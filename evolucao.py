"""Pegasus — Fase 7, parte 4: ciclo de evolução e lembretes (docs/PERFIL.md).

O ciclo do plano: observar (o que se repete, onde as ideias param), propor uma solução concreta, e aplicar só
com a aprovação da pessoa.

- **Pedidos que se repetem:** o Python conta, nas suas mensagens dos últimos 30 dias, pedidos de formato como
  "resumo", "em tópicos" ou "tabela". Com 5 mensagens ou mais em 3 conversas ou mais, sugere que vire padrão.
  Aceita, vira uma instrução curta de formato no pedido ao modelo. Nunca muda placar, notas ou análise.
- **Ideias paradas:** avaliadas há mais de 14 dias sem decisão, ou no Inbox há mais de 21 dias. Sugere um
  lembrete semanal; aceito, ele aparece no app na hora certa até você marcar como feito.
- Recusou, a mesma sugestão só volta depois de 60 dias.

Tudo fica no banco local do espelho (`perfil.db`) e só roda com o diário ligado (`PERFIL_ATIVO`).
"""
from __future__ import annotations

import re
import sqlite3
import time
from datetime import datetime

import chat_store
import perfil
import vault

JANELA_DIAS = 30
MIN_MENSAGENS = 5
MIN_CONVERSAS = 3
PARADA_AVALIADA_DIAS = 14
PARADA_INBOX_DIAS = 21
RECUSA_DIAS = 60
SEMANA_MS = 7 * 86400 * 1000

# (chave, padrão na mensagem normalizada, nome do pedido, instrução de formato quando vira padrão)
PEDIDOS = (
    ("resumo", r"\bresum(?:o|e|ir|a|indo)\b", "resumo",
     "Termine respostas longas com um resumo de 2 ou 3 linhas."),
    ("topicos", r"\b(?:em topicos|em lista|em itens|bullet points?)\b", "resposta em tópicos",
     "Prefira respostas em tópicos curtos."),
    ("tabela", r"\b(?:em|numa|uma) tabela\b", "tabela",
     "Quando comparar opções, use uma tabela."),
    ("curto", r"\b(?:mais curt[oa]|direto ao ponto|sem enrolar|bem curt[oa])\b", "resposta mais curta",
     "Responda de forma curta e direta."),
    ("exemplo", r"\b(?:um exemplo|exemplos? pratic[oa]s?|da um exemplo)\b", "exemplo prático",
     "Ao explicar algo, inclua um exemplo prático."),
    ("proximo_passo", r"\bproximo passo\b", "próximo passo",
     "Termine com o próximo passo concreto."),
)
_PEDIDOS_RE = {k: re.compile(p) for k, p, _, _ in PEDIDOS}


class EvolucaoErro(Exception):
    pass


def _Conn():
    return perfil._db()  # mesmo banco local do espelho (as tabelas são criadas em perfil._connect)


def limpar() -> None:
    """Apaga sugestões, preferências e lembretes (usado nos testes e por quem quiser recomeçar)."""
    with _Conn() as conn:
        for t in ("sugestoes", "preferencias", "lembretes"):
            conn.execute(f"DELETE FROM {t}")


def _agora_ms(agora: float | None) -> int:
    return int((time.time() if agora is None else agora) * 1000)


# ------------------------------------------------------------------ observar

def pedidos_repetidos(agora: float | None = None) -> list[dict]:
    """Pedidos de formato que aparecem em muitas mensagens suas, de várias conversas (contados pelo Python)."""
    desde = _agora_ms(agora) - JANELA_DIAS * 86400 * 1000
    try:
        conn = chat_store._connect()
        try:
            rows = conn.execute("SELECT chat_id, content FROM messages WHERE role = 'user' AND created_at >= ?",
                                (desde,)).fetchall()
        finally:
            conn.close()
    except sqlite3.Error:
        return []
    achados = []
    for chave, _, nome, instrucao in PEDIDOS:
        rx = _PEDIDOS_RE[chave]
        com = [r["chat_id"] for r in rows if rx.search(vault.normalize_text(r["content"] or ""))]
        if len(com) >= MIN_MENSAGENS and len(set(com)) >= MIN_CONVERSAS:
            achados.append({"chave": chave, "nome": nome, "mensagens": len(com), "conversas": len(set(com)),
                            "instrucao": instrucao})
    return achados


def _criada_ms(nota: dict) -> int:
    fm = nota.get("frontmatter") or {}
    try:
        return int(datetime.fromisoformat(str(fm.get("criado_em"))[:10]).timestamp() * 1000)
    except (TypeError, ValueError):
        return int(nota.get("updated_at") or 0)


def ideias_paradas(cfg: dict, agora: float | None = None) -> dict:
    """Avaliadas há mais de 14 dias sem decisão que as cite; Inbox há mais de 21 dias ainda como "nova"."""
    vp = cfg["obsidian_vault_path"]
    agora_ms = _agora_ms(agora)
    decisoes = " ".join(vault.normalize_text(n["content"]) for n in vault.list_notes(vp, ["03-Decisoes"]))
    avaliadas = [n for n in vault.list_notes(vp, ["02-Ideias-Avaliadas"])
                 if agora_ms - _criada_ms(n) > PARADA_AVALIADA_DIAS * 86400 * 1000
                 and vault.normalize_text(n["title"]) not in decisoes
                 and n["path"].rsplit("/", 1)[-1][:-3] not in decisoes]
    inbox = [n for n in vault.list_notes(vp, ["01-Inbox"])
             if agora_ms - _criada_ms(n) > PARADA_INBOX_DIAS * 86400 * 1000
             and str((n.get("frontmatter") or {}).get("status") or "nova") == "nova"]
    return {"avaliadas": [n["title"] for n in avaliadas], "inbox": [n["title"] for n in inbox]}


# ------------------------------------------------------------------ propor

def _propor(conn, chave: str, tipo: str, texto: str, agora_ms: int) -> None:
    ultima = conn.execute("SELECT situacao, decidida_em FROM sugestoes WHERE chave = ? ORDER BY id DESC LIMIT 1",
                          (chave,)).fetchone()
    if ultima is not None:
        if ultima["situacao"] in ("pendente", "aceita"):
            return
        if ultima["situacao"] == "recusada" and agora_ms - (ultima["decidida_em"] or 0) < RECUSA_DIAS * 86400 * 1000:
            return
    conn.execute("INSERT INTO sugestoes (chave, tipo, texto, criada_em) VALUES (?,?,?,?)",
                 (chave, tipo, texto, agora_ms))


def atualizar(cfg: dict, agora: float | None = None) -> None:
    """Observa e cria as sugestões novas. Sem o diário ligado, não faz nada."""
    if not perfil.ativo(cfg):
        return
    agora_ms = _agora_ms(agora)
    pedidos = pedidos_repetidos(agora)
    paradas = ideias_paradas(cfg, agora)
    with _Conn() as conn:
        for p in pedidos:
            _propor(conn, f"pedido:{p['chave']}", "preferencia",
                    f"Você pediu {p['nome']} em {p['mensagens']} mensagens de {p['conversas']} conversas no último mês. "
                    "Quer que vire padrão?", agora_ms)
        if paradas["avaliadas"]:
            n = len(paradas["avaliadas"])
            _propor(conn, "lembrete:avaliadas", "lembrete",
                    f"{n} ideia(s) avaliada(s) estão sem decisão há mais de {PARADA_AVALIADA_DIAS} dias. "
                    "Quer um lembrete semanal para decidir?", agora_ms)
        if paradas["inbox"]:
            n = len(paradas["inbox"])
            _propor(conn, "lembrete:inbox", "lembrete",
                    f"{n} ideia(s) estão no Inbox há mais de {PARADA_INBOX_DIAS} dias sem avaliação. "
                    "Quer um lembrete semanal para revisar o Inbox?", agora_ms)


LEMBRETE_TEXTO = {
    "lembrete:avaliadas": "Hora de decidir as ideias avaliadas que estão paradas.",
    "lembrete:inbox": "Hora de revisar o Inbox: tem ideias esperando avaliação.",
}


# ------------------------------------------------------------------ aplicar com aprovação

def decidir(sugestao_id: int, aceitar: bool, agora: float | None = None) -> dict:
    agora_ms = _agora_ms(agora)
    with _Conn() as conn:
        s = conn.execute("SELECT * FROM sugestoes WHERE id = ?", (int(sugestao_id),)).fetchone()
        if s is None or s["situacao"] != "pendente":
            raise EvolucaoErro("Sugestão não encontrada ou já decidida.")
        conn.execute("UPDATE sugestoes SET situacao = ?, decidida_em = ? WHERE id = ?",
                     ("aceita" if aceitar else "recusada", agora_ms, s["id"]))
        if aceitar and s["chave"].startswith("pedido:"):
            chave = s["chave"].split(":", 1)[1]
            instrucao = next(i for k, _, _, i in PEDIDOS if k == chave)
            conn.execute("INSERT OR REPLACE INTO preferencias (chave, instrucao, criada_em) VALUES (?,?,?)",
                         (chave, instrucao, agora_ms))
        elif aceitar and s["chave"] in LEMBRETE_TEXTO:
            conn.execute("INSERT OR REPLACE INTO lembretes (chave, texto, proximo_em, criado_em) VALUES (?,?,?,?)",
                         (s["chave"], LEMBRETE_TEXTO[s["chave"]], agora_ms + SEMANA_MS, agora_ms))
    return {"id": s["id"], "situacao": "aceita" if aceitar else "recusada"}


def remover_preferencia(pid: int) -> bool:
    with _Conn() as conn:
        p = conn.execute("SELECT chave FROM preferencias WHERE id = ?", (int(pid),)).fetchone()
        if p is None:
            return False
        conn.execute("DELETE FROM preferencias WHERE id = ?", (int(pid),))
        # volta a poder ser sugerida um dia: a aceitação antiga deixa de valer
        conn.execute("UPDATE sugestoes SET situacao = 'recusada' WHERE chave = ? AND situacao = 'aceita'",
                     (f"pedido:{p['chave']}",))
    return True


def lembrete_feito(lid: int, agora: float | None = None) -> bool:
    agora_ms = _agora_ms(agora)
    with _Conn() as conn:
        return conn.execute("UPDATE lembretes SET proximo_em = ? WHERE id = ?",
                            (agora_ms + SEMANA_MS, int(lid))).rowcount > 0


def remover_lembrete(lid: int) -> bool:
    with _Conn() as conn:
        l_ = conn.execute("SELECT chave FROM lembretes WHERE id = ?", (int(lid),)).fetchone()
        if l_ is None:
            return False
        conn.execute("DELETE FROM lembretes WHERE id = ?", (int(lid),))
        conn.execute("UPDATE sugestoes SET situacao = 'recusada' WHERE chave = ? AND situacao = 'aceita'",
                     (l_["chave"],))
    return True


def estado(cfg: dict, agora: float | None = None) -> dict:
    """Sugestões pendentes, preferências aprovadas, lembretes e os que venceram."""
    atualizar(cfg, agora)
    agora_ms = _agora_ms(agora)
    with _Conn() as conn:
        sugestoes = [dict(r) for r in conn.execute(
            "SELECT id, tipo, texto, criada_em FROM sugestoes WHERE situacao = 'pendente' ORDER BY id")]
        prefs = [dict(r) for r in conn.execute("SELECT id, chave, instrucao, criada_em FROM preferencias ORDER BY id")]
        lembretes = [dict(r) for r in conn.execute("SELECT id, chave, texto, proximo_em FROM lembretes ORDER BY id")]
    return {"ativo": perfil.ativo(cfg), "sugestoes": sugestoes if perfil.ativo(cfg) else [],
            "preferencias": prefs, "lembretes": lembretes,
            "vencidos": [l_ for l_ in lembretes if l_["proximo_em"] <= agora_ms] if perfil.ativo(cfg) else []}


def instrucoes(cfg: dict) -> str:
    """Preferências de formato aprovadas, para o pedido ao modelo. Só formato: nada de perfil."""
    if not perfil.ativo(cfg) or not perfil.db_path().exists():
        return ""
    with _Conn() as conn:
        linhas = [r["instrucao"] for r in conn.execute("SELECT instrucao FROM preferencias ORDER BY id")]
    if not linhas:
        return ""
    return "\n\n## Preferências de formato que o usuário aprovou\n" + "\n".join(f"- {x}" for x in linhas)
