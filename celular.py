"""Fase 8: Pegasus no celular pelo Tailscale, com senha.

O servidor continua escutando só em 127.0.0.1. Quem leva o Pegasus até o celular é o `tailscale serve`,
que publica a porta local só para os aparelhos da sua rede Tailscale, com HTTPS. Este módulo decide o que
um pedido que veio de fora (pelo celular) pode fazer:

- Um pedido é "de fora" quando o Host não é 127.0.0.1/localhost ou quando traz cabeçalhos de proxy
  (X-Forwarded-*, Forwarded, Tailscale-User-*). O navegador do próprio PC não manda nenhum deles.
- De fora, nada funciona com o acesso desligado, sem senha definida ou com um Host diferente do endereço
  configurado. Com tudo certo, é preciso entrar com a senha; a sessão dura 30 dias num cookie assinado.
- Algumas coisas nunca são feitas de fora, nem com sessão: mudar configurações e chaves, aprovar as mãos no
  computador, terminal, OpenCode, autoedição do código, abrir pastas do PC e trocar a senha.
- Errar a senha 5 vezes trava o login por 15 minutos.

A senha nunca é guardada: só um hash PBKDF2 em DATA_DIR/celular.json, com o segredo que assina as sessões.
Trocar a senha troca o segredo, e todas as sessões abertas caem.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
from pathlib import Path

import config

COOKIE = "pegasus_sessao"
SESSAO_DIAS = 30
SENHA_MIN = 8
SENHA_MAX = 200
ITERACOES = 240_000
MAX_FALHAS = 5
TRAVA_S = 15 * 60
LOGIN_PATH = "/celular/entrar"

CABECALHOS_PROXY = ("x-forwarded-for", "x-forwarded-host", "x-forwarded-proto", "forwarded",
                    "tailscale-user-login", "tailscale-user-name")

# Nunca de fora, nem com sessão. (prefixo, métodos; None = todos)
BLOQUEADO_DE_FORA = (
    ("/api/config", {"POST", "PUT", "PATCH", "DELETE"}),  # ler pode (a interface precisa); mudar, não
    ("/api/celular/senha", None),
    ("/api/celular/encerrar", None),
    ("/api/maos", {"POST", "PUT", "PATCH", "DELETE"}),
    ("/api/terminal", None),
    ("/api/opencode", None),
    ("/api/autoedicao", None),
    ("/api/system", None),
    ("/api/vault/lixeira", {"DELETE"}),  # apagar de vez: só no PC (mandar para a lixeira e restaurar pode)
)
LIVRE_SEM_SESSAO = {("GET", LOGIN_PATH), ("HEAD", LOGIN_PATH), ("POST", LOGIN_PATH), ("GET", "/favicon.ico")}

HOST_RE = re.compile(r"^(?=.{1,253}$)[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)+$")

_lock = threading.RLock()
_falhas: list[float] = []
_travado_ate = 0.0


class CelularErro(Exception):
    def __init__(self, message: str, status: int = 403):
        super().__init__(message)
        self.message = message
        self.status = status


class PrecisaEntrar(Exception):
    """Pedido de fora sem sessão válida: página vai para o login, API responde 401."""


# ------------------------------------------------------------------ arquivo de senha

def _arquivo() -> Path:
    return Path(config.DATA_DIR) / "celular.json"


def _ler() -> dict:
    try:
        data = json.loads(_arquivo().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _gravar(data: dict) -> None:
    p = _arquivo()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, p)


def _hash(senha: str, sal: bytes, iteracoes: int) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), sal, iteracoes)


def senha_definida() -> bool:
    d = _ler()
    return bool(d.get("hash") and d.get("sal") and d.get("segredo"))


def definir_senha(senha: str) -> None:
    senha = str(senha or "")
    if len(senha) < SENHA_MIN:
        raise CelularErro(f"A senha precisa ter pelo menos {SENHA_MIN} caracteres.", status=400)
    if len(senha) > SENHA_MAX:
        raise CelularErro("Senha longa demais.", status=400)
    sal = secrets.token_bytes(16)
    with _lock:
        _gravar({"sal": sal.hex(), "iteracoes": ITERACOES, "hash": _hash(senha, sal, ITERACOES).hex(),
                 "segredo": secrets.token_hex(32)})
        _limpar_falhas()


def apagar_senha() -> None:
    with _lock:
        try:
            _arquivo().unlink()
        except FileNotFoundError:
            pass


def encerrar_sessoes() -> None:
    """Troca o segredo das sessões: todo celular conectado precisa entrar de novo."""
    with _lock:
        d = _ler()
        if d:
            d["segredo"] = secrets.token_hex(32)
            _gravar(d)


def _limpar_falhas() -> None:
    global _travado_ate
    _falhas.clear()
    _travado_ate = 0.0


def travado(agora: float | None = None) -> int:
    """Segundos que faltam para o login destravar (0 = livre)."""
    agora = time.time() if agora is None else agora
    return max(0, int(_travado_ate - agora))


def conferir_senha(senha: str, agora: float | None = None) -> bool:
    global _travado_ate
    agora = time.time() if agora is None else agora
    with _lock:
        if travado(agora):
            raise CelularErro("Muitas tentativas erradas. Espere alguns minutos e tente de novo.", status=429)
        d = _ler()
        if not d.get("hash"):
            return False
        certo = hmac.compare_digest(
            _hash(str(senha or "")[:SENHA_MAX], bytes.fromhex(d["sal"]), int(d.get("iteracoes") or ITERACOES)).hex(),
            d["hash"])
        if certo:
            _limpar_falhas()
            return True
        _falhas[:] = [t for t in _falhas if agora - t < TRAVA_S] + [agora]
        if len(_falhas) >= MAX_FALHAS:
            _travado_ate = agora + TRAVA_S
        return False


# ------------------------------------------------------------------ sessão

def criar_sessao(agora: float | None = None) -> str:
    d = _ler()
    if not d.get("segredo"):
        raise CelularErro("Defina a senha do celular primeiro.", status=400)
    exp = int((time.time() if agora is None else agora) + SESSAO_DIAS * 86400)
    corpo = f"{exp}.{secrets.token_hex(8)}"
    assin = hmac.new(bytes.fromhex(d["segredo"]), corpo.encode(), hashlib.sha256).hexdigest()
    return f"{corpo}.{assin}"


def sessao_valida(token: str | None, agora: float | None = None) -> bool:
    if not token or token.count(".") != 2:
        return False
    d = _ler()
    if not d.get("segredo"):
        return False
    exp, nonce, assin = token.split(".")
    certo = hmac.new(bytes.fromhex(d["segredo"]), f"{exp}.{nonce}".encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(certo, assin):
        return False
    try:
        return int(exp) > (time.time() if agora is None else agora)
    except ValueError:
        return False


def cookie_sessao(token: str) -> str:
    return f"{COOKIE}={token}; Path=/; Max-Age={SESSAO_DIAS * 86400}; HttpOnly; Secure; SameSite=Strict"


def cookie_sair() -> str:
    return f"{COOKIE}=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Strict"


# ------------------------------------------------------------------ quem pode o quê

def endereco(cfg: dict) -> str:
    return str(cfg.get("celular_endereco") or "").strip().lower()


def validar_endereco(valor: str) -> str:
    v = str(valor or "").strip().lower()
    v = re.sub(r"^https?://", "", v).rstrip("/")
    if v and not HOST_RE.match(v):
        raise ValueError("Endereço inválido. Use o nome do PC na rede Tailscale, ex.: meu-pc.tail1234.ts.net.")
    return v


def eh_de_fora(headers, host: str, locais: set[str]) -> bool:
    if host not in locais:
        return True
    return any(headers.get(h) for h in CABECALHOS_PROXY)


def bloqueado(metodo: str, caminho: str) -> bool:
    for prefixo, metodos in BLOQUEADO_DE_FORA:
        if caminho == prefixo or caminho.startswith(prefixo + "/"):
            if metodos is None or metodo in metodos:
                return True
    return False


def checar_pedido(cfg: dict, metodo: str, caminho: str, host: str, origem: str, cookie: str | None) -> None:
    """Para pedidos de fora. Levanta CelularErro (403) ou PrecisaEntrar; volta normal quando pode seguir."""
    alvo = endereco(cfg)
    if not (cfg.get("celular_ativo") and alvo and senha_definida()):
        raise CelularErro("Acesso pelo celular desligado. Ligue em Configurações, no PC.")
    nome_host = host.split(":")[0]
    if nome_host not in (alvo, "127.0.0.1", "localhost"):
        raise CelularErro("Host não permitido.")
    if metodo not in ("GET", "HEAD") and origem and origem not in (f"https://{alvo}", f"https://{alvo}:443"):
        raise CelularErro("Origem não permitida.")
    if (metodo, caminho) in LIVRE_SEM_SESSAO:
        return
    if not sessao_valida(cookie):
        raise PrecisaEntrar()
    if bloqueado(metodo, caminho):
        raise CelularErro("Isso só pode ser feito no PC, não pelo celular.")


def status(cfg: dict) -> dict:
    porta = cfg.get("pegasus_port") or 4790
    return {
        "ativo": bool(cfg.get("celular_ativo")),
        "endereco": endereco(cfg),
        "senha_definida": senha_definida(),
        "comando": f"tailscale serve --bg {porta}",
        "link": f"https://{endereco(cfg)}" if endereco(cfg) else "",
        "sessao_dias": SESSAO_DIAS,
    }


# ------------------------------------------------------------------ página de entrada

def pagina_entrar(erro: str = "") -> str:
    aviso = f'<p class="erro" role="alert">{_esc(erro)}</p>' if erro else ""
    return f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Pegasus</title>
<style>
body{{font-family:system-ui,sans-serif;background:#111;color:#eee;display:flex;min-height:100vh;
align-items:center;justify-content:center;margin:0}}
form{{background:#1c1c1c;padding:24px;border-radius:12px;width:min(320px,90vw)}}
h1{{font-size:20px;margin:0 0 16px}}input,button{{width:100%;box-sizing:border-box;font-size:16px;
padding:10px;border-radius:8px;border:1px solid #444;margin-top:8px}}input{{background:#111;color:#eee}}
button{{background:#3b6;color:#fff;border:0;margin-top:16px}}.erro{{color:#f77}}
</style></head><body>
<form method="post" action="{LOGIN_PATH}">
<h1>Pegasus</h1>{aviso}
<label for="senha">Senha do celular</label>
<input id="senha" name="senha" type="password" autocomplete="current-password" required autofocus>
<button type="submit">Entrar</button>
</form></body></html>"""


def _esc(s: str) -> str:
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;"))
