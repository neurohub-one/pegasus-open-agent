"""Registro (auditoria) de tudo o que a IA fez com as mãos no computador.

Um arquivo JSON Lines em PEGASUS_DATA_DIR/maos/registro.jsonl, só no computador (nível local em
docs/PRIVACIDADE.md). Cada linha: quando, o quê, onde (caminho relativo à pasta permitida) e o resultado.
O conteúdo dos arquivos não entra no registro, só tamanhos; a saída dos comandos entra resumida e sem chaves.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import config

_lock = threading.Lock()
MAX_BYTES = 5 * 1024 * 1024  # passou disso, o arquivo vira .1 e começa de novo
MAX_CAMPO = 2000


def caminho() -> Path:
    return config.DATA_DIR / "maos" / "registro.jsonl"


def _limpar(valor):
    if isinstance(valor, str):
        valor = config.redact(valor)
        return valor if len(valor) <= MAX_CAMPO else valor[:MAX_CAMPO] + "…"
    if isinstance(valor, dict):
        return {str(k): _limpar(v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [_limpar(v) for v in list(valor)[:50]]
    return valor


def anotar(evento: str, **dados) -> None:
    """Acrescenta uma linha ao registro. Nunca derruba quem chamou."""
    linha = {"ts": int(time.time() * 1000), "evento": evento, **_limpar(dados)}
    try:
        path = caminho()
        with _lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists() and path.stat().st_size > MAX_BYTES:
                path.replace(path.with_suffix(".jsonl.1"))
            with path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(linha, ensure_ascii=False) + "\n")
    except OSError:
        pass


def ultimos(limite: int = 100) -> list[dict]:
    """Últimas linhas do registro, da mais nova para a mais antiga."""
    limite = max(1, min(int(limite), 1000))
    try:
        linhas = caminho().read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return []
    out = []
    for raw in reversed(linhas[-limite:]):
        try:
            out.append(json.loads(raw))
        except ValueError:
            continue
    return out
