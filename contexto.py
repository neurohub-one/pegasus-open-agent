"""Pegasus — montador de contexto (Fase 1).

Junta, para cada mensagem, só o que o modelo precisa: memória, índice do Vault, notas fixadas e as notas
mais relevantes (busca por significado + palavra-chave). Cada pedaço leva:

- uma **etiqueta de origem** (`N1`, `N2`...) que o modelo cita na resposta e o Python transforma na lista
  de fontes da mensagem;
- um **tipo** (memoria, indice, nota) e um **nível de privacidade** (docs/PRIVACIDADE.md), usado pelo
  cliente de IA para recusar mandar um pedaço a um provedor que não pode recebê-lo.

Camadas separadas: memória, Vault, Notion e biblioteca (e, nas próximas fases, perfil) entram em blocos
distintos, para um não contaminar o outro.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

import conhecimento
import indice
import vault
from providers.base import NIVEL_FORTE, max_nivel

log = logging.getLogger("pegasus.contexto")

CONTEXT_LIMIT = 16000
NOTE_LIMIT = 4000
PROJECT_FILES_LIMIT = 8000  # arquivos do projeto: orçamento próprio, fora do CONTEXT_LIMIT do Vault
RELEVANT_NOTES = 5
BIBLIOTECA_LIMIT = 6000  # fichas da biblioteca (Fase 5): orçamento próprio
BIBLIOTECA_FICHAS = 3
NOTION_LIMIT = 6000  # cofre do Notion (Fase 5): orçamento próprio, como a biblioteca
NOTION_NOTAS = 3
CITATION_RE = re.compile(r"\[(N\d{1,3})\]")


@dataclass
class Peca:
    id: str
    tipo: str            # memoria | indice | nota | projeto | arquivo | ficha | notion
    origem: str          # caminho da nota (ou MEMORIA.md)
    titulo: str
    texto: str
    nivel: str = NIVEL_FORTE
    motivo: str = ""     # fixada | relevante | avaliar


@dataclass
class Contexto:
    texto: str
    pecas: list = field(default_factory=list)
    included: list = field(default_factory=list)  # caminhos das notas que entraram inteiras
    pinned: list = field(default_factory=list)
    semantica: bool = False

    @property
    def nivel(self) -> str:
        return max_nivel(p.nivel for p in self.pecas)

    def fontes(self) -> dict:
        return {p.id: p for p in self.pecas if p.tipo in ("nota", "arquivo", "ficha", "notion")}

    def citadas(self, resposta: str) -> list[dict]:
        """Fontes que a resposta citou com [N1], [N2]..., na ordem da primeira citação."""
        fontes, out, vistos = self.fontes(), [], set()
        for m in CITATION_RE.finditer(resposta or ""):
            p = fontes.get(m.group(1))
            if p and p.id not in vistos:
                vistos.add(p.id)
                out.append({"id": p.id, "path": p.origem, "title": p.titulo, "tipo": p.tipo})
        return out


def _truncate(text: str, limit: int) -> str:
    text = text or ""
    return text if len(text) <= limit else text[:limit].rstrip() + "\n…(nota truncada)"


def _relevantes(cfg: dict, message: str, exclude: set) -> tuple[list, bool]:
    """Funde busca por significado e por palavra-chave (Reciprocal Rank Fusion)."""
    vp = cfg["obsidian_vault_path"]
    hits = indice.search(cfg, message, limit=12)
    sem_paths = []
    for h in hits:
        if h["path"] not in sem_paths and h["path"] not in exclude:
            sem_paths.append(h["path"])
    kw = [n for n in vault.relevant_notes(vault_path=vp, query=message, limit=RELEVANT_NOTES * 2, exclude=exclude)]
    scores, notes = {}, {}
    for rank, path in enumerate(sem_paths):
        scores[path] = scores.get(path, 0) + 1 / (60 + rank)
    for rank, n in enumerate(kw):
        scores[n["path"]] = scores.get(n["path"], 0) + 1 / (60 + rank)
        notes[n["path"]] = n
    ordered = sorted(scores, key=lambda p: scores[p], reverse=True)[:RELEVANT_NOTES]
    out = []
    for path in ordered:
        if path not in notes:
            try:
                note = vault.read_note(vp, path)
            except (ValueError, FileNotFoundError, OSError):
                continue
            notes[path] = {"path": note["path"], "title": note["title"], "content": note["content"]}
        out.append(notes[path])
    return out, bool(hits)


def _bloco_projeto(projeto: dict, ctx: Contexto) -> list:
    """Instruções e arquivos do projeto aberto, numa camada própria (não se mistura com o Vault)."""
    nome = str(projeto.get("name") or "Projeto")
    instr = str(projeto.get("instructions") or "").strip()
    parts = [f'<projeto nome="{nome}">', f"# Projeto: {nome}",
             "Esta conversa faz parte deste projeto. Siga as instruções dele e use os arquivos como referência."]
    if instr:
        parts += ["## Instruções do projeto", instr]
        ctx.pecas.append(Peca("P", "projeto", f"projeto:{projeto.get('id')}", nome, instr))
    restante = PROJECT_FILES_LIMIT
    for f in projeto.get("files") or []:
        if restante < 300:
            break
        n = sum(1 for p in ctx.pecas if p.id.startswith("N")) + 1
        corpo = _truncate(f.get("content") or "", min(NOTE_LIMIT, restante))
        origem = f"{nome}/{f.get('name')}"
        parts.append(f'<fonte id="N{n}" tipo="arquivo" caminho="{origem}">\n## Arquivo do projeto: {f.get("name")}\n{corpo}\n</fonte>')
        restante -= len(corpo)
        ctx.pecas.append(Peca(f"N{n}", "arquivo", origem, str(f.get("name") or ""), corpo, motivo="projeto"))
    parts.append("</projeto>")
    return parts


def montar(cfg: dict, message: str, mode: str, pinned_notes=None, projeto=None,
           fontes_preferidas=()) -> Contexto:
    """`projeto` (opcional): dict de projetos.get_project(..., with_content=True). Suas notas fixas
    entram antes das fixadas na mensagem. `fontes_preferidas` (Fase 6): fontes da biblioteca ligadas
    ao modo de conversa ativo; as fichas delas vêm antes das outras."""
    vp = cfg["obsidian_vault_path"]
    vault.ensure_vault(vp)
    index = vault.build_context_index(vp, max_chars=7000)
    try:
        memory = vault.read_memory(vp).strip()
    except OSError as e:
        log.warning("MEMORIA.md indisponível: %s", e)
        memory = ""
    pecas = [Peca("M", "memoria", vault.MEMORY_FILE, "Memória", memory), Peca("I", "indice", "", "Índice", index)]
    parts = ["<memoria>", memory or "(vazia)", "</memoria>", "<vault>", "# Índice do Vault (todas as notas)", index]
    used = sum(len(p) + 1 for p in parts)
    ctx = Contexto(texto="", pecas=pecas)
    if projeto:
        parts[3:3] = _bloco_projeto(projeto, ctx)  # entre a memória e o Vault
        pinned_notes = list(projeto.get("notes") or []) + [p for p in (pinned_notes or []) if p not in (projeto.get("notes") or [])]

    def add_note(path, title, content, motivo, label):
        nonlocal used
        remaining = CONTEXT_LIMIT - used - 160
        if remaining < 400:
            return False
        pid = f"N{sum(1 for p in ctx.pecas if p.id.startswith('N')) + 1}"
        body = _truncate(content, min(NOTE_LIMIT, remaining))
        block = f'\n<fonte id="{pid}" tipo="nota" caminho="{path}">\n## {label}: {path}\n{body}\n</fonte>\n'
        parts.append(block)
        used += len(block)
        ctx.pecas.append(Peca(pid, "nota", path, title, body, motivo=motivo))
        ctx.included.append(path)
        return True

    for rel in (pinned_notes or [])[:20 if projeto else 10]:
        if not isinstance(rel, str):
            continue
        try:
            note = vault.read_note(vp, rel)
        except (ValueError, FileNotFoundError, OSError):
            continue
        if note["path"] in ctx.included:
            continue
        do_projeto = projeto and note["path"] in (projeto.get("notes") or [])
        if add_note(note["path"], note["title"], note["content"], "projeto" if do_projeto else "fixada",
                    "Nota fixa do projeto" if do_projeto else "Nota fixada pelo usuário (conteúdo completo)"):
            ctx.pinned.append(note["path"])

    if mode == "avaliar":
        candidates, motivo = vault.list_notes(vp, ["01-Inbox", "02-Ideias-Avaliadas"])[:8], "avaliar"
    else:
        candidates, ctx.semantica = _relevantes(cfg, message, set(ctx.included))
        motivo = "relevante"
    for n in candidates:
        if n["path"] in ctx.included:
            continue
        if not add_note(n["path"], n["title"], n["content"], motivo, "Nota relevante (conteúdo completo)"):
            break

    parts.append("</vault>")
    parts += _bloco_notion(cfg, message, ctx)
    parts += _bloco_biblioteca(cfg, message, ctx, fontes_preferidas)
    ctx.texto = "\n".join(parts)
    return ctx


def _notas_notion(cfg: dict, message: str) -> tuple[str, list]:
    """Notas do cofre do Notion mais ligadas à mensagem (significado + palavra-chave, como no Vault).
    Só leitura: nada é criado nem gravado no cofre do Notion."""
    np = indice.notion_vault(cfg)
    if not np or not (message or "").strip():
        return np, []
    todas = {n["path"]: n for n in vault.list_notes(np, indice.NOTION_FOLDERS)}
    if not todas:
        return np, []
    scores = {}
    sem = []
    for h in indice.search_notion(cfg, message, limit=12):
        if h["path"] in todas and h["path"] not in sem:
            sem.append(h["path"])
    for rank, path in enumerate(sem):
        scores[path] = scores.get(path, 0) + 1 / (60 + rank)
    kw = vault.relevant_notes(vault_path=np, query=message, limit=NOTION_NOTAS * 2, folders=indice.NOTION_FOLDERS)
    for rank, n in enumerate(kw):
        scores[n["path"]] = scores.get(n["path"], 0) + 1 / (60 + rank)
    ordered = sorted(scores, key=lambda p: scores[p], reverse=True)[:NOTION_NOTAS]
    return np, [todas[p] for p in ordered if p in todas]


def _bloco_notion(cfg: dict, message: str, ctx: Contexto) -> list:
    """Fase 5: cópia do Notion num cofre separado, numa camada própria (não se mistura com o Vault de
    ideias). Cada nota entra como fonte citável, com o caminho marcado `notion:` para não ser confundida
    com uma nota do Vault."""
    try:
        np, notas = _notas_notion(cfg, message)
    except Exception as e:  # o cofre do Notion nunca derruba a conversa
        log.warning("Cofre do Notion indisponível: %s", type(e).__name__)
        return []
    if not notas:
        return []
    parts = ["<notion>", "# Notion (cópia só de leitura do seu Notion; cite como as notas do Vault)"]
    restante = NOTION_LIMIT
    for n in notas:
        if restante < 400:
            break
        corpo = _truncate(n.get("content") or "", min(NOTE_LIMIT, restante))
        pid = f"N{sum(1 for p in ctx.pecas if p.id.startswith('N')) + 1}"
        origem = "notion:" + n["path"]
        parts.append(f'<fonte id="{pid}" tipo="notion" caminho="{origem}">\n## Página do Notion: {n["title"]}\n{corpo}\n</fonte>')
        restante -= len(corpo)
        ctx.pecas.append(Peca(pid, "notion", origem, str(n.get("title") or ""), corpo, motivo="notion"))
    parts.append("</notion>")
    return parts if len(parts) > 3 else []


def _buscar_fichas(cfg: dict, message: str, fontes_preferidas=()) -> list:
    """Fichas das fontes do modo ativo primeiro (Fase 6), depois as mais relevantes do acervo todo."""
    achados, vistas = [], set()
    for slug in list(dict.fromkeys(fontes_preferidas or ()))[:6]:
        for a in conhecimento.buscar(cfg, message, limite=BIBLIOTECA_FICHAS, fonte=slug):
            if a["ficha"] not in vistas:
                vistas.add(a["ficha"])
                achados.append(a)
    achados.sort(key=lambda a: -a["relevancia"])
    achados = achados[:BIBLIOTECA_FICHAS]
    for a in conhecimento.buscar(cfg, message, limite=BIBLIOTECA_FICHAS):
        if len(achados) >= BIBLIOTECA_FICHAS:
            break
        if a["ficha"] not in vistas:
            vistas.add(a["ficha"])
            achados.append(a)
    return achados


def _bloco_biblioteca(cfg: dict, message: str, ctx: Contexto, fontes_preferidas=()) -> list:
    """Fase 5: o mapa de cada fonte aponta os capítulos certos e só essas fichas entram, numa camada
    própria (não se mistura com o Vault). Cada ficha vem com livro, capítulo e páginas para a citação."""
    try:
        achados = _buscar_fichas(cfg, message, fontes_preferidas)
    except Exception as e:  # biblioteca nunca derruba a conversa
        log.warning("Biblioteca indisponível: %s", type(e).__name__)
        return []
    if not achados:
        return []
    parts = ["<biblioteca>", "# Biblioteca (fichas de fontes curadas; reflexões próprias marcadas à parte)"]
    restante = BIBLIOTECA_LIMIT
    for a in achados:
        if restante < 400:
            break
        try:
            texto = conhecimento.ler_ficha(cfg, a["ficha"])
        except (ValueError, OSError):
            continue
        corpo = _truncate(texto, min(NOTE_LIMIT, restante))
        pid = f"N{sum(1 for p in ctx.pecas if p.id.startswith('N')) + 1}"
        titulo = f"{a['livro']}, cap. {a['capitulo']}" + (f", p. {a['paginas']}" if a.get("paginas") else "")
        tipo = "reflexao-propria" if a.get("propria") else f"fonte de autor, base {a.get('base')}"
        if a.get("situacao") == "rebaixada":
            tipo += ", rebaixada"
        parts.append(f'<fonte id="{pid}" tipo="ficha" caminho="{a["ficha"]}" livro="{a["livro"]}" '
                     f'autor="{a.get("autor") or ""}" capitulo="{a["capitulo"]}" paginas="{a.get("paginas") or ""}" '
                     f'peso="{tipo}">\n{corpo}\n</fonte>')
        restante -= len(corpo)
        ctx.pecas.append(Peca(pid, "ficha", a["ficha"], titulo, corpo, motivo="biblioteca"))
    parts.append("</biblioteca>")
    return parts if len(parts) > 3 else []
