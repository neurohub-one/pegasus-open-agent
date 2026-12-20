"""Pegasus — projetos de verdade (Fase 3).

Um projeto junta instruções, arquivos de texto e notas fixas do Vault. Toda conversa dentro do projeto
recebe esse contexto, num bloco separado da memória e do Vault (contexto.py).

Os projetos ficam no banco local (data/pegasus.db), não no Vault: instruções e arquivos podem ter
conteúdo de trabalho que não é nota. Excluir um projeto não apaga as conversas; elas só saem dele.
"""
from __future__ import annotations

import json

import chat_store
import vault

MAX_NAME = 80
MAX_INSTRUCTIONS = 8000
MAX_NOTES = 10
MAX_FILES = 20
MAX_FILE_CHARS = 200_000
MAX_FILE_NAME = 120


def _name(value) -> str:
    name = " ".join(str(value or "").split())[:MAX_NAME]
    if not name:
        raise ValueError("Dê um nome ao projeto.")
    return name


def _instructions(value) -> str:
    text = str(value or "").strip()
    if len(text) > MAX_INSTRUCTIONS:
        raise ValueError(f"Instruções longas demais (máx. {MAX_INSTRUCTIONS:,} caracteres).".replace(",", "."))
    return text


def _notes(vault_path: str, value) -> list:
    if not isinstance(value, list):
        raise ValueError("'notes' deve ser uma lista de caminhos de notas.")
    out = []
    for rel in value:
        target = vault.resolve_note_path(vault_path, str(rel))  # ValueError fora do Vault
        rel_ok = vault.rel_of(vault_path, target)
        if rel_ok not in out:
            out.append(rel_ok)
    if len(out) > MAX_NOTES:
        raise ValueError(f"No máximo {MAX_NOTES} notas fixas por projeto.")
    return out


def _row(conn, project_id: str):
    return conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()


def _files(conn, project_id: str, with_content=False) -> list:
    rows = conn.execute("SELECT id, name, content, created_at FROM project_files WHERE project_id = ? "
                        "ORDER BY created_at, rowid", (project_id,)).fetchall()
    out = []
    for r in rows:
        f = {"id": r["id"], "name": r["name"], "chars": len(r["content"] or ""), "created_at": r["created_at"]}
        if with_content:
            f["content"] = r["content"] or ""
        out.append(f)
    return out


def _dict(conn, row, with_content=False) -> dict:
    try:
        notes = json.loads(row["notes_json"] or "[]")
    except ValueError:
        notes = []
    chats = conn.execute("SELECT COUNT(*) FROM chats WHERE project_id = ?", (row["id"],)).fetchone()[0]
    return {
        "id": row["id"],
        "name": row["name"],
        "instructions": row["instructions"] or "",
        "notes": notes if isinstance(notes, list) else [],
        "files": _files(conn, row["id"], with_content),
        "chat_count": chats,
        "pasta": (row["pasta"] if "pasta" in row.keys() else "") or "",
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_projects() -> list:
    with chat_store._lock:
        conn = chat_store._connect()
        try:
            rows = conn.execute("SELECT * FROM projects ORDER BY updated_at DESC").fetchall()
            return [_dict(conn, r) for r in rows]
        finally:
            conn.close()


def get_project(project_id: str, with_content=False):
    with chat_store._lock:
        conn = chat_store._connect()
        try:
            row = _row(conn, str(project_id or ""))
            return _dict(conn, row, with_content) if row else None
        finally:
            conn.close()


def _require(project_id: str) -> dict:
    p = get_project(project_id)
    if not p:
        raise LookupError("Projeto não encontrado.")
    return p


def create_project(vault_path: str, body: dict) -> dict:
    name = _name(body.get("name"))
    instructions = _instructions(body.get("instructions"))
    notes = _notes(vault_path, body.get("notes") or [])
    pid, ts = chat_store.new_id("proj"), chat_store.now_ms()
    with chat_store._lock:
        conn = chat_store._connect()
        try:
            conn.execute("INSERT INTO projects (id, name, instructions, notes_json, created_at, updated_at) "
                         "VALUES (?, ?, ?, ?, ?, ?)", (pid, name, instructions, json.dumps(notes), ts, ts))
            conn.commit()
        finally:
            conn.close()
    return get_project(pid)


def update_project(vault_path: str, project_id: str, body: dict) -> dict:
    _require(project_id)
    fields = {}
    if "name" in body:
        fields["name"] = _name(body["name"])
    if "instructions" in body:
        fields["instructions"] = _instructions(body["instructions"])
    if "notes" in body:
        fields["notes_json"] = json.dumps(_notes(vault_path, body["notes"]))
    if "pasta" in body:  # já validada pela rota (maos.vinculo), que tem a configuração das pastas
        fields["pasta"] = str(body["pasta"] or "")
    if not fields:
        raise ValueError("Nada para atualizar: envie 'name', 'instructions' e/ou 'notes'.")
    fields["updated_at"] = chat_store.now_ms()
    with chat_store._lock:
        conn = chat_store._connect()
        try:
            sets = ", ".join(f"{k} = ?" for k in fields)
            conn.execute(f"UPDATE projects SET {sets} WHERE id = ?", (*fields.values(), project_id))
            conn.commit()
        finally:
            conn.close()
    return get_project(project_id)


def delete_project(project_id: str) -> None:
    _require(project_id)
    with chat_store._lock:
        conn = chat_store._connect()
        try:
            conn.execute("DELETE FROM project_files WHERE project_id = ?", (project_id,))
            conn.execute("UPDATE chats SET project_id = NULL WHERE project_id = ?", (project_id,))
            conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
            conn.commit()
        finally:
            conn.close()


def add_file(project_id: str, body: dict) -> dict:
    project = _require(project_id)
    name = " ".join(str(body.get("name") or "").replace("/", " ").replace("\\", " ").split())[:MAX_FILE_NAME]
    content = body.get("content")
    if not name:
        raise ValueError("Informe o nome do arquivo.")
    if not isinstance(content, str) or not content.strip():
        raise ValueError("O arquivo está vazio.")
    if "\x00" in content:
        raise ValueError("Só arquivos de texto (Markdown, TXT, CSV, JSON, código).")
    if len(content) > MAX_FILE_CHARS:
        raise ValueError("Arquivo grande demais (máx. 200.000 caracteres).")
    if len(project["files"]) >= MAX_FILES:
        raise ValueError(f"No máximo {MAX_FILES} arquivos por projeto.")
    fid, ts = chat_store.new_id("pfile"), chat_store.now_ms()
    with chat_store._lock:
        conn = chat_store._connect()
        try:
            conn.execute("INSERT INTO project_files (id, project_id, name, content, created_at) VALUES (?, ?, ?, ?, ?)",
                         (fid, project_id, name, content, ts))
            conn.execute("UPDATE projects SET updated_at = ? WHERE id = ?", (ts, project_id))
            conn.commit()
        finally:
            conn.close()
    return get_project(project_id)


def delete_file(project_id: str, file_id: str) -> dict:
    _require(project_id)
    with chat_store._lock:
        conn = chat_store._connect()
        try:
            cur = conn.execute("DELETE FROM project_files WHERE id = ? AND project_id = ?", (file_id, project_id))
            conn.commit()
        finally:
            conn.close()
    if not cur.rowcount:
        raise LookupError("Arquivo não encontrado.")
    return get_project(project_id)
