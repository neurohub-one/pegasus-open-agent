"""Pegasus — custo das chamadas de IA (Fase 1): registra tokens por chamada, calcula o valor em dólar
no Python e aplica o limite mensal (`LIMITE_MENSAL_USD`). Passou do limite, os provedores pagos saem da
cadeia até o mês virar (o Groq gratuito continua, se a regra de privacidade permitir).
"""
from __future__ import annotations

import datetime as _dt
import threading

import chat_store

# US$ por 1 milhão de tokens (entrada, saída, leitura de cache). Fonte: tabela de preços da Anthropic.
PRECOS = {
    "claude-opus-5-5": (4.00, 20.00, 0.20),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
}
GRATUITOS = ("groq",)
_lock = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS uso_ia (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts INTEGER, mes TEXT, provider TEXT, model TEXT, papel TEXT,
    input_tokens INTEGER, output_tokens INTEGER, cache_tokens INTEGER, custo_usd REAL
);
CREATE INDEX IF NOT EXISTS idx_uso_mes ON uso_ia(mes);
CREATE INDEX IF NOT EXISTS idx_uso_prov_ts ON uso_ia(provider, ts);
"""


def _mes(ts: _dt.datetime | None = None) -> str:
    return (ts or _dt.datetime.now()).strftime("%Y-%m")


CACHE_ESCRITA_FATOR = 1.25  # cache de 5 minutos (ephemeral)


def preco(cfg: dict, provider: str, model: str):
    """(entrada, saída, cache) em US$/1M tokens, ou None se o preço não é conhecido."""
    if provider in GRATUITOS:
        return (0.0, 0.0, 0.0)
    if model in PRECOS:
        return PRECOS[model]
    if provider == "gemini":
        try:
            ent = float(cfg.get("gemini_preco_entrada_usd") or 0)
            sai = float(cfg.get("gemini_preco_saida_usd") or 0)
        except ValueError:
            ent = sai = 0.0
        return (ent, sai, ent / 10)
    return None


def custo(cfg: dict, provider: str, model: str, usage: dict) -> float:
    p = preco(cfg, provider, model) or (0.0, 0.0, 0.0)
    cache = int(usage.get("cache_read_input_tokens") or 0)
    escrita = int(usage.get("cache_creation_input_tokens") or 0)  # gravar no cache custa 1,25x a entrada
    entrada = max(int(usage.get("input_tokens") or 0) - cache - escrita, 0)
    saida = int(usage.get("output_tokens") or 0)
    return round((entrada * p[0] + escrita * p[0] * CACHE_ESCRITA_FATOR + saida * p[1] + cache * p[2])
                 / 1_000_000, 6)


def _conn():
    conn = chat_store._connect()
    conn.executescript(SCHEMA)
    return conn


def registrar(cfg: dict, provider: str, model: str, papel: str, usage: dict) -> float:
    valor = custo(cfg, provider, model, usage or {})
    now = _dt.datetime.now()
    with _lock:
        conn = _conn()
        try:
            conn.execute("INSERT INTO uso_ia (ts, mes, provider, model, papel, input_tokens, output_tokens, "
                         "cache_tokens, custo_usd) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (int(now.timestamp() * 1000), _mes(now), provider, model, papel,
                          int(usage.get("input_tokens") or 0), int(usage.get("output_tokens") or 0),
                          int(usage.get("cache_read_input_tokens") or 0), valor))
            conn.commit()
        finally:
            conn.close()
    return valor


def limite(cfg: dict) -> float:
    try:
        return max(float(cfg.get("limite_mensal_usd") or 0), 0.0)
    except ValueError:
        return 0.0


def gasto_mes(mes: str | None = None) -> float:
    with _lock:
        conn = _conn()
        try:
            row = conn.execute("SELECT COALESCE(SUM(custo_usd), 0) FROM uso_ia WHERE mes = ?",
                               (mes or _mes(),)).fetchone()
        finally:
            conn.close()
    return round(float(row[0]), 6)


def bloqueia_pagos(cfg: dict) -> bool:
    lim = limite(cfg)
    return lim > 0 and gasto_mes() >= lim


def resumo(cfg: dict, mes: str | None = None) -> dict:
    mes = mes or _mes()
    with _lock:
        conn = _conn()
        try:
            rows = conn.execute(
                "SELECT provider, model, COUNT(*) AS chamadas, SUM(input_tokens) AS entrada, "
                "SUM(output_tokens) AS saida, SUM(custo_usd) AS custo FROM uso_ia WHERE mes = ? "
                "GROUP BY provider, model ORDER BY custo DESC, chamadas DESC", (mes,)).fetchall()
        finally:
            conn.close()
    modelos = [{"provider": r["provider"], "model": r["model"], "chamadas": r["chamadas"],
                "input_tokens": r["entrada"] or 0, "output_tokens": r["saida"] or 0,
                "custo_usd": round(r["custo"] or 0, 4),
                "preco_conhecido": preco(cfg, r["provider"], r["model"]) is not None} for r in rows]
    total = round(sum(m["custo_usd"] for m in modelos), 4)
    lim = limite(cfg)
    return {"ok": True, "mes": mes, "total_usd": total, "limite_usd": lim,
            "percentual": round(100 * total / lim, 1) if lim else None,
            "bloqueado": lim > 0 and total >= lim, "modelos": modelos}
