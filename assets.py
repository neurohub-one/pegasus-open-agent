"""Assets do Obsidian (Fase 3): cada gráfico (```grafico) e esquema (```mermaid) de uma resposta vira uma nota
em `05-Assets/`, com os dados que o geraram e o link para a conversa de origem. O Obsidian desenha o Mermaid
sozinho; o gráfico fica guardado como JSON, para o modelo reler e reinterpretar depois."""
from __future__ import annotations

import json
import logging
import re

import vault

log = logging.getLogger("pegasus")

BLOCK_RE = re.compile(r"^```(grafico|mermaid)[ \t]*\n(.*?)\n```[ \t]*$", re.S | re.M)
MAX_ASSETS = 6
MAX_SOURCE = 20000
FORMATO = {"grafico": "grafico", "mermaid": "esquema"}


def extrair(texto: str) -> list[dict]:
    """Blocos visuais da resposta: [{"formato", "fonte", "titulo"}]. Gráfico com JSON inválido fica de fora."""
    out = []
    for m in BLOCK_RE.finditer(texto or ""):
        lang, fonte = m.group(1), m.group(2).strip()
        if not fonte or len(fonte) > MAX_SOURCE:
            continue
        titulo = ""
        if lang == "grafico":
            try:
                dados = json.loads(fonte)
            except ValueError:
                continue
            if not isinstance(dados, dict):
                continue
            titulo = str(dados.get("titulo") or "").strip()
        out.append({"formato": FORMATO[lang], "lang": lang, "fonte": fonte, "titulo": titulo})
        if len(out) >= MAX_ASSETS:
            break
    return out


def salvar(vault_path: str, texto: str, chat_id: str, chat_title: str) -> list[dict]:
    """Grava os blocos visuais como notas em 05-Assets. Devolve ações {"type": "create_asset", "path", "title"}.
    Nunca derruba o chat: falha de disco vira aviso no log."""
    blocos = extrair(texto)
    if not blocos:
        return []
    resultados = []
    try:
        pasta = vault._root(vault_path) / vault.ASSETS_FOLDER
        pasta.mkdir(parents=True, exist_ok=True)
        for b in blocos:
            nome = b["titulo"] or ("Gráfico" if b["formato"] == "grafico" else "Esquema")
            titulo = f"{nome} ({chat_title})"[:120] if not b["titulo"] else nome[:120]
            fm = {"tipo": "asset", "formato": b["formato"], "titulo": titulo, "criado_em": vault.today(),
                  "conversa": chat_title[:120], "conversa_id": chat_id, "tags": ["asset", b["formato"]]}
            corpo = (f"# {titulo}\n\nGerado na conversa \u201c{chat_title}\u201d.\n\n"
                     f"```{b['lang']}\n{b['fonte']}\n```\n")
            base = f"{vault.today()}-{vault.slugify(nome)}"
            with vault._lock:
                n = 1
                while True:
                    alvo = pasta / (f"{base}.md" if n == 1 else f"{base}-{n}.md")
                    try:
                        with open(alvo, "x", encoding="utf-8", newline="\n") as fh:
                            fh.write(vault.compose_note(fm, corpo))
                        break
                    except FileExistsError:
                        n += 1
            resultados.append({"type": "create_asset", "path": vault.rel_of(vault_path, alvo), "title": titulo})
    except OSError as e:
        log.warning("Não consegui salvar os assets no Vault: %s", e)
    return resultados
