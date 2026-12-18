"""Comandos pedidos pela IA (Fase 4, PR 3).

A IA nunca roda nada sozinha: `propor` confere o comando contra a lista de bloqueados e a pasta contra as
pastas permitidas, e cria um pedido na fila de aprovações. Só depois do "ok" da pessoa, `executar` roda o
comando no PowerShell (no Windows) ou no bash (nos outros sistemas, usado nos testes), com tempo limite,
sem janela, sem as chaves de API no ambiente e com a saída cortada e sem segredos.
"""
from __future__ import annotations

import os
import signal
import subprocess
import time

import config
from maos import aprovacoes
from maos.permissoes import PermissaoNegada, checar_comando, raizes, relativo, resolver

MAX_SAIDA_INICIO = 6_000
MAX_SAIDA_FIM = 12_000
_VARIAVEIS_SECRETAS = ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "GROQ_API_KEY",
                       "OPENAI_API_KEY", "NVIDIA_API_KEY")


def propor(cfg: dict, chat_id, comando: str, pasta: str | None = None, motivo: str = "") -> dict:
    comando = str(comando or "").strip()
    bloqueio = checar_comando(comando)
    if bloqueio:
        raise PermissaoNegada(f"Comando bloqueado ({bloqueio}). Esse tipo de comando nunca roda pelo Pegasus; "
                              "se for mesmo necessário, a pessoa roda no próprio terminal.")
    lista = raizes(cfg)
    if not lista:
        raise PermissaoNegada("Nenhuma pasta permitida. Configure MAOS_PASTAS nas Configurações.")
    raiz, real = resolver(cfg, pasta or lista[0].nome, raizes_cache=lista)
    if not real.is_dir():
        raise PermissaoNegada("A pasta onde o comando roda precisa ser uma pasta, não um arquivo.")
    payload = {"comando": comando, "pasta": relativo(raiz, real), "tempo_limite": cfg.get("maos_tempo_limite", 120),
               "shell": "PowerShell" if config.IS_WINDOWS else "bash"}
    resumo = f"Rodar em {payload['pasta']}: {comando if len(comando) <= 120 else comando[:117] + '...'}"
    return aprovacoes.criar(chat_id, "rodar_comando", resumo, payload, motivo)


def _cmd(comando: str) -> list[str]:
    if config.IS_WINDOWS:
        # Saída em UTF-8 (o padrão do console é a página 850/1252, que estraga os acentos).
        prefixo = "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;$OutputEncoding=[System.Text.Encoding]::UTF8;"
        return ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", prefixo + comando]
    return ["/bin/bash", "-c", comando]


def _ambiente() -> dict:
    env = {k: v for k, v in os.environ.items() if k.upper() not in _VARIAVEIS_SECRETAS}
    env["PYTHONIOENCODING"] = "utf-8"
    env.setdefault("NO_COLOR", "1")
    return env


def _matar(proc: subprocess.Popen) -> None:
    try:
        if config.IS_WINDOWS:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, timeout=10,
                           creationflags=config.CREATE_NO_WINDOW)
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        try:
            proc.kill()
        except OSError:
            pass


def cortar_saida(texto: str) -> tuple[str, bool]:
    if len(texto) <= MAX_SAIDA_INICIO + MAX_SAIDA_FIM:
        return texto, False
    meio = len(texto) - MAX_SAIDA_INICIO - MAX_SAIDA_FIM
    return (texto[:MAX_SAIDA_INICIO] + f"\n\n… ({meio} caracteres do meio cortados) …\n\n"
            + texto[-MAX_SAIDA_FIM:]), True


def rodar(comando: str, cwd, tempo_limite: int) -> dict:
    """Roda e espera (sem aprovação: só para quem já conferiu as regras, como `executar`)."""
    inicio = time.monotonic()
    kwargs = {"cwd": str(cwd), "stdout": subprocess.PIPE, "stderr": subprocess.STDOUT, "stdin": subprocess.DEVNULL,
              "env": _ambiente()}
    if config.IS_WINDOWS:
        kwargs["creationflags"] = config.CREATE_NO_WINDOW
    else:
        kwargs["start_new_session"] = True
    proc = subprocess.Popen(_cmd(comando), **kwargs)
    estourou = False
    try:
        bruto, _ = proc.communicate(timeout=tempo_limite)
    except subprocess.TimeoutExpired:
        estourou = True
        _matar(proc)
        try:
            bruto, _ = proc.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            bruto = b""
    saida = config.redact((bruto or b"").decode("utf-8", errors="replace").replace("\r\n", "\n"))
    saida, cortada = cortar_saida(saida)
    return {"codigo_saida": None if estourou else proc.returncode, "saida": saida, "saida_cortada": cortada,
            "estourou_tempo": estourou, "duracao_ms": int((time.monotonic() - inicio) * 1000)}


def executar(cfg: dict, payload: dict) -> dict:
    comando = str(payload.get("comando") or "")
    bloqueio = checar_comando(comando)  # confere de novo: a lista pode ter mudado desde a proposta
    if bloqueio:
        raise PermissaoNegada(f"Comando bloqueado ({bloqueio}).")
    raiz, real = resolver(cfg, payload.get("pasta") or "")
    if not real.is_dir():
        raise PermissaoNegada("A pasta do comando não existe mais.")
    limite = int(payload.get("tempo_limite") or cfg.get("maos_tempo_limite") or 120)
    r = rodar(comando, real, limite)
    if r["estourou_tempo"]:
        msg = f"Passou de {limite} s e foi interrompido."
    else:
        msg = f"Terminou com código {r['codigo_saida']}."
    return {"ok": not r["estourou_tempo"] and r["codigo_saida"] == 0, "mensagem": msg, **r}


aprovacoes.registrar_executor("rodar_comando", executar)
