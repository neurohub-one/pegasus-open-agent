"""Pegasus — histórico local de conversas e execuções do OpenCode (data/pegasus.db)."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path

import config

_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS chats (
    id TEXT PRIMARY KEY,
    title TEXT,
    created_at INTEGER,
    updated_at INTEGER
);
CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    chat_id TEXT,
    role TEXT,
    content TEXT,
    mode TEXT,
    actions_json TEXT,
    model TEXT,
    created_at INTEGER
);
CREATE INDEX IF NOT EXISTS idx_messages_chat ON messages(chat_id, created_at);
CREATE TABLE IF NOT EXISTS opencode_runs (
    id TEXT PRIMARY KEY,
    title TEXT,
    agent TEXT,
    spec_path TEXT,
    session_id TEXT,
    status TEXT,
    started_at INTEGER,
    finished_at INTEGER,
    exit_code INTEGER,
    output_tail TEXT,
    summary_path TEXT
);
-- Fase 3: projetos de verdade (regras em projetos.py)
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    name TEXT,
    instructions TEXT,
    notes_json TEXT,
    created_at INTEGER,
    updated_at INTEGER
);
CREATE TABLE IF NOT EXISTS project_files (
    id TEXT PRIMARY KEY,
    project_id TEXT,
    name TEXT,
    content TEXT,
    created_at INTEGER
);
CREATE INDEX IF NOT EXISTS idx_project_files ON project_files(project_id, created_at);
-- Fase 4: pedidos da IA que só rodam com aprovação (regras em maos/aprovacoes.py)
CREATE TABLE IF NOT EXISTS maos_aprovacoes (
    id TEXT PRIMARY KEY,
    chat_id TEXT,
    tipo TEXT,
    resumo TEXT,
    motivo TEXT,
    payload_json TEXT,
    status TEXT,
    resultado_json TEXT,
    entregue INTEGER DEFAULT 0,
    criado_em INTEGER,
    decidido_em INTEGER
);
CREATE INDEX IF NOT EXISTS idx_maos_aprovacoes_chat ON maos_aprovacoes(chat_id, criado_em);
"""


def now_ms() -> int:
    return int(time.time() * 1000)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def db_path() -> Path:
    return config.DATA_DIR / "pegasus.db"


def _connect() -> sqlite3.Connection:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path()), timeout=10.0)
    conn.row_factory = sqlite3.Row
    return conn


# Colunas adicionadas depois da v1 (migração segura via PRAGMA table_info).
CHAT_MIGRATIONS = (
    ("kind", "TEXT DEFAULT 'chat'"),
    ("pinned", "INTEGER DEFAULT 0"),
    ("opencode_session_id", "TEXT"),
    ("opencode_agent", "TEXT"),
    ("opencode_run_id", "TEXT"),
    ("project_id", "TEXT"),  # Fase 3: projetos de verdade (projetos.py)
    ("deleted_at", "INTEGER"),  # lixeira: conversa apagada, guardada por LIXEIRA_DIAS antes de sumir de vez
    ("pasta", "TEXT"),  # Fase 6: pasta vinculada (apelido/sub), onde abre o terminal da conversa
    ("origem", "TEXT"),  # conversa que nasceu de uma ideia do chat geral: id da conversa de origem
)
PROJECT_MIGRATIONS = (
    ("pasta", "TEXT"),  # Fase 6: pasta do projeto; as conversas dele herdam
)
RUN_MIGRATIONS = (
    ("summary_path", "TEXT"),
    ("chat_id", "TEXT"),
    ("reply_msg_id", "TEXT"),
    # Fase 4: ciclo de verificação (verificacao.py)
    ("workdir", "TEXT"),
    ("verificar", "INTEGER DEFAULT 0"),
    ("tentativa", "INTEGER DEFAULT 0"),
    ("origem_run_id", "TEXT"),
    ("verificacao_json", "TEXT"),
)
MESSAGE_MIGRATIONS = (
    ("meta_json", "TEXT"),  # Fase 1: provedor, raciocínio, fontes citadas, uso de tokens
)
CHAT_KINDS = ("chat", "opencode", "geral")
LIXEIRA_DIAS = 30
CHAT_UPDATABLE = ("title", "kind", "pinned", "opencode_session_id", "opencode_agent", "opencode_run_id", "project_id",
                  "pasta", "origem")


def _migrate(conn, table: str, columns) -> None:
    cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
    for name, ddl in columns:
        if name not in cols:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")


def init() -> None:
    with _lock:
        conn = _connect()
        try:
            conn.executescript(SCHEMA)
            _migrate(conn, "opencode_runs", RUN_MIGRATIONS)
            _migrate(conn, "chats", CHAT_MIGRATIONS)
            _migrate(conn, "messages", MESSAGE_MIGRATIONS)
            _migrate(conn, "projects", PROJECT_MIGRATIONS)
            conn.commit()
        finally:
            conn.close()
    limpar_lixeira()


def _chat_dict(row) -> dict:
    keys = row.keys()

    def col(name, default=None):
        return row[name] if name in keys and row[name] is not None else default

    return {
        "id": row["id"],
        "title": row["title"],
        "updated_at": row["updated_at"],
        "kind": col("kind", "chat"),
        "pinned": bool(col("pinned", 0)),
        "opencode_session_id": col("opencode_session_id"),
        "opencode_agent": col("opencode_agent"),
        "opencode_run_id": col("opencode_run_id"),
        "project_id": col("project_id"),
        "pasta": col("pasta") or "",
        "origem": col("origem") or "",
        **({"deleted_at": col("deleted_at")} if col("deleted_at") else {}),
        **({"oc_status": col("oc_status")} if "oc_status" in keys else {}),
    }


def list_chats(limit: int = 50) -> list:
    with _lock:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT c.*, (SELECT r.status FROM opencode_runs r WHERE r.chat_id = c.id "
                "ORDER BY r.started_at DESC, r.rowid DESC LIMIT 1) AS oc_status "
                "FROM chats c WHERE c.deleted_at IS NULL ORDER BY COALESCE(c.pinned, 0) DESC, c.updated_at DESC LIMIT ?", (int(limit),)
            ).fetchall()
            return [_chat_dict(r) for r in rows]
        finally:
            conn.close()


def create_chat(title: str = "Nova conversa", kind: str = "chat", **fields) -> dict:
    ts = now_ms()
    kind = kind if kind in CHAT_KINDS else "chat"
    chat_id = new_id("chat")
    title = (title or "Nova conversa")[:120]
    with _lock:
        conn = _connect()
        try:
            conn.execute(
                "INSERT INTO chats (id, title, created_at, updated_at, kind, pinned) VALUES (?, ?, ?, ?, ?, 0)",
                (chat_id, title, ts, ts, kind),
            )
            conn.commit()
        finally:
            conn.close()
    extra = {k: v for k, v in fields.items() if k in CHAT_UPDATABLE and k not in ("title", "kind")}
    if extra:
        update_chat(chat_id, **extra)
    return get_chat(chat_id)


def chat_geral() -> dict:
    """A conversa geral (uma só, fixada no topo): onde a pessoa despeja ideias. Cria na primeira vez."""
    with _lock:
        conn = _connect()
        try:
            row = conn.execute("SELECT * FROM chats WHERE kind = 'geral' AND deleted_at IS NULL "
                               "ORDER BY created_at LIMIT 1").fetchone()
        finally:
            conn.close()
    if row:
        return _chat_dict(row)
    return create_chat("Chat geral", kind="geral", pinned=True)


def get_chat(chat_id: str, incluir_lixeira: bool = False):
    """Conversa pelo id. Conversa na lixeira só volta com `incluir_lixeira=True`."""
    sql = "SELECT * FROM chats WHERE id = ?" + ("" if incluir_lixeira else " AND deleted_at IS NULL")
    with _lock:
        conn = _connect()
        try:
            row = conn.execute(sql, (chat_id,)).fetchone()
            return _chat_dict(row) if row else None
        finally:
            conn.close()


def update_chat(chat_id: str, **fields):
    """Atualiza campos permitidos (fixar, renomear, vincular sessão OpenCode). Retorna o chat ou None."""
    fields = {k: v for k, v in fields.items() if k in CHAT_UPDATABLE}
    if "title" in fields:
        fields["title"] = str(fields["title"] or "").strip()[:120] or "Nova conversa"
    if "pinned" in fields:
        fields["pinned"] = 1 if fields["pinned"] else 0
    if "kind" in fields and fields["kind"] not in CHAT_KINDS:
        fields.pop("kind")
    if fields:
        with _lock:
            conn = _connect()
            try:
                sets = ", ".join(f"{k} = ?" for k in fields)
                conn.execute(f"UPDATE chats SET {sets} WHERE id = ?", (*fields.values(), chat_id))
                conn.commit()
            finally:
                conn.close()
    return get_chat(chat_id)


def rename_chat(chat_id: str, title: str) -> None:
    with _lock:
        conn = _connect()
        try:
            conn.execute("UPDATE chats SET title = ? WHERE id = ?", (title[:120], chat_id))
            conn.commit()
        finally:
            conn.close()


def delete_chat(chat_id: str) -> bool:
    """Apaga de vez a conversa e as mensagens (sem volta). A tela usa a lixeira antes disto."""
    with _lock:
        conn = _connect()
        try:
            cur = conn.execute("DELETE FROM chats WHERE id = ?", (chat_id,))
            conn.execute("DELETE FROM messages WHERE chat_id = ?", (chat_id,))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


# ---------------------------------------------------------------- lixeira (30 dias)

def mover_para_lixeira(chat_id: str, agora_ms: int | None = None) -> bool:
    """Tira a conversa da lista sem apagar nada. Volta com `restaurar` até LIXEIRA_DIAS depois."""
    with _lock:
        conn = _connect()
        try:
            cur = conn.execute("UPDATE chats SET deleted_at = ? WHERE id = ? AND deleted_at IS NULL",
                               (agora_ms or now_ms(), chat_id))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


def restaurar(chat_id: str) -> bool:
    with _lock:
        conn = _connect()
        try:
            cur = conn.execute("UPDATE chats SET deleted_at = NULL WHERE id = ? AND deleted_at IS NOT NULL",
                               (chat_id,))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


def listar_lixeira(limit: int = 200) -> list:
    """Conversas na lixeira, da apagada mais recente para a mais antiga, com o dia em que somem de vez."""
    with _lock:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT c.*, (SELECT COUNT(*) FROM messages m WHERE m.chat_id = c.id) AS n_msgs FROM chats c "
                "WHERE c.deleted_at IS NOT NULL ORDER BY c.deleted_at DESC LIMIT ?", (int(limit),)
            ).fetchall()
        finally:
            conn.close()
    dia = 24 * 3600 * 1000
    return [{**_chat_dict(r), "mensagens": r["n_msgs"], "apaga_em": r["deleted_at"] + LIXEIRA_DIAS * dia}
            for r in rows]


def limpar_lixeira(agora_ms: int | None = None, dias: int = LIXEIRA_DIAS) -> int:
    """Apaga de vez o que está na lixeira há mais de `dias`. Devolve quantas conversas sumiram."""
    limite = (agora_ms or now_ms()) - dias * 24 * 3600 * 1000
    with _lock:
        conn = _connect()
        try:
            ids = [r["id"] for r in conn.execute(
                "SELECT id FROM chats WHERE deleted_at IS NOT NULL AND deleted_at < ?", (limite,)).fetchall()]
        finally:
            conn.close()
    return sum(1 for i in ids if delete_chat(i))


def _msg_dict(row) -> dict:
    try:
        actions = json.loads(row["actions_json"] or "[]")
    except (ValueError, TypeError):
        actions = []
    msg = {
        "id": row["id"],
        "role": row["role"],
        "content": row["content"],
        "mode": row["mode"],
        "actions": actions,
        "created_at": row["created_at"],
    }
    if row["model"]:
        msg["model"] = row["model"]
    try:
        meta = json.loads(row["meta_json"]) if "meta_json" in row.keys() and row["meta_json"] else None
    except (ValueError, TypeError):
        meta = None
    if meta:
        msg["meta"] = meta
    return msg


def add_message(chat_id: str, role: str, content: str, mode: str = "rapido",
                actions=None, model=None, meta=None, quando: int | None = None) -> dict:
    ts = quando or now_ms()
    msg_id = new_id("msg")
    with _lock:
        conn = _connect()
        try:
            conn.execute(
                "INSERT INTO messages (id, chat_id, role, content, mode, actions_json, model, created_at, meta_json) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (msg_id, chat_id, role, content, mode, json.dumps(actions or [], ensure_ascii=False), model, ts,
                 json.dumps(meta, ensure_ascii=False) if meta else None),
            )
            conn.execute("UPDATE chats SET updated_at = MAX(updated_at, ?) WHERE id = ?", (ts, chat_id))
            conn.commit()
        finally:
            conn.close()
    msg = {"id": msg_id, "role": role, "content": content, "mode": mode,
           "actions": actions or [], "created_at": ts}
    if model:
        msg["model"] = model
    if meta:
        msg["meta"] = meta
    return msg


def get_messages(chat_id: str, limit=None) -> list:
    with _lock:
        conn = _connect()
        try:
            if limit:
                rows = conn.execute(
                    "SELECT * FROM (SELECT *, rowid AS _rid FROM messages WHERE chat_id = ? "
                    "ORDER BY created_at DESC, rowid DESC LIMIT ?) ORDER BY created_at ASC, _rid ASC",
                    (chat_id, int(limit)),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM messages WHERE chat_id = ? ORDER BY created_at ASC, rowid ASC", (chat_id,)
                ).fetchall()
            return [_msg_dict(r) for r in rows]
        finally:
            conn.close()


# ---------------------------------------------------------------- opencode_runs

RUN_FIELDS = ("id", "title", "agent", "spec_path", "session_id", "status", "started_at",
              "finished_at", "exit_code", "output_tail", "summary_path", "chat_id", "reply_msg_id",
              "workdir", "verificar", "tentativa", "origem_run_id", "verificacao_json")


def create_opencode_run(run_data: dict) -> str:
    run = {f: None for f in RUN_FIELDS}
    run.update({k: v for k, v in (run_data or {}).items() if k in RUN_FIELDS})
    run["id"] = run.get("id") or new_id("run")
    run["status"] = run.get("status") or "starting"
    run["started_at"] = run.get("started_at") or now_ms()
    run["output_tail"] = run.get("output_tail") or ""
    with _lock:
        conn = _connect()
        try:
            conn.execute(
                f"INSERT INTO opencode_runs ({', '.join(RUN_FIELDS)}) VALUES ({', '.join('?' * len(RUN_FIELDS))})",
                tuple(run[f] for f in RUN_FIELDS),
            )
            conn.commit()
        finally:
            conn.close()
    return run["id"]


def update_opencode_run(run_id: str, **fields) -> None:
    fields = {k: v for k, v in fields.items() if k in RUN_FIELDS and k != "id"}
    if not fields:
        return
    with _lock:
        conn = _connect()
        try:
            sets = ", ".join(f"{k} = ?" for k in fields)
            conn.execute(f"UPDATE opencode_runs SET {sets} WHERE id = ?", (*fields.values(), run_id))
            conn.commit()
        finally:
            conn.close()


def get_opencode_run(run_id: str):
    with _lock:
        conn = _connect()
        try:
            row = conn.execute("SELECT * FROM opencode_runs WHERE id = ?", (run_id,)).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()


def list_opencode_runs(limit: int = 20) -> list:
    with _lock:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT * FROM opencode_runs ORDER BY started_at DESC LIMIT ?", (int(limit),)
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def list_opencode_runs_for_chat(chat_id: str, limit: int = 20) -> list:
    with _lock:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT * FROM opencode_runs WHERE chat_id = ? ORDER BY started_at DESC, rowid DESC LIMIT ?",
                (chat_id, int(limit)),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()
