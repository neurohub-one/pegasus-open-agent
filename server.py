"""Pegasus — servidor HTTP local (127.0.0.1:4790) com FastAPI + Uvicorn. Ponto de entrada: python server.py

Fase 1: o `http.server` feito à mão foi trocado pelo FastAPI, mantendo as mesmas 28 rotas, os mesmos
formatos de resposta ({"ok": false, "error": ...}), a checagem de Host/Origin e os limites de corpo.
"""
from __future__ import annotations

import asyncio
import json
import logging
import logging.handlers
import mimetypes
import os
import re
import socket
import sqlite3
import sys
import threading
import time
import traceback
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.routing import APIRoute
from starlette.concurrency import run_in_threadpool
from starlette.responses import Response, StreamingResponse

import agentes
import autoedicao
import brain
import celular
import chat_store
import config
import importador
import conhecimento
import conselho
import diagnostico
import midia
import modos
import oticas
import evolucao
import pendentes
import perfil
import leitura
import groq_client
import indice
import projetos
import providers
import vault
import voz
import voz_propria
from maos import aprovacoes as maos_aprovacoes
from maos import ferramentas as maos_ferramentas  # noqa: F401  (registra quem executa cada pedido)
from maos import arquivos as maos_arquivos
from maos import liberar as maos_liberar
from maos import permissoes as maos_permissoes
from maos import pty_terminal
from maos import claude_code as maos_claude
from maos import sessoes as maos_sessoes
from maos import vinculo as maos_vinculo
from maos import registro as maos_registro
from providers.base import ProviderError

try:
    import opencode_bridge  # Camada 3 (opcional)
    _BRIDGE_ERROR = None
except ImportError as _e:  # módulo ainda não instalado
    opencode_bridge = None
    _BRIDGE_ERROR = str(_e)

log = logging.getLogger("pegasus")

MAX_JSON_BYTES = 2 * 1024 * 1024
MAX_AUDIO_BYTES = groq_client.MAX_AUDIO_BYTES + 1024
# A interface nova (Fase 3, React + TypeScript, compilada de ui/ para static/nova/) é a tela principal, no /.
# /nova continua funcionando para quem já tem o endereço salvo; a tela antiga fica em /antiga.
STATIC_FILES = {"/": "nova/index.html", "/nova": "nova/index.html", "/nova/": "nova/index.html",
                "/antiga": "index.html", "/antiga/": "index.html", "/index.html": "index.html",
                "/styles.css": "styles.css", "/app.js": "app.js"}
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
    from providers import opencode as oc_paths
    path = oc_paths.achar_db(cfg)
    if not path:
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
        "ai": providers.status(cfg),
        "indice": indice.status(cfg),
        "vault_ok": vault.ensure_vault(cfg["obsidian_vault_path"]),
        "opencode_cli_ok": providers.PROVIDERS["opencode"].achar_cli(cfg) is not None,
        "opencode_db_ok": opencode_db_ok(cfg),
    }


# ------------------------------------------------------------------ respostas

SECURITY_HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


def json_response(status: int, data: dict) -> Response:
    body = json.dumps(data, ensure_ascii=False).encode("utf-8")
    return Response(body, status_code=status, media_type="application/json; charset=utf-8")


def error_response(status: int, message: str, **extra) -> Response:
    payload = {"ok": False, "error": config.redact(message)}
    payload.update(extra)
    return json_response(status, payload)


# ------------------------------------------------------------------ segurança de origem

def _allowed_hosts(request: Request) -> set[str]:
    port = (request.scope.get("server") or ("", 0))[1]
    return {f"127.0.0.1:{port}", f"localhost:{port}"}


def check_origin(request: Request) -> None:
    allowed = _allowed_hosts(request)
    host = (request.headers.get("host") or "").strip().lower()
    if celular.eh_de_fora(request.headers, host, allowed):
        # Pedido que chegou pelo `tailscale serve` (celular). Regras em celular.py.
        request.state.de_fora = True
        celular.checar_pedido(config.load_config(), request.method, request.url.path, host,
                              (request.headers.get("origin") or "").strip().lower(),
                              request.cookies.get(celular.COOKIE))
        return
    request.state.de_fora = False
    if host not in allowed:
        raise HttpError(403, "Host não permitido.")
    if request.method in ("GET", "HEAD"):
        return
    origin = (request.headers.get("origin") or "").strip().lower()
    if origin and origin not in {f"http://{h}" for h in allowed}:
        raise HttpError(403, "Origem não permitida.")


# ------------------------------------------------------------------ leitura do corpo

async def read_body(request: Request, limit: int) -> bytes:
    if "chunked" in (request.headers.get("transfer-encoding") or "").lower():
        raise HttpError(411, "Envie o corpo com Content-Length.")
    try:
        length = int(request.headers.get("content-length") or 0)
    except ValueError:
        raise HttpError(400, "Content-Length inválido.")
    if length < 0:
        raise HttpError(400, "Content-Length inválido.")
    if length > limit:
        raise HttpError(413, "Conteúdo grande demais.")
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > limit:
            raise HttpError(413, "Conteúdo grande demais.")
    return bytes(data)


async def json_body(request: Request) -> dict:
    raw = await read_body(request, MAX_JSON_BYTES)
    if not raw.strip():
        return {}
    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise HttpError(400, "JSON inválido no corpo da requisição.")
    if not isinstance(data, dict):
        raise HttpError(400, "O corpo deve ser um objeto JSON.")
    return data


def _query(request: Request) -> dict:
    return {k: v for k, v in request.query_params.items()}


async def call(fn, *args, **kwargs):
    """Roda código bloqueante (disco, SQLite, Groq, OpenCode) fora do loop de eventos."""
    return await run_in_threadpool(fn, *args, **kwargs)


# ------------------------------------------------------------------ rota com tratamento de erros

class PegasusRoute(APIRoute):
    """Toda rota passa por aqui: checa Host/Origin, converte exceções no JSON de erro do Pegasus
    (mesmo mapeamento do servidor antigo) e põe os cabeçalhos de segurança."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "GET" in self.methods:
            self.methods.add("HEAD")  # como o servidor antigo: HEAD responde igual ao GET, sem corpo

    def get_route_handler(self):
        original = super().get_route_handler()

        async def handler(request: Request) -> Response:
            started = time.perf_counter()
            try:
                check_origin(request)
                response = await original(request)
            except HttpError as e:
                response = error_response(e.status, e.message, **e.extra)
            except celular.CelularErro as e:
                response = error_response(e.status, e.message)
            except celular.PrecisaEntrar:
                if request.url.path.startswith("/api/"):
                    response = error_response(401, "Entre com a senha do celular.", code="precisa_entrar")
                else:
                    response = Response(status_code=303, headers={"Location": celular.LOGIN_PATH})
            except ProviderError as e:
                log.warning("IA (%s): %s (%s)", e.provider or "?", e.message, e.code)
                response = error_response(e.status, e.message, code=e.code)
            except autoedicao.AutoedicaoErro as e:
                response = error_response(e.status, e.message)
            except maos_aprovacoes.AprovacaoErro as e:
                response = error_response(e.status, e.message)
            except maos_permissoes.PermissaoNegada as e:
                response = error_response(403, str(e))
            except maos_arquivos.ArquivoErro as e:
                response = error_response(400, e.message)
            except KeyError:
                log.error("Erro interno em %s %s\n%s", request.method, request.url.path, traceback.format_exc())
                response = error_response(500, "Erro interno do Pegasus. Detalhes em pegasus.log, na pasta de dados do Pegasus.")
            except (LookupError, FileNotFoundError) as e:
                response = error_response(404, str(e) or "Não encontrado.")
            except ValueError as e:
                response = error_response(400, str(e) or "Requisição inválida.")
            except asyncio.CancelledError:
                raise
            except Exception:
                log.error("Erro interno em %s %s\n%s", request.method, request.url.path, traceback.format_exc())
                response = error_response(500, "Erro interno do Pegasus. Detalhes em pegasus.log, na pasta de dados do Pegasus.")
            finally:
                log.debug("%s %s %.0fms", request.method, request.url.path, (time.perf_counter() - started) * 1000)
            for k, v in SECURITY_HEADERS.items():
                response.headers.setdefault(k, v)
            return response

        return handler


class StripApiTrailingSlash:
    """`/api/chats/` vale o mesmo que `/api/chats`, como no servidor antigo."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            path = scope.get("path") or ""
            if path.startswith("/api/") and len(path) > 5 and path.endswith("/"):
                scope = dict(scope, path=path.rstrip("/"))
        await self.app(scope, receive, send)


CHAT_ID_RE = re.compile(r"[A-Za-z0-9_\-]{1,80}")


def _chat_id(chat_id: str) -> str:
    if not CHAT_ID_RE.fullmatch(chat_id):
        raise HttpError(404, "Endpoint não encontrado.")
    return chat_id


async def _terminal_por_chave(ws: WebSocket, cfg: dict, lista, chave: str) -> None:
    """Fase 6: terminal da conversa ou do projeto. O shell vive no gerenciador e sobrevive à janela; esta
    conexão só assiste (e escreve, se for a janela escritora). Host e Origin já foram conferidos."""
    try:
        info = await call(maos_vinculo.da_chave, cfg, chave)
        if info["erro"]:
            raise maos_permissoes.PermissaoNegada(info["erro"])
        _, cwd = maos_permissoes.resolver(cfg, info["pasta"], raizes_cache=lista)  # S2: conferida a cada abertura
        if not cwd.is_dir():
            raise maos_permissoes.PermissaoNegada("A pasta não existe.")
        sg, nova = await call(maos_sessoes.gerenciador.obter_ou_abrir, cfg, chave, str(cwd), info["pasta"])
    except (maos_permissoes.PermissaoNegada, pty_terminal.TerminalIndisponivel, maos_sessoes.LimiteTerminais,
            LookupError, ValueError) as e:
        await ws.send_json({"type": "erro", "mensagem": str(e)})
        await ws.close(code=1000)
        return
    except Exception:
        log.error("Falha ao abrir o terminal\n%s", traceback.format_exc())
        await ws.send_json({"type": "erro", "mensagem": "Não foi possível abrir o terminal. Detalhes em pegasus.log."})
        await ws.close(code=1011)
        return
    loop = asyncio.get_running_loop()
    fila: asyncio.Queue = asyncio.Queue()
    janela = maos_sessoes.Janela(lambda m: loop.call_soon_threadsafe(fila.put_nowait, m))
    historico, escritor = sg.conectar(janela)
    if not nova:
        maos_registro.anotar("terminal_reconectado", chave=chave, pasta=sg.pasta)
    await ws.send_json({"type": "sessao", "nova": nova, "pasta": sg.pasta, "escritor": escritor})
    if historico:
        await ws.send_text(historico)

    async def saida():
        while True:
            m = await fila.get()
            if m is None:
                await ws.send_json({"type": "fim"})
                return
            if isinstance(m, dict):
                await ws.send_json(m)
            else:
                await ws.send_text(m)

    tarefa = asyncio.create_task(saida())
    try:
        while True:
            msg = json.loads(await ws.receive_text())
            tipo = msg.get("type")
            if tipo == "input" and isinstance(msg.get("data"), str):
                sg.escrever(janela, msg["data"][:65536])
            elif tipo == "resize":
                sg.redimensionar(janela, int(msg.get("rows") or 24), int(msg.get("cols") or 80))
            elif tipo == "assumir":
                sg.assumir(janela)
            elif tipo == "encerrar":
                await call(maos_sessoes.gerenciador.encerrar, chave, "pessoa")
            elif tipo == "claude" and sg.escritora == janela.id:  # botão da pessoa: vale como digitado por ela
                cmd = await call(maos_claude.comando, cfg, msg.get("continuar") is True)
                if cmd and sg.escrever(janela, cmd):
                    maos_registro.anotar("claude_code_iniciado", chave=chave, pasta=sg.pasta,
                                         continuar=msg.get("continuar") is True)
    except (WebSocketDisconnect, ValueError, RuntimeError):
        pass
    finally:
        sg.desconectar(janela)
        tarefa.cancel()


def _patch_chat(chat_id: str, body: dict) -> Response:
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
    if "project_id" in body:
        pid = body["project_id"]
        if pid is not None and not (isinstance(pid, str) and projetos.get_project(pid)):
            raise HttpError(404, "Projeto não encontrado.")
        updates["project_id"] = pid
    if "pasta" in body:  # Fase 6: pasta vinculada (só dentro das pastas permitidas)
        updates["pasta"] = maos_vinculo.validar(config.load_config(), body["pasta"])
    if not updates:
        raise HttpError(400, "Nada para atualizar: envie 'pinned', 'title', 'project_id' e/ou 'pasta'.")
    return json_response(200, {"ok": True, "chat": chat_store.update_chat(chat_id, **updates)})


def _post_config(body: dict) -> Response:
    updates = {k: body[k] for k in ("groq_api_key", "groq_chat_model", "auto_send_voice",
                                     "opencode_default_agent", "opencode_workdir",
                                     "anthropic_api_key", "gemini_api_key", "chat_provedor",
                                     "groq_reserva_conversa", "limite_mensal_usd", "conferente",
                                     "maos", "maos_pastas", "maos_tempo_limite", "perfil_ativo",
                                     "voz_motor", "voz_kokoro", "voz_velocidade", "voz_propria_url",
                                     "pendentes_pasta", "pesquisa", "pesquisa_reserva",
                                     "celular_ativo", "celular_endereco",
                                     "midia_modelo_imagem", "midia_modelo_video", "midia_comfy_url",
                                     "midia_fluxo_imagem", "midia_fluxo_video") if k in body}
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
    return json_response(200, config.public_config(cfg))


def _serve_static(path: str, port: int) -> Response:
    static_root = config.STATIC_DIR.resolve()
    name = STATIC_FILES.get(path)
    if name is None:
        name = path[len("/static/"):] if path.startswith("/static/") else path.lstrip("/")
    target = (static_root / name).resolve()
    if not target.is_relative_to(static_root):
        raise HttpError(404, "Arquivo não encontrado.")
    if not target.is_file():
        if name == "index.html":
            body = PLACEHOLDER_HTML.replace("{port}", str(port)).encode("utf-8")
            return Response(body, media_type=MIME[".html"])
        raise HttpError(404, "Arquivo não encontrado.")
    ctype = MIME.get(target.suffix.lower()) or mimetypes.guess_type(target.name)[0] or "application/octet-stream"
    return Response(target.read_bytes(), media_type=ctype)


# ------------------------------------------------------------------ app e rotas (28)

def create_app() -> FastAPI:
    app = FastAPI(title="Pegasus", docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False)
    app.router.route_class = PegasusRoute
    r = app.router

    # ---- saúde e configuração
    @r.get("/api/health")
    async def get_health():
        return json_response(200, await call(health, config.load_config()))

    @r.get("/api/config")
    async def get_config():
        return json_response(200, config.public_config(config.load_config()))

    @r.post("/api/config")
    async def post_config(request: Request):
        body = await json_body(request)
        return await call(_post_config, body)

    @r.post("/api/config/test-groq")
    async def test_groq(request: Request):
        body = await json_body(request)
        key = str(body.get("groq_api_key") or "").strip()
        if not key or "•" in key:
            key = config.load_config()["groq_api_key"]
        result = await call(groq_client.test_connection, key)
        if result.get("ok"):
            return json_response(200, {"ok": True, "message": result["message"]})
        return error_response(result.get("status", 400), result.get("error", "Falha ao validar a chave."))

    @r.post("/api/config/test-provider")
    async def test_provider(request: Request):
        body = await json_body(request)
        name = str(body.get("provider") or "")
        if name not in providers.PROVIDERS:
            raise HttpError(400, "Provedor inválido. Use claude, gemini ou groq.")
        key_field = {"claude": "anthropic_api_key", "gemini": "gemini_api_key", "groq": "groq_api_key"}[name]
        key = str(body.get("api_key") or "").strip()
        if not key or "•" in key:
            key = None  # usa a chave já salva
        result = await call(providers.get(name).test_key, config.load_config(), key)
        if result.get("ok"):
            return json_response(200, {"ok": True, "message": result["message"]})
        return error_response(result.get("status", 400), result.get("error", "Falha ao validar a chave."),
                              field=key_field)

    @r.post("/api/system/open-vault-folder")
    async def open_vault_folder(request: Request):
        await read_body(request, MAX_JSON_BYTES)
        vp = config.load_config()["obsidian_vault_path"]
        await call(vault.ensure_vault, vp)
        if not config.IS_WINDOWS:
            raise HttpError(400, "Abrir a pasta do Vault só está disponível no Windows.")
        os.startfile(vp)  # type: ignore[attr-defined]
        return json_response(200, {"ok": True})

    # ---- conversas
    @r.get("/api/chats")
    async def list_chats():
        chats = await call(chat_store.list_chats, 100)
        if opencode_bridge is not None:
            for c in chats:  # run "ativa" de outro processo do servidor: sem como saber, não pulsa
                if c.get("oc_status") in ("starting", "running", "working") and c.get("opencode_run_id") \
                        and not opencode_bridge._is_process_alive(c["opencode_run_id"]):
                    c["oc_status"] = "unknown"
        return json_response(200, {"ok": True, "chats": chats})

    @r.post("/api/chats")
    async def create_chat(request: Request):
        await read_body(request, MAX_JSON_BYTES)
        return json_response(201, {"ok": True, "chat": await call(chat_store.create_chat)})

    @r.get("/api/chats/{chat_id}")
    async def get_chat(chat_id: str):
        chat_id = _chat_id(chat_id)
        chat = await call(chat_store.get_chat, chat_id)
        if not chat:
            raise HttpError(404, "Conversa não encontrada.")
        return json_response(200, {"ok": True, "chat": chat, "messages": await call(chat_store.get_messages, chat_id)})

    @r.delete("/api/chats/{chat_id}")
    async def delete_chat(chat_id: str):
        """Manda para a lixeira (volta em até 30 dias) e recusa os pedidos de aprovação pendentes."""
        try:
            r_ = await call(importador.apagar_conversa, _chat_id(chat_id))
        except FileNotFoundError as e:
            raise HttpError(404, str(e)) from e
        maos_sessoes.gerenciador.encerrar(f"chat:{_chat_id(chat_id)}", "exclusao")
        return json_response(200, {"ok": True, **r_})

    @r.post("/api/chats/{chat_id}/guardar")
    async def guardar_chat(chat_id: str, request: Request):
        """Guarda a conversa no Vault (resumo, ideias, decisões, notas ligadas) e manda para a lixeira."""
        body = await json_body(request)
        try:
            r_ = await call(importador.guardar_conversa, config.load_config(), _chat_id(chat_id),
                            resumir_com_ia=bool(body.get("resumir", True)),
                            ideias_na_inbox=bool(body.get("ideias_na_inbox", False)))
        except FileNotFoundError as e:
            raise HttpError(404, str(e)) from e
        maos_sessoes.gerenciador.encerrar(f"chat:{_chat_id(chat_id)}", "exclusao")
        return json_response(200, {"ok": True, **r_})

    @r.get("/api/lixeira")
    async def lixeira():
        await call(chat_store.limpar_lixeira)
        return json_response(200, {"ok": True, "chats": await call(chat_store.listar_lixeira),
                                   "dias": chat_store.LIXEIRA_DIAS})

    @r.post("/api/lixeira/{chat_id}/restaurar")
    async def lixeira_restaurar(chat_id: str):
        if not await call(chat_store.restaurar, _chat_id(chat_id)):
            raise HttpError(404, "Conversa não está na lixeira.")
        return json_response(200, {"ok": True, "chat": await call(chat_store.get_chat, _chat_id(chat_id))})

    @r.delete("/api/lixeira/{chat_id}")
    async def lixeira_apagar(chat_id: str):
        """Apaga de vez, sem volta. Só vale para conversa que já está na lixeira."""
        chat_id = _chat_id(chat_id)
        if not await call(chat_store.get_chat, chat_id, True) or await call(chat_store.get_chat, chat_id):
            raise HttpError(404, "Conversa não está na lixeira.")
        await call(chat_store.delete_chat, chat_id)
        return json_response(200, {"ok": True})

    # ---- Fase 7: diário de sinais do espelho (local; nada daqui vai para a IA nem para o Vault)
    @r.get("/api/perfil")
    async def perfil_diario(request: Request):
        try:
            dias = min(max(int(_query(request).get("dias") or 30), 1), perfil.MAX_DIAS)
        except ValueError:
            raise HttpError(400, "Período inválido.")
        cfg = config.load_config()
        return json_response(200, {"ok": True, "ativo": perfil.ativo(cfg),
                                   "resumo": await call(perfil.resumo, dias),
                                   "sinais": await call(perfil.listar, dias, 200),
                                   "termometro": await call(perfil.termometro),
                                   "retrato": await call(perfil.ultimo_retrato)})

    @r.post("/api/perfil/retrato")
    async def perfil_retrato():
        """Escreve o retrato agora (o automático é semanal). Só Claude ou Gemini, nunca o Groq."""
        try:
            return json_response(200, {"ok": True, "retrato": await call(perfil.gerar_retrato, config.load_config())})
        except perfil.PerfilErro as e:
            raise HttpError(400, str(e))

    @r.delete("/api/perfil/sinais")
    async def perfil_apagar_tudo():
        return json_response(200, {"ok": True, "apagados": await call(perfil.apagar_tudo)})

    @r.delete("/api/perfil/sinais/{sid}")
    async def perfil_apagar(sid: str):
        if not sid.isdigit() or not await call(perfil.apagar, int(sid)):
            raise HttpError(404, "Sinal não encontrado.")
        return json_response(200, {"ok": True})

    # ---- Fase 7 (parte 4): ciclo de evolução e lembretes (só aplica com a aprovação da pessoa)
    @r.get("/api/evolucao")
    async def evolucao_estado():
        return json_response(200, {"ok": True, **await call(evolucao.estado, config.load_config())})

    @r.post("/api/evolucao/sugestoes/{sid}/{acao}")
    async def evolucao_decidir(sid: str, acao: str):
        if not sid.isdigit() or acao not in ("aceitar", "recusar"):
            raise HttpError(404, "Sugestão não encontrada.")
        try:
            r_ = await call(evolucao.decidir, int(sid), acao == "aceitar")
        except evolucao.EvolucaoErro as e:
            raise HttpError(404, str(e))
        return json_response(200, {"ok": True, **r_})

    @r.delete("/api/evolucao/preferencias/{pid}")
    async def evolucao_remover_preferencia(pid: str):
        if not pid.isdigit() or not await call(evolucao.remover_preferencia, int(pid)):
            raise HttpError(404, "Preferência não encontrada.")
        return json_response(200, {"ok": True})

    @r.post("/api/evolucao/lembretes/{lid}/feito")
    async def evolucao_lembrete_feito(lid: str):
        if not lid.isdigit() or not await call(evolucao.lembrete_feito, int(lid)):
            raise HttpError(404, "Lembrete não encontrado.")
        return json_response(200, {"ok": True})

    @r.delete("/api/evolucao/lembretes/{lid}")
    async def evolucao_remover_lembrete(lid: str):
        if not lid.isdigit() or not await call(evolucao.remover_lembrete, int(lid)):
            raise HttpError(404, "Lembrete não encontrado.")
        return json_response(200, {"ok": True})

    @r.patch("/api/chats/{chat_id}")
    async def patch_chat(chat_id: str, request: Request):
        chat_id = _chat_id(chat_id)
        return await call(_patch_chat, chat_id, await json_body(request))

    # ---- Fase 8: voz natural local (Kokoro). O texto vira áudio no computador; nada sai dele.
    @r.get("/api/voz")
    async def voz_status():
        return json_response(200, {"ok": True, **await call(voz.status, config.load_config())})

    @r.post("/api/voz/falar")
    async def voz_falar(request: Request):
        body = await json_body(request)
        try:
            audio = await call(voz.falar, config.load_config(), str(body.get("texto") or ""))
        except voz.VozErro as e:
            raise HttpError(e.status, e.message)
        return Response(audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})

    # ---- voz própria (XTTS v2 num servidor à parte, só neste PC): gravações e status
    def _vp(fn, *a):
        try:
            return fn(*a)
        except voz_propria.VozPropriaErro as e:
            raise HttpError(e.status, e.message)

    @r.get("/api/voz/minha")
    async def voz_minha_status():
        return json_response(200, {"ok": True, **await call(voz_propria.status, config.load_config())})

    @r.post("/api/voz/minha")
    async def voz_minha_enviar(request: Request):
        from urllib.parse import unquote
        dados = await read_body(request, voz_propria.MAX_ARQUIVO)
        nome = unquote(request.headers.get("x-filename") or "")
        return json_response(200, {"ok": True, "amostra": await call(_vp, voz_propria.guardar, nome, dados)})

    @r.delete("/api/voz/minha/{nome}")
    async def voz_minha_apagar(nome: str):
        return json_response(200, {"ok": await call(_vp, voz_propria.apagar, nome)})

    @r.post("/api/voz/baixar")
    async def voz_baixar():
        try:
            return json_response(200, {"ok": True, "download": await call(voz.baixar_modelo)})
        except voz.VozErro as e:
            raise HttpError(e.status, e.message)

    # ---- projetos (Fase 3): instruções, arquivos e notas fixas
    @r.get("/api/projects")
    async def list_projects():
        return json_response(200, {"ok": True, "projects": await call(projetos.list_projects)})

    @r.post("/api/projects")
    async def create_project(request: Request):
        body = await json_body(request)
        vp = config.load_config()["obsidian_vault_path"]
        return json_response(201, {"ok": True, "project": await call(projetos.create_project, vp, body)})

    @r.get("/api/projects/{project_id}")
    async def get_project(project_id: str):
        project = await call(projetos.get_project, _chat_id(project_id))
        if not project:
            raise HttpError(404, "Projeto não encontrado.")
        return json_response(200, {"ok": True, "project": project})

    @r.patch("/api/projects/{project_id}")
    async def patch_project(project_id: str, request: Request):
        body = await json_body(request)
        if "pasta" in body:
            body["pasta"] = await call(maos_vinculo.validar, config.load_config(), body["pasta"])
        vp = config.load_config()["obsidian_vault_path"]
        return json_response(200, {"ok": True, "project": await call(projetos.update_project, vp, _chat_id(project_id), body)})

    @r.delete("/api/projects/{project_id}")
    async def delete_project(project_id: str):
        await call(projetos.delete_project, _chat_id(project_id))
        maos_sessoes.gerenciador.encerrar(f"projeto:{_chat_id(project_id)}", "exclusao")
        return json_response(200, {"ok": True})

    @r.post("/api/projects/{project_id}/files")
    async def add_project_file(project_id: str, request: Request):
        body = await json_body(request)
        return json_response(201, {"ok": True, "project": await call(projetos.add_file, _chat_id(project_id), body)})

    @r.delete("/api/projects/{project_id}/files/{file_id}")
    async def delete_project_file(project_id: str, file_id: str):
        return json_response(200, {"ok": True, "project": await call(projetos.delete_file, _chat_id(project_id), _chat_id(file_id))})

    @r.post("/api/chats/{chat_id}/pin")
    async def pin_chat(chat_id: str, request: Request):
        chat_id = _chat_id(chat_id)
        body = await json_body(request)
        chat = await call(chat_store.get_chat, chat_id)
        if not chat:
            raise HttpError(404, "Conversa não encontrada.")
        pinned = body["pinned"] if isinstance(body.get("pinned"), bool) else not chat["pinned"]
        return await call(_patch_chat, chat["id"], {"pinned": pinned})

    @r.post("/api/chat")
    async def post_chat(request: Request):
        body = await json_body(request)
        return json_response(200, await call(brain.handle_chat, config.load_config(), body))

    @r.post("/api/chat/stream")
    async def post_chat_stream(request: Request):
        """Mesmo que /api/chat, mas em Server-Sent Events: `delta` (texto parcial), `actions` (gravações),
        `done` (resposta final, igual à do /api/chat) ou `error`."""
        body = await json_body(request)
        cfg = config.load_config()
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue()

        def emit(event: dict) -> None:
            loop.call_soon_threadsafe(queue.put_nowait, event)

        def worker() -> None:
            try:
                emit({"type": "done", **brain.handle_chat(cfg, body, on_event=emit)})
            except HttpError as e:
                emit({"type": "error", "status": e.status, "error": config.redact(e.message)})
            except ProviderError as e:
                log.warning("IA (%s): %s (%s)", e.provider or "?", e.message, e.code)
                emit({"type": "error", "status": e.status, "error": config.redact(e.message), "code": e.code})
            except (LookupError, FileNotFoundError) as e:
                emit({"type": "error", "status": 404, "error": config.redact(str(e) or "Não encontrado.")})
            except ValueError as e:
                emit({"type": "error", "status": 400, "error": config.redact(str(e) or "Requisição inválida.")})
            except Exception:
                log.error("Erro interno em /api/chat/stream\n%s", traceback.format_exc())
                emit({"type": "error", "status": 500, "error": "Erro interno do Pegasus. Detalhes em pegasus.log, na pasta de dados do Pegasus."})
            finally:
                emit({"type": "_end"})

        threading.Thread(target=worker, name="pegasus-chat-stream", daemon=True).start()

        async def events():
            while True:
                event = await queue.get()
                if event.get("type") == "_end":
                    return
                yield "data: " + json.dumps(event, ensure_ascii=False) + "\n\n"

        return StreamingResponse(events(), media_type="text/event-stream; charset=utf-8",
                                 headers={"X-Accel-Buffering": "no"})

    @r.get("/api/custos")
    async def get_custos(request: Request):
        import custos
        mes = _query(request).get("mes") or None
        if mes and not re.fullmatch(r"\d{4}-\d{2}", mes):
            raise HttpError(400, "Mês inválido. Use AAAA-MM.")
        cfg = config.load_config()

        def montar():
            import cota
            out = custos.resumo(cfg, mes)
            out["cotas"] = cota.resumo(cfg, providers.configured(cfg))
            return out
        return json_response(200, await call(montar))

    # ---- voz
    @r.post("/api/transcribe")
    async def transcribe(request: Request):
        cfg = config.load_config()
        ctype = (request.headers.get("content-type") or "").split(";")[0].strip().lower()
        if ctype not in groq_client.AUDIO_TYPES:
            raise HttpError(415, "Envie o áudio bruto com Content-Type audio/webm, audio/ogg, audio/wav ou audio/mp4.")
        if not cfg["groq_api_key"]:
            await read_body(request, MAX_AUDIO_BYTES)
            raise HttpError(400, "Chave Groq não configurada. Abra Configurações e cole sua GROQ_API_KEY.",
                            code="groq_key_missing")
        audio = await read_body(request, MAX_AUDIO_BYTES)
        filename = os.path.basename(request.headers.get("x-filename") or "") or "gravacao.webm"
        result = await call(groq_client.transcribe_audio, cfg, audio, ctype, filename)
        return json_response(200, {"ok": True, **result})

    # ---- status do Pegasus: o que funciona, o que falta e o que está quebrado (sem gastar crédito)
    @r.get("/api/diagnostico")
    async def diagnostico_geral(request: Request):
        erro = _BRIDGE_ERROR if opencode_bridge is None else None
        return json_response(200, await call(diagnostico.geral, config.load_config(), erro or None))

    # ---- pesquisa na web: qual fonte está valendo (SearXNG ou reserva) e o que falta
    @r.get("/api/pesquisa")
    async def pesquisa_estado(request: Request):
        from research import busca as _busca
        cfg = config.load_config()
        return json_response(200, {**await call(_busca.estado, cfg), "pesquisa": cfg["pesquisa"],
                                   "pesquisa_reserva": cfg["pesquisa_reserva"]})

    # ---- pasta de pendentes (Fase 8): ideias e áudios do celular viram notas no 01-Inbox
    @r.get("/api/pendentes")
    async def pendentes_status(request: Request):
        return json_response(200, await call(pendentes.status))

    @r.post("/api/pendentes/processar")
    async def pendentes_processar(request: Request):
        cfg = config.load_config()
        if not pendentes.pasta(cfg):
            raise HttpError(400, "Escolha a pasta de pendentes em Configurações primeiro.")
        try:
            out = await call(pendentes.processar, cfg)
        except pendentes.PendentesErro as e:
            raise HttpError(e.status, e.message)
        return json_response(200, {**out, "status": await call(pendentes.status, cfg)})

    # ---- Vault
    def _vp() -> str:
        return config.load_config()["obsidian_vault_path"]

    @r.get("/api/vault/tree")
    async def vault_tree(request: Request):
        return json_response(200, await call(vault.get_tree, _vp(), _query(request).get("q")))

    @r.get("/api/vault/note")
    async def get_note(request: Request):
        return json_response(200, {"ok": True, **await call(vault.read_note, _vp(), _query(request).get("path", ""))})

    @r.post("/api/vault/note")
    async def create_note(request: Request):
        body = await json_body(request)
        folder = body.get("folder") or "01-Inbox"
        if folder not in vault.FOLDERS:
            raise HttpError(400, "Pasta inválida. Use uma das 4 pastas canônicas do Vault.")
        title = str(body.get("title") or "").strip() or vault.title_from_text(body.get("content") or "")
        rel = await call(vault.create_note, _vp(), folder, title, str(body.get("content") or ""))
        return json_response(201, {"ok": True, "path": rel})

    @r.put("/api/vault/note")
    async def update_note(request: Request):
        body = await json_body(request)
        if not isinstance(body.get("content"), str):
            raise HttpError(400, "Campo 'content' obrigatório.")
        base = body.get("base") if isinstance(body.get("base"), str) else None
        try:
            rel = await call(vault.update_note, _vp(), str(body.get("path") or ""), body["content"], base)
        except vault.NotaMudou as e:
            raise HttpError(409, str(e), code="nota_mudou")
        return json_response(200, {"ok": True, "path": rel})

    @r.delete("/api/vault/note")
    async def delete_note(request: Request):
        """Manda a nota para a lixeira do Vault (volta em até 30 dias)."""
        await call(vault.delete_note, _vp(), _query(request).get("path", ""))
        return json_response(200, {"ok": True, "lixeira": True, "dias": vault.LIXEIRA_NOTAS_DIAS})

    @r.get("/api/vault/lixeira")
    async def vault_lixeira():
        await call(vault.limpar_lixeira_notas, _vp())
        return json_response(200, {"ok": True, "notas": await call(vault.listar_lixeira_notas, _vp()),
                                   "dias": vault.LIXEIRA_NOTAS_DIAS})

    @r.post("/api/vault/lixeira/{item_id}/restaurar")
    async def vault_lixeira_restaurar(item_id: str):
        return json_response(200, {"ok": True, "path": await call(vault.restaurar_nota, _vp(), item_id)})

    @r.delete("/api/vault/lixeira/{item_id}")
    async def vault_lixeira_apagar(item_id: str):
        """Apaga de vez, sem volta. Só vale para nota que já está na lixeira."""
        await call(vault.apagar_da_lixeira, _vp(), item_id)
        return json_response(200, {"ok": True})

    @r.get("/api/vault/memory")
    async def get_memory():
        content = await call(vault.read_memory, _vp(), max_chars=None)
        return json_response(200, {"ok": True, "path": vault.MEMORY_FILE, "content": content})

    @r.put("/api/vault/memory")
    async def put_memory(request: Request):
        body = await json_body(request)
        if not isinstance(body.get("content"), str):
            raise HttpError(400, "Campo 'content' obrigatório.")
        base = body.get("base") if isinstance(body.get("base"), str) else None
        try:
            rel = await call(vault.update_memory, _vp(), content=body["content"], base=base)
        except vault.NotaMudou as e:
            raise HttpError(409, str(e), code="nota_mudou")
        return json_response(200, {"ok": True, "path": rel})

    @r.post("/api/vault/quick-save")
    async def quick_save(request: Request):
        body = await json_body(request)
        res = await call(vault.quick_save_inbox, _vp(), str(body.get("content") or ""), body.get("title"),
                         str(body.get("source") or "chat"))
        return json_response(201, {"ok": True, **res})

    # ---- OpenCode (Camada 3)
    def _bridge():
        if opencode_bridge is None:
            raise HttpError(501, "Módulo OpenCode ainda não instalado")
        return opencode_bridge

    def _oc_result(result, status: int) -> Response:
        if not isinstance(result, dict):
            result = {"ok": True, "data": result}
        status = int(result.pop("status_code", status))
        result.setdefault("ok", True)
        if result.get("ok") is False and status < 400:
            status = 400
        return json_response(status, result)

    async def _oc_json(request: Request) -> dict:
        body = await json_body(request)
        _bridge()
        return body

    @r.get("/api/opencode/chat/{chat_id}/live")
    async def oc_live(chat_id: str):
        ob = _bridge()
        return _oc_result(await call(ob.get_chat_live, config.load_config(), _chat_id(chat_id)), 200)

    @r.post("/api/opencode/chat")
    async def oc_chat(request: Request):
        body = await _oc_json(request)
        return _oc_result(await call(opencode_bridge.chat_turn, config.load_config(), body), 202)

    @r.get("/api/opencode/agents")
    async def oc_agents():
        ob = _bridge()
        return _oc_result(await call(ob.list_agents, config.load_config()), 200)

    @r.post("/api/opencode/prepare-spec")
    async def oc_prepare_spec(request: Request):
        body = await _oc_json(request)
        return _oc_result(await call(opencode_bridge.prepare_spec, config.load_config(), body), 200)

    @r.post("/api/opencode/run")
    async def oc_run(request: Request):
        body = await _oc_json(request)
        return _oc_result(await call(opencode_bridge.start_run, config.load_config(), body), 202)

    @r.get("/api/opencode/status")
    async def oc_status(request: Request):
        ob = _bridge()
        return _oc_result(await call(ob.get_status, config.load_config(), _query(request).get("run_id") or None), 200)

    @r.post("/api/opencode/save-summary")
    async def oc_save_summary(request: Request):
        body = await _oc_json(request)
        return _oc_result(await call(opencode_bridge.save_summary, config.load_config(),
                                     str(body.get("run_id") or "")), 200)

    # ---- Fase 4: mãos no computador (aprovações e registro)
    APR_ID = re.compile(r"apr_[a-f0-9]{12}")

    def _apr_id(aid: str) -> str:
        if not APR_ID.fullmatch(aid):
            raise HttpError(404, "Pedido não encontrado.")
        return aid

    def _apr(fn, *args) -> Response:
        try:
            a = fn(*args)
        except maos_aprovacoes.AprovacaoErro as e:
            raise HttpError(e.status, e.message)
        if a is None:
            raise HttpError(404, "Pedido não encontrado.")
        return json_response(200, {"ok": True, "aprovacao": maos_aprovacoes.publico(a)})

    @r.get("/api/maos")
    async def maos_status():
        cfg = config.load_config()
        lista = await call(maos_permissoes.raizes, cfg)
        return json_response(200, {"ok": True, "modo": cfg["maos"], "ativo": bool(lista),
                                   "ativo_na_conversa": await call(brain.maos_ativas_para, cfg),
                                   "tempo_limite": cfg["maos_tempo_limite"],
                                   "pastas": [{"nome": x.nome, "caminho": str(x.caminho)} for x in lista]})

    @r.get("/api/maos/aprovacoes")
    async def maos_lista(request: Request):
        q = _query(request)
        status = q.get("status") or None
        if status and status not in maos_aprovacoes.STATUS:
            raise HttpError(400, "Status inválido.")
        chat = q.get("chat_id") or None
        if chat:
            _chat_id(chat)
        itens = await call(maos_aprovacoes.listar, chat, status)
        return json_response(200, {"ok": True, "aprovacoes": [maos_aprovacoes.publico(a) for a in itens]})

    @r.get("/api/maos/aprovacoes/{aid}")
    async def maos_obter(aid: str):
        return await call(_apr, maos_aprovacoes.obter, _apr_id(aid))

    @r.post("/api/maos/aprovacoes/{aid}/aprovar")
    async def maos_aprovar(aid: str, request: Request):
        await json_body(request)
        return await call(_apr, maos_aprovacoes.aprovar, config.load_config(), _apr_id(aid))

    @r.post("/api/maos/aprovacoes/{aid}/recusar")
    async def maos_recusar(aid: str, request: Request):
        await json_body(request)
        return await call(_apr, maos_aprovacoes.recusar, _apr_id(aid))

    @r.post("/api/maos/pastas")
    async def maos_liberar_pasta(request: Request):
        """Libera uma pasta colando o caminho (Explorer, file:///, com aspas). Ler fica livre dentro dela;
        escrever e rodar comando continuam pedindo aprovação."""
        body = await json_body(request)
        try:
            out = await call(maos_liberar.liberar, str(body.get("caminho") or ""))
        except maos_liberar.LiberarErro as e:
            raise HttpError(400, str(e))
        return json_response(200, {"ok": True, **out})

    @r.delete("/api/maos/pastas/{nome}")
    async def maos_remover_pasta(nome: str, request: Request):
        try:
            await call(maos_liberar.remover, nome)
        except maos_liberar.LiberarErro as e:
            raise HttpError(404, str(e))
        return json_response(200, {"ok": True})

    @r.get("/api/maos/registro")
    async def maos_registro_rota(request: Request):
        try:
            limite = int(_query(request).get("limite") or 100)
        except ValueError:
            raise HttpError(400, "Limite inválido.")
        return json_response(200, {"ok": True, "registro": await call(maos_registro.ultimos, limite)})

    # ---- Fase 4: curadoria dos agentes (fichas e especialistas salvos)
    def _esp_id(aid: str) -> str:
        if not re.fullmatch(r"[a-z0-9][a-z0-9\-]{0,39}", aid):
            raise HttpError(404, "Especialista não encontrado.")
        return aid

    @r.get("/api/agentes")
    async def agentes_fichas():
        return json_response(200, await call(agentes.fichas, config.load_config()))

    @r.post("/api/agentes/especialistas")
    async def agentes_salvar(request: Request):
        body = await json_body(request)
        return json_response(201, {"ok": True, "especialista": await call(agentes.salvar_especialista, body)})

    @r.delete("/api/agentes/especialistas/{aid}")
    async def agentes_apagar(aid: str):
        if not await call(agentes.apagar_especialista, _esp_id(aid)):
            raise HttpError(404, "Especialista não encontrado.")
        return json_response(200, {"ok": True})

    @r.post("/api/agentes/especialistas/{aid}/exportar")
    async def agentes_exportar(aid: str, request: Request):
        await json_body(request)
        return json_response(200, await call(agentes.exportar_para_opencode, config.load_config(), _esp_id(aid)))

    # ---- Fase 6: modos de conversa (molde, referências oficiais e fontes da biblioteca)
    @r.get("/api/modos")
    async def modos_lista():
        return json_response(200, {"ok": True, "modos": await call(modos.resumo, config.load_config())})

    @r.post("/api/modos/{mid}/referencias")
    async def modos_ref_nova(mid: str, request: Request):
        body = await json_body(request)
        novas = await call(modos.adicionar_referencias, mid, [body], "manual")
        if not novas:
            raise HttpError(409, "Essa referência já está na lista do modo.")
        return json_response(200, {"ok": True, "referencia": novas[0]})

    @r.post("/api/modos/{mid}/referencias/pesquisar")
    async def modos_ref_pesquisar(mid: str, request: Request):
        body = await json_body(request)
        modo_pesquisa = body.get("modo") if body.get("modo") in ("rapido", "profundo") else "profundo"
        return json_response(200, {"ok": True, **await call(modos.pesquisar_referencias, config.load_config(),
                                                            mid, modo_pesquisa)})

    @r.patch("/api/modos/{mid}/referencias/{rid}")
    async def modos_ref_mudar(mid: str, rid: str, request: Request):
        body = await json_body(request)
        situacao = body.get("situacao") if "situacao" in body else None
        fonte = str(body.get("fonte") or "") if "fonte" in body else None
        return json_response(200, {"ok": True, "referencia": await call(
            modos.atualizar_referencia, mid, rid, situacao, fonte, config.load_config())})

    @r.delete("/api/modos/{mid}/referencias/{rid}")
    async def modos_ref_apagar(mid: str, rid: str):
        if not await call(modos.remover_referencia, mid, rid):
            raise HttpError(404, "Referência não encontrada.")
        return json_response(200, {"ok": True})

    # ---- Fase 6: Conselho (rodada por vários modos, parecer salvo em 08-Conselho)
    @r.get("/api/conselho/estimativa")
    async def conselho_estimativa(request: Request):
        q = _query(request)
        ids = [x for x in (q.get("modos") or "").split(",") if x]
        cfg = config.load_config()
        n = len(conselho.ordenar(ids)) if ids else len(conselho.PADRAO)
        pesquisa = await call(brain.pesquisa_ativa_para, cfg)
        return json_response(200, {"ok": True, **conselho.estimativa(n, not ids, pesquisa)})

    @r.post("/api/conselho")
    async def conselho_iniciar(request: Request):
        body = await json_body(request)
        escolhidos = body.get("modos") if isinstance(body.get("modos"), list) else None
        rid = await call(conselho.iniciar, config.load_config(), str(body.get("nota") or "") or None,
                         str(body.get("texto") or "") or None, escolhidos, body.get("perguntar") is not False)
        return json_response(200, {"ok": True, "rodada": await call(conselho.rodada, rid)})

    @r.get("/api/conselho/{rid}")
    async def conselho_ver(rid: str):
        return json_response(200, {"ok": True, "rodada": await call(conselho.rodada, rid)})

    @r.post("/api/conselho/{rid}/responder")
    async def conselho_responder(rid: str, request: Request):
        body = await json_body(request)
        if body.get("seguir") is True:
            return json_response(200, {"ok": True, "rodada": await call(conselho.seguir_sem_responder, rid)})
        return json_response(200, {"ok": True, "rodada": await call(conselho.responder, rid,
                                                                    str(body.get("respostas") or ""))})

    # ---- Fase 6: questionamento por óticas
    @r.post("/api/oticas")
    async def oticas_iniciar(request: Request):
        body = await json_body(request)
        sid = await call(oticas.iniciar, config.load_config(), str(body.get("nota") or "") or None,
                         str(body.get("texto") or "") or None)
        return json_response(200, {"ok": True, "sessao": await call(oticas.sessao, sid)})

    @r.get("/api/oticas/{sid}")
    async def oticas_ver(sid: str):
        return json_response(200, {"ok": True, "sessao": await call(oticas.sessao, sid)})

    @r.post("/api/oticas/{sid}/responder")
    async def oticas_responder(sid: str, request: Request):
        body = await json_body(request)
        respostas = body.get("respostas") if isinstance(body.get("respostas"), dict) else {}
        return json_response(200, {"ok": True, "sessao": await call(oticas.responder, sid, respostas,
                                                                    body.get("concluir") is True)})

    # ---- Fase 5: biblioteca de conhecimento (acervo curado)
    @r.get("/api/conhecimento")
    async def conhecimento_resumo():
        return json_response(200, {"ok": True, **await call(conhecimento.resumo, config.load_config())})

    @r.get("/api/conhecimento/conceito")
    async def conhecimento_conceito(request: Request):
        q = _query(request)
        return json_response(200, {"ok": True, **await call(conhecimento.conceito, config.load_config(),
                                                            q.get("nome") or "", q.get("lente") or "padrao")})

    @r.put("/api/conhecimento/conceito")
    async def conhecimento_definir(request: Request):
        body = await json_body(request)
        await call(conhecimento.definir_padrao, config.load_config(), str(body.get("nome") or ""),
                   str(body.get("definicao") or ""))
        return json_response(200, {"ok": True})

    @r.get("/api/conhecimento/sugestoes")
    async def conhecimento_sugestoes():
        return json_response(200, {"ok": True, "sugestoes": await call(conhecimento.sugestoes_de_busca,
                                                                       config.load_config())})

    @r.get("/api/conhecimento/grafo")
    async def conhecimento_grafo():
        return json_response(200, {"ok": True, **await call(conhecimento.grafo, config.load_config())})

    @r.get("/api/conhecimento/revisar")
    async def conhecimento_cartoes(request: Request):
        q = _query(request)
        try:
            quantos = int(q.get("quantos") or 5)
        except ValueError:
            raise HttpError(400, "Quantidade inválida.")
        return json_response(200, {"ok": True, "cartoes": await call(conhecimento.cartoes, config.load_config(),
                                                                      q.get("fonte") or None, quantos)})

    @r.post("/api/conhecimento/revisar")
    async def conhecimento_revisado(request: Request):
        body = await json_body(request)
        return json_response(200, {"ok": True, **await call(conhecimento.registrar_revisao, config.load_config(),
                                                            str(body.get("ficha") or ""), body.get("lembrei") is True)})

    @r.post("/api/conhecimento/aplicar")
    async def conhecimento_aplicar(request: Request):
        body = await json_body(request)
        return json_response(200, {"ok": True, **await call(conhecimento.aplicar, config.load_config(),
                                                            str(body.get("nota") or ""), body.get("fonte") or None)})

    @r.post("/api/conhecimento/aplicar/salvar")
    async def conhecimento_aplicar_salvar(request: Request):
        body = await json_body(request)
        fontes_ = body.get("fontes") if isinstance(body.get("fontes"), list) else []
        path = await call(conhecimento.salvar_aplicacao, config.load_config(), str(body.get("nota") or ""),
                          str(body.get("texto") or ""), fontes_)
        return json_response(200, {"ok": True, "path": path})

    @r.get("/api/conhecimento/uso")
    async def conhecimento_uso():
        return json_response(200, {"ok": True, **await call(conhecimento.uso, config.load_config())})

    @r.get("/api/conhecimento/fontes/{fonte}")
    async def conhecimento_fonte(fonte: str):
        cfg = config.load_config()
        return json_response(200, {"ok": True, "fonte": await call(conhecimento.ler_dados, cfg, fonte),
                                   "impacto": await call(conhecimento.impacto, cfg, fonte)})

    @r.post("/api/conhecimento/fontes/{fonte}/situacao")
    async def conhecimento_situacao(fonte: str, request: Request):
        body = await json_body(request)
        return json_response(200, {"ok": True, **await call(conhecimento.mudar_situacao, config.load_config(), fonte,
                                                            str(body.get("situacao") or ""),
                                                            str(body.get("motivo") or ""))})

    @r.post("/api/conhecimento/fontes/{fonte}/revisar")
    async def conhecimento_revisar(fonte: str, request: Request):
        await json_body(request)
        return json_response(201, {"ok": True, "rascunho": await call(conhecimento.revisar, config.load_config(), fonte)})

    @r.get("/api/conhecimento/rascunhos/{rid}")
    async def conhecimento_rascunho(rid: str):
        return json_response(200, {"ok": True, "rascunho": await call(conhecimento.ler_rascunho, rid)})

    @r.post("/api/conhecimento/rascunhos")
    async def conhecimento_rascunho_novo(request: Request):
        body = await json_body(request)
        return json_response(201, {"ok": True, "rascunho": await call(conhecimento.salvar_rascunho, body)})

    @r.put("/api/conhecimento/rascunhos/{rid}")
    async def conhecimento_rascunho_salvar(rid: str, request: Request):
        body = await json_body(request)
        await call(conhecimento.ler_rascunho, rid)  # 404 se não existe
        return json_response(200, {"ok": True, "rascunho": await call(conhecimento.salvar_rascunho, body, rid)})

    @r.post("/api/conhecimento/rascunhos/{rid}/aprovar")
    async def conhecimento_aprovar(rid: str, request: Request):
        await json_body(request)
        return json_response(200, {"ok": True, **await call(conhecimento.aprovar, config.load_config(), rid)})

    @r.post("/api/conhecimento/originais")
    async def conhecimento_original(request: Request):
        """Recebe o arquivo (PDF, ePub, .txt, .md) como corpo cru, com o nome em X-Filename. Guarda só no
        computador e devolve a ficha de origem sugerida e os capítulos achados."""
        dados = await read_body(request, leitura.MAX_ORIGINAL)
        from urllib.parse import unquote
        oid = await call(leitura.guardar_original, unquote(request.headers.get("x-filename") or ""), dados)
        try:
            doc = await call(leitura.ler_original, oid)
        except leitura.LeituraErro:
            await call(lambda: leitura.caminho_original(oid).unlink(missing_ok=True))
            raise
        return json_response(201, {"ok": True, "arquivo": oid, "previa": leitura.previa(doc)})

    @r.post("/api/conhecimento/tratar")
    async def conhecimento_tratar(request: Request):
        """Começa o tratamento de leitura: de um arquivo já enviado, de um link ou de um texto colado."""
        body = await json_body(request)
        if body.get("arquivo"):
            doc = await call(leitura.ler_original, str(body["arquivo"]))
        elif body.get("url"):
            doc = await call(leitura.ler_link, str(body["url"]))
        elif body.get("texto"):
            doc = await call(leitura.ler_texto, str(body["texto"]), str(body.get("titulo") or ""))
        else:
            raise HttpError(400, "Envie um arquivo, um link ou um texto.")
        origem = {k: body.get(k) for k in ("titulo", "autor", "ano", "tipo", "base", "url", "arquivo")}
        tid = await call(leitura.iniciar, config.load_config(), doc, origem)
        return json_response(202, {"ok": True, "tarefa": leitura.tarefa(tid)})

    @r.get("/api/conhecimento/tratar/{tid}")
    async def conhecimento_tarefa(tid: str):
        return json_response(200, {"ok": True, "tarefa": leitura.tarefa(tid)})

    # ---- Fase 5: importador de conversas (ChatGPT, Claude, Gemini)
    @r.post("/api/importar")
    async def importar_abrir(request: Request):
        """Recebe o .zip ou .json exportado (corpo cru, nome em X-Filename) e devolve as conversas achadas."""
        from urllib.parse import unquote
        dados = await read_body(request, importador.MAX_ARQUIVO)
        return json_response(201, {"ok": True, **await call(importador.abrir, config.load_config(),
                                                            unquote(request.headers.get("x-filename") or ""), dados)})

    @r.post("/api/importar/{sid}")
    async def importar_rodar(sid: str, request: Request):
        body = await json_body(request)
        ids = body.get("ids") if isinstance(body.get("ids"), list) else []
        return json_response(202, {"ok": True, "andamento": await call(
            importador.importar, config.load_config(), sid, [str(i) for i in ids],
            body.get("resumir") is True, body.get("ideias_na_inbox") is True)})

    @r.get("/api/importar/{sid}")
    async def importar_andamento(sid: str):
        return json_response(200, {"ok": True, "andamento": importador.andamento(sid)})

    @r.delete("/api/conhecimento/rascunhos/{rid}")
    async def conhecimento_descartar(rid: str):
        if not await call(conhecimento.descartar_rascunho, rid):
            raise HttpError(404, "Rascunho não encontrado.")
        return json_response(200, {"ok": True})

    # ---- Fase 4: terminal e editor dentro do app (a própria pessoa mexe, sem aprovação)
    @r.get("/api/maos/pasta")
    async def maos_pasta(request: Request):
        return json_response(200, {"ok": True, **await call(maos_arquivos.listar, config.load_config(),
                                                            _query(request).get("caminho") or None)})

    @r.get("/api/maos/arquivo")
    async def maos_abrir(request: Request):
        return json_response(200, {"ok": True, **await call(maos_arquivos.abrir, config.load_config(),
                                                            _query(request).get("caminho", ""))})

    @r.put("/api/maos/arquivo")
    async def maos_salvar(request: Request):
        body = await json_body(request)
        if not isinstance(body.get("conteudo"), str):
            raise HttpError(400, "Campo 'conteudo' obrigatório.")
        hash_antigo = body.get("hash") if isinstance(body.get("hash"), str) else None
        return json_response(200, await call(maos_arquivos.salvar_manual, config.load_config(),
                                             str(body.get("caminho") or ""), body["conteudo"], hash_antigo,
                                             body.get("criar") is True))

    @r.get("/api/terminal/pasta")
    async def terminal_pasta(request: Request):
        """Fase 6: onde o terminal de uma conversa ou projeto abre (com herança e o motivo se não abrir)."""
        return json_response(200, {"ok": True, **await call(maos_vinculo.da_chave, config.load_config(),
                                                            _query(request).get("chave") or "")})

    @r.get("/api/terminal/claude")
    async def terminal_claude():
        """Fase 6: Claude Code instalado? Com qual login (assinatura, sem login, chave de API)?"""
        return json_response(200, {"ok": True, **await call(maos_claude.status, config.load_config())})

    @r.post("/api/terminal/trecho")
    async def terminal_trecho(request: Request):
        """N5: trecho que a pessoa selecionou no terminal, sem chaves, para ela revisar no campo de mensagem.
        Nada da saída do terminal vai para um modelo sem esse clique."""
        body = await json_body(request)
        texto = str(body.get("texto") or "")[:20000]
        return json_response(200, {"ok": True, "texto": config.redact(texto)})

    @r.get("/api/terminal/sessoes")
    async def terminal_sessoes():
        """Terminais de conversa e de projeto abertos (chave, pasta, desde quando, quantas janelas)."""
        return json_response(200, {"ok": True, "sessoes": maos_sessoes.gerenciador.listar()})

    @r.delete("/api/terminal/sessoes/{chave}")
    async def terminal_encerrar(chave: str):
        if not await call(maos_sessoes.gerenciador.encerrar, chave, "pessoa"):
            raise HttpError(404, "Terminal não encontrado.")
        return json_response(200, {"ok": True})

    @r.websocket("/api/terminal/ws")
    async def terminal_ws(ws: WebSocket):
        """PowerShell real. Só aceita a própria janela do Pegasus (Host e Origin) e só com pastas permitidas."""
        port = (ws.scope.get("server") or ("", 0))[1]
        permitidos = {f"127.0.0.1:{port}", f"localhost:{port}"}
        host = (ws.headers.get("host") or "").strip().lower()
        origin = (ws.headers.get("origin") or "").strip().lower()
        if host not in permitidos or origin not in {f"http://{h}" for h in permitidos}:
            await ws.close(code=1008)  # sem Origin válido: página de outro site tentando abrir um terminal
            return
        cfg = config.load_config()
        lista = maos_permissoes.raizes(cfg)
        await ws.accept()
        if not lista:
            await ws.send_json({"type": "erro", "mensagem": "Configure ao menos uma pasta permitida em Configurações."})
            await ws.close(code=1000)
            return
        chave = ws.query_params.get("chave")
        if chave:
            await _terminal_por_chave(ws, cfg, lista, chave)
            return
        try:
            alvo = ws.query_params.get("pasta") or lista[0].nome
            _, cwd = maos_permissoes.resolver(cfg, alvo, raizes_cache=lista)
            if not cwd.is_dir():
                raise maos_permissoes.PermissaoNegada("A pasta não existe.")
            sessao = await call(pty_terminal.Sessao, str(cwd), limite=cfg.get("terminal_max_sessoes"))
        except (maos_permissoes.PermissaoNegada, pty_terminal.TerminalIndisponivel, LookupError, ValueError) as e:
            await ws.send_json({"type": "erro", "mensagem": str(e)})
            await ws.close(code=1000)
            return
        except Exception:
            log.error("Falha ao abrir o terminal\n%s", traceback.format_exc())
            await ws.send_json({"type": "erro", "mensagem": "Não foi possível abrir o terminal. Detalhes em pegasus.log."})
            await ws.close(code=1011)
            return
        maos_registro.anotar("terminal_aberto", pasta=maos_permissoes.relativo(
            next(x for x in lista if cwd == x.caminho or cwd.is_relative_to(x.caminho)), cwd))
        loop = asyncio.get_running_loop()

        async def saida():
            while True:
                texto = await loop.run_in_executor(None, sessao.ler)
                if texto is None:
                    await ws.send_json({"type": "fim"})
                    return
                await ws.send_text(texto)

        tarefa = asyncio.create_task(saida())
        try:
            while True:
                msg = json.loads(await ws.receive_text())
                if msg.get("type") == "input" and isinstance(msg.get("data"), str):
                    sessao.escrever(msg["data"][:65536])
                elif msg.get("type") == "resize":
                    sessao.redimensionar(int(msg.get("rows") or 24), int(msg.get("cols") or 80))
        except (WebSocketDisconnect, ValueError, RuntimeError):
            pass
        finally:
            tarefa.cancel()
            await call(sessao.fechar)
            maos_registro.anotar("terminal_fechado")

    # ---- Fase 4: autoedição segura (cópia, testes, aplicar e reiniciar)
    def _ae_id(aid: str) -> str:
        if not re.fullmatch(r"[a-f0-9]{8}", aid):
            raise HttpError(404, "Sessão de autoedição não encontrada.")
        return aid

    @r.get("/api/autoedicao")
    async def ae_lista():
        return json_response(200, {"ok": True, "sessoes": await call(autoedicao.listar)})

    @r.post("/api/autoedicao")
    async def ae_iniciar(request: Request):
        body = await json_body(request)
        return json_response(201, {"ok": True, "sessao": await call(autoedicao.iniciar, str(body.get("titulo") or ""))})

    @r.get("/api/autoedicao/{aid}/diff")
    async def ae_diff(aid: str):
        return json_response(200, await call(autoedicao.diff, _ae_id(aid)))

    @r.post("/api/autoedicao/{aid}/testar")
    async def ae_testar(aid: str, request: Request):
        await json_body(request)
        return json_response(202, {"ok": True, "sessao": await call(autoedicao.rodar_testes, _ae_id(aid))})

    @r.get("/api/autoedicao/{aid}")
    async def ae_obter(aid: str):
        d = await call(autoedicao.obter, _ae_id(aid))
        return json_response(200, {"ok": True, "sessao": await call(autoedicao.publico, d),
                                   "testes": d.get("testes")})

    @r.post("/api/autoedicao/{aid}/aplicar")
    async def ae_aplicar(aid: str, request: Request):
        await json_body(request)
        return json_response(200, await call(autoedicao.aplicar, _ae_id(aid)))

    @r.post("/api/autoedicao/{aid}/reverter")
    async def ae_reverter(aid: str, request: Request):
        await json_body(request)
        return json_response(200, await call(autoedicao.reverter, _ae_id(aid)))

    @r.post("/api/autoedicao/{aid}/descartar")
    async def ae_descartar(aid: str, request: Request):
        await json_body(request)
        return json_response(200, await call(autoedicao.descartar, _ae_id(aid)))

    # ---- celular pelo Tailscale (Fase 8): entrar com senha; configurar só no PC
    def _html(status: int, html: str, **headers) -> Response:
        return Response(html.encode("utf-8"), status_code=status, media_type="text/html; charset=utf-8",
                        headers=headers or None)

    @r.get(celular.LOGIN_PATH)
    async def celular_pagina(request: Request):
        return _html(200, celular.pagina_entrar())

    @r.post(celular.LOGIN_PATH)
    async def celular_entrar(request: Request):
        from urllib.parse import parse_qs
        raw = await read_body(request, 4096)
        senha = (parse_qs(raw.decode("utf-8", "replace")).get("senha") or [""])[0]
        try:
            certo = await call(celular.conferir_senha, senha)
        except celular.CelularErro as e:
            return _html(e.status, celular.pagina_entrar(e.message))
        if not certo:
            return _html(401, celular.pagina_entrar("Senha errada."))
        token = await call(celular.criar_sessao)
        return Response(status_code=303, headers={"Location": "/", "Set-Cookie": celular.cookie_sessao(token)})

    @r.post("/api/celular/sair")
    async def celular_sair(request: Request):
        resp = json_response(200, {"ok": True})
        resp.headers["Set-Cookie"] = celular.cookie_sair()
        return resp

    @r.get("/api/celular")
    async def celular_status(request: Request):
        out = celular.status(config.load_config())
        out["de_fora"] = bool(getattr(request.state, "de_fora", False))
        return json_response(200, out)

    @r.post("/api/celular/senha")
    async def celular_senha(request: Request):
        body = await json_body(request)
        try:
            if body.get("apagar"):
                await call(celular.apagar_senha)
            else:
                await call(celular.definir_senha, str(body.get("senha") or ""))
        except celular.CelularErro as e:
            raise HttpError(e.status, e.message)
        return json_response(200, celular.status(config.load_config()))

    @r.post("/api/celular/encerrar")
    async def celular_encerrar(request: Request):
        await call(celular.encerrar_sessoes)
        return json_response(200, {"ok": True})

    # ---- imagem e vídeo (Fase 8): pago (Gemini) ou local (ComfyUI), com aviso de placa de vídeo
    def _midia(fn, *a, **k):
        try:
            return fn(*a, **k)
        except midia.MidiaErro as e:
            raise HttpError(e.status, e.message)

    @r.get("/api/midia")
    async def midia_status(request: Request):
        return json_response(200, await call(midia.status, config.load_config()))

    @r.post("/api/midia/gerar")
    async def midia_gerar(request: Request):
        body = await json_body(request)
        cfg = config.load_config()
        t = await call(_midia, midia.iniciar, cfg, str(body.get("tipo") or ""), str(body.get("modo") or ""),
                       str(body.get("prompt") or ""), str(body.get("proporcao") or "1:1"),
                       body.get("confirmar") is True)
        return json_response(202, {"tarefa": t})

    @r.get("/api/midia/tarefas/{tid}")
    async def midia_tarefa(tid: str, request: Request):
        return json_response(200, {"tarefa": _midia(midia.tarefa, tid)})

    @r.get("/api/midia/{mid}/arquivo")
    async def midia_arquivo(mid: str, request: Request):
        caminho, mime = await call(_midia, midia.arquivo, mid)
        dados = await call(caminho.read_bytes)
        return Response(dados, media_type=mime)

    @r.delete("/api/midia/{mid}")
    async def midia_apagar(mid: str, request: Request):
        return json_response(200, {"ok": await call(_midia, midia.apagar, mid)})

    # ---- resto: 404 na API, estáticos no GET, 405 nos demais métodos
    @r.api_route("/{path:path}", methods=["GET", "HEAD", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"],
                 include_in_schema=False)
    async def fallback(path: str, request: Request):
        full = request.url.path
        if full.startswith("/api/"):
            if opencode_bridge is None and full.startswith("/api/opencode/"):
                if request.method in ("POST", "PUT"):
                    await read_body(request, MAX_JSON_BYTES)
                raise HttpError(501, "Módulo OpenCode ainda não instalado")
            raise HttpError(404, "Endpoint não encontrado.")
        if request.method in ("GET", "HEAD"):
            port = (request.scope.get("server") or ("", 0))[1]
            return await call(_serve_static, full, port)
        raise HttpError(405, "Método não permitido.")

    return StripApiTrailingSlash(app)


# ------------------------------------------------------------------ servidor

class PegasusServer:
    """Servidor Uvicorn num socket já aberto em 127.0.0.1. Mantém a interface do servidor antigo
    (`server_address`, `serve_forever`, `shutdown`, `server_close`), usada pelos testes e pelo `main`."""

    def __init__(self, sock: socket.socket):
        self.socket = sock
        self.server_address = sock.getsockname()[:2]
        cfg = uvicorn.Config(create_app(), log_config=None, access_log=False, server_header=False,
                             lifespan="off", timeout_graceful_shutdown=2)
        self._server = uvicorn.Server(cfg)
        self._stopped = threading.Event()

    def serve_forever(self, poll_interval: float = 0.5) -> None:  # poll_interval: compatibilidade
        self._stopped.clear()
        try:
            self._server.run(sockets=[self.socket])
        finally:
            self._stopped.set()

    def shutdown(self) -> None:
        self._server.should_exit = True
        self._stopped.wait(timeout=10)

    def server_close(self) -> None:
        try:
            self.socket.close()
        except OSError:
            pass


def create_server(host=None, port=None) -> PegasusServer:
    cfg = config.load_config()
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    # No Windows SO_REUSEADDR permite dois processos na mesma porta: manter desligado lá.
    if not config.IS_WINDOWS:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind((config.LOOPBACK, int(port if port is not None else cfg["pegasus_port"])))
        sock.listen(32)
    except OSError:
        sock.close()
        raise
    sock.set_inheritable(True)
    return PegasusServer(sock)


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
    else:
        indice.sync_in_background(cfg)  # monta/atualiza o índice das notas sem atrasar a abertura
    pendentes.iniciar_ciclo()  # Fase 8: pasta de pendentes do celular (só faz algo com a pasta configurada)
    perfil.iniciar_ciclo()  # Fase 7: retrato semanal do espelho, só com o diário ligado e modelo forte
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
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
