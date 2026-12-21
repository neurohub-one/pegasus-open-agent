"""Fase 6: Claude Code no terminal da conversa, pela assinatura da pessoa (docs/TERMINAL_POR_CONVERSA.md, N4).

- Detecção: `claude` no PATH ou CLAUDE_CODE_CAMINHO no .env.
- Os botões escrevem `claude` ou `claude --continue` no terminal daquela conversa: é um clique da pessoa, vale
  como digitado por ela. Nunca passam `--dangerously-skip-permissions` nem mudam o modo de permissão (S9).
- Assinatura, não API: o ambiente do terminal não leva as chaves do Pegasus nem as variáveis que desviam do
  login claude.ai (pty_terminal.VARIAVEIS_DESVIO). O selo confere com `claude auth status`, rodado com o MESMO
  ambiente do terminal. O Pegasus nunca lê nem guarda o token; o login é feito pela pessoa (`/login`).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import config
from maos import pty_terminal

DOC_INSTALAR = "https://code.claude.com/docs/en/setup"
METODOS_API = {"api_key", "api_key_helper", "third_party", "apikey", "api-key"}


def localizar(cfg: dict) -> tuple[str, bool] | None:
    """(comando, veio_do_path) ou None. O caminho completo nunca sai do computador (não vai para a tela)."""
    manual = str(cfg.get("claude_code_caminho") or "").strip().strip('"')
    if manual:
        p = Path(os.path.expandvars(os.path.expanduser(manual)))
        if p.is_file():
            return str(p), False
    achado = shutil.which("claude", path=pty_terminal._ambiente().get("PATH"))
    return (achado, True) if achado else None


def comando(cfg: dict, continuar: bool) -> str | None:
    """O que o botão escreve no terminal (com Enter). Só `claude` ou `claude --continue`."""
    loc = localizar(cfg)
    if not loc:
        return None
    exe, do_path = loc
    base = "claude" if do_path else para_terminal(cfg, exe)
    return base + (" --continue" if continuar else "") + "\r"


def para_terminal(cfg: dict, exe: str) -> str:
    """Caminho de um programa pronto para digitar no terminal da conversa (PowerShell ou bash/Git Bash)."""
    if config.IS_WINDOWS and cfg.get("terminal_shell") != "gitbash":
        return "& '" + exe.replace("'", "''") + "'"  # PowerShell
    return "'" + exe.replace("'", "'\\''") + "'"


def comando_opencode(cfg: dict) -> str | None:
    """O que o botão OpenCode escreve no terminal: o OpenCode interativo, na pasta da conversa."""
    from providers import opencode
    exe = opencode.achar_cli(cfg)
    if not exe:
        return None
    return para_terminal(cfg, str(exe)) + "\r"


def _json(texto: str) -> dict | None:
    m = re.search(r"\{.*\}", texto or "", re.S)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
    except ValueError:
        return None
    return d if isinstance(d, dict) else None


def selo(dados: dict | None) -> dict:
    """Converte a resposta de `claude auth status` no selo da tela."""
    if not dados:
        return {"selo": "desconhecido", "texto": "Não deu para ler o login do Claude Code. Rode /status nele."}
    metodo = str(dados.get("authMethod") or "").strip()
    provedor = str(dados.get("apiProvider") or "firstParty")
    if metodo.lower() in METODOS_API or provedor not in ("firstParty", ""):
        return {"selo": "api", "metodo": metodo or provedor,
                "texto": "Usando chave de API: isso vem da configuração do próprio Claude Code (fora do Pegasus) e "
                         "cobra por uso. Para usar a assinatura, remova a chave dele e rode /login."}
    if dados.get("loggedIn") is False or metodo.lower() in ("", "none"):
        return {"selo": "sem_login", "metodo": metodo or "none", "texto": "Sem login: abra o Claude Code e rode /login."}
    if metodo.lower() in ("claude.ai", "claudeai", "oauth", "subscription"):
        return {"selo": "assinatura", "metodo": metodo, "texto": "Assinatura (claude.ai)"}
    return {"selo": "desconhecido", "metodo": metodo, "texto": f"Login do Claude Code: {metodo}."}


def status(cfg: dict, rodar=None) -> dict:
    """Instalado? Qual login? `rodar` é para os testes (recebe a lista do comando e o ambiente)."""
    loc = localizar(cfg)
    if not loc:
        return {"instalado": False, "selo": "nao_instalado", "doc": DOC_INSTALAR,
                "texto": "Claude Code não encontrado. Instale (no PowerShell: irm https://claude.ai/install.ps1 | iex) "
                         "ou informe CLAUDE_CODE_CAMINHO no .env."}
    env = pty_terminal._ambiente()
    try:
        if rodar:
            saida = rodar([loc[0], "auth", "status"], env)
        else:
            r = subprocess.run([loc[0], "auth", "status"], env=env, capture_output=True, text=True, timeout=20,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            saida = r.stdout or ""
    except (OSError, subprocess.SubprocessError):
        saida = ""
    return {"instalado": True, **selo(_json(saida))}
