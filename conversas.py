"""Memória das conversas no Obsidian: cada conversa deixa uma nota em `07-Conversas`, e o chat geral lê essas notas.

- **Nota da conversa** (`07-Conversas/<título>-<id>.md`): do que se trata (a primeira mensagem), as últimas
  perguntas, um trecho da última resposta e as ligações (a conversa de origem e as que nasceram dela).
  É montada pelo Python a cada resposta, sem chamar IA (não gasta cota).
- **Chat geral**: uma conversa fixa para despejar ideias. Ela recebe no contexto o resumo das notas das
  conversas mais recentes, para ligar uma ideia ao que já foi conversado.
- **Ideia séria vira conversa**: `virar_conversa` cria uma conversa nova com a ideia, e as duas notas ficam
  linkadas ([[...]]) uma na outra.

Só o Pegasus escreve no cofre (ele fica no OneDrive, e escritas ao mesmo tempo dão conflito); OpenCode,
Claude Code e as outras IAs só leem.
"""
from __future__ import annotations

import datetime as _dt
import logging
import re
from pathlib import Path

import chat_store
import vault

log = logging.getLogger("pegasus.conversas")

PASTA = vault.CONVERSAS_FOLDER  # "07-Conversas"
NOTA_GERAL = "Chat geral"
MAX_PERGUNTAS = 10
TRECHO_RESPOSTA = 700
GERAL_NOTAS = 12  # quantas conversas recentes o chat geral enxerga
GERAL_CHARS = 3500


def _slug(texto: str) -> str:
    t = re.sub(r"[\\/:*?\"<>|#^\[\]]+", " ", str(texto or "")).strip()
    t = re.sub(r"\s+", " ", t)[:60].strip(" .")
    return t or "Conversa"


def _sufixo(chat_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", chat_id)[-6:]


def caminho_nota(vault_path: str, chat: dict) -> Path:
    """Arquivo da nota da conversa. Se o título mudou, acha a nota antiga pelo fim do nome (o id)."""
    base = vault._root(vault_path) / PASTA
    if chat.get("kind") == "geral":
        return base / f"{NOTA_GERAL}.md"
    suf = _sufixo(chat["id"])
    existentes = sorted(base.glob(f"*-{suf}.md")) if base.is_dir() else []
    return existentes[0] if existentes else base / f"{_slug(chat.get('title'))}-{suf}.md"


def link(vault_path: str, chat: dict) -> str:
    return f"[[{caminho_nota(vault_path, chat).stem}]]"


def _curto(texto: str, n: int) -> str:
    t = re.sub(r"\s+", " ", str(texto or "")).strip()
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


def montar(vault_path: str, chat: dict, mensagens: list[dict]) -> str:
    usuario = [m for m in mensagens if m.get("role") == "user" and str(m.get("content") or "").strip()]
    respostas = [m for m in mensagens if m.get("role") == "assistant" and str(m.get("content") or "").strip()]
    hoje = _dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    linhas = ["---", "tipo: conversa", f"chat_id: {chat['id']}", f"atualizado: {hoje}",
              f"mensagens: {len(mensagens)}", "---", f"# {chat.get('title') or 'Conversa'}", ""]
    if chat.get("kind") == "geral":
        linhas += ["Conversa fixa para despejar ideias. As ideias sérias viram conversas próprias, linkadas abaixo.", ""]
    elif usuario:
        linhas += ["## Do que se trata", _curto(usuario[0]["content"], 400), ""]
    if usuario:
        linhas.append("## Últimas perguntas")
        linhas += [f"- {_curto(m['content'], 180)}" for m in usuario[-MAX_PERGUNTAS:]]
        linhas.append("")
    if respostas:
        linhas += ["## Última resposta", _curto(respostas[-1]["content"], TRECHO_RESPOSTA), ""]
    ligacoes = []
    if chat.get("origem"):
        origem = chat_store.get_chat(chat["origem"])
        if origem:
            ligacoes.append(f"- Nasceu de: {link(vault_path, origem)}")
    for filho in filhos(chat["id"]):
        ligacoes.append(f"- Virou a conversa: {link(vault_path, filho)}")
    if ligacoes:
        linhas += ["## Ligações", *ligacoes, ""]
    return "\n".join(linhas).rstrip() + "\n"


def filhos(chat_id: str) -> list[dict]:
    return [c for c in chat_store.list_chats(limit=500) if c.get("origem") == chat_id]


def gravar(cfg: dict, chat: dict) -> str | None:
    """Grava (ou atualiza) a nota da conversa no cofre. Devolve o caminho relativo, ou None. Nunca derruba o chat."""
    vault_path = cfg.get("obsidian_vault_path")
    if not vault_path or not chat or chat.get("kind") == "opencode":
        return None
    try:
        mensagens = chat_store.get_messages(chat["id"], limit=200)
        alvo = caminho_nota(vault_path, chat)
        alvo.parent.mkdir(parents=True, exist_ok=True)
        conteudo = montar(vault_path, chat, mensagens)
        novo_nome = alvo.parent / (f"{NOTA_GERAL}.md" if chat.get("kind") == "geral"
                                   else f"{_slug(chat.get('title'))}-{_sufixo(chat['id'])}.md")
        if alvo.exists() and novo_nome != alvo and not novo_nome.exists():
            alvo.rename(novo_nome)  # a conversa foi renomeada: a nota acompanha
            alvo = novo_nome
        # Compare-and-swap: se a pessoa editou a nota no Obsidian, a dela fica e a nova vai para a cópia.
        return vault.rel_of(vault_path, vault.gravar_gerada(vault_path, alvo, conteudo))
    except Exception as e:  # noqa: BLE001 - a nota é extra
        log.warning("Nota da conversa não gravada: %s", type(e).__name__)
        return None


def contexto_geral(cfg: dict, chat_geral_id: str) -> str:
    """Para o chat geral: o que as outras conversas recentes trataram (lido das notas do cofre)."""
    vault_path = cfg.get("obsidian_vault_path")
    if not vault_path:
        return ""
    base = vault._root(vault_path) / PASTA
    if not base.is_dir():
        return ""
    notas = sorted((p for p in base.glob("*.md") if p.stem != NOTA_GERAL and vault.SUFIXO_COPIA not in p.stem),
                   key=lambda p: p.stat().st_mtime, reverse=True)[:GERAL_NOTAS]
    partes, total = [], 0
    for p in notas:
        try:
            fm, corpo = vault.split_frontmatter(p.read_text(encoding="utf-8"))
        except OSError:
            continue
        if fm.get("tipo") != "conversa":
            continue
        trata = re.search(r"## Do que se trata\n(.+)", corpo)
        linha = f"- [[{p.stem}]]: {_curto(trata.group(1) if trata else corpo, 220)}"
        if total + len(linha) > GERAL_CHARS:
            break
        partes.append(linha)
        total += len(linha)
    if not partes:
        return ""
    return ("\n\n## Outras conversas recentes (notas do cofre, só leitura)\n"
            "Este é o chat geral, onde a pessoa despeja ideias. Ligue a ideia ao que já foi conversado quando "
            "fizer sentido, citando a conversa pelo nome. Se a ideia for séria e merecer conversa própria, "
            "sugira em 1 frase usar o botão \"Virar conversa\".\n" + "\n".join(partes) + "\n")


def virar_conversa(cfg: dict, origem_id: str, texto: str) -> dict:
    """Cria uma conversa nova com a ideia (vinda do chat geral ou de outra conversa) e liga as duas notas."""
    origem = chat_store.get_chat(origem_id)
    if not origem:
        raise LookupError("Conversa não encontrada.")
    ideia = re.sub(r"\s+", " ", str(texto or "")).strip()
    if not ideia:
        raise ValueError("Escreva a ideia.")
    titulo = _curto(ideia, 60)
    nova = chat_store.create_chat(titulo, origem=origem["id"])
    chat_store.add_message(nova["id"], "user", ideia, "rapido")
    chat_store.add_message(nova["id"], "assistant",
                           f"Esta conversa nasceu de uma ideia em **{origem.get('title') or 'outra conversa'}**. "
                           "Continue daqui: as duas notas ficam ligadas no Obsidian.", "rapido")
    nova = chat_store.get_chat(nova["id"])
    gravar(cfg, nova)
    gravar(cfg, origem)  # a origem ganha o link para a conversa nova
    return nova
