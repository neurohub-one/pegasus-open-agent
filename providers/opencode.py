"""Pegasus — OpenCode como último recurso da conversa, e onde achar o OpenCode neste PC.

O OpenCode Desktop traz vários modelos (os da conta da pessoa e os gratuitos dele). Quando nenhum outro
modelo responde, o Pegasus chama `opencode run` com o agente `plan` (só lê e responde, não muda arquivos),
numa pasta vazia do próprio Pegasus, e usa o texto que voltar. Não tem ferramentas nem streaming.

As funções `achar_cli`, `achar_db` e `pasta_trabalho` também servem à ponte do OpenCode: o caminho padrão do
executável tinha a versão escrita nele (`cli\\2.5.1-x64`) e quebrava a cada atualização do OpenCode Desktop.

Procura automática: além do OPENCODE_CLI_PATH, o Pegasus olha o PATH, as versões do OpenCode Desktop no AppData e
~/.opencode/bin. A variável de ambiente PEGASUS_OPENCODE_PROCURAR=0 desliga essa procura e vale só o caminho dado.
Os testes desligam a procura para não enxergar o OpenCode instalado no PC de quem roda a suíte (no app, fica ligada).
"""
from __future__ import annotations

import glob
import logging
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

import config
from providers.base import NIVEL_PUBLICO, ChatResult, ProviderError, plain_system

log = logging.getLogger("pegasus.opencode_ia")

NAME = "opencode"
NIVEL = NIVEL_PUBLICO
TIMEOUT = 150
MAX_PROMPT = 24_000  # a linha de comando do Windows aceita ~32 mil caracteres
_ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
_cache: dict = {}
_lock = threading.Lock()


def _procurar_sozinho() -> bool:
    """False com PEGASUS_OPENCODE_PROCURAR=0 (os testes usam): aí só vale o OPENCODE_CLI_PATH."""
    valor = os.environ.get("PEGASUS_OPENCODE_PROCURAR", "").strip().lower()
    return valor not in ("0", "false", "nao", "não", "desligado", "off")


def _candidatos_cli(cfg: dict) -> list[Path]:
    out = []
    fixo = str(cfg.get("opencode_cli_path") or "").strip()
    if fixo:
        out.append(Path(fixo).expanduser())
    if not _procurar_sozinho():
        return out
    for nome in ("opencode", "opencode-cli"):
        achado = shutil.which(nome)
        if achado:
            out.append(Path(achado))
    appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    versoes = glob.glob(os.path.join(appdata, "ai.opencode.desktop", "cli", "*", "opencode-cli*"))
    versoes.sort(key=lambda p: os.path.getmtime(p) if os.path.exists(p) else 0, reverse=True)
    out += [Path(p) for p in versoes]
    out.append(Path.home() / ".opencode" / "bin" / ("opencode.exe" if config.IS_WINDOWS else "opencode"))
    return out


def achar_cli(cfg: dict) -> Path | None:
    """O executável do OpenCode: o do .env se existir; senão o do PATH; senão a versão mais nova do Desktop."""
    chave = ("cli", str(cfg.get("opencode_cli_path") or ""), _procurar_sozinho())
    with _lock:
        c = _cache.get(chave)
        if c and time.monotonic() - c[0] < 60 and (c[1] is None or c[1].is_file()):
            return c[1]
    achado = next((p for p in _candidatos_cli(cfg) if p.is_file()), None)
    with _lock:
        _cache[chave] = (time.monotonic(), achado)
    return achado


def achar_db(cfg: dict) -> Path | None:
    """O banco de sessões do OpenCode. O CLI novo usa `opencode-<canal>.db`; fica o mais recente."""
    fixo = Path(str(cfg.get("opencode_db_path") or "")).expanduser()
    if str(fixo) and fixo.is_file():
        return fixo
    pasta = fixo.parent if str(fixo) else Path.home() / ".local" / "share" / "opencode"
    dbs = [Path(p) for p in glob.glob(str(pasta / "opencode*.db"))]
    return max(dbs, key=lambda p: p.stat().st_mtime) if dbs else None


def pasta_trabalho(cfg: dict) -> Path:
    """A pasta do .env se existir; senão uma pasta do Pegasus (criada na hora)."""
    fixo = Path(str(cfg.get("opencode_workdir") or "")).expanduser()
    if str(cfg.get("opencode_workdir") or "").strip() and fixo.is_dir():
        return fixo
    p = config.DATA_DIR / "opencode-trabalho"
    p.mkdir(parents=True, exist_ok=True)
    return p


def is_configured(cfg: dict) -> bool:
    return achar_cli(cfg) is not None


def _prompt(system: str, messages: list) -> str:
    partes = []
    for m in messages[-8:]:
        papel = {"user": "Usuário", "assistant": "Assistente", "tool": "Resultado de ferramenta"}.get(m.get("role"))
        if papel and str(m.get("content") or "").strip():
            partes.append(f"{papel}: {m['content']}")
    sistema = plain_system(system)
    conversa = "\n\n".join(partes)
    sobra = max(MAX_PROMPT - len(conversa) - 200, 2000)
    if len(sistema) > sobra:
        sistema = sistema[:sobra] + "\n[instruções cortadas]"
    return (f"{sistema}\n\n# Conversa\n{conversa}\n\nResponda à última mensagem do usuário, em português, "
            "só com o texto da resposta (sem usar ferramentas).")[: MAX_PROMPT]


def _limpar(saida: str) -> str:
    texto = _ANSI.sub("", saida or "").replace("\r\n", "\n").replace("\r", "\n")
    return re.sub(r"\n{3,}", "\n\n", texto).strip()


def chat(cfg: dict, *, system: str, messages: list, tools=None, temperature: float = 0.3,
         reasoning: str = "curto", on_text=None, model: str | None = None, rodar=subprocess.run) -> ChatResult:
    cli = achar_cli(cfg)
    if not cli:
        raise ProviderError("O OpenCode não foi encontrado neste PC.", status=400, code="opencode_ausente",
                            provider=NAME)
    modelo = (model or cfg.get("opencode_modelo") or "").strip()
    cmd = [str(cli), "run", "--agent", "plan"] + (["--model", modelo] if modelo else [])
    prompt = _prompt(system, messages)
    cmd.append(" " + prompt if prompt.startswith("-") else prompt)
    kw = {"cwd": str(cfg.get("_pasta_conversa") or pasta_trabalho(cfg)), "stdin": subprocess.DEVNULL, "capture_output": True, "text": True,
          "encoding": "utf-8", "errors": "replace", "timeout": TIMEOUT}
    if config.IS_WINDOWS:
        kw["creationflags"] = config.CREATE_NO_WINDOW
    t0 = time.perf_counter()
    try:
        r = rodar(cmd, **kw)
    except subprocess.TimeoutExpired:
        raise ProviderError("O OpenCode demorou demais para responder.", status=504, code="opencode_timeout",
                            provider=NAME) from None
    except OSError as e:
        raise ProviderError(f"Não consegui abrir o OpenCode ({type(e).__name__}).", status=502,
                            code="opencode_erro", provider=NAME) from None
    texto = _limpar(r.stdout)
    if r.returncode != 0 or not texto:
        detalhe = config.redact(_limpar(r.stderr or r.stdout))[-300:]
        log.warning("OpenCode saiu com código %s: %s", r.returncode, detalhe)
        raise ProviderError("O OpenCode não respondeu" + (f": {detalhe}" if detalhe else "."), status=502,
                            code="opencode_erro", provider=NAME)
    if on_text:
        on_text(texto)
    return ChatResult(text=texto, model=modelo or "opencode", provider=NAME,
                      latency_ms=int((time.perf_counter() - t0) * 1000))


def test_connection(cfg: dict) -> dict:
    cli = achar_cli(cfg)
    return {"ok": bool(cli), "message": "OpenCode encontrado." if cli else "OpenCode não encontrado."}
