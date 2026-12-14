"""Pegasus — orquestração da secretária: contexto real do Vault, prompt, parser de pegasus_action e gravação."""
from __future__ import annotations

import json
import logging
import re

import chat_store
import groq_client
import vault

log = logging.getLogger("pegasus.brain")

CONTEXT_LIMIT = 16000
NOTE_LIMIT = 4000
HISTORY_MESSAGES = 12
HISTORY_CHARS = 2000
MAX_ACTIONS = 10
MODES = ("rapido", "avaliar")

SYSTEM_PROMPT = """Você é o **Pegasus**, secretária pessoal de brainstorm, memória e decisões do usuário.
Responda SEMPRE em português do Brasil, direto, prático e sem enrolação. Use Markdown simples (títulos curtos, listas, negrito, tabelas quando ajudarem).

## Memória real (anti-alucinação)
- <memoria> traz o arquivo `MEMORIA.md` (preferências, foco atual e decisões permanentes do usuário). Respeite-o em toda resposta.
- Sua memória de longo prazo é o Vault do Obsidian mostrado abaixo em <vault>. Ele é lido do disco agora, a cada mensagem.
- Só cite notas, ideias, scores e decisões que aparecem em <vault>. Nunca invente notas, caminhos, números ou datas.
- Se algo não estiver no Vault, diga claramente que não encontrou e ofereça anotar.
- Ao citar uma nota, use o caminho exato (ex.: `01-Inbox/2026-12-13-minha-ideia.md`).

## Pastas do Vault
- `01-Inbox`: ideias soltas recém-capturadas.
- `02-Ideias-Avaliadas`: ideias com notas de Retorno, Velocidade e Esforço.
- `03-Decisoes`: comparativos e decisões tomadas.
- `04-Projetos-OpenCode`: SPECs enviados ao OpenCode.

## Critérios de avaliação (notas inteiras de 1 a 10)
- `retorno`: potencial financeiro direto (10 = altíssimo).
- `velocidade`: quão rápido dá para lançar e ver resultado (10 = muito rápido).
- `esforco`: complexidade/tempo/atrito técnico (10 = muito difícil).
NÃO calcule o score final você mesmo: o sistema calcula `score = retorno*0.45 + velocidade*0.35 + (11-esforco)*0.20` e grava o resultado. Faixas: >= 7.50 Prioridade Alta (Executar); 5.50–7.49 Validar Antes; < 5.50 Congelar / Descartar.

## Gravação no Vault (pegasus_action)
Emita UM bloco `pegasus_action` no FINAL da resposta SOMENTE quando o usuário pedir para anotar, salvar, registrar, estruturar, avaliar ou decidir — ou quando o modo for "Avaliar & Decidir" e houver ideias suficientes. Nas demais conversas, NÃO emita o bloco.
O usuário não vê o bloco; ele vê sua resposta em texto e um chip de confirmação. Formato exato (JSON válido, aspas duplas, sem comentários):

```pegasus_action
{"actions": [
  {"type": "create_note", "folder": "01-Inbox", "title": "Título curto", "tags": ["tag"], "body": "## Resumo\\n...\\n\\n## Próximos passos\\n- ..."}
]}
```

Regras por tipo:
- Captura simples → `create_note` em `01-Inbox` com `title`, `tags` e `body` (resumo fiel do que o usuário disse + próximos passos curtos).
- Ao salvar uma ideia nova em `01-Inbox`, termine o texto da resposta com 1 linha de estimativa inicial: `Estimativa inicial: Retorno X/10 · Velocidade Y/10 · Esforço Z/10 — quer que eu já avalie e mova para 02-Ideias-Avaliadas?` (X, Y e Z são inteiros de 1 a 10).
- A estimativa inicial é só texto da resposta: não crie nota em `02-Ideias-Avaliadas` nem use `scores` até o usuário confirmar.
- Avaliação de uma ideia → `create_note` em `02-Ideias-Avaliadas` com `scores`: {"retorno": n, "velocidade": n, "esforco": n} e `body` com as seções `## Resumo da Oportunidade` e `## Riscos e Próximo Passo`. Não escreva a tabela de pontuação: o sistema gera. Se a ideia veio da Inbox, adicione também `{"type": "update_note", "path": "<caminho exato da Inbox>", "status": "avaliada"}`.
- Comparação/decisão → `create_note` em `03-Decisoes` com `matrix`: [{"ideia": "Nome", "retorno": n, "velocidade": n, "esforco": n}, ...], `escolhida` (opcional) e `body` com `## Decisão Final e Justificativa` e `## Próximo Passo Imediato`. Não escreva a tabela: o sistema monta a Matriz Comparativa ordenada pelo score.
- Atualizar nota existente → `update_note` com `path` exato do <vault> e um ou mais de: `append` (texto a acrescentar), `body` (substitui o conteúdo), `status`, `tags`, `scores`.
- `body` é Markdown sem frontmatter e sem o título `#` (o sistema adiciona).
- `update_note` com `body` substitui a nota inteira: o sistema mostra um diff e só grava depois que o usuário confirmar. Prefira `append` quando bastar acrescentar.
- Ao criar nota em `02-Ideias-Avaliadas` ou `03-Decisoes` a partir de notas existentes, inclua `"source_notes": ["<caminho exato>", ...]`: o sistema gera a seção `## Referências` com [[wikilinks]] do Obsidian.
- Memória permanente: quando o usuário pedir "lembra que eu...", "salva na memória..." ou declarar uma preferência/decisão duradoura, emita `{"type": "update_memory", "append": "- fato curto e objetivo"}`. Nunca grave segredos, senhas ou chaves na memória.
"""

AVALIAR_INSTRUCTIONS = """
## Modo atual: Avaliar & Decidir
- Avalie as ideias reais do Vault (Inbox e Ideias Avaliadas) com notas inteiras de 1 a 10 para retorno, velocidade e esforço, justificando cada nota em 1 linha.
- Mostre uma tabela comparativa curta na resposta (sem a coluna score; o sistema calcula e grava).
- Se houver 2 ou mais ideias, grave a decisão em `03-Decisoes` com `matrix`. Para ideias da Inbox ainda não avaliadas, grave também as avaliações em `02-Ideias-Avaliadas`.
- Termine indicando qual ideia executar primeiro e o próximo passo imediato.
"""

RAPIDO_INSTRUCTIONS = """
## Modo atual: Rápido
Brainstorm, captura e organização. Seja breve. Grave no Vault só quando o usuário pedir.
"""

_THINK_RE = re.compile(r"<think(?:ing)?>.*?</think(?:ing)?>", re.S | re.I)
_ACTION_RE = re.compile(r"```[ \t]*pegasus_action[ \t]*\r?\n?\s*(\{.*?\})\s*```", re.S | re.I)
_ACTION_OPEN_RE = re.compile(r"```[ \t]*pegasus_action\b.*\Z", re.S | re.I)


# ------------------------------------------------------------------ score determinístico

def _to_grade(value):
    if isinstance(value, bool):
        raise ValueError
    n = float(value)
    if n != n:
        raise ValueError
    n = int(round(n))
    return max(1, min(10, n))


def recommendation(score: float) -> str:
    if score >= 7.5:
        return "Prioridade Alta (Executar)"
    if score >= 5.5:
        return "Validar Antes"
    return "Congelar / Descartar"


def compute_score(retorno, velocidade, esforco) -> dict:
    r, v, e = _to_grade(retorno), _to_grade(velocidade), _to_grade(esforco)
    score = round((r * 0.45) + (v * 0.35) + ((11 - e) * 0.20), 2)
    return {"retorno": r, "velocidade": v, "esforco": e, "score": score, "recomendacao": recommendation(score)}


def _parse_scores(obj):
    if not isinstance(obj, dict):
        return None
    try:
        return compute_score(obj.get("retorno"), obj.get("velocidade"), obj.get("esforco"))
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------------ limpeza e parser

def strip_think(text: str) -> str:
    text = _THINK_RE.sub("", text or "")
    closing = re.search(r"</think(?:ing)?>", text, re.I)
    if closing:
        text = text[closing.end():]
    opening = re.search(r"<think(?:ing)?>", text, re.I)
    if opening:
        text = text[: opening.start()]
    return text.strip()


def extract_actions(text: str):
    """Retorna (texto_limpo, lista_de_ações, erro_ou_None). Nunca deixa JSON cru no texto."""
    actions, error = [], None
    for m in _ACTION_RE.finditer(text or ""):
        raw = m.group(1)
        try:
            data = json.loads(raw)
        except ValueError:
            try:
                data = json.loads(re.sub(r",\s*([}\]])", r"\1", raw))
            except ValueError as e:
                error = f"pegasus_action malformado: {e}"
                continue
        items = data.get("actions") if isinstance(data, dict) else None
        if isinstance(items, list):
            actions.extend(a for a in items if isinstance(a, dict))
        elif isinstance(data, dict) and data.get("type"):
            actions.append(data)
        else:
            error = "pegasus_action sem lista 'actions'"
    clean = _ACTION_RE.sub("", text or "")
    if _ACTION_OPEN_RE.search(clean):
        clean = _ACTION_OPEN_RE.sub("", clean)
        error = error or "pegasus_action incompleto (resposta truncada)"
    clean = re.sub(r"\n{3,}", "\n\n", clean).strip()
    return clean, actions[:MAX_ACTIONS], error


# ------------------------------------------------------------------ contexto

def _truncate(text: str, limit: int) -> str:
    text = text or ""
    return text if len(text) <= limit else text[:limit].rstrip() + "\n…(nota truncada)"


def build_context(vault_path: str, message: str, mode: str, pinned_notes=None) -> dict:
    vault.ensure_vault(vault_path)
    index = vault.build_context_index(vault_path, max_chars=7000)
    try:
        memory = vault.read_memory(vault_path).strip()
    except OSError as e:
        log.warning("MEMORIA.md indisponível: %s", e)
        memory = ""
    parts = ["<memoria>", memory or "(vazia)", "</memoria>", "<vault>", "# Índice do Vault (todas as notas)", index]
    used = sum(len(p) + 1 for p in parts)
    included, pinned_ok = [], []

    def add_note(path, content, label):
        nonlocal used
        remaining = CONTEXT_LIMIT - used - 120
        if remaining < 400:
            return False
        block = f"\n## {label}: {path}\n{_truncate(content, min(NOTE_LIMIT, remaining))}\n"
        parts.append(block)
        used += len(block)
        included.append(path)
        return True

    for rel in (pinned_notes or [])[:10]:
        if not isinstance(rel, str):
            continue
        try:
            note = vault.read_note(vault_path, rel)
        except (ValueError, FileNotFoundError, OSError):
            continue
        if note["path"] in included:
            continue
        if add_note(note["path"], note["content"], "Nota fixada pelo usuário (conteúdo completo)"):
            pinned_ok.append(note["path"])

    if mode == "avaliar":
        candidates = vault.list_notes(vault_path, ["01-Inbox", "02-Ideias-Avaliadas"])[:8]
    else:
        candidates = vault.relevant_notes(vault_path, message, limit=5, exclude=set(included))
    for n in candidates:
        if n["path"] in included:
            continue
        if not add_note(n["path"], n["content"], "Nota relevante (conteúdo completo)"):
            break

    parts.append("</vault>")
    return {"text": "\n".join(parts), "included": included, "pinned": pinned_ok}


def build_messages(history: list, message: str, mode: str, context_text: str) -> list:
    system = SYSTEM_PROMPT + (AVALIAR_INSTRUCTIONS if mode == "avaliar" else RAPIDO_INSTRUCTIONS)
    system += f"\nData de hoje: {vault.today()}.\n\n{context_text}"
    msgs = [{"role": "system", "content": system}]
    for m in history[-HISTORY_MESSAGES:]:
        if m.get("role") in ("user", "assistant") and m.get("content"):
            msgs.append({"role": m["role"], "content": _truncate(m["content"], HISTORY_CHARS)})
    msgs.append({"role": "user", "content": message})
    return msgs


# ------------------------------------------------------------------ execução das ações

def _clean_tags(tags, base):
    out = list(base)
    if isinstance(tags, (list, tuple)):
        for t in tags:
            t = vault.slugify(str(t), 30)
            if t and t != "nota" and t not in out:
                out.append(t)
    return out[:12]


def _score_table(s: dict) -> str:
    return (
        "## Pontuação (Retorno × Velocidade × Esforço)\n"
        "| Critério | Nota (1–10) | Peso |\n|---|---|---|\n"
        f"| Retorno / Dinheiro | {s['retorno']} | 45% |\n"
        f"| Velocidade | {s['velocidade']} | 35% |\n"
        f"| Esforço (invertido) | {s['esforco']} | 20% |\n"
        f"| **Score Final** | **{s['score']:.2f}** | **100%** |\n\n"
        f"**Recomendação:** {s['recomendacao']}"
    )


_SCORE_SECTION_RE = re.compile(r"## Pontuação \(Retorno × Velocidade × Esforço\).*?(?=\n## |\Z)", re.S)


def _insert_score_table(body: str, s: dict) -> str:
    table = _score_table(s)
    body = (body or "").strip()
    if _SCORE_SECTION_RE.search(body):
        return _SCORE_SECTION_RE.sub(lambda _: table + "\n", body, count=1).strip()
    m = re.search(r"^## Riscos", body, re.M)
    if m:
        return (body[: m.start()].rstrip() + "\n\n" + table + "\n\n" + body[m.start():]).strip()
    return (body + "\n\n" + table).strip()


def _strip_heading(body: str) -> str:
    return re.sub(r"^\s*#\s+[^\n]*\n+", "", str(body or "").strip("\n"), count=1).strip()


def _matrix_rows(raw):
    rows = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("ideia") or item.get("nome") or item.get("titulo") or item.get("title") or "").strip()
        s = _parse_scores(item.get("scores") if isinstance(item.get("scores"), dict) else item)
        if name and s:
            rows.append({"ideia": name[:80].replace("|", "/"), **s})
    rows.sort(key=lambda r: r["score"], reverse=True)
    return rows


def _matrix_table(rows) -> str:
    lines = ["## Matriz Comparativa",
             "| Ideia | Retorno | Velocidade | Esforço | Score | Veredito |", "|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['ideia']} | {r['retorno']} | {r['velocidade']} | {r['esforco']} | "
                     f"{r['score']:.2f} | {r['recomendacao']} |")
    return "\n".join(lines)


def _with_references(vault_path: str, body: str, a: dict, context_sources) -> str:
    raw = a.get("source_notes") if isinstance(a.get("source_notes"), list) else []
    refs = vault.existing_note_paths(vault_path, list(raw) + list(context_sources or []))
    missing = [p for p in refs if vault.wikilink(p) not in body]
    if not missing:
        return body
    section = vault.references_section(missing)
    return (body.rstrip() + "\n\n" + section).strip() if body.strip() else section


def _create(vault_path: str, a: dict, context_sources=()) -> dict:
    folder = a.get("folder") or "01-Inbox"
    if folder not in vault.FOLDERS:
        raise ValueError(f"Pasta inválida: {folder}")
    body = _strip_heading(a.get("body") or a.get("content") or "")
    title = re.sub(r"\s+", " ", str(a.get("title") or "")).strip()[:100] or vault.title_from_text(body)
    result = {"type": "create_note", "title": title}
    today = vault.today()

    if folder == "01-Inbox":
        fm = {"tipo": "inbox", "titulo": title, "criado_em": today, "status": "nova",
              "origem": "pegasus", "tags": _clean_tags(a.get("tags"), ["ideia"])}
        text = vault.compose_note(fm, f"# {title}\n\n{body}")
    elif folder == "02-Ideias-Avaliadas":
        s = _parse_scores(a.get("scores"))
        fm = {"tipo": "ideia-avaliada", "titulo": title, "criado_em": today, "status": "avaliada"}
        if s:
            fm.update({k: s[k] for k in ("retorno", "velocidade", "esforco", "score", "recomendacao")})
            body = _insert_score_table(body, s)
            result["score"] = s["score"]
        fm["tags"] = _clean_tags(a.get("tags"), ["ideia", "avaliada"])
        body = _with_references(vault_path, body, a, context_sources)
        text = vault.compose_note(fm, f"# {title}\n\n{body}")
    elif folder == "03-Decisoes":
        rows = _matrix_rows(a.get("matrix") or a.get("matriz") or a.get("ideias"))
        escolhida = str(a.get("escolhida") or (rows[0]["ideia"] if rows else "")).strip()[:100]
        fm = {"tipo": "decisao", "titulo": title, "criado_em": today, "escolhida": escolhida, "status": "decidida"}
        tags = _clean_tags(a.get("tags"), [])
        if tags:
            fm["tags"] = tags
        sections = []
        if rows:
            sections.append(_matrix_table(rows))
            result["score"] = rows[0]["score"]
        if body:
            sections.append(body)
        refs = _with_references(vault_path, "", a, context_sources)
        if refs:
            sections.append(refs)
        text = vault.compose_note(fm, f"# {title}\n\n" + "\n\n".join(sections))
    else:
        fm = {"tipo": "projeto-opencode", "titulo": title, "criado_em": today,
              "agente": "gerente", "status": "rascunho"}
        text = vault.compose_note(fm, f"# {title}\n\n{body}")

    result["path"] = vault.create_note(vault_path, folder, title, text)
    return result


def _update(vault_path: str, a: dict) -> dict:
    """Atualiza nota existente. `status`/`tags`/`append`/`scores` gravam direto; `body` (sobrescrita
    total) NÃO grava: devolve `pending_update` com o diff para o usuário confirmar no frontend."""
    rel = a.get("path")
    note = vault.read_note(vault_path, rel)
    fm, body = vault.split_frontmatter(note["content"])
    changed = False
    replaces_body = False
    if isinstance(a.get("status"), str) and a["status"].strip():
        fm["status"] = vault.slugify(a["status"], 30)
        changed = True
    if a.get("tags"):
        fm["tags"] = _clean_tags(a.get("tags"), fm.get("tags") if isinstance(fm.get("tags"), list) else [])
        changed = True
    heading = re.match(r"^\s*#\s+[^\n]*", body)
    head = heading.group(0).strip() if heading else f"# {note['title']}"
    if isinstance(a.get("body"), str) and a["body"].strip():
        body = head + "\n\n" + _strip_heading(a["body"])
        changed = True
        replaces_body = True
    if isinstance(a.get("append"), str) and a["append"].strip():
        body = body.rstrip() + "\n\n" + a["append"].strip()
        changed = True
    s = _parse_scores(a.get("scores"))
    result = {"type": "update_note", "title": note["title"]}
    if s:
        fm.update({k: s[k] for k in ("retorno", "velocidade", "esforco", "score", "recomendacao")})
        body = _insert_score_table(body, s)
        result["score"] = s["score"]
        changed = True
    if not changed:
        raise ValueError("update_note sem alterações válidas")
    new_content = vault.compose_note(fm, body) if fm else body
    if not new_content.endswith("\n"):
        new_content += "\n"
    if replaces_body:
        if new_content == note["content"]:
            raise ValueError("update_note sem alterações reais no conteúdo")
        return {"type": "pending_update", "path": note["path"], "title": note["title"],
                "old_content": note["content"], "new_content": new_content}
    result["path"] = vault.update_note(vault_path, rel, new_content)
    return result


def _update_memory(vault_path: str, a: dict) -> dict:
    append = a.get("append") or a.get("text") or a.get("content")
    if not isinstance(append, str) or not append.strip():
        raise ValueError("update_memory sem texto em 'append'")
    path = vault.update_memory(vault_path, append=append)
    return {"type": "update_memory", "path": path, "title": "Memória"}


def execute_actions(vault_path: str, actions: list, pinned_notes=None) -> list:
    actions = [a for a in actions[:MAX_ACTIONS] if isinstance(a, dict)]
    # Notas de origem da resposta: fixadas pelo usuário + notas que o próprio lote atualiza.
    context_sources = [p for p in (pinned_notes or []) if isinstance(p, str)]
    context_sources += [a["path"] for a in actions
                        if a.get("type") == "update_note" and isinstance(a.get("path"), str)]
    results = []
    for a in actions:
        kind = a.get("type")
        try:
            if kind == "create_note":
                results.append(_create(vault_path, a, context_sources))
            elif kind == "update_note":
                results.append(_update(vault_path, a))
            elif kind == "update_memory":
                results.append(_update_memory(vault_path, a))
            else:
                raise ValueError(f"Tipo de ação desconhecido: {kind}")
        except (ValueError, FileNotFoundError, OSError) as e:
            log.warning("Ação do Pegasus ignorada (%s): %s", kind, e)
            results.append({"type": "error", "message": f"Não consegui gravar no Vault: {e}"})
    return results


# ------------------------------------------------------------------ fluxo completo do chat

def handle_chat(cfg: dict, payload: dict) -> dict:
    message = str(payload.get("message") or "").strip()
    if not message:
        raise ValueError("A mensagem está vazia.")
    if len(message) > 20000:
        raise ValueError("Mensagem longa demais (máx. 20.000 caracteres).")
    mode = payload.get("mode") if payload.get("mode") in MODES else "rapido"
    pinned = payload.get("pinned_notes") if isinstance(payload.get("pinned_notes"), list) else []
    chat_id = payload.get("chat_id") or None
    vault_path = cfg["obsidian_vault_path"]

    chat = chat_store.get_chat(chat_id) if chat_id else None
    if chat_id and not chat:
        raise LookupError("Conversa não encontrada.")
    history = chat_store.get_messages(chat_id, limit=HISTORY_MESSAGES) if chat else []

    ctx = build_context(vault_path, message, mode, pinned)
    result = groq_client.chat_completion(cfg, build_messages(history, message, mode, ctx["text"]),
                                         temperature=0.3 if mode == "avaliar" else 0.5)
    text = strip_think(result["text"])
    clean, actions, parse_error = extract_actions(text)
    if parse_error:
        log.warning("Resposta do modelo com pegasus_action inválido: %s", parse_error)
    executed = execute_actions(vault_path, actions, pinned) if actions else []
    pending = [a for a in executed if a.get("type") == "pending_update"]
    if not clean:
        saved = [a for a in executed if a.get("path") and a.get("type") != "pending_update"]
        if saved:
            clean = "Pronto! Registrei no seu Vault."
        elif pending:
            clean = "Preparei uma alteração em nota existente. Revise o diff abaixo antes de aplicar."
        else:
            clean = "Não consegui gerar uma resposta agora. Tente de novo."

    title_seed = re.sub(r"\s+", " ", message)
    auto_title = title_seed[:48] + ("..." if len(title_seed) > 48 else "")
    if not chat:
        chat = chat_store.create_chat(auto_title)
    elif chat["title"] in ("", "Nova conversa") and not history:
        chat_store.rename_chat(chat["id"], auto_title)
        chat["title"] = auto_title

    user_msg = chat_store.add_message(chat["id"], "user", message, mode)
    assistant = chat_store.add_message(chat["id"], "assistant", clean, mode, executed, result["model"])
    return {
        "ok": True,
        "chat_id": chat["id"],
        "chat_title": chat["title"],
        "user_message_id": user_msg["id"],
        "assistant_message": assistant,
        "pending_updates": pending,
        "latency_ms": result["latency_ms"],
    }
