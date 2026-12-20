"""Pegasus — Fase 7, parte 1: diário de sinais do espelho (docs/PERFIL.md).

A cada mensagem, com o diário ligado (`PERFIL_ATIVO=true`), o Pegasus anota só sinais, nunca o texto:
horário, dia da semana, até 4 palavras de tema, a energia que as palavras mostram, o modo e se a mensagem
começou (ideia nova no Inbox) ou fez andar (avaliação, decisão, SPEC) alguma ideia.

Privacidade (docs/PRIVACIDADE.md): o diário é nível **local**. Fica num banco próprio, `perfil.db`, em
`PEGASUS_DATA_DIR` (fora do OneDrive), separado das conversas e do Vault. Nada daqui entra no contexto
da conversa, em notas, decisões, SPECs ou no placar. A única saída prevista é a leitura semanal pelo
modelo forte (parte 2): `gerar_retrato` manda só as contas do diário (nunca há texto de mensagem nele) e
só para o Claude ou o Gemini, com o nível de privacidade "perfil".

Parte 3: o **espelho na conversa** é um comentário curto, separado da resposta e identificado ("Pelo seu
padrão"), montado pelo Python a partir das contas do diário. O perfil nunca entra no pedido ao modelo, então
não tem como mudar a resposta, as notas ou o placar (regra anti-viés).

Parte 2: o **termômetro** compara os últimos 7 dias com o normal da pessoa (média das semanas anteriores) nas
7 frentes do plano, com contas feitas pelo Python; o **retrato** é um texto curto escrito uma vez por semana.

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

import logging

import config
import providers
import vault
from providers.base import NIVEL_PERFIL

log = logging.getLogger("pegasus.perfil")

ENERGIAS = ("animado", "cansado", "travado", "ansioso", "neutro")
FAIXAS = (("madrugada", 0, 5), ("manhã", 6, 11), ("tarde", 12, 17), ("noite", 18, 23))
DIAS_SEMANA = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")
MAX_TEMAS = 4
MAX_DIAS = 365
SEMANA_S = 7 * 86400
SEMANAS_NORMAL = 6       # quantas semanas antes da atual formam o "normal"
MIN_SEMANA_BASE = 3      # semana com menos mensagens que isso não entra no normal
MIN_SEMANA_ATUAL = 5     # com menos que isso na semana atual, o termômetro não aponta nada fora do padrão
MIN_SINAIS_RETRATO = 10  # sinais (em 8 semanas) para valer a pena escrever um retrato
INTERVALO_RETRATO_DIAS = 7
CHECAR_RETRATO_S = 6 * 3600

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
    conn.execute("""CREATE TABLE IF NOT EXISTS retratos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        em INTEGER NOT NULL,
        texto TEXT NOT NULL,
        provedor TEXT,
        modelo TEXT,
        mensagens INTEGER NOT NULL DEFAULT 0,
        termometro TEXT NOT NULL DEFAULT '{}')""")
    conn.execute("CREATE TABLE IF NOT EXISTS espelhos (chat_id TEXT NOT NULL, em INTEGER NOT NULL)")
    # Parte 4 (evolucao.py): sugestões, preferências de formato aprovadas e lembretes.
    conn.execute("""CREATE TABLE IF NOT EXISTS sugestoes (
        id INTEGER PRIMARY KEY AUTOINCREMENT, chave TEXT NOT NULL, tipo TEXT NOT NULL, texto TEXT NOT NULL,
        situacao TEXT NOT NULL DEFAULT 'pendente', criada_em INTEGER NOT NULL, decidida_em INTEGER)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS preferencias (
        id INTEGER PRIMARY KEY AUTOINCREMENT, chave TEXT NOT NULL UNIQUE, instrucao TEXT NOT NULL,
        criada_em INTEGER NOT NULL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS lembretes (
        id INTEGER PRIMARY KEY AUTOINCREMENT, chave TEXT NOT NULL UNIQUE, texto TEXT NOT NULL,
        proximo_em INTEGER NOT NULL, criado_em INTEGER NOT NULL)""")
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
        conn.execute("DELETE FROM retratos")  # o retrato vem do diário: some junto
        conn.execute("DELETE FROM espelhos")
    with _db() as conn:
        conn.execute("VACUUM")  # o que foi apagado não fica no arquivo
    return n


# ------------------------------------------------------------------ parte 2: termômetro (contas do Python)

class PerfilErro(Exception):
    pass


def _pct(parte: float, total: float):
    return round(100 * parte / total) if total else None


def _medidas(sinais: list[dict]) -> dict:
    """Uma medida por frente do plano, para um conjunto de sinais (uma semana)."""
    n = len(sinais)
    if not n:
        return {}
    comecou = sum(s["comecou"] for s in sinais)
    avancou = sum(s["avancou"] for s in sinais)
    return {
        "energia_rotina": _pct(sum(1 for s in sinais if s["hora"] >= 22 or s["hora"] < 6), n),
        "foco_execucao": _pct(min(avancou, comecou), comecou) if comecou else None,
        "jeito_decidir": avancou,
        "estado_emocional": _pct(sum(1 for s in sinais if s["energia"] in ("cansado", "travado", "ansioso")), n),
        "comunicacao": round(sum(s["palavras"] for s in sinais) / n),
        "autossabotagem": _pct(sum(1 for s in sinais if s["energia"] == "travado"), n),
    }


# (id, frente do plano, o que mede, unidade, tipo de limiar)
FRENTES = (
    ("energia_rotina", "Energia e rotina", "mensagens entre 22h e 6h", "%", "pct"),
    ("foco_execucao", "Foco e execução", "ideias começadas que andaram", "%", "pct"),
    ("jeito_decidir", "Jeito de decidir", "ideias avaliadas ou decididas na semana", "", "num"),
    ("estado_emocional", "Estado emocional", "mensagens com cansaço, trava ou ansiedade", "%", "pct"),
    ("temas", "Temas que puxam", "temas da semana que não estão no seu normal", "", "temas"),
    ("comunicacao", "Comunicação", "palavras por mensagem", "", "rel"),
    ("autossabotagem", "Sinais de autossabotagem", "mensagens em que você diz estar travado", "%", "pct"),
)


def _fora(tipo: str, valor, normal) -> bool:
    if valor is None or normal is None:
        return False
    if tipo == "pct":
        return abs(valor - normal) >= 20
    if tipo == "num":
        return abs(valor - normal) >= max(2, 0.5 * abs(normal))
    if tipo == "rel":
        return abs(valor - normal) >= max(5, 0.5 * abs(normal))
    return False


def _top_temas(sinais, n):
    return [t for t, _ in Counter(t for s in sinais for t in s["temas"]).most_common(n)]


def termometro(agora: float | None = None) -> dict:
    """Últimos 7 dias contra o normal (média das semanas anteriores com mensagens suficientes)."""
    agora = time.time() if agora is None else agora
    todos = listar(7 * (SEMANAS_NORMAL + 1), limite=5000, agora=agora)
    corte = lambda k: int((agora - k * SEMANA_S) * 1000)  # noqa: E731
    semanas = [[s for s in todos if corte(k + 1) <= s["em"] < corte(k) + (1 if k == 0 else 0)]
               for k in range(SEMANAS_NORMAL + 1)]
    atual, base = semanas[0], [w for w in semanas[1:] if len(w) >= MIN_SEMANA_BASE]
    med_atual = _medidas(atual)
    med_base = [_medidas(w) for w in base]
    temas_normal = _top_temas([s for w in base for s in w], 8)
    temas_semana = _top_temas(atual, 3)
    novos = [t for t in temas_semana if temas_normal and t not in temas_normal]
    suficiente = len(atual) >= MIN_SEMANA_ATUAL and len(base) >= 2
    frentes = []
    for fid, nome, medida, unidade, tipo in FRENTES:
        if tipo == "temas":
            valor, normal = len(novos), None
            fora = suficiente and len(novos) >= 2
        else:
            valor = med_atual.get(fid)
            vals = [m[fid] for m in med_base if m.get(fid) is not None]
            normal = round(sum(vals) / len(vals)) if vals else None
            fora = suficiente and _fora(tipo, valor, normal)
        direcao = None
        if fora and valor is not None and normal is not None:
            direcao = "acima" if valor > normal else "abaixo"
        frentes.append({"id": fid, "nome": nome, "medida": medida, "unidade": unidade, "semana": valor,
                        "normal": normal, "fora_do_padrao": bool(fora), "direcao": direcao})
    return {"mensagens_semana": len(atual), "semanas_no_normal": len(base), "suficiente": suficiente,
            "frentes": frentes, "temas": {"semana": temas_semana, "normal": temas_normal[:5], "novos": novos}}


# ------------------------------------------------------------------ parte 2: retrato semanal (modelo forte)

PROMPT_RETRATO = """Você escreve o retrato semanal do Espelho do Pegasus, uma secretária pessoal.
Você recebe só contas de um diário de sinais (horários das mensagens, energia que as palavras mostram, temas,
ideias começadas e que andaram) e o termômetro, que compara a última semana com o normal da pessoa.

Regras:
- Descreva padrões. Não é diagnóstico: nada de rótulos de personalidade, termos clínicos ou suposições de saúde.
- Registre como a pessoa é, não como deveria ser. Não dê conselhos nem diga o que fazer.
- Não opine sobre o mérito de ideias, projetos ou decisões.
- Cada afirmação se apoia num número dos dados. Se os dados forem poucos, diga isso.
- Se houver retrato anterior, diga em uma linha o que mudou.

Formato: português do Brasil, falando com "você". De 3 a 6 itens curtos começando com "- ".
Termine com uma linha "Para observar:" e uma única pergunta aberta, sem conselho."""


def _semanas_resumo(agora: float, n: int = 8) -> list[dict]:
    todos = listar(7 * n, limite=5000, agora=agora)
    out = []
    for k in range(n):
        ini, fim = int((agora - (k + 1) * SEMANA_S) * 1000), int((agora - k * SEMANA_S) * 1000)
        w = [s for s in todos if ini <= s["em"] < fim + (1 if k == 0 else 0)]
        if not w:
            continue
        out.append({"semanas_atras": k, "mensagens": len(w), "dias_ativos": len({s["data"] for s in w}),
                    "energia": dict(Counter(s["energia"] for s in w)),
                    "faixas": dict(Counter(_faixa(s["hora"]) for s in w)),
                    "comecou": sum(s["comecou"] for s in w), "avancou": sum(s["avancou"] for s in w),
                    "temas": _top_temas(w, 3)})
    return out


def ultimo_retrato() -> dict | None:
    if not db_path().exists():
        return None
    with _db() as conn:
        r = conn.execute("SELECT * FROM retratos ORDER BY em DESC, id DESC LIMIT 1").fetchone()
    if not r:
        return None
    d = dict(r)
    try:
        d["termometro"] = json.loads(d.get("termometro") or "{}")
    except ValueError:
        d["termometro"] = {}
    return d


def retrato_vencido(agora: float | None = None) -> bool:
    ultimo = ultimo_retrato()
    agora = time.time() if agora is None else agora
    return ultimo is None or (agora * 1000 - ultimo["em"]) >= INTERVALO_RETRATO_DIAS * 86400 * 1000


def gerar_retrato(cfg: dict, agora: float | None = None) -> dict:
    """Escreve o retrato com o modelo forte (nível "perfil": nunca Groq) e guarda no banco local."""
    if not ativo(cfg):
        raise PerfilErro("O diário do espelho está desligado (Configurações > Diário do espelho).")
    agora = time.time() if agora is None else agora
    semanas = _semanas_resumo(agora)
    total = sum(w["mensagens"] for w in semanas)
    if total < MIN_SINAIS_RETRATO:
        raise PerfilErro(f"Ainda há poucos sinais ({total}); o retrato precisa de pelo menos {MIN_SINAIS_RETRATO}.")
    chain = [n for n in providers.chat_chain(cfg) if n in providers.STRONG]
    if not chain:
        raise PerfilErro("O retrato só é escrito pelo Claude ou pelo Gemini. Configure uma dessas chaves.")
    term = termometro(agora)
    anterior = ultimo_retrato()
    dados = {"semanas": semanas, "termometro": term,
             "retrato_anterior": (anterior or {}).get("texto") or None}
    r = providers.chat(cfg, system=PROMPT_RETRATO, role="especialista", temperature=0.3, reasoning="curto",
                       messages=[{"role": "user", "content": "Dados do diário (JSON):\n"
                                  + json.dumps(dados, ensure_ascii=False)}],
                       chain=chain, nivel=NIVEL_PERFIL)
    texto = re.sub(r"<think>.*?</think>", "", r.text or "", flags=re.S).strip()[:3000]
    if not texto:
        raise PerfilErro("O modelo não devolveu o retrato. Tente de novo mais tarde.")
    with _db() as conn:
        cur = conn.execute("INSERT INTO retratos (em, texto, provedor, modelo, mensagens, termometro)"
                           " VALUES (?,?,?,?,?,?)", (int(agora * 1000), texto, r.provider, r.model, total,
                                                    json.dumps(term, ensure_ascii=False)))
        rid = cur.lastrowid
    return {"id": rid, "em": int(agora * 1000), "texto": texto, "provedor": r.provider, "modelo": r.model,
            "mensagens": total, "termometro": term}


def checar_retrato(cfg: dict, agora: float | None = None) -> dict | None:
    """Escreve o retrato da semana quando está na hora; sem diário, sem sinais ou sem modelo forte, não faz nada."""
    if not ativo(cfg) or not retrato_vencido(agora):
        return None
    if not [n for n in providers.chat_chain(cfg) if n in providers.STRONG]:
        return None
    try:
        return gerar_retrato(cfg, agora)
    except PerfilErro:
        return None
    except Exception as e:  # rede, cota, provedor fora: tenta de novo na próxima checagem
        log.warning("Retrato semanal adiado: %s", type(e).__name__)
        return None


def iniciar_ciclo(carregar_cfg=config.load_config, intervalo: float = CHECAR_RETRATO_S) -> threading.Thread:
    """Confere a cada `intervalo` se o retrato da semana está vencido (o Pegasus pode ficar dias aberto)."""
    def laco():
        while True:
            try:
                checar_retrato(carregar_cfg())
            except Exception as e:
                log.warning("Checagem do retrato falhou: %s", type(e).__name__)
            time.sleep(intervalo)

    t = threading.Thread(target=laco, name="pegasus-retrato", daemon=True)
    t.start()
    return t


# ------------------------------------------------------------------ parte 3: espelho na conversa (anti-viés)

ESPELHO_RE = re.compile(
    r"\b(?:quero (?:comecar|fazer|criar|tirar)|vou (?:comecar|fazer)|como (?:faco|comeco|posso)|plano|planejar|"
    r"proximo passo|por onde|devo|vale a pena|qual (?:escolho|escolher)|decidir|retomar|voltar a|organizar)\b")
ESPELHO_JANELA_DIAS = 28
ESPELHO_TEMA_MIN = 4      # vezes que o tema apareceu no período para contar como recorrente
ESPELHO_HORARIO_MIN = 5   # ideias que andaram no período para falar de horário
ESPELHO_INTERVALO_S = 24 * 3600  # no máximo um comentário por conversa a cada 24 h


def _ja_mostrou(chat_id: str, agora: float) -> bool:
    if not chat_id or not db_path().exists():
        return False
    with _db() as conn:
        r = conn.execute("SELECT MAX(em) FROM espelhos WHERE chat_id = ?", (chat_id,)).fetchone()
    return bool(r and r[0] and agora * 1000 - r[0] < ESPELHO_INTERVALO_S * 1000)


def comentario(cfg: dict, mensagem: str, *, mode: str = "rapido", modo_conversa: str = "", chat_id: str = "",
               agora: float | None = None) -> dict | None:
    """Comentário do espelho para esta mensagem, ou None.

    Regra anti-viés: nada aqui entra no pedido ao modelo nem nas notas. Não aparece no modo Avaliar (placar)
    nem com um modo de conversa ativo, só em mensagens de planejar, começar ou decidir, no máximo uma vez por
    conversa a cada 24 h, e só diz o que os números do diário mostram."""
    if not ativo(cfg) or mode != "rapido" or modo_conversa:
        return None
    t = vault.normalize_text(mensagem or "")
    if not ESPELHO_RE.search(t):
        return None
    agora = time.time() if agora is None else agora
    if _ja_mostrou(chat_id, agora):
        return None
    sinais = listar(ESPELHO_JANELA_DIAS, limite=5000, agora=agora)
    if not sinais:
        return None
    texto, tipo = None, None
    # 1) tema que volta sem nenhuma ideia andar
    for tema in temas(mensagem):
        com = [s for s in sinais if tema in s["temas"]]
        if len(com) >= ESPELHO_TEMA_MIN and not any(s["avancou"] for s in com):
            semanas = max(1, round(ESPELHO_JANELA_DIAS / 7))
            texto = (f"Você falou de {tema} em {len(com)} mensagens nas últimas {semanas} semanas, e nenhuma ideia "
                     "sobre isso andou ainda. O que está travando?")
            tipo = "tema_parado"
            break
    # 2) horário em que as ideias costumam andar
    if texto is None:
        andou = Counter()
        for s in sinais:
            if s["avancou"]:
                andou[_faixa(s["hora"])] += s["avancou"]
        total = sum(andou.values())
        if total >= ESPELHO_HORARIO_MIN:
            faixa, n = andou.most_common(1)[0]
            agora_faixa = _faixa(datetime.fromtimestamp(agora).hour)
            if n / total >= 0.6 and faixa != agora_faixa:
                texto = (f"{round(100 * n / total)}% das suas ideias que andaram nas últimas semanas andaram de "
                         f"{faixa}. Se este passo for pesado, ele pode render mais nesse horário.")
                tipo = "horario"
    if texto is None:
        return None
    if chat_id:
        with _db() as conn:
            conn.execute("INSERT INTO espelhos (chat_id, em) VALUES (?, ?)", (chat_id, int(agora * 1000)))
    return {"rotulo": "Pelo seu padrão", "texto": texto, "tipo": tipo}
