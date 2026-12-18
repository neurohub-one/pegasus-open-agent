"""Pegasus — Cérebro Persistente: CRUD seguro de notas Markdown no Vault do Obsidian."""
from __future__ import annotations

import datetime as _dt
import os
import re
import threading
import unicodedata
from pathlib import Path

FOLDERS = ["01-Inbox", "02-Ideias-Avaliadas", "03-Decisoes", "04-Projetos-OpenCode"]
FOLDER_LABELS = {
    "01-Inbox": "Inbox",
    "02-Ideias-Avaliadas": "Ideias Avaliadas",
    "03-Decisoes": "Decisões",
    "04-Projetos-OpenCode": "Projetos OpenCode",
}
# Gráficos e esquemas gerados nas respostas (Fase 3): fora das 4 pastas de ideias, mas legíveis pela API.
ASSETS_FOLDER = "05-Assets"
MAX_NOTE_BYTES = 2 * 1024 * 1024

_lock = threading.RLock()
_cache: dict = {}

STOPWORDS = set("""
a o as os um uma uns umas de da do das dos e em no na nos nas por para pra pro com sem que se
ao aos à às ou mas mais menos muito muita como qual quais quando onde isso essa esse esta este
isto aquilo meu minha meus minhas seu sua seus suas eu voce você ele ela nos nós eles elas
ja já nao não sim tem ter ser foi era sao são vai vou fazer faz the and for with this that from
anota anotar salva salvar registra registrar ideia ideias nota notas sobre algo coisa
""".split())


# ------------------------------------------------------------------ utilidades

def today() -> str:
    return _dt.date.today().isoformat()


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return text.casefold()


def slugify(text: str, max_len: int = 60) -> str:
    s = normalize_text(text)
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    s = s[:max_len].strip("-")
    return s or "nota"


def keywords(text: str) -> list:
    words = re.findall(r"[a-z0-9]{3,}", normalize_text(text))
    seen, out = set(), []
    for w in words:
        if w in STOPWORDS or w in seen:
            continue
        seen.add(w)
        out.append(w)
    return out


def _root(vault_path) -> Path:
    return Path(vault_path).expanduser().resolve()


def ensure_vault(vault_path) -> bool:
    try:
        root = Path(vault_path).expanduser()
        for folder in FOLDERS:
            (root / folder).mkdir(parents=True, exist_ok=True)
        return all((root / f).is_dir() for f in FOLDERS)
    except OSError:
        return False


def resolve_note_path(vault_path: str, rel_path: str) -> Path:
    """Resolve um caminho relativo de nota bloqueando path traversal e arquivos não-.md."""
    if not isinstance(rel_path, str) or not rel_path.strip() or "\x00" in rel_path:
        raise ValueError("Caminho de nota inválido")
    rel = rel_path.strip().replace("\\", "/")
    if rel.startswith("/") or re.match(r"^[A-Za-z]:", rel):
        raise ValueError("Caminho de nota inválido")
    root = _root(vault_path)
    target = (root / rel).resolve()
    if not target.is_relative_to(root) or target.suffix.lower() != ".md":
        raise ValueError("Caminho de nota inválido")
    parts = target.relative_to(root).parts
    if len(parts) < 2 or parts[0] not in (*FOLDERS, ASSETS_FOLDER) or any(p.startswith(".") for p in parts):
        raise ValueError("Caminho de nota inválido")
    return target


def rel_of(vault_path, target: Path) -> str:
    return target.resolve().relative_to(_root(vault_path)).as_posix()


def _atomic_write(path: Path, text: str) -> None:
    tmp = path.with_name("." + path.name + ".pegasus.tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    os.replace(tmp, path)


# ------------------------------------------------------------------ frontmatter

def _parse_scalar(value: str):
    v = value.strip()
    if v == "":
        return ""
    if len(v) >= 2 and v[0] == v[-1] and v[0] in ("'", '"'):
        inner = v[1:-1]
        return inner.replace('\\"', '"') if v[0] == '"' else inner.replace("''", "'")
    if v.startswith("[") and v.endswith("]"):
        inner = v[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(x) for x in re.split(r",(?=(?:[^\"']|\"[^\"]*\"|'[^']*')*$)", inner)]
    low = v.lower()
    if low in ("true", "false"):
        return low == "true"
    if low in ("null", "~"):
        return None
    if re.fullmatch(r"-?\d+", v):
        try:
            return int(v)
        except ValueError:
            return v
    if re.fullmatch(r"-?\d+\.\d+", v):
        try:
            return float(v)
        except ValueError:
            return v
    return v


def split_frontmatter(text: str):
    """Retorna (frontmatter_dict, body). Tolerante a frontmatter ausente ou malformado."""
    text = (text or "").lstrip("﻿")
    if not text.startswith("---"):
        return {}, text
    lines = text.split("\n")
    if lines[0].strip() != "---":
        return {}, text
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() in ("---", "..."):
            end = i
            break
    if end is None:
        return {}, text
    fm: dict = {}
    current_list_key = None
    for raw in lines[1:end]:
        line = raw.rstrip("\r")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m_item = re.match(r"^\s+-\s*(.*)$", line) or (re.match(r"^-\s+(.*)$", line) if current_list_key else None)
        if m_item and current_list_key:
            fm[current_list_key].append(_parse_scalar(m_item.group(1)))
            continue
        m = re.match(r"^([A-Za-z0-9_\-]+)\s*:\s*(.*)$", line)
        if not m:
            current_list_key = None
            continue
        key, value = m.group(1), m.group(2)
        if value.strip() == "":
            fm[key] = []
            current_list_key = key
        else:
            fm[key] = _parse_scalar(value)
            current_list_key = None
    for k, v in list(fm.items()):
        if v == [] and k not in ("tags", "notas_origem"):
            fm[k] = ""
    body = "\n".join(lines[end + 1:])
    return fm, body.lstrip("\r\n")


def _yaml_str(value: str) -> str:
    s = str(value).replace("\r", " ").replace("\n", " ").replace("\\", "\\\\").replace('"', '\\"')
    return f'"{s}"'


def _yaml_value(key: str, value, quote_keys=("titulo", "recomendacao", "escolhida")):
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "null"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, (list, tuple)):
        items = []
        for x in value:
            x = str(x).strip()
            items.append(x if re.fullmatch(r"[\w\-áàâãéêíóôõúçÁÀÂÃÉÊÍÓÔÕÚÇ]+", x) else _yaml_str(x))
        return "[" + ", ".join(items) + "]"
    s = str(value)
    if key in quote_keys or s == "" or re.search(r"[:#\[\]{}&*!|>'\"%@`,]|^\s|\s$|^-", s):
        return _yaml_str(s)
    return s


def render_frontmatter(fm: dict) -> str:
    lines = ["---"]
    for key, value in fm.items():
        if key == "notas_origem" and isinstance(value, (list, tuple)):
            lines.append(f"{key}:")
            for item in value:
                lines.append(f"  - {_yaml_str(item)}")
            if not value:
                lines[-1] = f"{key}: []"
            continue
        lines.append(f"{key}: {_yaml_value(key, value)}")
    lines.append("---")
    return "\n".join(lines) + "\n"


def compose_note(fm: dict, body: str) -> str:
    return render_frontmatter(fm) + "\n" + (body or "").strip("\n") + "\n"


def _title_from(fm: dict, body: str, filename: str) -> str:
    title = fm.get("titulo") or fm.get("title")
    if isinstance(title, str) and title.strip():
        return title.strip()
    m = re.search(r"^#\s+(.+)$", body or "", re.M)
    if m:
        return m.group(1).strip()
    stem = Path(filename).stem
    stem = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", stem)
    return stem.replace("-", " ").strip().capitalize() or "Sem título"


def _summary_line(body: str, max_len: int = 110) -> str:
    for line in (body or "").splitlines():
        t = line.strip()
        if not t or t.startswith("#") or t.startswith("|") or t.startswith("---") or t.startswith("```"):
            continue
        t = re.sub(r"^[-*+>]\s+", "", t)
        t = re.sub(r"[*_`]", "", t)
        if t:
            return (t[: max_len - 1] + "…") if len(t) > max_len else t
    return ""


def _to_score(value):
    if isinstance(value, bool) or value is None or value == "":
        return None
    try:
        return round(float(value), 2)
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------------ leitura

def _load_meta(vault_path, path: Path):
    """Lê nota com cache por (mtime, size)."""
    try:
        st = path.stat()
    except OSError:
        return None
    key = str(path)
    with _lock:
        hit = _cache.get(key)
        if hit and hit[0] == st.st_mtime_ns and hit[1] == st.st_size:
            return hit[2]
    if st.st_size > MAX_NOTE_BYTES:
        text = ""
    else:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None
    fm, body = split_frontmatter(text)
    meta = {
        "path": rel_of(vault_path, path),
        "filename": path.name,
        "title": _title_from(fm, body, path.name),
        "status": str(fm.get("status") or fm.get("tipo") or "") or None,
        "score": _to_score(fm.get("score")),
        "updated_at": int(st.st_mtime * 1000),
        "frontmatter": fm,
        "body": body,
        "content": text,
    }
    with _lock:
        _cache[key] = (st.st_mtime_ns, st.st_size, meta)
    return meta


def _iter_folder(vault_path, folder: str):
    base = _root(vault_path) / folder
    if not base.is_dir():
        return []
    root = _root(vault_path)
    out = []
    for p in base.rglob("*.md"):
        rel_parts = p.relative_to(base).parts
        if any(part.startswith(".") for part in rel_parts) or not p.is_file():
            continue
        try:
            if not p.resolve().is_relative_to(root):
                continue
        except OSError:
            continue
        meta = _load_meta(vault_path, p)
        if meta:
            out.append(meta)
    out.sort(key=lambda m: m["updated_at"], reverse=True)
    return out


def list_notes(vault_path, folders=None) -> list:
    notes = []
    for folder in folders or FOLDERS:
        notes.extend(_iter_folder(vault_path, folder))
    return notes


def read_note(vault_path: str, rel_path: str) -> dict:
    target = resolve_note_path(vault_path, rel_path)
    if not target.is_file():
        raise FileNotFoundError("Nota não encontrada")
    meta = _load_meta(vault_path, target)
    if meta is None:
        raise FileNotFoundError("Nota não encontrada")
    return {
        "path": meta["path"],
        "title": meta["title"],
        "frontmatter": meta["frontmatter"],
        "content": meta["content"],
    }


def get_tree(vault_path: str, q=None) -> dict:
    ensure_vault(vault_path)
    terms = [t for t in normalize_text(q or "").split() if t]
    folders = []
    for folder in FOLDERS:
        notes = _iter_folder(vault_path, folder)
        if terms:
            notes = [n for n in notes
                     if all(t in normalize_text(n["title"] + "\n" + n["filename"] + "\n" + n["body"]) for t in terms)]
        folders.append({
            "name": folder,
            "label": FOLDER_LABELS[folder],
            "count": len(notes),
            "notes": [{k: n[k] for k in ("path", "filename", "title", "status", "score", "updated_at")} for n in notes],
        })
    return {"ok": True, "vault_path": str(Path(vault_path)), "folders": folders}


# ------------------------------------------------------------------ escrita

def _default_inbox_fm(title: str, origem: str = "chat", tags=None) -> dict:
    return {
        "tipo": "inbox",
        "titulo": title,
        "criado_em": today(),
        "status": "nova",
        "origem": origem or "chat",
        "tags": list(tags) if tags else ["ideia"],
    }


def _default_fm_for(folder: str, title: str) -> dict:
    if folder == "01-Inbox":
        return _default_inbox_fm(title)
    if folder == "02-Ideias-Avaliadas":
        return {"tipo": "ideia-avaliada", "titulo": title, "criado_em": today(), "status": "avaliada",
                "tags": ["ideia", "avaliada"]}
    if folder == "03-Decisoes":
        return {"tipo": "decisao", "titulo": title, "criado_em": today(), "status": "decidida"}
    return {"tipo": "projeto-opencode", "titulo": title, "criado_em": today(), "status": "rascunho"}


def create_note(vault_path: str, folder: str, title: str, content: str, slug_suffix: str = "") -> str:
    """Cria nota nova (nunca sobrescreve). `content` com frontmatter é gravado como está;
    sem frontmatter recebe o template padrão da pasta. Retorna o caminho relativo."""
    if folder not in FOLDERS:
        raise ValueError("Pasta inválida. Use uma das 4 pastas canônicas do Vault.")
    title = re.sub(r"\s+", " ", str(title or "")).strip()[:120] or "Sem título"
    ensure_vault(vault_path)
    content = str(content or "")
    if content.lstrip("﻿").startswith("---") and split_frontmatter(content)[0]:
        text = content if content.endswith("\n") else content + "\n"
    else:
        body = content.strip("\n")
        if not re.match(r"^#\s+", body):
            body = f"# {title}\n\n{body}".rstrip()
        text = compose_note(_default_fm_for(folder, title), body)
    suffix = slugify(slug_suffix, 20) if slug_suffix else ""
    base = f"{today()}-{slugify(title)}" + (f"-{suffix}" if suffix else "")
    folder_dir = _root(vault_path) / folder
    with _lock:
        n = 1
        while True:
            name = f"{base}.md" if n == 1 else f"{base}-{n}.md"
            target = folder_dir / name
            try:
                with open(target, "x", encoding="utf-8", newline="\n") as fh:
                    fh.write(text)
                break
            except FileExistsError:
                n += 1
                if n > 999:
                    raise ValueError("Não foi possível gerar nome único para a nota.")
    return rel_of(vault_path, target)


def update_note(vault_path: str, rel_path: str, content: str) -> str:
    target = resolve_note_path(vault_path, rel_path)
    if not target.is_file():
        raise FileNotFoundError("Nota não encontrada")
    content = str(content or "")
    if len(content.encode("utf-8")) > MAX_NOTE_BYTES:
        raise ValueError("Nota grande demais (máx. 2 MB).")
    with _lock:
        _atomic_write(target, content if content.endswith("\n") else content + "\n")
        _cache.pop(str(target), None)
    return rel_of(vault_path, target)


def delete_note(vault_path: str, rel_path: str) -> bool:
    target = resolve_note_path(vault_path, rel_path)
    if not target.is_file():
        raise FileNotFoundError("Nota não encontrada")
    with _lock:
        target.unlink()
        _cache.pop(str(target), None)
    return True


def title_from_text(content: str, max_len: int = 60) -> str:
    for line in str(content or "").splitlines():
        t = re.sub(r"^[#>\-*+\s]+", "", line).strip()
        t = re.sub(r"[*_`\[\]]", "", t).strip()
        if t:
            return (t[: max_len - 1].rstrip() + "…") if len(t) > max_len else t
    return "Nota rápida"


def quick_save_inbox(vault_path: str, content: str, title=None, source: str = "chat") -> dict:
    content = str(content or "").strip()
    if not content:
        raise ValueError("Nada para salvar: o conteúdo está vazio.")
    title = (str(title).strip() if title else "") or title_from_text(content)
    title = title[:60]
    origem = re.sub(r"[^a-z0-9\-]", "", str(source or "chat").lower())[:30] or "chat"
    fm = _default_inbox_fm(title, origem)
    body = f"# {title}\n\n{content}"
    rel = create_note(vault_path, "01-Inbox", title, compose_note(fm, body))
    return {"path": rel, "title": title}


# ------------------------------------------------------------------ memória persistente (MEMORIA.md)

MEMORY_FILE = "MEMORIA.md"
MEMORY_CONTEXT_CHARS = 2500
MEMORY_APPEND_MAX = 600

DEFAULT_MEMORY = """# Memória Persistente — Pegasus

Este arquivo guarda o perfil evolutivo do usuário: como ele compreende melhor as respostas, como trabalha,
como pesquisa e valida ideias, o foco atual e as decisões permanentes. O Pegasus lê este arquivo em todas as
conversas, calibra cada resposta por ele e grava fatos curtos quando aprende algo duradouro (cada gravação
aparece como chip na conversa). Os fatos mais recentes ficam no topo de cada seção. Edite à vontade.

## Como Compreendo e Prefiro Respostas
- Preferência de comunicação: direta, prática, em português do Brasil.

## Meu Jeito de Trabalhar e Produtividade

## Como Pesquiso e Valido Ideias

## Foco Atual e Critérios de Decisão

## Decisões Permanentes

## Lembretes do Pegasus
"""

# Seções do MEMORIA.md onde o Pegasus grava os aprendizados (`update_memory` com `secao`).
MEMORY_SECTIONS = (
    "Como Compreendo e Prefiro Respostas",
    "Meu Jeito de Trabalhar e Produtividade",
    "Como Pesquiso e Valido Ideias",
    "Foco Atual e Critérios de Decisão",
    "Decisões Permanentes",
    "Lembretes do Pegasus",
)
MEMORY_DEFAULT_SECTION = "Lembretes do Pegasus"
# Nomes antigos das seções (MEMORIA.md criados antes): o fato entra no título antigo se o novo não existir,
# sem renomear nada no arquivo do usuário.
MEMORY_LEGACY_SECTIONS = {
    "Perfil e Estilo": "Como Compreendo e Prefiro Respostas",
    "Como Pesquisa e Valida Ideias": "Como Pesquiso e Valido Ideias",
    "Critérios de Decisão": "Foco Atual e Critérios de Decisão",
    "Projetos e Foco Atual": "Foco Atual e Critérios de Decisão",
    "Decisões Registradas": "Decisões Permanentes",
}
MEMORY_ITEM_CONTEXT_CHARS = 400  # no contexto resumido, cada fato longo é cortado neste tamanho


def canonical_section(secao):
    """Nome atual da seção (aceita os nomes antigos); None se não for uma seção conhecida."""
    if secao in MEMORY_SECTIONS:
        return secao
    return MEMORY_LEGACY_SECTIONS.get(secao)


def memory_path(vault_path) -> Path:
    return _root(vault_path) / MEMORY_FILE


def _ensure_memory(vault_path) -> Path:
    target = memory_path(vault_path)
    if not target.is_file():
        Path(vault_path).expanduser().mkdir(parents=True, exist_ok=True)
        fm = {"tipo": "memoria", "atualizado_em": today()}
        with _lock:
            try:
                with open(target, "x", encoding="utf-8", newline="\n") as fh:
                    fh.write(compose_note(fm, DEFAULT_MEMORY))
            except FileExistsError:
                pass
    return target


def _memory_sections(body: str):
    """Divide o corpo do MEMORIA.md em (título_da_seção, [itens]) na ordem do arquivo.
    Itens são as linhas não vazias da seção (comentários HTML e citações ficam de fora)."""
    sections, current = [], None
    for raw in body.split("\n"):
        line = raw.rstrip()
        if line.startswith("## "):
            current = (line[3:].strip(), [])
            sections.append(current)
        elif current is not None and line.strip() and not line.lstrip().startswith(("<!--", ">")):
            current[1].append(line)
    return sections


def _memory_compact(text: str, max_chars: int) -> str:
    """Resumo do MEMORIA.md que cabe em `max_chars` sem perder os fatos mais recentes.

    Os fatos novos entram no topo de cada seção, então o 1º item de cada seção é o mais recente. Os itens
    entram em rodadas (o 1º de todas as seções, depois o 2º...) até o orçamento acabar: nenhuma seção
    perde o seu aprendizado mais recente por causa do tamanho das outras."""
    _fm, body = split_frontmatter(text)
    title = next((l.strip() for l in body.split("\n") if l.startswith("# ")), "# Memória Persistente")
    sections = [(h, items) for h, items in _memory_sections(body) if items]
    marker = "\n…(memória resumida: fatos mais antigos omitidos; veja o MEMORIA.md)"
    budget = max_chars - len(title) - len(marker) - 2
    budget -= sum(len(h) + 5 for h, _ in sections)
    item_max = max(60, min(MEMORY_ITEM_CONTEXT_CHARS, max_chars // 4))
    chosen = [[] for _ in sections]
    depth = max((len(items) for _, items in sections), default=0)
    for rank in range(depth):
        for i, (_h, items) in enumerate(sections):
            if rank >= len(items):
                continue
            item = items[rank] if len(items[rank]) <= item_max else items[rank][: item_max - 1].rstrip() + "…"
            if len(item) + 1 <= budget:
                chosen[i].append(item)
                budget -= len(item) + 1
    parts = [title]
    for (h, _items), picked in zip(sections, chosen):
        if picked:
            parts.append(f"\n## {h}\n" + "\n".join(picked))
    out = "\n".join(parts).rstrip() + marker
    return out if len(out) <= max_chars else out[: max_chars - len(marker)].rstrip() + marker


def read_memory(vault_path, max_chars=MEMORY_CONTEXT_CHARS) -> str:
    """Lê MEMORIA.md (cria o padrão se faltar). `max_chars=None` devolve o arquivo inteiro.

    Acima de `max_chars`, devolve um resumo por seção que sempre mantém os fatos mais recentes (topo de
    cada seção) em vez de cortar o fim do arquivo."""
    target = _ensure_memory(vault_path)
    try:
        text = target.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    if max_chars is not None and len(text) > max_chars:
        text = _memory_compact(text, max_chars)
    return text


def _touch_memory_date(text: str) -> str:
    fm, body = split_frontmatter(text)
    if not fm:
        return text
    fm["atualizado_em"] = today()
    return compose_note(fm, body)


# Nada que pareça segredo entra na memória (chaves de API, tokens, IDs de organização, senhas).
_MEMORY_SECRET_RE = re.compile(
    r"gsk_[A-Za-z0-9]{6,}|sk-[A-Za-z0-9_\-]{6,}|AIza[0-9A-Za-z_\-]{10,}|org_[A-Za-z0-9]{6,}"
    r"|gh[pousr]_[A-Za-z0-9]{10,}|xox[abp]-[A-Za-z0-9\-]{10,}|eyJ[A-Za-z0-9_\-]{20,}"
    r"|\b(senha|password|api[ _-]?key|token|segredo|chave)\b\s*(de\s+\w+\s*)?[:=]",
    re.I,
)
_BULLET_RE = re.compile(r"^[-*+]\s")


def _memory_line(append: str) -> str:
    line = re.sub(r"\s+", " ", append).strip()[:MEMORY_APPEND_MAX]
    return line if _BULLET_RE.match(line) else "- " + line


def _norm_fact(line: str) -> str:
    return re.sub(r"[^\w]+", " ", re.sub(r"^[-*+]\s+", "", line).lower()).strip()


def _fact_key(line: str) -> str:
    """Chave de um fato no formato "Chave: valor" (ex.: "Formato preferido: tópicos"); "" se não tiver."""
    m = re.match(r"^[-*+]\s+\**([^:\n]{3,40}?)\**\s*:\s+\S", line.strip())
    return _norm_fact(m.group(1)) if m else ""


def _section_bounds(lines: list, section):
    """(índice do título, fim) da seção `## section` (ou de um nome antigo equivalente); None se faltar."""
    nomes = [section] + [old for old, new in MEMORY_LEGACY_SECTIONS.items() if new == section]
    for nome in nomes:
        head = next((i for i, l in enumerate(lines) if l.strip().lower() == f"## {nome}".lower()), None)
        if head is not None:
            end = next((i for i in range(head + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
            return head, end
    return None


def _insert_in_section(text: str, section: str, line: str) -> str:
    """Põe `line` no TOPO da seção `## section` (mais recente primeiro). Cria a seção no fim se faltar."""
    lines = text.rstrip("\n").split("\n")
    bounds = _section_bounds(lines, section)
    if bounds is None:
        return "\n".join(lines) + f"\n\n## {section}\n{line}\n"
    head, end = bounds
    pos = head + 1
    while pos < end and lines[pos].lstrip().startswith(("<!--", ">")):
        pos += 1  # comentário/descrição logo abaixo do título continua em cima
    lines.insert(pos, line)
    return "\n".join(lines) + "\n"


def _remove_facts(text: str, section, old, key: str):
    """Tira de `text` os fatos substituídos: o que bate com `old` (texto do fato antigo) em qualquer seção,
    ou, dentro de `section`, o que tem a mesma chave "Chave:" do fato novo. Devolve (texto, removidos)."""
    lines = text.split("\n")
    alvo = _norm_fact(old) if isinstance(old, str) else ""
    bounds = _section_bounds(lines, section) if section else None
    removed, keep = [], []
    for i, l in enumerate(lines):
        if _BULLET_RE.match(l):
            fato = _norm_fact(l)
            by_old = bool(alvo) and (fato == alvo or (len(alvo) >= 12 and alvo in fato))
            by_key = bool(key) and bounds is not None and bounds[0] < i < bounds[1] and _fact_key(l) == key
            if by_old or by_key:
                removed.append(l.strip())
                continue
        keep.append(l)
    return "\n".join(keep), removed


def update_memory(vault_path, content=None, append=None, secao=None, substitui=None) -> str:
    """Substitui o arquivo (`content`) ou grava um fato (`append`) em MEMORIA.md. Escrita atômica UTF-8.

    Com `secao` (uma de MEMORY_SECTIONS, ou um nome antigo), o fato entra no TOPO daquela seção (mais
    recente primeiro); sem ela, vai para o fim do arquivo. Quando uma preferência muda, `substitui` (texto
    do fato antigo) ou a mesma chave "Chave: valor" na seção trocam o fato antigo pelo novo, sem deixar
    regras contraditórias. Fato repetido ou com cara de segredo é recusado (ValueError).
    """
    return memory_update(vault_path, content=content, append=append, secao=secao, substitui=substitui)["path"]


def memory_update(vault_path, content=None, append=None, secao=None, substitui=None) -> dict:
    """Como update_memory, mas diz o que aconteceu: {"path", "secao", "substituidos": [fatos trocados]}."""
    target = _ensure_memory(vault_path)
    removed, secao_ok = [], None
    with _lock:
        if isinstance(content, str):
            text = content
        elif isinstance(append, str) and append.strip():
            line = _memory_line(append)
            if _MEMORY_SECRET_RE.search(line) or (isinstance(substitui, str) and _MEMORY_SECRET_RE.search(substitui)):
                raise ValueError("Isso parece um segredo (chave, token ou senha): não gravo na memória.")
            current = target.read_text(encoding="utf-8", errors="replace").rstrip("\n")
            fato = _norm_fact(line)
            if fato and any(_norm_fact(x) == fato for x in current.split("\n") if _BULLET_RE.match(x)):
                raise ValueError("Esse fato já está no MEMORIA.md; nada foi alterado.")
            secao_ok = canonical_section(secao)
            current, removed = _remove_facts(current, secao_ok, substitui, _fact_key(line))
            if secao_ok:
                text = _touch_memory_date(_insert_in_section(current, secao_ok, line))
            else:
                text = _touch_memory_date(current + "\n" + line + "\n")
        else:
            raise ValueError("Nada para gravar na memória.")
        if len(text.encode("utf-8")) > MAX_NOTE_BYTES:
            raise ValueError("Memória grande demais (máx. 2 MB).")
        _atomic_write(target, text if text.endswith("\n") else text + "\n")
    return {"path": MEMORY_FILE, "secao": secao_ok, "substituidos": removed}


# ------------------------------------------------------------------ wikilinks do Obsidian

def wikilink(rel_path: str) -> str:
    """`01-Inbox/2026-01-01-ideia.md` -> `[[01-Inbox/2026-01-01-ideia]]`."""
    rel = str(rel_path or "").replace("\\", "/").strip()
    if rel.lower().endswith(".md"):
        rel = rel[:-3]
    rel = rel.replace("[", "").replace("]", "").replace("|", "")
    return f"[[{rel}]]"


def existing_note_paths(vault_path, paths) -> list:
    """Filtra caminhos válidos que existem no Vault (sem duplicar, mantendo a ordem)."""
    out = []
    for rel in paths or []:
        if not isinstance(rel, str):
            continue
        try:
            target = resolve_note_path(vault_path, rel)
        except ValueError:
            continue
        if target.is_file():
            clean = rel_of(vault_path, target)
            if clean not in out:
                out.append(clean)
    return out


def references_section(paths) -> str:
    if not paths:
        return ""
    return "## Referências\n" + "\n".join(f"- {wikilink(p)}" for p in paths)


# ------------------------------------------------------------------ contexto para a IA

def build_context_index(vault_path: str, max_chars: int = 7000) -> str:
    """Índice compacto (~30 tokens/nota): caminho | título | status | score | resumo."""
    lines = []
    total = 0
    for folder in FOLDERS:
        notes = _iter_folder(vault_path, folder)
        header = f"## {folder} ({len(notes)} notas)"
        lines.append(header)
        total += len(header) + 1
        for n in notes:
            parts = [n["path"], n["title"]]
            if n["status"]:
                parts.append(f"status={n['status']}")
            if n["score"] is not None:
                parts.append(f"score={n['score']}")
            summary = _summary_line(n["body"], 90)
            if summary and summary != n["title"]:
                parts.append(summary)
            line = "- " + " | ".join(parts)
            if total + len(line) + 1 > max_chars:
                lines.append("- … (índice truncado; há mais notas nesta pasta)")
                total += 48
                break
            lines.append(line)
            total += len(line) + 1
    return "\n".join(lines)


def relevant_notes(vault_path: str, query: str, limit: int = 5, folders=None, exclude=()) -> list:
    """Notas mais relevantes por sobreposição de palavras-chave (título pesa 3x)."""
    terms = keywords(query)
    if not terms:
        return []
    scored = []
    for n in list_notes(vault_path, folders):
        if n["path"] in exclude:
            continue
        title_n = normalize_text(n["title"] + " " + n["filename"])
        body_n = normalize_text(n["body"])
        score = 0
        for t in terms:
            if t in title_n:
                score += 3
            if t in body_n:
                score += 1 + min(body_n.count(t), 4) * 0.25
        if score > 0:
            scored.append((score, n["updated_at"], n))
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [n for _, _, n in scored[:limit]]
