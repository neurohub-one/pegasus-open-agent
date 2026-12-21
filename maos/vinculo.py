"""Fase 6: pasta vinculada a cada conversa e a cada projeto (docs/TERMINAL_POR_CONVERSA.md, N1 e S2).

A pasta é guardada como caminho relativo com apelido (`meu-projeto/src`), nunca o caminho completo (ele tem o
nome do usuário do Windows). Só vale pasta dentro de MAOS_PASTAS, conferida de novo a cada abertura pelo
`resolver` (que nega `..`, caminhos completos e links que saem da pasta).

Herança: conversa dentro de um projeto usa a pasta do projeto, a menos que tenha a própria. Conversa solta e
sem pasta usa a primeira pasta permitida e avisa que não há pasta vinculada. Se o vínculo deixar de valer, ele
continua guardado, mas o terminal não abre e mostra o motivo.
"""
from __future__ import annotations

import re

import chat_store
import projetos
from maos import permissoes

CHAVE_RE = re.compile(r"^(chat|projeto):([A-Za-z0-9_\-]{1,80})$")


class VinculoErro(ValueError):
    pass


def validar(cfg: dict, rel: str) -> str:
    """Confere a pasta escolhida e devolve a forma guardada (`apelido/sub`). Vazio desfaz o vínculo."""
    rel = str(rel or "").strip()
    if not rel:
        return ""
    try:
        raiz, real = permissoes.resolver(cfg, rel)
    except permissoes.PermissaoNegada as e:
        raise VinculoErro(str(e)) from None
    if not real.is_dir():
        raise VinculoErro("Escolha uma pasta, não um arquivo.")
    return permissoes.relativo(raiz, real)


def efetiva(cfg: dict, chat: dict | None = None, projeto: dict | None = None) -> dict:
    """Onde o terminal abre. Devolve {pasta, origem: conversa|projeto|padrao, vinculada, erro}.
    `erro` vem preenchido quando o vínculo existe mas não vale mais (o terminal não abre)."""
    if chat and not projeto and chat.get("project_id"):
        projeto = projetos.get_project(chat["project_id"])
    if chat and chat.get("pasta"):
        guardada, origem = chat["pasta"], "conversa"
    elif projeto and projeto.get("pasta"):
        guardada, origem = projeto["pasta"], "projeto"
    else:
        guardada, origem = "", "padrao"
    lista = permissoes.raizes(cfg)
    if not guardada:
        if not lista:
            return {"pasta": "", "origem": origem, "vinculada": False,
                    "erro": "Configure ao menos uma pasta permitida em Configurações."}
        return {"pasta": lista[0].nome, "origem": origem, "vinculada": False, "erro": ""}
    try:
        _, real = permissoes.resolver(cfg, guardada, raizes_cache=lista)
        erro = "" if real.is_dir() else "A pasta vinculada não existe mais."
    except permissoes.PermissaoNegada:
        erro = "A pasta vinculada saiu da lista de pastas permitidas."
    return {"pasta": guardada, "origem": origem, "vinculada": True, "erro": erro}


def da_chave(cfg: dict, chave: str) -> dict:
    """Pasta efetiva de `chat:<id>` ou `projeto:<id>`. LookupError se a conversa ou o projeto não existe."""
    m = CHAVE_RE.match(str(chave or ""))
    if not m:
        raise VinculoErro("Chave de terminal inválida.")
    tipo, ident = m.groups()
    if tipo == "chat":
        chat = chat_store.get_chat(ident)
        if not chat:
            raise LookupError("Conversa não encontrada.")
        return efetiva(cfg, chat=chat)
    projeto = projetos.get_project(ident)
    if not projeto:
        raise LookupError("Projeto não encontrado.")
    return efetiva(cfg, projeto=projeto)


REGISTRO_PASTA = ".pegasus/registro.md"


def pasta_real(cfg: dict, chat: dict | None):
    """Caminho real da pasta vinculada à conversa (ou ao projeto dela), ou None se não houver vínculo válido."""
    info = efetiva(cfg, chat=chat) if chat else None
    if not info or not info["vinculada"] or info["erro"]:
        return None
    try:
        return permissoes.resolver(cfg, info["pasta"])[1]
    except permissoes.PermissaoNegada:
        return None


def anotar_na_pasta(cfg: dict, chat_id, texto: str) -> None:
    """Registro do que a IA fez dentro da pasta vinculada: uma linha em `.pegasus/registro.md` da própria pasta.
    Nunca derruba quem chamou."""
    import datetime as _dt
    try:
        chat = chat_store.get_chat(chat_id) if chat_id else None
        real = pasta_real(cfg, chat)
        if real is None:
            return
        arq = real / REGISTRO_PASTA
        arq.parent.mkdir(parents=True, exist_ok=True)
        novo = not arq.exists()
        with arq.open("a", encoding="utf-8") as f:
            if novo:
                f.write("# Registro do Pegasus nesta pasta\n\n")
            agora = _dt.datetime.now().strftime("%Y-%m-%d %H:%M")
            f.write(f"- {agora} · {chat.get('title') or 'Conversa'}: {texto.strip()[:300]}\n")
    except Exception:  # noqa: BLE001 - registro é extra
        pass
