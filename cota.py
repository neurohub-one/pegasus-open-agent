"""Pegasus — controle de cota e limite de uso por provedor de IA.

O limite mensal em dólar (custos.py) cuida do dinheiro. Este módulo cuida da COTA: quantas chamadas
e quantos tokens cada provedor aceita por minuto e por dia (a camada gratuita do Gemini e a Groq têm
esses tetos). As contas são feitas pelo Python, a partir do registro de uso (`uso_ia`), sem chamada extra.

Como funciona:

1. Antes de chamar, `filtrar` tira da cadeia o provedor que já passou do limite configurado
   (`COTA_<PROVEDOR>_POR_MINUTO`, `_POR_DIA`, `_TOKENS_DIA`; 0 = sem limite).
2. Se o provedor responde "limite atingido" (HTTP 429), `pausar` deixa ele de fora por um tempo que
   dobra a cada 429 seguido (1 min, 2, 4... até 1 h). Uma resposta boa zera a pausa.
3. A conversa segue no próximo provedor da cadeia. Quando a cota volta, o provedor volta sozinho.

Janelas: "minuto" = últimos 60 s; "dia" = últimas 24 h (janela móvel, independe do fuso do provedor).
"""
from __future__ import annotations

import threading
import time

import chat_store
import custos

PROVEDORES = ("claude", "gemini", "groq", "nvidia", "local", "opencode")
CAMPOS = ("por_minuto", "por_dia", "tokens_dia")
# Padrões conservadores para a camada gratuita; ajuste no .env conforme a cota da sua conta.
PADROES = {
    "claude": {"por_minuto": 0, "por_dia": 0, "tokens_dia": 0},
    "gemini": {"por_minuto": 10, "por_dia": 250, "tokens_dia": 0},
    # Groq grátis (dez/2026): 10 pedidos por minuto e 100 por dia em CADA modelo; o Pegasus usa dois modelos.
    # O limite do dia fica com a própria Groq, que avisa com 429 e diz quanto esperar.
    "groq": {"por_minuto": 18, "por_dia": 0, "tokens_dia": 0},
    "nvidia": {"por_minuto": 30, "por_dia": 0, "tokens_dia": 0},
    "local": {"por_minuto": 0, "por_dia": 0, "tokens_dia": 0},
    "opencode": {"por_minuto": 6, "por_dia": 0, "tokens_dia": 0},
}
PAUSA_INICIAL = 60
PAUSA_MAXIMA = 3600

_lock = threading.Lock()
_pausas: dict[str, dict] = {}  # provedor -> {"ate": epoch, "seguidas": n}


def chave(provedor: str, campo: str) -> str:
    return f"cota_{provedor}_{campo}"


def defaults() -> dict:
    """Entradas para config.DEFAULTS (strings, como vêm do .env)."""
    return {chave(p, c): str(v) for p, campos in PADROES.items() for c, v in campos.items()}


def limites(cfg: dict, provedor: str) -> dict:
    out = {}
    for c in CAMPOS:
        try:
            out[c] = max(int(str(cfg.get(chave(provedor, c), PADROES.get(provedor, {}).get(c, 0))).strip()), 0)
        except ValueError:
            out[c] = PADROES.get(provedor, {}).get(c, 0)
    return out


def _uso(provedor: str, agora: float) -> dict:
    ms = int(agora * 1000)
    with custos._lock:  # o mesmo lock que grava o uso, para ler um número consistente
        conn = chat_store._connect()
        try:
            conn.executescript(custos.SCHEMA)
            minuto = conn.execute("SELECT COUNT(*) FROM uso_ia WHERE provider = ? AND ts >= ?",
                                  (provedor, ms - 60_000)).fetchone()[0]
            dia = conn.execute("SELECT COUNT(*), COALESCE(SUM(input_tokens), 0) + COALESCE(SUM(output_tokens), 0) "
                               "FROM uso_ia WHERE provider = ? AND ts >= ?",
                               (provedor, ms - 86_400_000)).fetchone()
        finally:
            conn.close()
    return {"por_minuto": int(minuto or 0), "por_dia": int(dia[0] or 0), "tokens_dia": int(dia[1] or 0)}


def _pausa(provedor: str, agora: float) -> float:
    """Segundos que faltam de pausa (0 = livre)."""
    with _lock:
        p = _pausas.get(provedor)
        return max(p["ate"] - agora, 0.0) if p else 0.0


def estado(cfg: dict, provedor: str, agora: float | None = None) -> dict:
    agora = time.time() if agora is None else agora
    lim = limites(cfg, provedor)
    uso = _uso(provedor, agora)
    pausa = _pausa(provedor, agora)
    motivo = ""
    if pausa > 0:
        motivo = f"o provedor avisou limite atingido; volta em {_tempo(pausa)}"
    else:
        for campo, nome in (("por_minuto", "chamadas por minuto"), ("por_dia", "chamadas por dia"),
                            ("tokens_dia", "tokens por dia")):
            if lim[campo] and uso[campo] >= lim[campo]:
                motivo = f"limite de {lim[campo]:,} {nome} atingido".replace(",", ".")
                break
    return {"provider": provedor, "limites": lim, "uso": uso, "pausa_segundos": round(pausa),
            "disponivel": not motivo, "motivo": motivo}


def disponivel(cfg: dict, provedor: str) -> bool:
    return estado(cfg, provedor)["disponivel"]


def filtrar(cfg: dict, chain: list[str]) -> tuple[list[str], dict]:
    """(cadeia só com quem tem cota, {provedor: motivo} dos que saíram)."""
    livres, fora = [], {}
    for n in chain:
        e = estado(cfg, n)
        if e["disponivel"]:
            livres.append(n)
        else:
            fora[n] = e["motivo"]
    return livres, fora


def espera(cfg: dict, chain: list[str], agora: float | None = None) -> float | None:
    """Segundos até algum provedor da cadeia voltar, se o bloqueio é passageiro (pausa por 429 ou limite
    por minuto). None quando todos estão parados pelo limite do dia: aí não adianta esperar."""
    agora = time.time() if agora is None else agora
    menor = None
    for n in chain:
        e = estado(cfg, n, agora)
        if e["disponivel"]:
            return 0.0
        lim, uso = e["limites"], e["uso"]
        if any(lim[c] and uso[c] >= lim[c] for c in ("por_dia", "tokens_dia")):
            continue
        seg = e["pausa_segundos"] or 60.0
        menor = seg if menor is None else min(menor, seg)
    return menor


def pausar(provedor: str, agora: float | None = None, segundos: float | None = None) -> float:
    """Registra um 429 do provedor. Devolve quantos segundos ele fica de fora.

    Quando o provedor diz quanto esperar (`retry-after`), vale o que ele disse: um limite por minuto costuma
    voltar em segundos, e tirar o provedor do app por 1 minuto ou mais derrubava a conversa à toa."""
    agora = time.time() if agora is None else agora
    with _lock:
        p = _pausas.get(provedor) or {"ate": 0.0, "seguidas": 0}
        p["seguidas"] += 1
        if segundos is not None and segundos >= 0:
            dur = min(max(float(segundos), 1.0), PAUSA_MAXIMA * 24)
        else:
            dur = min(PAUSA_INICIAL * 2 ** (p["seguidas"] - 1), PAUSA_MAXIMA)
        p["ate"] = agora + dur
        _pausas[provedor] = p
    return dur


def liberar(provedor: str) -> None:
    """Resposta boa: zera a pausa e a contagem de 429 seguidos."""
    with _lock:
        _pausas.pop(provedor, None)


def limpar_pausas() -> None:
    with _lock:
        _pausas.clear()


def resumo(cfg: dict, configurados: list[str] | None = None) -> list[dict]:
    nomes = configurados if configurados is not None else list(PROVEDORES)
    return [estado(cfg, n) for n in nomes]


def _tempo(seg: float) -> str:
    seg = int(round(seg))
    if seg < 60:
        return f"{seg} s"
    if seg < 3600:
        return f"{seg // 60} min"
    return f"{seg // 3600} h {seg % 3600 // 60} min"
