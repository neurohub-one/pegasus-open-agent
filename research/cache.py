"""Pesquisa — cache local em SQLite com validade (buscas e páginas lidas).

Fica em `PEGASUS_DATA_DIR/pesquisa_cache.db`, fora do repositório e do OneDrive. Guarda só conteúdo
público (resultados de busca e texto de páginas da web).
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
from pathlib import Path

import config

_lock = threading.Lock()
MAX_ENTRADAS = 5000


def caminho() -> Path:
    return config.DATA_DIR / "pesquisa_cache.db"


def _conn() -> sqlite3.Connection:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(caminho()), timeout=10.0)
    c.execute("CREATE TABLE IF NOT EXISTS cache (chave TEXT PRIMARY KEY, tipo TEXT, valor TEXT, criado REAL)")
    return c


def _chave(tipo: str, texto: str) -> str:
    return tipo + ":" + hashlib.sha256(texto.encode("utf-8")).hexdigest()


def ler(tipo: str, texto: str, horas: float, agora=None):
    """Valor guardado (já decodificado do JSON) se ainda vale; senão None. `horas=0` desliga o cache."""
    if horas <= 0:
        return None
    agora = time.time() if agora is None else agora
    with _lock:
        c = _conn()
        try:
            row = c.execute("SELECT valor, criado FROM cache WHERE chave = ?", (_chave(tipo, texto),)).fetchone()
        finally:
            c.close()
    if not row or agora - row[1] > horas * 3600:
        return None
    try:
        return json.loads(row[0])
    except ValueError:
        return None


def gravar(tipo: str, texto: str, valor, agora=None) -> None:
    agora = time.time() if agora is None else agora
    with _lock:
        c = _conn()
        try:
            c.execute("INSERT OR REPLACE INTO cache VALUES (?, ?, ?, ?)",
                      (_chave(tipo, texto), tipo, json.dumps(valor, ensure_ascii=False), agora))
            total = c.execute("SELECT COUNT(*) FROM cache").fetchone()[0]
            if total > MAX_ENTRADAS:  # mantém o arquivo pequeno: apaga as mais antigas
                c.execute("DELETE FROM cache WHERE chave IN (SELECT chave FROM cache ORDER BY criado LIMIT ?)",
                          (total - MAX_ENTRADAS,))
            c.commit()
        finally:
            c.close()


def limpar() -> None:
    with _lock:
        c = _conn()
        try:
            c.execute("DELETE FROM cache")
            c.commit()
        finally:
            c.close()
