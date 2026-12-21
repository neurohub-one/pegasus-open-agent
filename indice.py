"""Pegasus — índice das notas e busca por significado (Fase 1).

- As notas das 4 pastas do Vault são cortadas em trechos (por seção `##`) e viram vetores com um modelo
  local (fastembed/ONNX). Nada sai do computador: nem as notas nem os vetores.
- Os vetores ficam num banco LanceDB em `PEGASUS_DATA_DIR/indice` (fora do OneDrive).
- A atualização é incremental: só notas novas ou alteradas são reprocessadas; notas apagadas saem.
- Sem o modelo (primeira vez offline, erro), a busca por significado fica desligada e o Pegasus usa a
  busca por palavra-chave de sempre (`vault.relevant_notes`).
- O cofre do Notion (`NOTION_VAULT_PATH`, Fase 5) tem um índice próprio, em `PEGASUS_DATA_DIR/indice-notion`.
  Ele só lê esse cofre: nada é criado nem gravado lá (quem escreve é só o importador, `notion_sync.py`).
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import time
from pathlib import Path

import config
import vault

log = logging.getLogger("pegasus.indice")

TABLE = "notas"
CHUNK_CHARS = 1200
SEARCH_WAIT_S = 0.5  # quanto a busca espera o índice antes de cair na palavra-chave
MIN_SIMILARITY = 0.35  # abaixo disso o trecho não entra como "relevante"
DEFAULT_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


# ------------------------------------------------------------------ embeddings

class LocalEmbedder:
    """Embeddings locais com fastembed (ONNX). O modelo é baixado uma vez para a pasta de dados."""

    def __init__(self, model: str = DEFAULT_MODEL, cache_dir: Path | None = None):
        self.name = model
        self.cache_dir = cache_dir
        self._model = None
        self._lock = threading.Lock()

    def _load(self):
        with self._lock:
            if self._model is None:
                from fastembed import TextEmbedding
                kwargs = {"cache_dir": str(self.cache_dir)} if self.cache_dir else {}
                self._model = TextEmbedding(self.name, **kwargs)
        return self._model

    def embed_docs(self, texts: list[str]) -> list[list[float]]:
        return [list(map(float, v)) for v in self._load().embed(texts)]

    def embed_query(self, text: str) -> list[float]:
        return [float(x) for x in next(iter(self._load().query_embed(text)))]


# ------------------------------------------------------------------ trechos

def chunk_note(meta: dict) -> list[dict]:
    """Corta uma nota em trechos por seção `##` (e por parágrafo, se a seção for longa)."""
    body = meta.get("body") or ""
    title = meta.get("title") or meta.get("path")
    sections, current, heading = [], [], ""
    for line in body.splitlines():
        if re.match(r"^#{1,3}\s+", line):
            if "".join(current).strip():
                sections.append((heading, "\n".join(current).strip()))
            heading, current = re.sub(r"^#{1,3}\s+", "", line).strip(), []
            continue
        current.append(line)
    if "".join(current).strip():
        sections.append((heading, "\n".join(current).strip()))
    if not sections:
        sections = [("", title)]
    chunks = []
    for heading, text in sections:
        parts, buf = [], ""
        for para in re.split(r"\n\s*\n", text):
            if buf and len(buf) + len(para) > CHUNK_CHARS:
                parts.append(buf)
                buf = ""
            buf = (buf + "\n\n" + para).strip() if buf else para[:CHUNK_CHARS * 2]
        if buf:
            parts.append(buf)
        for part in parts:
            chunks.append({"heading": heading, "text": part})
    out = []
    for i, c in enumerate(chunks):
        label = f"{title} — {c['heading']}" if c["heading"] and c["heading"] != title else title
        out.append({"id": f"{meta['path']}#{i}", "path": meta["path"], "title": title,
                    "folder": meta["path"].split("/", 1)[0], "heading": c["heading"],
                    "text": c["text"], "embed_text": f"{label}\n{c['text']}"})
    return out


def _note_hash(meta: dict) -> str:
    return hashlib.sha1((meta.get("content") or "").encode("utf-8")).hexdigest()


# ------------------------------------------------------------------ índice

class NoteIndex:
    def __init__(self, vault_path: str, directory: Path, embedder, folders=None):
        """`folders`: pastas lidas, relativas ao cofre ("" = o cofre inteiro). Sem elas, as do Vault de
        ideias, e o Vault é criado se faltar. Com elas (cofre do Notion), o cofre só é lido."""
        self.vault_path = vault_path
        self.folders = list(folders) if folders is not None else None
        self.dir = Path(directory)
        self.embedder = embedder
        self._lock = threading.RLock()
        self._db = None
        self._table = None
        self._manifest = None
        self._signature = None
        self.error: str | None = None
        self.last_sync_ms = 0

    # ---- armazenamento
    @property
    def _manifest_path(self) -> Path:
        return self.dir / "manifesto.json"

    def _load_manifest(self) -> dict:
        if self._manifest is None:
            try:
                data = json.loads(self._manifest_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                data = {}
            if data.get("model") != self.embedder.name or data.get("vault") != str(self.vault_path):
                data = {"model": self.embedder.name, "vault": str(self.vault_path), "notes": {}}
                self._reset_table()
            self._manifest = data
        return self._manifest

    def _save_manifest(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self._manifest_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._manifest, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self._manifest_path)

    def _connect(self):
        if self._db is None:
            import lancedb
            self.dir.mkdir(parents=True, exist_ok=True)
            self._db = lancedb.connect(str(self.dir))
        return self._db

    def _reset_table(self) -> None:
        db = self._connect()
        try:
            db.drop_table(TABLE)
        except Exception:
            pass
        self._table = None

    def _open_table(self, dim: int | None = None):
        if self._table is not None:
            return self._table
        db = self._connect()
        try:
            self._table = db.open_table(TABLE)
        except Exception:
            if dim is None:
                return None
            import pyarrow as pa
            schema = pa.schema([
                pa.field("id", pa.string()), pa.field("path", pa.string()), pa.field("title", pa.string()),
                pa.field("folder", pa.string()), pa.field("heading", pa.string()), pa.field("text", pa.string()),
                pa.field("vector", pa.list_(pa.float32(), dim)),
            ])
            self._table = db.create_table(TABLE, schema=schema, mode="overwrite")
        return self._table

    # ---- sincronização
    def _current_notes(self) -> list[dict]:
        if self.folders is not None:  # cofre só de leitura (Notion): não cria pasta nenhuma
            return vault.list_notes(self.vault_path, self.folders)
        vault.ensure_vault(self.vault_path)
        # Conversas importadas (Fase 5) entram na busca por significado: "isso tem a ver com aquela conversa".
        return vault.list_notes(self.vault_path, [*vault.FOLDERS, vault.CONVERSAS_FOLDER, vault.CONSELHO_FOLDER,
                                                  vault.BIBLIOTECA_FOLDER, vault.INSIGHTS_FOLDER])

    def sync(self, force: bool = False) -> dict:
        """Atualiza o índice com o Vault. Devolve quantas notas mudaram."""
        with self._lock:
            notes = self._current_notes()
            signature = tuple(sorted((n["path"], n["updated_at"]) for n in notes))
            if not force and signature == self._signature:
                return {"changed": 0, "removed": 0}
            manifest = self._load_manifest()
            known = manifest["notes"]
            current = {n["path"]: n for n in notes}
            changed = [n for p, n in current.items() if known.get(p) != _note_hash(n)]
            removed = [p for p in known if p not in current]
            stale = removed + [n["path"] for n in changed if n["path"] in known]
            rows = []
            if changed:
                chunks = [c for n in changed for c in chunk_note(n)]
                vectors = self.embedder.embed_docs([c["embed_text"] for c in chunks]) if chunks else []
                for c, v in zip(chunks, vectors):
                    rows.append({k: c[k] for k in ("id", "path", "title", "folder", "heading", "text")}
                                | {"vector": v})
            table = self._open_table(len(rows[0]["vector"]) if rows else None)
            if table is not None and stale:
                quoted = ", ".join("'" + p.replace("'", "''") + "'" for p in stale)
                table.delete(f"path IN ({quoted})")
            if rows:
                table.add(rows)
            for p in removed:
                known.pop(p, None)
            for n in changed:
                known[n["path"]] = _note_hash(n)
            if changed or removed:
                self._save_manifest()
            self._signature = signature
            self.last_sync_ms = int(time.time() * 1000)
            self.error = None
            if changed or removed:
                log.info("Índice atualizado: %s nota(s) nova(s)/alterada(s), %s removida(s).", len(changed), len(removed))
            return {"changed": len(changed), "removed": len(removed)}

    # ---- busca
    def search(self, query: str, limit: int = 8) -> list[dict]:
        """Trechos mais parecidos com a pergunta: [{path, title, heading, text, similarity}]."""
        query = (query or "").strip()
        if not query:
            return []
        # Se o índice está sendo montado (ou o modelo baixando), não trava o chat: a palavra-chave assume.
        if not self._lock.acquire(timeout=SEARCH_WAIT_S):
            log.info("Índice ocupado; usando só a busca por palavra-chave nesta mensagem.")
            return []
        try:
            self.sync()
            table = self._open_table()
            if table is None:
                return []
            vec = self.embedder.embed_query(query)
            rows = table.search(vec).distance_type("cosine").limit(limit).to_list()
        finally:
            self._lock.release()
        hits = []
        for r in rows:
            sim = 1.0 - float(r.get("_distance", 1.0))
            if sim >= MIN_SIMILARITY:
                hits.append({"path": r["path"], "title": r["title"], "heading": r["heading"],
                             "text": r["text"], "similarity": round(sim, 3)})
        return hits

    def stats(self) -> dict:
        if not self._lock.acquire(timeout=SEARCH_WAIT_S):
            return {"ativo": self.error is None, "modelo": self.embedder.name, "ocupado": True, "erro": self.error}
        try:
            manifest = self._manifest or {}
            table = self._table
            try:
                chunks = table.count_rows() if table is not None else 0
            except Exception:
                chunks = 0
            return {"ativo": self.error is None, "modelo": self.embedder.name,
                    "notas": len(manifest.get("notes", {})), "trechos": chunks, "erro": self.error}
        finally:
            self._lock.release()


# ------------------------------------------------------------------ instância do app

_instance: NoteIndex | None = None
_notion_instance: NoteIndex | None = None
_instance_lock = threading.Lock()
_embedder_override = None
_locais: dict[str, LocalEmbedder] = {}  # um modelo carregado por nome, dividido entre notas, Notion e biblioteca
NOTION_FOLDERS = [""]  # o cofre do Notion inteiro (pastas que começam com ponto, como .notion, ficam de fora)


def set_embedder(embedder) -> None:
    """Para testes: troca o modelo de embeddings (e descarta os índices abertos)."""
    global _embedder_override, _instance, _notion_instance
    with _instance_lock:
        _embedder_override = embedder
        _instance = None
        _notion_instance = None


def _local(model: str) -> LocalEmbedder:
    """O modelo local já carregado com esse nome (ou um novo). Chamar com `_instance_lock` preso."""
    if model not in _locais:
        _locais[model] = LocalEmbedder(model, config.DATA_DIR / "modelos")
    return _locais[model]


def embedder(cfg: dict):
    """O modelo de embeddings local, o mesmo das notas (biblioteca.py usa este)."""
    with _instance_lock:
        if _embedder_override is not None:
            return _embedder_override
        return _local(cfg.get("embeddings_modelo") or DEFAULT_MODEL)


def notion_vault(cfg: dict) -> str:
    """Pasta do cofre do Notion, se configurada, existente e diferente do Vault de ideias; senão ""."""
    np = str(cfg.get("notion_vault_path") or "").strip()
    if not np:
        return ""
    try:
        root = Path(np).expanduser()
        if not root.is_dir():
            return ""
        ideias = str(cfg.get("obsidian_vault_path") or "").strip()
        if ideias and root.resolve() == Path(ideias).expanduser().resolve():
            return ""
    except OSError:
        return ""
    return np


def get_index(cfg: dict) -> NoteIndex | None:
    """Índice do Vault configurado, ou None se a busca por significado estiver desligada."""
    global _instance
    if not cfg.get("busca_semantica", True):
        return None
    with _instance_lock:
        vp = cfg["obsidian_vault_path"]
        model = cfg.get("embeddings_modelo") or DEFAULT_MODEL
        if _instance is not None and _instance.vault_path == vp and \
                (_embedder_override is not None or _instance.embedder.name == model):
            return _instance
        embedder = _embedder_override or _local(model)
        _instance = NoteIndex(vp, config.DATA_DIR / "indice", embedder)
        return _instance


def get_notion_index(cfg: dict) -> NoteIndex | None:
    """Índice do cofre do Notion (só leitura), ou None sem cofre ou com a busca por significado desligada."""
    global _notion_instance
    if not cfg.get("busca_semantica", True):
        return None
    np = notion_vault(cfg)
    if not np:
        return None
    with _instance_lock:
        model = cfg.get("embeddings_modelo") or DEFAULT_MODEL
        if _notion_instance is not None and _notion_instance.vault_path == np and \
                (_embedder_override is not None or _notion_instance.embedder.name == model):
            return _notion_instance
        embedder = _embedder_override or _local(model)
        _notion_instance = NoteIndex(np, config.DATA_DIR / "indice-notion", embedder, folders=NOTION_FOLDERS)
        return _notion_instance


def _search_in(idx: NoteIndex | None, query: str, limit: int) -> list[dict]:
    if idx is None:
        return []
    try:
        return idx.search(query, limit)
    except Exception as e:  # modelo indisponível, disco, etc.: nunca derruba o chat
        if idx.error != str(e):
            log.warning("Busca por significado indisponível (usando palavra-chave): %s", e)
        idx.error = str(e)[:300]
        return []


def search(cfg: dict, query: str, limit: int = 8) -> list[dict]:
    """Busca por significado; em qualquer falha devolve [] e registra o erro (a palavra-chave assume)."""
    return _search_in(get_index(cfg), query, limit)


def search_notion(cfg: dict, query: str, limit: int = 8) -> list[dict]:
    """Busca por significado no cofre do Notion; mesmas regras de falha de `search`."""
    return _search_in(get_notion_index(cfg), query, limit)


def sync_in_background(cfg: dict) -> None:
    indices = [i for i in (get_index(cfg), get_notion_index(cfg)) if i is not None]
    if not indices:
        return

    def run():
        for idx in indices:  # um de cada vez: o modelo de embeddings é o mesmo
            try:
                idx.sync(force=True)
            except Exception as e:
                idx.error = str(e)[:300]
                log.warning("Não foi possível montar o índice de %s: %s",
                            "notas do Notion" if idx.folders is not None else "notas", e)

    threading.Thread(target=run, name="pegasus-indice", daemon=True).start()


def status(cfg: dict) -> dict:
    idx = get_index(cfg)
    if idx is None:
        return {"ativo": False, "desligado": True}
    out = idx.stats()
    notion = get_notion_index(cfg)
    if notion is not None:
        out["notion"] = notion.stats()
    return out
