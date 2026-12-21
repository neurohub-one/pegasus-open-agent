"""Fila de aprovações: pedidos da IA que só rodam depois do "ok" da pessoa, um por um.

Ciclo de um pedido:
    pendente -> (aprovar) executando -> executado | falhou
    pendente -> (recusar) recusado
    pendente -> (passou do prazo) expirado

O pedido guarda tudo o que precisa para rodar (o novo conteúdo do arquivo, o comando, a pasta). Na hora de
aprovar, as regras de permissão são conferidas de novo: se a pessoa mudou MAOS_PASTAS ou o arquivo mudou
desde a proposta, o pedido não roda. O resultado volta para a IA na mensagem seguinte da mesma conversa.
"""
from __future__ import annotations

import json
import threading

import chat_store
from maos import registro

STATUS = ("pendente", "executando", "executado", "falhou", "recusado", "expirado")
TIPOS = ("escrever_arquivo", "editar_arquivo", "mover_arquivo", "rodar_comando")
PRAZO_MS = 24 * 60 * 60 * 1000  # pedido não decidido em 24 h expira
MAX_RESULTADOS_CONTEXTO = 6

_lock = threading.RLock()
_executores: dict = {}


class AprovacaoErro(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


def registrar_executor(tipo: str, fn) -> None:
    """`fn(cfg, payload) -> dict` roda o pedido aprovado. Cada módulo registra os seus tipos."""
    _executores[tipo] = fn


def _row(row) -> dict:
    def _j(v, padrao):
        try:
            return json.loads(v) if v else padrao
        except (ValueError, TypeError):
            return padrao
    return {
        "id": row["id"], "chat_id": row["chat_id"], "tipo": row["tipo"], "resumo": row["resumo"],
        "motivo": row["motivo"] or "", "payload": _j(row["payload_json"], {}), "status": row["status"],
        "resultado": _j(row["resultado_json"], None), "criado_em": row["criado_em"],
        "decidido_em": row["decidido_em"],
    }


def publico(a: dict) -> dict:
    """Visão para a tela: o payload vai inteiro (diff, comando), menos campos internos."""
    payload = {k: v for k, v in (a.get("payload") or {}).items() if not k.startswith("_")}
    return {**{k: v for k, v in a.items() if k != "payload"}, "payload": payload}


def criar(chat_id, tipo: str, resumo: str, payload: dict, motivo: str = "") -> dict:
    if tipo not in TIPOS:
        raise ValueError(f"Tipo de pedido desconhecido: {tipo}")
    ts = chat_store.now_ms()
    aid = chat_store.new_id("apr")
    with _lock:
        conn = chat_store._connect()
        try:
            conn.execute(
                "INSERT INTO maos_aprovacoes (id, chat_id, tipo, resumo, motivo, payload_json, status, "
                "entregue, criado_em) VALUES (?, ?, ?, ?, ?, ?, 'pendente', 0, ?)",
                (aid, chat_id, tipo, resumo[:300], (motivo or "")[:500], json.dumps(payload, ensure_ascii=False), ts))
            conn.commit()
        finally:
            conn.close()
    registro.anotar("proposta", id=aid, tipo=tipo, resumo=resumo, motivo=motivo, chat_id=chat_id)
    return obter(aid)


def obter(aid: str):
    with _lock:
        conn = chat_store._connect()
        try:
            row = conn.execute("SELECT * FROM maos_aprovacoes WHERE id = ?", (str(aid),)).fetchone()
        finally:
            conn.close()
    if not row:
        return None
    a = _row(row)
    if a["status"] == "pendente" and chat_store.now_ms() - (a["criado_em"] or 0) > PRAZO_MS:
        _atualizar(a["id"], status="expirado", decidido_em=chat_store.now_ms())
        a["status"] = "expirado"
    return a


def listar(chat_id=None, status=None, limite: int = 50) -> list[dict]:
    sql, params = "SELECT * FROM maos_aprovacoes", []
    cond = []
    if chat_id:
        cond.append("chat_id = ?")
        params.append(chat_id)
    if status:
        cond.append("status = ?")
        params.append(status)
    if cond:
        sql += " WHERE " + " AND ".join(cond)
    sql += " ORDER BY criado_em DESC LIMIT ?"
    params.append(max(1, min(int(limite), 500)))
    with _lock:
        conn = chat_store._connect()
        try:
            rows = conn.execute(sql, params).fetchall()
        finally:
            conn.close()
    return [_row(r) for r in rows]


def _atualizar(aid: str, **campos) -> None:
    cols = ", ".join(f"{k} = ?" for k in campos)
    with _lock:
        conn = chat_store._connect()
        try:
            conn.execute(f"UPDATE maos_aprovacoes SET {cols} WHERE id = ?", (*campos.values(), aid))
            conn.commit()
        finally:
            conn.close()


def vincular_chat(ids, chat_id: str) -> None:
    """A conversa nova só existe no fim da mensagem: liga a ela os pedidos feitos nessa mensagem."""
    for aid in ids or []:
        _atualizar(aid, chat_id=chat_id)


def _pegar_para_decidir(aid: str, novo_status: str) -> dict:
    with _lock:
        a = obter(aid)
        if a is None:
            raise AprovacaoErro("Pedido não encontrado.", 404)
        if a["status"] != "pendente":
            raise AprovacaoErro(f"Este pedido já foi decidido ({a['status']}).", 409)
        _atualizar(aid, status=novo_status, decidido_em=chat_store.now_ms())
        a["status"] = novo_status
        return a


def recusar(aid: str) -> dict:
    a = _pegar_para_decidir(aid, "recusado")
    _atualizar(aid, resultado_json=json.dumps({"ok": False, "mensagem": "Recusado pela pessoa."}))
    registro.anotar("recusado", id=aid, tipo=a["tipo"], resumo=a["resumo"])
    return obter(aid)


def aprovar(cfg: dict, aid: str) -> dict:
    """Roda o pedido aprovado e guarda o resultado. Só um aprovador ganha (status muda sob trava)."""
    a = _pegar_para_decidir(aid, "executando")
    fn = _executores.get(a["tipo"])
    registro.anotar("aprovado", id=aid, tipo=a["tipo"], resumo=a["resumo"])
    try:
        if fn is None:
            raise AprovacaoErro("Ninguém sabe executar este tipo de pedido.")
        resultado = fn(cfg, a["payload"]) or {}
        resultado.setdefault("ok", True)
    except Exception as e:  # o pedido falhou, mas o servidor segue de pé
        msg = getattr(e, "message", None) or str(e) or type(e).__name__
        resultado = {"ok": False, "mensagem": msg}
    status = "executado" if resultado.get("ok") else "falhou"
    _atualizar(aid, status=status, resultado_json=json.dumps(resultado, ensure_ascii=False))
    registro.anotar(status, id=aid, tipo=a["tipo"], resumo=a["resumo"],
                    resultado={k: v for k, v in resultado.items() if k in ("ok", "mensagem", "codigo_saida",
                                                                          "duracao_ms", "caminho")})
    if status == "executado" and a.get("chat_id"):
        from maos import vinculo  # import tardio: vinculo depende de chat_store e projetos
        vinculo.anotar_na_pasta(cfg, a["chat_id"], a["resumo"])
    return obter(aid)


def resultados_para_ia(chat_id: str) -> list[dict]:
    """Pedidos da conversa já decididos e ainda não contados para a IA (marque com `marcar_entregues`
    depois que o modelo respondeu, para não perder o resultado se a chamada falhar)."""
    if not chat_id:
        return []
    with _lock:
        conn = chat_store._connect()
        try:
            rows = conn.execute(
                "SELECT * FROM maos_aprovacoes WHERE chat_id = ? AND entregue = 0 AND status IN "
                "('executado', 'falhou', 'recusado', 'expirado') ORDER BY decidido_em ASC LIMIT ?",
                (chat_id, MAX_RESULTADOS_CONTEXTO)).fetchall()
        finally:
            conn.close()
    return [_row(r) for r in rows]


def marcar_entregues(ids) -> None:
    for aid in ids or []:
        _atualizar(aid, entregue=1)
