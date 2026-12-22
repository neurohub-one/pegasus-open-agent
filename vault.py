"""Pegasus — Cérebro Persistente: CRUD seguro de notas Markdown no Vault do Obsidian."""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import logging
import os
import re
import threading
import time
import unicodedata
from pathlib import Path

FOLDERS = ["01-Inbox", "02-Ideias-Avaliadas", "03-Decisoes", "04-Projetos-OpenCode"]
FOLDER_LABELS = {
    "01-Inbox": "Inbox",
    "02-Ideias-Avaliadas": "Ideias Avaliadas",
    "03-Decisoes": "Decisões",
    "04-Projetos-OpenCode": "Projetos OpenCode",
    "07-Conversas": "Conversas",
    "09-Biblioteca": "Biblioteca",
    "10-Insights": "Insights",
}
# Pastas que aparecem na lista de notas: as 4 de ideias e as da memória do Pegasus (conversas, biblioteca e insights).
TREE_FOLDERS = [*FOLDERS, "07-Conversas", "09-Biblioteca", "10-Insights"]
# Gráficos e esquemas gerados nas respostas (Fase 3): fora das 4 pastas de ideias, mas legíveis pela API.
ASSETS_FOLDER = "05-Assets"
CONHECIMENTO_FOLDER = "06-Conhecimento"  # Fase 5: biblioteca (conhecimento.py)
CONVERSAS_FOLDER = "07-Conversas"  # Fase 5: conversas importadas de outros chats (importador.py)
BIBLIOTECA_FOLDER = "09-Biblioteca"  # fontes que a pessoa enviou (biblioteca.py): uma ficha por arquivo
INSIGHTS_FOLDER = "10-Insights"  # insights que a IA tirou de cada fonte da biblioteca
CONSELHO_FOLDER = "08-Conselho"  # Fase 6: pareceres do Conselho (conselho.py)
MAX_NOTE_BYTES = 2 * 1024 * 1024

_lock = threading.RLock()
_cache: dict = {}
log = logging.getLogger("pegasus.vault")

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


_DIAS = ("segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo")


def agora_local(agora: _dt.datetime | None = None) -> str:
    """Data, dia da semana, hora e fuso deste computador, para o modelo entender "hoje", "amanhã" e "às 15h".

    Ideia de src/ultron/prompt/time_context.py do Open Ultron (Apache 2.0; créditos em THIRD_PARTY_NOTICES.md).
    O fuso sai do relógio do computador; o nome (ex.: America/Cuiaba) só aparece quando o sistema informa.
    """
    local = agora if agora is not None and agora.tzinfo is not None else (agora or _dt.datetime.now()).astimezone()
    minutos = int((local.utcoffset() or _dt.timedelta()).total_seconds() // 60)
    sinal = "+" if minutos >= 0 else "-"
    h, m = divmod(abs(minutos), 60)
    deslocamento = f"UTC{sinal}{h:02d}:{m:02d}"
    nome = getattr(local.tzinfo, "key", None)
    fuso = f"{nome} ({deslocamento})" if nome else deslocamento
    return (f"Data de hoje: {local.date().isoformat()} ({_DIAS[local.weekday()]}). "
            f"Hora local: {local.strftime('%H:%M')}, fuso {fuso}. Use essa data e hora para \"hoje\", "
            "\"amanhã\", \"daqui a\" e horários; ferramentas e páginas costumam dar horários em UTC.")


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


def _caminho(vault_path) -> Path:
    """Caminho do Vault já expandido. Precisa ser completo: um caminho relativo (por exemplo um caminho do
    Windows lido no Linux) criaria o Vault dentro da pasta onde o Pegasus foi aberto, e ele já entrou no Git."""
    p = Path(str(vault_path or "")).expanduser()
    if not str(vault_path or "").strip() or not p.is_absolute():
        raise ValueError("O caminho do Vault (OBSIDIAN_VAULT_PATH) precisa ser completo, ex.: C:\\Users\\...\\Pegasus-Vault.")
    return p


def _root(vault_path) -> Path:
    return _caminho(vault_path).resolve()


def ensure_vault(vault_path) -> bool:
    try:
        root = _caminho(vault_path)
        for folder in FOLDERS:
            (root / folder).mkdir(parents=True, exist_ok=True)
        return all((root / f).is_dir() for f in FOLDERS)
    except (OSError, ValueError):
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
    if len(parts) < 2 or parts[0] not in (*FOLDERS, ASSETS_FOLDER, CONHECIMENTO_FOLDER, CONVERSAS_FOLDER, CONSELHO_FOLDER,
                                         BIBLIOTECA_FOLDER, INSIGHTS_FOLDER) or any(p.startswith(".") for p in parts):
        raise ValueError("Caminho de nota inválido")
    return target


def rel_of(vault_path, target: Path) -> str:
    return target.resolve().relative_to(_root(vault_path)).as_posix()


# No Windows, o OneDrive (sincronizando) e o Obsidian (indexando) seguram o arquivo por um instante: abrir o
# temporário ou trocar o arquivo dá PermissionError transitório. Tenta de novo com espera curta e crescente
# (0,05 s, 0,1 s, 0,2 s, 0,4 s, 0,8 s: no máximo ~1,5 s) e só então desiste, sem deixar o temporário para trás.
ESPERAS_ESCRITA = (0.05, 0.1, 0.2, 0.4, 0.8)
_dormir_escrita = time.sleep  # os testes trocam por uma função que não dorme


def _atomic_write(path: Path, text: str) -> None:
    path = Path(path)
    tmp = path.with_name("." + path.name + ".pegasus.tmp")
    for tentativa in range(len(ESPERAS_ESCRITA) + 1):
        try:
            with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
            os.replace(tmp, path)
            return
        except PermissionError:
            if tentativa == len(ESPERAS_ESCRITA):
                try:
                    tmp.unlink()
                except OSError:
                    pass
                raise
            log.info("Arquivo ocupado (%s); tentando de novo.", path.name)
            _dormir_escrita(ESPERAS_ESCRITA[tentativa])


def escrever_atomico(path: Path, text: str) -> None:
    """Grava o arquivo inteiro de uma vez (temporário + troca), com as novas tentativas do Windows.
    Para arquivos de estado (JSON) que só o Pegasus escreve. Nota que a pessoa edita usa CAS."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    _atomic_write(path, text)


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
        "hash": hash_texto(meta["content"]),
    }


def get_tree(vault_path: str, q=None) -> dict:
    ensure_vault(vault_path)
    terms = [t for t in normalize_text(q or "").split() if t]
    folders = []
    for folder in TREE_FOLDERS:
        notes = _iter_folder(vault_path, folder)
        if folder not in FOLDERS and not notes and not terms:
            continue  # pasta da memória ainda vazia: não aparece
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


class NotaMudou(ValueError):
    """A nota (ou a memória) mudou desde que a alteração foi proposta: gravar agora apagaria a mudança."""


def _normalizar_fim(texto: str) -> str:
    return str(texto or "").lstrip("\ufeff").replace("\r\n", "\n").rstrip("\n")


# ------------------------------------------------------------------ compare-and-swap por hash (Fase 1)
#
# O cofre fica no OneDrive e a pessoa edita no Obsidian enquanto o Pegasus grava. Toda escrita que parte de uma
# leitura (acrescentar, mudar status/tags/notas, regravar nota gerada) confere, na hora de gravar, se o arquivo
# ainda é o que foi lido: o hash do que está no disco tem de bater com o hash da leitura. Se não bate, ninguém
# sobrescreve nada em silêncio: a alteração é refeita sobre o texto novo (modificar_nota) ou recusada (NotaMudou).
# O hash ignora só o que o Windows/OneDrive mudam sozinhos (BOM, CRLF e quebras de linha no fim).

TENTATIVAS_CAS = 3


def hash_texto(texto: str) -> str:
    return hashlib.sha256(_normalizar_fim(texto).encode("utf-8")).hexdigest()


def _ler_disco(target: Path) -> str:
    """Lê direto do disco, sem o cache por (mtime, size): o CAS não pode confiar no cache."""
    return target.read_text(encoding="utf-8", errors="replace")


def _gravar_se_igual(target: Path, texto: str, esperado: str | None) -> None:
    """Grava `texto` só se o hash do que está no disco é `esperado` (None: o arquivo não pode existir)."""
    with _lock:
        if esperado is None:
            if target.exists():
                raise NotaMudou("A nota foi criada por outro programa enquanto o Pegasus gravava.")
        elif not target.is_file() or hash_texto(_ler_disco(target)) != esperado:
            raise NotaMudou("A nota mudou enquanto o Pegasus gravava. Nada foi sobrescrito.")
        _atomic_write(target, texto if texto.endswith("\n") else texto + "\n")
        _cache.pop(str(target), None)


def modificar_nota(vault_path: str, rel_path: str, transformar, tentativas: int = TENTATIVAS_CAS) -> str:
    """Lê, aplica `transformar(texto_atual) -> texto_novo` e grava com compare-and-swap.

    Se a nota mudou entre a leitura e a gravação (o Obsidian salvou no meio), a transformação é refeita sobre o
    texto novo: um acréscimo, um status ou uma tag entram por cima da edição da pessoa, sem apagá-la. Depois de
    `tentativas` colisões seguidas, desiste com NotaMudou (nada é gravado)."""
    target = resolve_note_path(vault_path, rel_path)
    for _ in range(max(1, tentativas)):
        if not target.is_file():
            raise FileNotFoundError("Nota não encontrada")
        atual = _ler_disco(target)
        novo = str(transformar(atual) or "")
        if len(novo.encode("utf-8")) > MAX_NOTE_BYTES:
            raise ValueError("Nota grande demais (máx. 2 MB).")
        if _normalizar_fim(novo) == _normalizar_fim(atual):
            return rel_of(vault_path, target)  # nada mudou: não regrava
        try:
            _gravar_se_igual(target, novo, hash_texto(atual))
            return rel_of(vault_path, target)
        except NotaMudou:
            continue
    raise NotaMudou("A nota mudou várias vezes enquanto o Pegasus gravava. Nada foi sobrescrito; tente de novo.")


def update_note(vault_path: str, rel_path: str, content: str, base: str | None = None,
                base_hash: str | None = None) -> str:
    """Grava a nota inteira. Com `base` (o conteúdo que a pessoa viu) ou `base_hash` (o hash dele), recusa se a
    nota mudou desde então. Sem nenhum dos dois, grava como antes (quem chama assume a sobrescrita)."""
    target = resolve_note_path(vault_path, rel_path)
    if not target.is_file():
        raise FileNotFoundError("Nota não encontrada")
    content = str(content or "")
    if len(content.encode("utf-8")) > MAX_NOTE_BYTES:
        raise ValueError("Nota grande demais (máx. 2 MB).")
    esperado = base_hash or (hash_texto(base) if base is not None else None)
    with _lock:
        if esperado is not None:
            try:
                _gravar_se_igual(target, content, esperado)
            except NotaMudou:
                raise NotaMudou("A nota mudou desde a proposta. Abra a nota e confira antes de aplicar.") from None
        else:
            _atomic_write(target, content if content.endswith("\n") else content + "\n")
            _cache.pop(str(target), None)
    return rel_of(vault_path, target)


# ------------------------------------------------------------------ notas geradas pelo Pegasus

MARCA_GERADA = "pegasus_hash"
SUFIXO_COPIA = " (versão do Pegasus)"
_MARCA_RE = re.compile(r"(?m)^" + MARCA_GERADA + r":[^\n]*\n")


def _sem_marca(texto: str) -> str:
    """O texto sem a linha `pegasus_hash:` do frontmatter (a marca não entra no próprio hash)."""
    t = str(texto or "").lstrip("\ufeff").replace("\r\n", "\n")
    if not t.startswith("---\n"):
        return t
    fim = t.find("\n---", 3)
    if fim < 0:
        return t
    return _MARCA_RE.sub("", t[:fim + 1], count=1) + t[fim + 1:]


def _com_marca(texto: str) -> str:
    """Põe `pegasus_hash: <hash do texto>` no frontmatter (cria um se não houver)."""
    t = _sem_marca(texto)
    h = hash_texto(t)
    if t.startswith("---\n") and t.find("\n---", 3) >= 0:
        return f"---\n{MARCA_GERADA}: {h}\n" + t[4:]
    return f"---\n{MARCA_GERADA}: {h}\n---\n" + t


def editada_fora(texto: str) -> bool:
    """A nota gerada foi mexida fora do Pegasus? Sem marca (nota antiga, de antes da Fase 1): não."""
    m = re.search(r"(?m)^" + MARCA_GERADA + r":\s*([0-9a-f]{64})\s*$", str(texto or "").replace("\r\n", "\n"))
    return bool(m) and m.group(1) != hash_texto(_sem_marca(texto))


# Fase 2: conflito em nota gerada não fica só no log. A cópia leva no frontmatter um `pegasus_aviso` dizendo qual
# nota foi editada e o cofre guarda a lista em `.pegasus/conflitos.json` (o Obsidian esconde pastas com ponto),
# que a API mostra em GET /api/vault/conflitos. A edição da pessoa nunca é apagada nem escondida.
MARCA_AVISO = "pegasus_aviso"
PASTA_AVISOS = ".pegasus"
MAX_CONFLITOS = 200


def _com_aviso(texto: str, nome_original: str) -> str:
    """Põe `pegasus_aviso: "..."` no frontmatter da cópia (cria um se não houver)."""
    aviso = (f"A nota {nome_original} foi editada fora do Pegasus e ficou como você deixou. Esta é a versão "
             "nova do Pegasus: compare as duas e junte à mão.")
    t = re.sub(r"(?m)^" + MARCA_AVISO + r":[^\n]*\n", "", _sem_marca(texto), count=1)
    linha = f"{MARCA_AVISO}: {_yaml_str(aviso)}\n"
    if t.startswith("---\n") and t.find("\n---", 3) >= 0:
        return "---\n" + linha + t[4:]
    return "---\n" + linha + "---\n" + t


def _arquivo_conflitos(root: Path) -> Path:
    return root / PASTA_AVISOS / "conflitos.json"


def _ler_conflitos(root: Path) -> list[dict]:
    try:
        dados = json.loads(_arquivo_conflitos(root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [c for c in dados if isinstance(c, dict) and c.get("original")] if isinstance(dados, list) else []


def _registrar_conflito(root: Path, original: Path, copia: Path) -> None:
    """Anota que `original` foi editada fora do Pegasus e a versão nova foi para `copia` (uma linha por nota)."""
    try:
        # resolve(): no Windows o caminho pode vir curto (RUNNER~1) e a raiz, resolvida.
        rel_o, rel_c = original.resolve().relative_to(root).as_posix(), copia.resolve().relative_to(root).as_posix()
    except ValueError:
        rel_o, rel_c = original.name, copia.name
    with _lock:
        lista = _ler_conflitos(root)
        antes = next((c for c in lista if c.get("original") == rel_o), {})
        lista = [c for c in lista if c.get("original") != rel_o]
        lista.insert(0, {"original": rel_o, "copia": rel_c,
                         "em": _dt.datetime.now().isoformat(timespec="seconds"),
                         "vezes": int(antes.get("vezes") or 0) + 1})
        try:
            escrever_atomico(_arquivo_conflitos(root), json.dumps(lista[:MAX_CONFLITOS], ensure_ascii=False,
                                                                  indent=1) + "\n")
        except OSError as e:  # o aviso no frontmatter da cópia e o log continuam valendo
            log.warning("Não consegui registrar o conflito de %s: %s", original.name, type(e).__name__)


def listar_conflitos(vault_path) -> list[dict]:
    """Notas geradas que a pessoa editou fora do Pegasus (a versão nova do Pegasus está na cópia). Some da lista
    quando a cópia deixa de existir (a pessoa juntou e apagou) ou quando é dispensada."""
    root = _root(vault_path)
    return [c for c in _ler_conflitos(root) if (root / c.get("copia", "")).is_file()]


def dispensar_conflito(vault_path, original_rel: str) -> bool:
    root = _root(vault_path)
    with _lock:
        lista = _ler_conflitos(root)
        resto = [c for c in lista if c.get("original") != original_rel]
        if len(resto) == len(lista):
            return False
        escrever_atomico(_arquivo_conflitos(root), json.dumps(resto, ensure_ascii=False, indent=1) + "\n")
        return True


def gravar_gerada(vault_path, alvo: Path, conteudo: str) -> Path:
    """Grava uma nota que o Pegasus gera e regera sozinho (conversa, ficha de livro, capítulo, insights).

    A nota leva no frontmatter o hash do que o Pegasus escreveu. Se a pessoa mexeu nela no Obsidian (o hash não
    bate), a versão dela fica intacta e a nova vai para `<nome> (versão do Pegasus).md`. A gravação em si é
    compare-and-swap: se o arquivo muda entre a leitura e a escrita, tenta de novo do zero. Devolve onde gravou."""
    root = _root(vault_path)
    destino = Path(alvo)
    if not destino.resolve().is_relative_to(root):
        raise ValueError("Caminho de nota inválido")
    texto = _com_marca(conteudo)
    mexidas: set[Path] = set()  # mudaram entre a leitura e a gravação: alguém está editando, então não são do Pegasus
    for _ in range(TENTATIVAS_CAS):
        caminho, n = destino, 1
        while True:
            atual = _ler_disco(caminho) if caminho.is_file() else None
            if atual is None or (caminho not in mexidas and not editada_fora(atual)):
                break
            n += 1
            if n > 20:
                raise NotaMudou("Muitas cópias editadas desta nota; nada foi gravado.")
            sufixo = SUFIXO_COPIA if n == 2 else f" (versão do Pegasus {n - 1})"
            caminho = destino.with_name(destino.stem + sufixo + destino.suffix)
        gravar = texto
        if caminho != destino:
            log.warning("Nota gerada editada fora do Pegasus (%s): a versão nova foi para a cópia.", destino.name)
            gravar = _com_marca(_com_aviso(conteudo, destino.name))
        caminho.parent.mkdir(parents=True, exist_ok=True)
        if atual is not None and _normalizar_fim(atual) == _normalizar_fim(gravar):
            return caminho
        try:
            _gravar_se_igual(caminho, gravar, hash_texto(atual) if atual is not None else None)
            if caminho != destino:
                _registrar_conflito(root, destino, caminho)
            return caminho
        except NotaMudou:
            mexidas.add(caminho)
            continue
    raise NotaMudou("A nota mudou várias vezes enquanto o Pegasus gravava. Nada foi sobrescrito.")


# ------------------------------------------------------------------ lixeira de notas

LIXEIRA_NOTAS = ".lixeira"  # dentro do Vault; o Obsidian esconde pastas que começam com ponto
LIXEIRA_NOTAS_DIAS = 30
_ITEM_RE = re.compile(r"^(\d{14})-([0-9a-f]{8})$")


def _lixeira_dir(vault_path) -> Path:
    return _root(vault_path) / LIXEIRA_NOTAS


def delete_note(vault_path: str, rel_path: str) -> bool:
    """Manda a nota para a lixeira do Vault (volta em até 30 dias). Nada é apagado de vez aqui."""
    import secrets
    target = resolve_note_path(vault_path, rel_path)
    if not target.is_file():
        raise FileNotFoundError("Nota não encontrada")
    rel = rel_of(vault_path, target)
    with _lock:
        item = _lixeira_dir(vault_path) / f"{_dt.datetime.now().strftime('%Y%m%d%H%M%S')}-{secrets.token_hex(4)}"
        destino = item.joinpath(*rel.split("/"))
        destino.parent.mkdir(parents=True, exist_ok=True)
        os.replace(target, destino)
        _cache.pop(str(target), None)
    return True


def _item_lixeira(vault_path, item_id: str) -> Path:
    if not _ITEM_RE.match(str(item_id or "")):
        raise FileNotFoundError("Nota não está na lixeira.")
    item = _lixeira_dir(vault_path) / item_id
    if not item.is_dir():
        raise FileNotFoundError("Nota não está na lixeira.")
    return item


def _nota_do_item(item: Path) -> tuple[Path, str] | None:
    for p in sorted(item.rglob("*.md")):
        return p, p.relative_to(item).as_posix()
    return None


def limpar_lixeira_notas(vault_path, agora: _dt.datetime | None = None) -> int:
    """Apaga de vez o que está na lixeira há mais de LIXEIRA_NOTAS_DIAS."""
    import shutil
    base = _lixeira_dir(vault_path)
    if not base.is_dir():
        return 0
    limite = (agora or _dt.datetime.now()) - _dt.timedelta(days=LIXEIRA_NOTAS_DIAS)
    n = 0
    for item in base.iterdir():
        m = _ITEM_RE.match(item.name)
        if item.is_dir() and m and _dt.datetime.strptime(m.group(1), "%Y%m%d%H%M%S") < limite:
            shutil.rmtree(item, ignore_errors=True)
            n += 1
    return n


def listar_lixeira_notas(vault_path) -> list[dict]:
    base = _lixeira_dir(vault_path)
    if not base.is_dir():
        return []
    out = []
    for item in sorted(base.iterdir(), reverse=True):
        m = _ITEM_RE.match(item.name)
        achada = _nota_do_item(item) if item.is_dir() and m else None
        if not achada:
            continue
        arquivo, rel = achada
        apagada = _dt.datetime.strptime(m.group(1), "%Y%m%d%H%M%S")
        texto = arquivo.read_text(encoding="utf-8", errors="replace")
        fm, body = split_frontmatter(texto)
        titulo = str(fm.get("titulo") or "") or title_from_text(body) or arquivo.stem
        out.append({"id": item.name, "path": rel, "title": titulo,
                    "apagada_em": int(apagada.timestamp() * 1000),
                    "apaga_em": int((apagada + _dt.timedelta(days=LIXEIRA_NOTAS_DIAS)).timestamp() * 1000)})
    return out


def restaurar_nota(vault_path, item_id: str) -> str:
    """Devolve a nota ao lugar de antes. Se já existe outra com o mesmo nome, volta com "(restaurada)"."""
    import shutil
    item = _item_lixeira(vault_path, item_id)
    achada = _nota_do_item(item)
    if not achada:
        raise FileNotFoundError("Nota não está na lixeira.")
    arquivo, rel = achada
    with _lock:
        destino = resolve_note_path(vault_path, rel)
        n = 1
        while destino.exists():
            sufixo = " (restaurada)" if n == 1 else f" (restaurada {n})"
            destino = resolve_note_path(vault_path, rel[:-3] + sufixo + ".md")
            n += 1
        destino.parent.mkdir(parents=True, exist_ok=True)
        os.replace(arquivo, destino)
        shutil.rmtree(item, ignore_errors=True)
    return rel_of(vault_path, destino)


def apagar_da_lixeira(vault_path, item_id: str) -> bool:
    """Apaga de vez, sem volta. Só vale para o que já está na lixeira."""
    import shutil
    item = _item_lixeira(vault_path, item_id)
    with _lock:
        shutil.rmtree(item)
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

Este arquivo guarda preferências, decisões permanentes e foco atual do usuário.
O Pegasus lê este arquivo como contexto fixo em todas as conversas e atualiza quando solicitado.

## Perfil e Estilo
- Preferência de comunicação: direta, prática, em português do Brasil.

## Projetos e Foco Atual

## Decisões Registradas

## Lembretes do Pegasus
"""


def memory_path(vault_path) -> Path:
    return _root(vault_path) / MEMORY_FILE


def _ensure_memory(vault_path) -> Path:
    target = memory_path(vault_path)
    if not target.is_file():
        _caminho(vault_path).mkdir(parents=True, exist_ok=True)
        fm = {"tipo": "memoria", "atualizado_em": today()}
        with _lock:
            try:
                with open(target, "x", encoding="utf-8", newline="\n") as fh:
                    fh.write(compose_note(fm, DEFAULT_MEMORY))
            except FileExistsError:
                pass
    return target


def read_memory(vault_path, max_chars=MEMORY_CONTEXT_CHARS) -> str:
    """Lê MEMORIA.md (cria o padrão se faltar). `max_chars=None` devolve o arquivo inteiro."""
    target = _ensure_memory(vault_path)
    try:
        text = target.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    if max_chars is not None and len(text) > max_chars:
        text = text[:max_chars].rstrip() + "\n…(memória truncada)"
    return text


def _touch_memory_date(text: str) -> str:
    fm, body = split_frontmatter(text)
    if not fm:
        return text
    fm["atualizado_em"] = today()
    return compose_note(fm, body)


def _memory_appended(current: str, append: str) -> str:
    line = re.sub(r"\s+", " ", append).strip()[:MEMORY_APPEND_MAX]
    if not re.match(r"^[-*+]\s", line):
        line = "- " + line
    return _touch_memory_date(current.rstrip("\n") + "\n" + line + "\n")


def memory_proposal(vault_path, append: str) -> tuple[str, str]:
    """(conteúdo atual, conteúdo com a linha nova) sem gravar: para a pessoa confirmar antes."""
    if not isinstance(append, str) or not append.strip():
        raise ValueError("Nada para gravar na memória.")
    target = _ensure_memory(vault_path)
    current = target.read_text(encoding="utf-8", errors="replace")
    return current, _memory_appended(current, append)


def update_memory(vault_path, content=None, append=None, base: str | None = None) -> str:
    """Substitui (`content`) ou acrescenta uma linha (`append`) em MEMORIA.md. Escrita atômica UTF-8."""
    target = _ensure_memory(vault_path)
    if isinstance(content, str):
        if len(content.encode("utf-8")) > MAX_NOTE_BYTES:
            raise ValueError("Memória grande demais (máx. 2 MB).")
        with _lock:
            if base is not None:
                try:
                    _gravar_se_igual(target, content, hash_texto(base))
                except NotaMudou:
                    raise NotaMudou("A memória mudou desde a proposta. Abra a memória e confira antes de gravar.") from None
            else:
                _atomic_write(target, content if content.endswith("\n") else content + "\n")
        return MEMORY_FILE
    if not (isinstance(append, str) and append.strip()):
        raise ValueError("Nada para gravar na memória.")
    # Acréscimo: compare-and-swap. Se a pessoa salvou a memória no Obsidian no meio, a linha entra no texto novo.
    for _ in range(TENTATIVAS_CAS):
        atual = _ler_disco(target)
        text = _memory_appended(atual, append)
        if len(text.encode("utf-8")) > MAX_NOTE_BYTES:
            raise ValueError("Memória grande demais (máx. 2 MB).")
        try:
            _gravar_se_igual(target, text, hash_texto(atual))
            return MEMORY_FILE
        except NotaMudou:
            continue
    raise NotaMudou("A memória mudou várias vezes enquanto o Pegasus gravava. Nada foi sobrescrito.")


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
