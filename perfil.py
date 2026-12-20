"""Pegasus — Fase 7, parte 1: diário de sinais do espelho (docs/PERFIL.md).

A cada mensagem, com o diário ligado (`PERFIL_ATIVO=true`), o Pegasus anota só sinais, nunca o texto:
horário, dia da semana, até 4 palavras de tema, a energia que as palavras mostram, o modo e se a mensagem
começou (ideia nova no Inbox) ou fez andar (avaliação, decisão, SPEC) alguma ideia.

Privacidade (docs/PRIVACIDADE.md): o diário é nível **local**. Fica num banco próprio, `perfil.db`, em
`PEGASUS_DATA_DIR` (fora do OneDrive), separado das conversas e do Vault. Nada daqui entra no contexto
da conversa, em notas, decisões, SPECs ou no placar. A única saída prevista é a leitura semanal pelo
modelo forte, na parte 2 da Fase 7.

Regra anti-viés: o diário descreve como a pessoa é, não como deveria ser. A energia é só o que as palavras
mostram ("cansado", "travei"...), não um diagnóstico.
"""
from __future__ import annotations

import json
import re
import sqlite3
import threading
import time
from collections import Counter
from contextlib import contextmanager
from datetime import datetime

import config
import vault

ENERGIAS = ("animado", "cansado", "travado", "ansioso", "neutro")
FAIXAS = (("madrugada", 0, 5), ("manhã", 6, 11), ("tarde", 12, 17), ("noite", 18, 23))
DIAS_SEMANA = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")
MAX_TEMAS = 4
MAX_DIAS = 365

# Palavras (sem acento, em minúsculas) que mostram a energia de quem escreve. Prefixos casam variações
# ("cansad" pega cansado e cansada). Em empate, vale a ordem desta tabela.
_LEXICO = {
    "travado": (r"travad\w*", r"travei", r"trava(?:ndo)?", r"empacad\w*", r"emperrad\w*", r"nao consigo",
                r"nao sai", r"bloquead\w*", r"sem ideia", r"perdid[oa]s?", r"procrastin\w*", r"enrolando",
                r"parad[oa] (?:nisso|ha)"),
    "ansioso": (r"ansios\w*", r"ansiedade", r"preocupad\w*", r"nervos\w*", r"estressad\w*", r"estresse",
                r"angusti\w*", r"medo", r"desesper\w*", r"correria", r"atrasad[oa]s?"),
    "cansado": (r"cansad\w*", r"cansaco", r"exaust\w*", r"esgotad\w*", r"sem energia", r"sono(?:lent\w*)?",
                r"dormi pouco", r"morto de", r"acabad[oa]", r"desanimad\w*"),
    "animado": (r"animad[oa]s?", r"empolgad\w*", r"motivad\w*", r"feliz", r"adorei", r"amei", r"incrivel",
                r"otimo", r"excelente", r"bora", r"vamos nessa", r"massa", r"demais", r"top"),
}
_LEXICO_RE = {e: re.compile(r"\b(?:" + "|".join(p) + r")\b") for e, p in _LEXICO.items()}
# Palavras comuns que não dizem o assunto (além das STOPWORDS do Vault e das palavras de energia).
_NAO_TEMA = set("""hoje ontem amanha agora depois antes sempre nunca ainda estou esta estao tava tive tenho
quero queria preciso precisa fazer faz fiz feito consigo consegui sei acho achei vou vamos pode poderia
dormi pouco muito muita coisa coisas ideia ideias tudo nada algo assim bem mal sobre gente voce pra pro
dia dias semana vez vezes energia sono favor obrigado ola oi""".split())

_lock = threading.Lock()


# ------------------------------------------------------------------ armazenamento (local)

def db_path():
    return config.DATA_DIR / "perfil.db"


@contextmanager
def _db():
    """Conexão curta: grava e fecha (no Windows, arquivo aberto trava a pasta)."""
    with _lock:
        conn = _connect()
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()


def _connect() -> sqlite3.Connection:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path()), timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE IF NOT EXISTS sinais (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        em INTEGER NOT NULL,
        data TEXT NOT NULL,
        hora INTEGER NOT NULL,
        dia_semana INTEGER NOT NULL,
        chat_id TEXT,
        projeto_id TEXT,
        modo TEXT,
        temas TEXT NOT NULL DEFAULT '[]',
        energia TEXT NOT NULL,
        palavras INTEGER NOT NULL DEFAULT 0,
        comecou INTEGER NOT NULL DEFAULT 0,
        avancou INTEGER NOT NULL DEFAULT 0)""")
    conn.execute("CREATE INDEX IF NOT EXISTS sinais_em ON sinais(em)")
    return conn


# ------------------------------------------------------------------ leitura dos sinais (sem modelo)

def energia(texto: str) -> str:
    """Energia que as palavras mostram: animado, cansado, travado, ansioso ou neutro."""
    t = vault.normalize_text(texto or "")
    contagem = {e: len(rx.findall(t)) for e, rx in _LEXICO_RE.items()}
    melhor = max(contagem.values()) if contagem else 0
    if melhor == 0:
        return "neutro"
    return next(e for e in _LEXICO if contagem[e] == melhor)


def temas(texto: str, limite: int = MAX_TEMAS) -> list[str]:
    """Até `limite` palavras de assunto, as mais repetidas primeiro (sem as palavras de energia)."""
    palavras = re.findall(r"[a-z0-9]{3,}", vault.normalize_text(texto or ""))
    contagem = Counter(w for w in palavras if w not in vault.STOPWORDS and w not in _NAO_TEMA and not w.isdigit()
                       and not any(rx.fullmatch(w) for rx in _LEXICO_RE.values()))
    return [k for k, _ in contagem.most_common(limite)]


def _passos(executadas) -> tuple[int, int]:
    """(ideias começadas no Inbox, ideias que andaram para avaliação, decisão ou SPEC) nesta mensagem."""
    comecou = avancou = 0
    for a in executadas or []:
        if not isinstance(a, dict) or a.get("type") != "create_note":
            continue
        pasta = str(a.get("path") or "").split("/", 1)[0]
        if pasta == "01-Inbox":
            comecou += 1
        elif pasta in ("02-Ideias-Avaliadas", "03-Decisoes", "04-Projetos-OpenCode"):
            avancou += 1
    return comecou, avancou


def ativo(cfg: dict) -> bool:
    return bool((cfg or {}).get("perfil_ativo"))


def registrar(cfg: dict, mensagem: str, *, modo: str = "", chat_id: str = "", projeto_id: str = "",
              executadas=None, agora: float | None = None) -> dict | None:
    """Anota os sinais de uma mensagem do usuário. Sem o diário ligado, não faz nada e devolve None."""
    if not ativo(cfg) or not (mensagem or "").strip():
        return None
    ts = time.time() if agora is None else agora
    local = datetime.fromtimestamp(ts)
    comecou, avancou = _passos(executadas)
    sinal = {"em": int(ts * 1000), "data": local.strftime("%Y-%m-%d"), "hora": local.hour,
             "dia_semana": local.weekday(), "chat_id": chat_id or None, "projeto_id": projeto_id or None,
             "modo": (modo or "")[:40] or None, "temas": temas(mensagem), "energia": energia(mensagem),
             "palavras": len((mensagem or "").split()), "comecou": comecou, "avancou": avancou}
    with _db() as conn:
        cur = conn.execute(
            "INSERT INTO sinais (em, data, hora, dia_semana, chat_id, projeto_id, modo, temas, energia, palavras,"
            " comecou, avancou) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (sinal["em"], sinal["data"], sinal["hora"], sinal["dia_semana"], sinal["chat_id"], sinal["projeto_id"],
             sinal["modo"], json.dumps(sinal["temas"], ensure_ascii=False), sinal["energia"], sinal["palavras"],
             sinal["comecou"], sinal["avancou"]))
        sinal["id"] = cur.lastrowid
    return sinal


def _row(r) -> dict:
    d = dict(r)
    try:
        d["temas"] = json.loads(d.get("temas") or "[]")
    except ValueError:
        d["temas"] = []
    return d


def listar(dias: int = 30, limite: int = 200, agora: float | None = None) -> list[dict]:
    """Sinais dos últimos `dias`, do mais novo para o mais antigo."""
    desde = int(((time.time() if agora is None else agora) - max(1, min(int(dias), MAX_DIAS)) * 86400) * 1000)
    if not db_path().exists():
        return []
    with _db() as conn:
        rows = conn.execute("SELECT * FROM sinais WHERE em >= ? ORDER BY em DESC, id DESC LIMIT ?",
                            (desde, max(1, min(int(limite), 5000)))).fetchall()
    return [_row(r) for r in rows]


def _faixa(hora: int) -> str:
    return next(nome for nome, a, b in FAIXAS if a <= hora <= b)


def resumo(dias: int = 30, agora: float | None = None) -> dict:
    """Contas do período, feitas pelo Python: energia, horários, dias da semana, temas e passos."""
    sinais = listar(dias, limite=5000, agora=agora)
    energias = Counter(s["energia"] for s in sinais)
    faixas = Counter(_faixa(s["hora"]) for s in sinais)
    semana = Counter(DIAS_SEMANA[s["dia_semana"]] for s in sinais)
    temas_ = Counter(t for s in sinais for t in s["temas"])
    return {
        "dias": dias,
        "mensagens": len(sinais),
        "dias_ativos": len({s["data"] for s in sinais}),
        "energia": {e: energias.get(e, 0) for e in ENERGIAS},
        "faixas": {nome: faixas.get(nome, 0) for nome, _, _ in FAIXAS},
        "dias_semana": {d: semana.get(d, 0) for d in DIAS_SEMANA},
        "temas": [{"tema": t, "vezes": n} for t, n in temas_.most_common(8)],
        "comecou": sum(s["comecou"] for s in sinais),
        "avancou": sum(s["avancou"] for s in sinais),
    }


def apagar(sinal_id: int) -> bool:
    if not db_path().exists():
        return False
    with _db() as conn:
        return conn.execute("DELETE FROM sinais WHERE id = ?", (int(sinal_id),)).rowcount > 0


def apagar_tudo() -> int:
    if not db_path().exists():
        return 0
    with _db() as conn:
        n = conn.execute("DELETE FROM sinais").rowcount
    with _db() as conn:
        conn.execute("VACUUM")  # o que foi apagado não fica no arquivo
    return n
