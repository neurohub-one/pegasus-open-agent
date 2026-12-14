"""Pegasus — servidor HTTP local (127.0.0.1:4790), 100% stdlib. Ponto de entrada: python server.py"""
from __future__ import annotations

import http.server
import json
import logging
import logging.handlers
import mimetypes
import os
import re
import socketserver
import sqlite3
import sys
import time
import traceback
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import brain
import chat_store
import config
import groq_client
import vault

try:
    import opencode_bridge  # Camada 3 (opcional)
    _BRIDGE_ERROR = None
except ImportError as _e:  # módulo ainda não instalado
    opencode_bridge = None
    _BRIDGE_ERROR = str(_e)

log = logging.getLogger("pegasus")

MAX_JSON_BYTES = 2 * 1024 * 1024
MAX_AUDIO_BYTES = groq_client.MAX_AUDIO_BYTES + 1024
STATIC_FILES = {"/": "index.html", "/index.html": "index.html", "/styles.css": "styles.css", "/app.js": "app.js"}
MIME = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
        ".js": "application/javascript; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png",
        ".ico": "image/x-icon", ".json": "application/json; charset=utf-8", ".webmanifest": "application/manifest+json"}

PLACEHOLDER_HTML = """<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>Pegasus</title>
<style>body{background:#060608;color:#ffffff;font-family:'Segoe UI',system-ui,sans-serif;display:grid;
place-items:center;height:100vh;margin:0}main{max-width:520px;text-align:center}code{color:#ffffff}</style>
</head><body><main><h1>Pegasus</h1><p>Backend rodando em <code>127.0.0.1:{port}</code>.</p>
<p>Interface ainda não instalada: coloque <code>index.html</code>, <code>styles.css</code> e <code>app.js</code>
em <code>static/</code>.</p></main></body></html>"""


class HttpError(Exception):
    def __init__(self, status: int, message: str, **extra):
        super().__init__(message)
        self.status = status
        self.message = message
        self.extra = extra


# ------------------------------------------------------------------ logging sem segredos

class RedactingFormatter(logging.Formatter):
    def format(self, record):
        return config.redact(super().format(record))


def setup_logging() -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger("pegasus")
    if root.handlers:
        return
    root.setLevel(logging.INFO)
    fmt = RedactingFormatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    fh = logging.handlers.RotatingFileHandler(config.DATA_DIR / "pegasus.log", maxBytes=1_000_000,
                                              backupCount=3, encoding="utf-8")
    fh.setFormatter(fmt)
    root.addHandler(fh)
    if sys.stderr is not None and not sys.executable.lower().endswith("pythonw.exe"):
        sh = logging.StreamHandler(sys.stderr)
        sh.setFormatter(fmt)
        root.addHandler(sh)
    root.propagate = False


# ------------------------------------------------------------------ diagnósticos

def opencode_db_ok(cfg: dict) -> bool:
    path = Path(cfg["opencode_db_path"])
    if not path.is_file():
        return False
    try:
        conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=1.0)
        try:
            conn.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchall()
        finally:
            conn.close()
        return True
    except sqlite3.Error:
        return False


def health(cfg: dict) -> dict:
    return {
        "ok": True,
        "app": config.APP_NAME,
        "port": cfg["pegasus_port"],
        "groq_configured": bool(cfg["groq_api_key"]),
        "vault_ok": vault.ensure_vault(cfg["obsidian_vault_path"]),
        "opencode_cli_ok": Path(cfg["opencode_cli_path"]).is_file(),
        "opencode_db_ok": opencode_db_ok(cfg),
    }


# ------------------------------------------------------------------ handler

class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "Pegasus/1.0"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # pythonw não tem stderr
        log.debug("%s - %s", self.address_string(), fmt % args)

    # -------------------------------------------------- utilidades de resposta

    def _send(self, status: int, body: bytes, content_type: str, extra_headers=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if self.close_connection:
            self.send_header("Connection", "close")
        for k, v in (extra_headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def send_json(self, status: int, data: dict):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def send_error_json(self, status: int, message: str, **extra):
        payload = {"ok": False, "error": config.redact(message)}
        payload.update(extra)
        self.send_json(status, payload)

    # -------------------------------------------------- segurança de origem

    def _allowed_hosts(self):
        port = self.server.server_address[1]
        return {f"127.0.0.1:{port}", f"localhost:{port}"}

    def _check_origin(self) -> None:
        host = (self.headers.get("Host") or "").strip().lower()
        if host not in self._allowed_hosts():
            raise HttpError(403, "Host não permitido.")
        if self.command in ("GET", "HEAD"):
            return
        origin = (self.headers.get("Origin") or "").strip().lower()
        if origin and origin not in {f"http://{h}" for h in self._allowed_hosts()}:
            raise HttpError(403, "Origem não permitida.")

    # -------------------------------------------------- leitura do corpo

    def _read_body(self, limit: int) -> bytes:
        if "chunked" in (self.headers.get("Transfer-Encoding") or "").lower():
            raise HttpError(411, "Envie o corpo com Content-Length.")
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise HttpError(400, "Content-Length inválido.")
        if length < 0:
            raise HttpError(400, "Content-Length inválido.")
        if length > limit:
            self.close_connection = True
            raise HttpError(413, "Conteúdo grande demais.")
        data = b""
        while len(data) < length:
            chunk = self.rfile.read(length - len(data))
            if not chunk:
                break
            data += chunk
        return data

    def _json_body(self) -> dict:
        raw = self._read_body(MAX_JSON_BYTES)
        if not raw.strip():
            return {}
        try:
            data = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise HttpError(400, "JSON inválido no corpo da requisição.")
        if not isinstance(data, dict):
            raise HttpError(400, "O corpo deve ser um objeto JSON.")
        return data

    # -------------------------------------------------- despacho

    def do_GET(self):
        self._dispatch("GET")

    def do_HEAD(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_PUT(self):
        self._dispatch("PUT")

    def do_DELETE(self):
        self._dispatch("DELETE")

    def do_PATCH(self):
        self._dispatch("PATCH")

    def do_OPTIONS(self):
        self.send_error_json(405, "Método não permitido.")

    def _dispatch(self, method: str):
        started = time.perf_counter()
        try:
            self._check_origin()
            parts = urlsplit(self.path)
            path = unquote(parts.path)
            query = {k: v[0] for k, v in parse_qs(parts.query, keep_blank_values=True).items()}
            if path.startswith("/api/"):
                self._route_api(method, path.rstrip("/") or "/", query)
            elif method == "GET":
                self._serve_static(path)
            else:
                raise HttpError(405, "Método não permitido.")
        except HttpError as e:
            self._safe_error(e.status, e.message, **e.extra)
        except groq_client.GroqError as e:
            log.warning("Groq: %s (%s)", e.message, e.code)
            self._safe_error(e.status, e.message, code=e.code)
        except KeyError:
            log.error("Erro interno em %s %s\n%s", method, self.path, traceback.format_exc())
            self._safe_error(500, "Erro interno do Pegasus. Detalhes em data/pegasus.log.")
        except LookupError as e:
            self._safe_error(404, str(e) or "Não encontrado.")
        except FileNotFoundError as e:
            self._safe_error(404, str(e) or "Não encontrado.")
        except ValueError as e:
            self._safe_error(400, str(e) or "Requisição inválida.")
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except Exception:
            log.error("Erro interno em %s %s\n%s", method, self.path, traceback.format_exc())
            self._safe_error(500, "Erro interno do Pegasus. Detalhes em data/pegasus.log.")
        finally:
            log.debug("%s %s %.0fms", method, self.path, (time.perf_counter() - started) * 1000)

    def _safe_error(self, status, message, **extra):
        self.close_connection = True
        try:
            self.send_error_json(status, message, **extra)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    # -------------------------------------------------- estáticos

    def _serve_static(self, path: str):
        static_root = config.STATIC_DIR.resolve()
        name = STATIC_FILES.get(path)
        if name is None:
            rel = path[len("/static/"):] if path.startswith("/static/") else path.lstrip("/")
            name = rel
        target = (static_root / name).resolve()
        if not target.is_relative_to(static_root):
            raise HttpError(404, "Arquivo não encontrado.")
        if not target.is_file():
            if name == "index.html":
                port = self.server.server_address[1]
                body = PLACEHOLDER_HTML.replace("{port}", str(port)).encode("utf-8")
                return self._send(200, body, MIME[".html"])
            raise HttpError(404, "Arquivo não encontrado.")
        ctype = MIME.get(target.suffix.lower()) or mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        self._send(200, target.read_bytes(), ctype)

    # -------------------------------------------------- API

    def _route_api(self, method: str, path: str, q: dict):
        cfg = config.load_config()
        vp = cfg["obsidian_vault_path"]

        # ---- saúde e configuração
        if path == "/api/health" and method == "GET":
            return self.send_json(200, health(cfg))
        if path == "/api/config" and method == "GET":
            return self.send_json(200, config.public_config(cfg))
        if path == "/api/config" and method == "POST":
            return self._post_config(self._json_body())
        if path == "/api/config/test-groq" and method == "POST":
            body = self._json_body()
            key = str(body.get("groq_api_key") or "").strip()
            if not key or "•" in key:
                key = cfg["groq_api_key"]
            result = groq_client.test_connection(key)
            if result.get("ok"):
                return self.send_json(200, {"ok": True, "message": result["message"]})
            return self.send_error_json(result.get("status", 400), result.get("error", "Falha ao validar a chave."))
        if path == "/api/system/open-vault-folder" and method == "POST":
            self._read_body(MAX_JSON_BYTES)
            vault.ensure_vault(vp)
            if not config.IS_WINDOWS:
                raise HttpError(400, "Abrir a pasta do Vault só está disponível no Windows.")
            os.startfile(vp)  # type: ignore[attr-defined]
            return self.send_json(200, {"ok": True})

        # ---- conversas
        if path == "/api/chats" and method == "GET":
            chats = chat_store.list_chats(100)
            if opencode_bridge is not None:
                for c in chats:  # run "ativa" de outro processo do servidor: sem como saber, não pulsa
                    if c.get("oc_status") in ("starting", "running", "working") and c.get("opencode_run_id")                             and not opencode_bridge._is_process_alive(c["opencode_run_id"]):
                        c["oc_status"] = "unknown"
            return self.send_json(200, {"ok": True, "chats": chats})
        if path == "/api/chats" and method == "POST":
            self._read_body(MAX_JSON_BYTES)
            return self.send_json(201, {"ok": True, "chat": chat_store.create_chat()})
        m = re.fullmatch(r"/api/chats/([A-Za-z0-9_\-]{1,80})", path)
        if m:
            chat_id = m.group(1)
            if method == "GET":
                chat = chat_store.get_chat(chat_id)
                if not chat:
                    raise HttpError(404, "Conversa não encontrada.")
                return self.send_json(200, {"ok": True, "chat": chat, "messages": chat_store.get_messages(chat_id)})
            if method == "DELETE":
                if not chat_store.delete_chat(chat_id):
                    raise HttpError(404, "Conversa não encontrada.")
                return self.send_json(200, {"ok": True})
            if method == "PATCH":
                return self._patch_chat(chat_id, self._json_body())
        m = re.fullmatch(r"/api/chats/([A-Za-z0-9_\-]{1,80})/pin", path)
        if m and method == "POST":
            body = self._json_body()
            chat = chat_store.get_chat(m.group(1))
            if not chat:
                raise HttpError(404, "Conversa não encontrada.")
            pinned = body["pinned"] if isinstance(body.get("pinned"), bool) else not chat["pinned"]
            return self._patch_chat(chat["id"], {"pinned": pinned})
        if path == "/api/chat" and method == "POST":
            return self.send_json(200, brain.handle_chat(cfg, self._json_body()))

        # ---- voz
        if path == "/api/transcribe" and method == "POST":
            ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            if ctype not in groq_client.AUDIO_TYPES:
                raise HttpError(415, "Envie o áudio bruto com Content-Type audio/webm, audio/ogg, audio/wav ou audio/mp4.")
            if not cfg["groq_api_key"]:
                self._read_body(MAX_AUDIO_BYTES)
                raise HttpError(400, "Chave Groq não configurada. Abra Configurações e cole sua GROQ_API_KEY.",
                                code="groq_key_missing")
            audio = self._read_body(MAX_AUDIO_BYTES)
            filename = os.path.basename(self.headers.get("X-Filename") or "") or "gravacao.webm"
            result = groq_client.transcribe_audio(cfg, audio, ctype, filename)
            return self.send_json(200, {"ok": True, **result})

        # ---- Vault
        if path == "/api/vault/tree" and method == "GET":
            return self.send_json(200, vault.get_tree(vp, q.get("q")))
        if path == "/api/vault/note":
            if method == "GET":
                return self.send_json(200, {"ok": True, **vault.read_note(vp, q.get("path", ""))})
            if method == "POST":
                body = self._json_body()
                folder = body.get("folder") or "01-Inbox"
                if folder not in vault.FOLDERS:
                    raise HttpError(400, "Pasta inválida. Use uma das 4 pastas canônicas do Vault.")
                title = str(body.get("title") or "").strip() or vault.title_from_text(body.get("content") or "")
                rel = vault.create_note(vp, folder, title, str(body.get("content") or ""))
                return self.send_json(201, {"ok": True, "path": rel})
            if method == "PUT":
                body = self._json_body()
                if not isinstance(body.get("content"), str):
                    raise HttpError(400, "Campo 'content' obrigatório.")
                rel = vault.update_note(vp, str(body.get("path") or ""), body["content"])
                return self.send_json(200, {"ok": True, "path": rel})
            if method == "DELETE":
                vault.delete_note(vp, q.get("path", ""))
                return self.send_json(200, {"ok": True})
        if path == "/api/vault/memory":
            if method == "GET":
                return self.send_json(200, {"ok": True, "path": vault.MEMORY_FILE,
                                            "content": vault.read_memory(vp, max_chars=None)})
            if method == "PUT":
                body = self._json_body()
                if not isinstance(body.get("content"), str):
                    raise HttpError(400, "Campo 'content' obrigatório.")
                rel = vault.update_memory(vp, content=body["content"])
                return self.send_json(200, {"ok": True, "path": rel})
        if path == "/api/vault/quick-save" and method == "POST":
            body = self._json_body()
            res = vault.quick_save_inbox(vp, str(body.get("content") or ""), body.get("title"),
                                         str(body.get("source") or "chat"))
            return self.send_json(201, {"ok": True, **res})

        # ---- OpenCode (Camada 3)
        if path.startswith("/api/opencode/"):
            return self._opencode(method, path, q, cfg)

        raise HttpError(404, "Endpoint não encontrado.")

    def _patch_chat(self, chat_id: str, body: dict):
        if not chat_store.get_chat(chat_id):
            raise HttpError(404, "Conversa não encontrada.")
        updates = {}
        if "pinned" in body:
            if not isinstance(body["pinned"], bool):
                raise HttpError(400, "Campo 'pinned' deve ser true ou false.")
            updates["pinned"] = body["pinned"]
        if "title" in body:
            title = str(body.get("title") or "").strip()
            if not title:
                raise HttpError(400, "O título não pode ficar vazio.")
            updates["title"] = title
        if not updates:
            raise HttpError(400, "Nada para atualizar: envie 'pinned' e/ou 'title'.")
        return self.send_json(200, {"ok": True, "chat": chat_store.update_chat(chat_id, **updates)})

    def _post_config(self, body: dict):
        updates = {k: body[k] for k in ("groq_api_key", "groq_chat_model", "auto_send_voice",
                                         "opencode_default_agent", "opencode_workdir") if k in body}
        cfg = config.save_config(updates)
        if body.get("startup_enabled") is not None:
            wanted = bool(body.get("startup_enabled"))
            if wanted != config.is_startup_enabled():
                try:
                    config.set_startup_enabled(wanted)
                except RuntimeError as e:
                    raise HttpError(400, str(e))
                except Exception as e:
                    log.error("Falha ao alterar inicialização com o Windows: %s", e)
                    raise HttpError(500, "Não foi possível alterar a inicialização com o Windows.")
        return self.send_json(200, config.public_config(cfg))

    def _opencode(self, method: str, path: str, q: dict, cfg: dict):
        if opencode_bridge is None:
            if method in ("POST", "PUT"):
                self._read_body(MAX_JSON_BYTES)
            raise HttpError(501, "Módulo OpenCode ainda não instalado")
        action = path[len("/api/opencode/"):]
        m = re.fullmatch(r"chat/([A-Za-z0-9_\-]{1,80})/live", action)
        if m and method == "GET":
            return self.send_json(200, opencode_bridge.get_chat_live(cfg, m.group(1)))
        routes = {
            ("POST", "chat"): (lambda: opencode_bridge.chat_turn(cfg, self._json_body()), 202),
            ("GET", "agents"): (lambda: opencode_bridge.list_agents(cfg), 200),
            ("POST", "prepare-spec"): (lambda: opencode_bridge.prepare_spec(cfg, self._json_body()), 200),
            ("POST", "run"): (lambda: opencode_bridge.start_run(cfg, self._json_body()), 202),
            ("GET", "status"): (lambda: opencode_bridge.get_status(cfg, q.get("run_id") or None), 200),
            ("POST", "save-summary"): (lambda: opencode_bridge.save_summary(cfg, str(self._json_body().get("run_id") or "")), 200),
        }
        entry = routes.get((method, action))
        if not entry:
            raise HttpError(404, "Endpoint não encontrado.")
        fn, status = entry
        result = fn()
        if not isinstance(result, dict):
            result = {"ok": True, "data": result}
        status = int(result.pop("status_code", status))
        result.setdefault("ok", True)
        if result.get("ok") is False and status < 400:
            status = 400
        return self.send_json(status, result)


# ------------------------------------------------------------------ servidor

class PegasusServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True
    # No Windows SO_REUSEADDR permite dois processos na mesma porta: manter desligado lá.
    allow_reuse_address = not config.IS_WINDOWS
    request_queue_size = 32

    def server_bind(self):
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = host  # evita socket.getfqdn() (lento no Windows)
        self.server_port = port


def create_server(host=None, port=None) -> PegasusServer:
    cfg = config.load_config()
    return PegasusServer((config.LOOPBACK, int(port if port is not None else cfg["pegasus_port"])), Handler)


def startup() -> None:
    config.ensure_env()
    setup_logging()
    log.info("Pasta de dados: %s", config.DATA_DIR)
    if config.is_cloud_synced(config.DATA_DIR):
        log.warning("PEGASUS_DATA_DIR está numa pasta sincronizada (ex.: OneDrive). "
                    "O SQLite pode travar; prefira %s.", config.default_data_dir())
    # Migração única de app/data para PEGASUS_DATA_DIR. Ignorada quando a variável de ambiente
    # é definida explicitamente (testes e usos avançados), para nunca copiar dados reais para lá.
    if not os.environ.get("PEGASUS_DATA_DIR"):
        try:
            if config.migrate_legacy_data():
                log.info("Banco copiado de %s para %s.", config.LEGACY_DATA_DIR, config.DATA_DIR)
        except Exception as e:
            log.warning("Falha ao migrar o banco antigo (nada foi apagado): %s", e)
    chat_store.init()
    cfg = config.load_config()
    if not vault.ensure_vault(cfg["obsidian_vault_path"]):
        log.warning("Vault indisponível em %s", cfg["obsidian_vault_path"])
    if opencode_bridge is None:
        log.info("opencode_bridge ausente (%s): endpoints /api/opencode/* respondem 501.", _BRIDGE_ERROR)
    elif hasattr(opencode_bridge, "init"):
        try:
            opencode_bridge.init(cfg)
        except Exception as e:
            log.warning("Falha ao iniciar opencode_bridge: %s", e)


def main() -> int:
    startup()
    cfg = config.load_config()
    try:
        httpd = create_server()
    except OSError as e:
        log.error("Não foi possível abrir 127.0.0.1:%s (%s). Outro Pegasus já está rodando?", cfg["pegasus_port"], e)
        return 1
    log.info("Pegasus ouvindo em http://127.0.0.1:%s", httpd.server_address[1])
    try:
        httpd.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
