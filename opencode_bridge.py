"""Pegasus — Ponte com o OpenCode (Modo Profundo): SPEC, disparo silencioso do CLI e monitoramento read-only."""
from __future__ import annotations

import collections
import json
import logging
import re
import sqlite3
import subprocess
import threading
import time
from pathlib import Path

import brain
import chat_store
import config
import groq_client
import vault
from providers import opencode as oc_paths

log = logging.getLogger("pegasus.opencode")

AGENTS = [
    {"id": "gerente", "label": "Gerente", "role": "Orquestrador Principal", "icon": "target"},
    {"id": "estrategista", "label": "Estrategista", "role": "Estratégia e Planejamento", "icon": "compass"},
    {"id": "copy", "label": "Copy", "role": "Textos, Persuasão e Roteiros", "icon": "pen"},
    {"id": "pesquisador", "label": "Pesquisador", "role": "Pesquisa e Dados", "icon": "search"},
    {"id": "dev", "label": "Dev", "role": "Desenvolvimento", "icon": "code"},
    {"id": "revisor", "label": "Revisor", "role": "Revisão e Qualidade", "icon": "shield"},
]
# Fase 2: o "video" foi fundido ao "copy" (roteiro é texto e não havia ferramenta de mídia). Pedidos antigos com
# "video" (tela velha, .env, SPEC guardado) vão para o "copy" em vez de dar "Agente inválido".
AGENT_ALIASES = dict(config.AGENT_ALIASES)
AGENT_IDS = [a["id"] for a in AGENTS]
AGENT_META = {a["id"]: a for a in AGENTS}

SPEC_FOLDER = "04-Projetos-OpenCode"
TITLE_PREFIX = "[Pegasus] "
CORRELATION_SLACK_MS = 10_000
WORKING_ALERT_MS = 5 * 60 * 1000
LOOP_ALERT_CHILDREN = 8
OUTPUT_TAIL_CHARS = 8000
MAX_SPEC_CHARS = 200_000
NOTES_CONTEXT_CHARS = 12_000
CHAT_DEFAULT_AGENT = "pesquisador"  # pesquisa segura: não altera arquivos do Vault
MAX_CHAT_CHARS = 20_000
MAX_CHAT_FILES = 8
CHAT_TITLE_CHARS = 54
PARTIAL_TEXT_CHARS = 1500
# Quando o provedor do modelo não responde, o OpenCode suspende a sessão e o CLI fica tentando de novo por
# muito tempo (ou para sempre). Passado este prazo sem a sessão voltar, o Pegasus encerra a execução e avisa.
SUSPENDED_GRACE_MS = 120_000
SUSPENDED_MESSAGE = ("O OpenCode suspendeu a sessão sem conseguir resposta do modelo. Costuma ser o provedor do "
                     "modelo fora do ar ou sem acesso (conta desconectada, chave ou limite). Abra o OpenCode "
                     "Desktop, confira o modelo e a conta do provedor e mande a mensagem de novo.")

_procs: dict = {}  # run_id -> Popen (None = thread disparada, processo ainda subindo)
_stop_reasons: dict = {}  # run_id -> motivo, quando o Pegasus encerra o CLI parado
_procs_lock = threading.Lock()
_verificando: set = set()  # run_ids com a conferência automática em andamento (Fase 4)
_finalize_lock = threading.Lock()


def _now_ms() -> int:
    return int(time.time() * 1000)


# ======================================================================== agentes

def _agent_file_meta(agents_dir: str, agent_id: str) -> dict:
    path = Path(agents_dir or "") / f"{agent_id}.md"
    if not agents_dir or not path.is_file():
        return {"configured": False}
    try:
        fm, body = vault.split_frontmatter(path.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return {"configured": False}
    model = fm.get("model") or fm.get("modelo") or ""
    desc = fm.get("description") or fm.get("descricao") or ""
    return {"configured": True, "model": str(model) if model else None,
            "description": str(desc)[:200] if desc else None}


def _agentes_validos(cfg: dict) -> list[str]:
    """Os 6 agentes fixos e os especialistas salvos já exportados para o OpenCode (Fase 4)."""
    try:
        import agentes
        return agentes.ids_validos(cfg)
    except Exception:  # curadoria fora do ar nunca impede uma execução com os agentes fixos
        return list(AGENT_IDS)


def list_agents(cfg: dict) -> dict:
    agents_dir = cfg.get("opencode_agents_dir") or ""
    out = []
    for a in AGENTS:
        item = dict(a)
        item.update(_agent_file_meta(agents_dir, a["id"]))
        out.append(item)
    try:
        import agentes
        for e in agentes.listar_especialistas():
            if e["id"] in _agentes_validos(cfg) and e["id"] not in AGENT_IDS:
                out.append({"id": e["id"], "label": e["nome"], "role": "Especialista salvo", "icon": "star",
                            **_agent_file_meta(agents_dir, e["id"])})
    except Exception as e:
        log.warning("Não consegui listar os especialistas salvos: %s", type(e).__name__)
    default = cfg.get("opencode_default_agent") if cfg.get("opencode_default_agent") in AGENT_IDS else "gerente"
    return {"ok": True, "default_agent": default, "agents": out}


# ======================================================================== SPEC

SPEC_SYSTEM = """Você é o Pegasus preparando um SPEC objetivo para agentes de execução do OpenCode.
Escreva em português do Brasil, direto e verificável. Use SOMENTE as informações fornecidas (notas reais do Vault,
trecho do chat e instruções). Não invente fatos, números ou requisitos que não estejam no material; quando algo
for incerto, registre como premissa explícita.

Responda APENAS com o Markdown do SPEC, sem cercas de código e sem comentários, exatamente nesta estrutura:

# SPEC — <Título curto do projeto>

## Objetivo
<1 a 3 frases com o resultado concreto esperado>

## Contexto do Vault
<resumo fiel das notas de origem, citando os caminhos entre crases>

## Entregáveis Esperados
- <entregável verificável>

## Critérios de Pronto
- <critério objetivo e testável>

## Restrições e Premissas
- <restrições técnicas, prazo, custo, premissas>

## Critérios de Aceite
- [comando] <comando que prova que funciona, rodado na pasta do projeto; ex.: python -m pytest -q>
- [arquivo] <caminho relativo de um arquivo que precisa existir>
- [contem] <caminho relativo> :: <texto que precisa aparecer no arquivo>
- [manual] <critério que não dá para medir por comando ou arquivo>

Regras dos Critérios de Aceite (o Pegasus confere sozinho quando o OpenCode termina): cada linha começa com
[comando], [arquivo], [contem] ou [manual]. Prefira [comando], [arquivo] e [contem], que o Python confere; use
[manual] só para o que não dá para medir. Caminhos são relativos à pasta do projeto. Comandos não podem apagar,
formatar, instalar nada globalmente nem mexer em credenciais. Para tarefas sem código, use [arquivo], [contem] e [manual].
"""


def _unwrap_fence(text: str) -> str:
    m = re.match(r"^\s*```[a-zA-Z]*\s*\n(.*?)\n```\s*$", text, re.S)
    return m.group(1) if m else text


def _spec_title(md: str):
    m = re.search(r"^#\s+(?:SPEC\s*[—\-–:]\s*)?(.+?)\s*$", md, re.M)
    return m.group(1).strip() if m else None


def _escrever_spec(cfg: dict, messages: list) -> dict:
    """Fase 4: o SPEC define os critérios de aceite (e comandos que rodam no fim), então quem escreve é um
    modelo forte (o "especialista", Sonnet por padrão). Sem Claude nem Gemini configurado, cai no Groq, como antes.
    O material (notas do Vault) é nível forte e só vai ao Groq quando não existe modelo forte."""
    import providers  # import tardio: providers depende de config
    chain = [n for n in providers.chat_chain(cfg) if n in providers.STRONG]
    if chain:
        res = providers.chat(cfg, system=messages[0]["content"], messages=messages[1:], temperature=0.2,
                             reasoning="curto", role="especialista", chain=chain)
        return {"text": res.text, "model": res.model}
    return groq_client.chat_completion(cfg, messages, temperature=0.2)


def prepare_spec(cfg: dict, payload: dict) -> dict:
    payload = payload or {}
    vp = cfg["obsidian_vault_path"]
    paths = payload.get("note_paths") or []
    if not isinstance(paths, list):
        raise ValueError("note_paths deve ser uma lista.")
    extra = str(payload.get("extra_instructions") or "").strip()[:2000]
    excerpt = str(payload.get("chat_excerpt") or "").strip()[:6000]

    notes, used = [], 0
    for rel in paths[:12]:
        note = vault.read_note(vp, str(rel))
        content = note["content"]
        budget = max(0, NOTES_CONTEXT_CHARS - used)
        if budget < 300:
            break
        if len(content) > budget:
            content = content[:budget] + "\n…(nota truncada)"
        used += len(content)
        notes.append(note | {"content": content})
    if not notes and not excerpt:
        raise ValueError("Selecione ao menos uma nota do Vault (ou envie um trecho do chat).")

    parts = []
    for n in notes:
        parts.append(f"### Nota `{n['path']}` — {n['title']}\n{n['content']}")
    if excerpt:
        parts.append(f"### Trecho do chat\n{excerpt}")
    if extra:
        parts.append(f"### Instruções extras do usuário\n{extra}")
    messages = [
        {"role": "system", "content": SPEC_SYSTEM},
        {"role": "user", "content": "Gere o SPEC a partir deste material:\n\n" + "\n\n".join(parts)},
    ]
    result = _escrever_spec(cfg, messages)
    text = brain.strip_think(result["text"])
    text, _, _ = brain.extract_actions(text)
    spec_md = _unwrap_fence(text).strip()
    title = _spec_title(spec_md) or (notes[0]["title"] if notes else "Projeto Pegasus")
    if not spec_md.lstrip().startswith("#"):
        spec_md = f"# SPEC — {title}\n\n{spec_md}"
    default_agent = cfg.get("opencode_default_agent") if cfg.get("opencode_default_agent") in AGENT_IDS else "gerente"
    return {
        "ok": True,
        "suggested_title": title[:120],
        "suggested_agent": default_agent,
        "spec_markdown": spec_md,
        "model": result.get("model"),
    }


# ======================================================================== disparo

_CONTEXT_SECTION_RE = re.compile(r"^##\s+Contexto do Vault\s*$", re.M)


def _link_sources_in_context(body: str, sources: list) -> str:
    """Garante [[wikilinks]] das notas de origem dentro de `## Contexto do Vault`."""
    missing = [s for s in sources if vault.wikilink(s) not in body]
    if not missing:
        return body
    links = "Notas de origem: " + ", ".join(vault.wikilink(s) for s in missing)
    m = _CONTEXT_SECTION_RE.search(body)
    if not m:
        return body.rstrip() + "\n\n## Contexto do Vault\n\n" + links
    nxt = re.search(r"^##\s+", body[m.end():], re.M)
    cut = m.end() + nxt.start() if nxt else len(body)
    section = body[:cut].rstrip()
    rest = body[cut:]
    return section + "\n\n" + links + ("\n\n" + rest.lstrip("\n") if rest.strip() else "")


def _build_spec_note(title: str, agent: str, spec_md: str, sources: list) -> str:
    _, body = vault.split_frontmatter(spec_md)
    body = body.strip()
    if not re.match(r"^#\s+", body):
        body = f"# SPEC — {title}\n\n{body}"
    body = _link_sources_in_context(body, sources)
    fm = {
        "tipo": "projeto-opencode",
        "titulo": title,
        "criado_em": vault.today(),
        "agente": agent,
        "status": "enviado",
        "notas_origem": sources,
    }
    return vault.compose_note(fm, body)


def _vault_context(cfg: dict) -> str:
    """Bloco injetado no prompt: caminho do Vault e pastas permitidas (o cwd segue em OPENCODE_WORKDIR)."""
    vp = str(cfg.get("obsidian_vault_path") or "").strip()
    if not vp:
        return ""
    return (
        f"[Contexto Pegasus] Vault do Obsidian: {vp}\n"
        "Para tarefas de texto/negócio, leia e grave SOMENTE nas pastas 01-Inbox, 02-Ideias-Avaliadas, "
        "03-Decisoes, 04-Projetos-OpenCode e no arquivo MEMORIA.md desse Vault. "
        "NÃO leia nem altere a subpasta app\\ nem qualquer arquivo .env. "
        "O diretório de trabalho atual (cwd) é só para tarefas de código e não é o Vault.\n\n"
    )


def _prompt_message(spec_abs: Path, title: str, cfg: dict | None = None) -> str:
    return (_vault_context(cfg) if cfg else "") + (
        f'Execute o SPEC anexado ("{spec_abs.name}") do projeto "{title}" do início ao fim. '
        "Siga o Objetivo, os Entregáveis Esperados, os Critérios de Pronto e os Critérios de Aceite "
        "(o Pegasus confere os Critérios de Aceite automaticamente quando você terminar). "
        "Ao terminar, responda com um resumo final da entrega: o que foi feito, arquivos criados ou alterados, "
        "como testar e pendências."
    )


def auto_permitido(cfg: dict, workdir: Path) -> tuple[bool, str]:
    """Fase 3 (risco do --auto): o OpenCode pode aprovar sozinho o que o opencode.json não nega?

    `OPENCODE_AUTO=pasta` (padrão): só quando a pasta de trabalho é a do OpenCode (OPENCODE_WORKDIR ou a pasta do
    Pegasus) ou fica dentro de uma pasta de MAOS_PASTAS, e nunca no Vault nem numa pasta que contém o Vault.
    `sempre`: como antes. `nunca`: nunca. Devolve (usa --auto?, motivo em português para o log e o histórico)."""
    modo = str(cfg.get("opencode_auto") or "pasta")
    if modo == "sempre":
        return True, "OPENCODE_AUTO=sempre"
    if modo == "nunca":
        return False, "OPENCODE_AUTO=nunca"
    try:
        alvo = Path(workdir).expanduser().resolve()
    except (OSError, RuntimeError):
        return False, "não deu para conferir a pasta de trabalho"
    vp = str(cfg.get("obsidian_vault_path") or "").strip()
    if vp:
        try:
            cofre = Path(vp).expanduser().resolve()
            if alvo == cofre or cofre.is_relative_to(alvo) or alvo.is_relative_to(cofre):
                return False, "a pasta de trabalho é o Vault ou contém o Vault"
        except (OSError, RuntimeError):
            pass
    permitidas = []
    try:
        permitidas.append(oc_paths.pasta_trabalho(cfg).resolve())
    except OSError:
        pass
    try:
        from maos import permissoes  # import tardio: maos não depende da ponte
        permitidas += [r.caminho for r in permissoes.raizes(cfg)]
    except Exception as e:  # noqa: BLE001 - sem a lista, fica só a pasta do OpenCode
        log.warning("Pastas permitidas indisponíveis: %s", type(e).__name__)
    if any(alvo == p or alvo.is_relative_to(p) for p in permitidas):
        return True, "pasta de trabalho permitida"
    return False, "pasta de trabalho fora da OPENCODE_WORKDIR e de MAOS_PASTAS"


def _flag_auto(cfg: dict, workdir: Path) -> list[str]:
    usa, motivo = auto_permitido(cfg, workdir)
    if not usa:
        log.warning("OpenCode sem --auto (%s): valem as regras do opencode.json; um 'ask' pode deixar a execução "
                    "esperando.", motivo)
    return ["--auto"] if usa else []


def _popen_kwargs(workdir: Path) -> dict:
    kw = {
        "cwd": str(workdir),
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.STDOUT,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "bufsize": 1,
    }
    if config.IS_WINDOWS:
        kw["creationflags"] = subprocess.CREATE_NO_WINDOW
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 0  # SW_HIDE
        kw["startupinfo"] = si
    return kw


def start_run(cfg: dict, payload: dict) -> dict:
    payload = payload or {}
    vp = cfg["obsidian_vault_path"]
    title = re.sub(r"\s+", " ", str(payload.get("title") or "")).strip()[:120]
    if not title:
        raise ValueError("Informe o título do projeto.")
    agent = str(payload.get("agent") or cfg.get("opencode_default_agent") or "gerente").strip()
    agent = AGENT_ALIASES.get(agent, agent)
    validos = _agentes_validos(cfg)
    if agent not in validos:
        raise ValueError(f"Agente inválido. Use um destes: {', '.join(validos)}.")
    spec_md = str(payload.get("spec_markdown") or "").strip()
    if not spec_md:
        raise ValueError("O SPEC está vazio.")
    if len(spec_md) > MAX_SPEC_CHARS:
        raise ValueError("SPEC grande demais (máx. 200.000 caracteres).")
    pedido = str(payload.get("workdir") or "").strip()
    workdir = Path(pedido).expanduser() if pedido else oc_paths.pasta_trabalho(cfg)
    if not workdir.is_dir():
        raise ValueError(f"Diretório de trabalho não encontrado: {workdir}")
    cli = oc_paths.achar_cli(cfg)
    if not cli:
        raise ValueError("Não achei o OpenCode neste PC. Instale o OpenCode Desktop ou ajuste OPENCODE_CLI_PATH no .env.")

    sources = []
    for rel in payload.get("source_notes") or []:
        try:
            target = vault.resolve_note_path(vp, str(rel))
            if target.is_file():
                sources.append(vault.rel_of(vp, target))
        except ValueError:
            continue

    rel_spec = vault.create_note(vp, SPEC_FOLDER, title, _build_spec_note(title, agent, spec_md, sources),
                                 slug_suffix="spec")
    spec_abs = vault.resolve_note_path(vp, rel_spec)
    # Projeto do Modal também vira um chat kind='opencode' (aparece na sidebar e pode ser continuado).
    chat = chat_store.create_chat(title, kind="opencode", opencode_agent=agent)
    chat_store.add_message(
        chat["id"], "user",
        f"**Executar SPEC:** {title}\n\nAgente: `{agent}` · SPEC: {vault.wikilink(rel_spec)}",
        mode="opencode",
    )
    import verificacao  # import tardio: verificacao usa maos/, que não depende da ponte
    criterios = verificacao.extrair_criterios(spec_md)
    run_id = chat_store.create_opencode_run({
        "title": title, "agent": agent, "spec_path": rel_spec, "status": "starting", "started_at": _now_ms(),
        "chat_id": chat["id"], "workdir": str(workdir.resolve()), "verificar": 1 if criterios else 0,
        "tentativa": 0,
    })
    chat_store.update_chat(chat["id"], opencode_run_id=run_id)
    cmd = [
        str(cli), "run",
        "--agent", agent,
        "--title", f"{TITLE_PREFIX}{title}",
        "--file", str(spec_abs),
        *_flag_auto(cfg, workdir),
        _prompt_message(spec_abs, title, cfg),
    ]
    _spawn(cfg, run_id, cmd, workdir)
    log.info("OpenCode disparado: run=%s agente=%s spec=%s", run_id, agent, rel_spec)
    return {"ok": True, "run_id": run_id, "spec_path": rel_spec, "status": "starting", "status_code": 202,
            "chat": chat_store.get_chat(chat["id"])}


def _spawn(cfg: dict, run_id: str, cmd: list, workdir: Path) -> None:
    with _procs_lock:
        _procs[run_id] = None  # marca como vivo antes da thread subir (evita finalizar cedo demais)
    t = threading.Thread(target=_run_worker, args=(cfg, run_id, cmd, workdir), name=f"opencode-{run_id}", daemon=True)
    t.start()


def _run_worker(cfg: dict, run_id: str, cmd: list, workdir: Path) -> None:
    tail: collections.deque = collections.deque()
    tail_len = 0

    def push(line: str):
        nonlocal tail_len
        line = config.redact(line)
        tail.append(line)
        tail_len += len(line)
        while tail_len > OUTPUT_TAIL_CHARS and len(tail) > 1:
            tail_len -= len(tail.popleft())

    try:
        proc = subprocess.Popen(cmd, **_popen_kwargs(workdir))
    except OSError as e:
        chat_store.update_opencode_run(run_id, status="error", finished_at=_now_ms(), exit_code=-1,
                                       output_tail=f"Falha ao iniciar o OpenCode: {e}")
        log.error("Falha ao iniciar OpenCode (run=%s): %s", run_id, e)
        with _procs_lock:
            _procs.pop(run_id, None)
        _finalize_safely(cfg, run_id)
        return

    with _procs_lock:
        _procs[run_id] = proc
    chat_store.update_opencode_run(run_id, status="running")
    last_flush = 0.0
    try:
        for line in proc.stdout:
            push(line)
            now = time.monotonic()
            if now - last_flush > 2.0:
                last_flush = now
                chat_store.update_opencode_run(run_id, output_tail="".join(tail))
                _try_correlate(cfg, run_id)
        code = proc.wait()
    except Exception as e:  # leitura interrompida
        push(f"\n[Pegasus] Erro lendo saída do OpenCode: {e}\n")
        try:
            code = proc.wait(timeout=5)
        except Exception:
            code = -1
    finally:
        try:
            proc.stdout.close()
        except Exception:
            pass
        with _procs_lock:
            _procs.pop(run_id, None)

    reason = _stop_reasons.pop(run_id, None)
    if reason:
        push(("\n" if tail else "") + reason)
    if (chat_store.get_opencode_run(run_id) or {}).get("verificar"):
        _verificando.add(run_id)  # a tela continua "trabalhando" até a conferência terminar
    _try_correlate(cfg, run_id)
    chat_store.update_opencode_run(
        run_id,
        status="done" if code == 0 and not reason else "error",
        exit_code=code,
        finished_at=_now_ms(),
        output_tail="".join(tail),
    )
    log.info("OpenCode finalizado: run=%s exit=%s", run_id, code)
    _finalize_safely(cfg, run_id)
    _verificar_safely(cfg, run_id)


def _verificar_safely(cfg: dict, run_id: str) -> None:
    """Fase 4: ciclo de verificação (critérios de aceite) depois de uma execução de SPEC."""
    try:
        import verificacao
        verificacao.depois_da_execucao(cfg, run_id, devolver=devolver_para_corrigir)
    except Exception:
        log.exception("Falha na conferência automática (run=%s)", run_id)
    finally:
        _verificando.discard(run_id)


def devolver_para_corrigir(cfg: dict, run: dict, mensagem: str, tentativa: int) -> str:
    """Devolve ao OpenCode, na mesma sessão, com os erros exatos da conferência. Devolve o run_id novo."""
    import verificacao
    cli = oc_paths.achar_cli(cfg)
    if not cli:
        raise ValueError("Não achei o OpenCode neste PC. Ajuste OPENCODE_CLI_PATH no .env.")
    workdir = Path(run.get("workdir") or "")
    if not workdir.is_dir():
        raise ValueError("A pasta do projeto não existe mais.")
    chat_id = run.get("chat_id")
    session_id = run.get("session_id") or _try_correlate(cfg, run["id"])
    origem = run.get("origem_run_id") or run["id"]
    spec_path = run.get("spec_path") or (chat_store.get_opencode_run(origem) or {}).get("spec_path")
    if chat_id:
        chat_store.add_message(chat_id, "user", f"**Pegasus devolveu ao OpenCode** (devolução {tentativa} de "
                               f"{verificacao.MAX_DEVOLUCOES}):\n\n{mensagem}", mode="opencode")
    new_id = chat_store.create_opencode_run({
        "title": run.get("title"), "agent": run.get("agent"), "spec_path": None, "session_id": session_id,
        "status": "starting", "started_at": _now_ms(), "chat_id": chat_id, "workdir": str(workdir),
        "verificar": 1, "tentativa": tentativa, "origem_run_id": origem,
    })
    if chat_id:
        chat_store.update_chat(chat_id, opencode_run_id=new_id)
    cmd = [str(cli), "run"]
    if session_id:
        cmd += ["--session", session_id]
    else:  # sessão não encontrada: começa outra, com o SPEC anexado de novo
        cmd += ["--title", f"{TITLE_PREFIX}{run.get('title') or 'Correção'}"]
        if spec_path:
            try:
                cmd += ["--file", str(vault.resolve_note_path(cfg["obsidian_vault_path"], spec_path))]
            except ValueError:
                pass
    cmd += ["--agent", run.get("agent") or "gerente", *_flag_auto(cfg, Path(workdir))]
    cmd.append(" " + mensagem if mensagem.startswith("-") else mensagem)
    _spawn(cfg, new_id, cmd, workdir)
    log.info("OpenCode devolvido para correção: run=%s origem=%s tentativa=%s", new_id, origem, tentativa)
    return new_id


def _finalize_safely(cfg: dict, run_id: str) -> None:
    try:
        finalize_chat_run(cfg, run_id)
    except Exception:
        log.exception("Falha ao gravar a resposta do OpenCode no chat (run=%s)", run_id)


def _is_process_alive(run_id: str) -> bool:
    with _procs_lock:
        if run_id not in _procs:
            return False
        proc = _procs[run_id]
    return proc is None or proc.poll() is None


def _stop_run(run_id: str, reason: str) -> bool:
    """Encerra o CLI de uma execução parada; o worker grava o motivo como erro e finaliza o chat."""
    with _procs_lock:
        proc = _procs.get(run_id)
        if proc is None or proc.poll() is not None or run_id in _stop_reasons:
            return False
        _stop_reasons[run_id] = reason
    log.warning("OpenCode parado, encerrando o CLI (run=%s): %s", run_id, reason)
    try:
        if config.IS_WINDOWS:  # derruba a árvore: um .cmd/.exe pode ter filhos segurando a saída
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, timeout=10,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        if proc.poll() is None:
            proc.kill()
    except (OSError, subprocess.SubprocessError):
        pass
    return True


def _stop_if_stalled(run: dict, live) -> None:
    if live and live.get("stalled") and _is_process_alive(run["id"]):
        _stop_run(run["id"], SUSPENDED_MESSAGE)


# ======================================================================== leitura read-only do opencode.db

def _connect_ro(cfg: dict):
    path = oc_paths.achar_db(cfg)
    if not path:
        return None
    uri = f"file:{path.as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=2.0)
    conn.row_factory = sqlite3.Row
    return conn


def _rows(conn, sql: str, params=()) -> list:
    try:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    except sqlite3.Error as e:
        log.debug("Consulta opencode.db falhou: %s", e)
        return []


def _json(value):
    if isinstance(value, (dict, list)):
        return value
    if not value:
        return {}
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return {}


def _int(value):
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _suspended_at(s: dict):
    """Momento em que o OpenCode suspendeu a sessão, se ela segue suspensa (sem voltar a trabalhar nem terminar)."""
    sus = _int(s.get("time_suspended"))
    if sus is None:
        return None
    busy, idle = _int(s.get("time_busy")), _int(s.get("time_idle"))
    if (busy is not None and busy > sus) or (idle is not None and idle >= sus):
        return None
    return sus


def is_stalled(s: dict, now=None) -> bool:
    sus = _suspended_at(s)
    return sus is not None and ((now or _now_ms()) - sus) >= SUSPENDED_GRACE_MS


def session_state(s: dict, now=None) -> str:
    if _suspended_at(s) is not None:
        return "error" if is_stalled(s, now) else "working"
    busy, idle = _int(s.get("time_busy")), _int(s.get("time_idle"))
    outcome = s.get("idle_outcome")
    if busy is not None and (idle is None or busy > idle):
        return "working"
    if outcome in ("failed", "error"):
        return "error"
    if idle is not None or outcome == "succeeded":
        return "done"
    return "idle"


def _model_label(value) -> str:
    if not value:
        return ""
    data = _json(value) if isinstance(value, str) and value.strip().startswith("{") else value
    if isinstance(data, dict):
        return str(data.get("modelID") or data.get("model") or data.get("id") or data.get("name") or "")
    return str(value)


def _find_session_for_run(conn, run: dict):
    title = TITLE_PREFIX + (run.get("title") or "")
    started = _int(run.get("started_at")) or 0
    rows = _rows(conn,
                 "SELECT * FROM session_v2 WHERE parent_id IS NULL AND title = ? AND time_created >= ? "
                 "ORDER BY time_created ASC LIMIT 10",
                 (title, started - CORRELATION_SLACK_MS))
    if not rows:
        return None
    taken = {r.get("session_id") for r in chat_store.list_opencode_runs(200)
             if r.get("session_id") and r.get("id") != run.get("id")}
    for row in rows:
        if row.get("id") not in taken:
            return row
    return None


def _try_correlate(cfg: dict, run_id: str):
    run = chat_store.get_opencode_run(run_id)
    if not run or run.get("session_id"):
        return run.get("session_id") if run else None
    try:
        conn = _connect_ro(cfg)
    except sqlite3.Error:
        return None
    if conn is None:
        return None
    try:
        row = _find_session_for_run(conn, run)
    finally:
        conn.close()
    if row:
        chat_store.update_opencode_run(run_id, session_id=row["id"])
        return row["id"]
    return None


def _session_tree(conn, root_id: str, max_sessions: int = 60) -> list:
    root = _rows(conn, "SELECT * FROM session_v2 WHERE id = ?", (root_id,))
    if not root:
        return []
    sessions = [root[0]]
    frontier = [root_id]
    depth = 0
    while frontier and len(sessions) < max_sessions and depth < 4:
        marks = ",".join("?" * len(frontier))
        children = _rows(conn, f"SELECT * FROM session_v2 WHERE parent_id IN ({marks}) ORDER BY time_created ASC",
                         tuple(frontier))
        children = children[: max_sessions - len(sessions)]
        sessions.extend(children)
        frontier = [c["id"] for c in children]
        depth += 1
    return sessions


def _part_text(data: dict) -> str:
    return str(data.get("text") or data.get("content") or "").strip()


def _tool_info(data: dict) -> dict:
    state = data.get("state") if isinstance(data.get("state"), dict) else {}
    inp = state.get("input") if isinstance(state.get("input"), dict) else (data.get("input") if isinstance(data.get("input"), dict) else {})
    name = str(data.get("tool") or data.get("name") or "tool")
    status = str(state.get("status") or data.get("status") or "")
    detail = ""
    if name == "task":
        sub = inp.get("subagent_type") or inp.get("agent") or ""
        desc = inp.get("description") or ""
        detail = f"Subagente {sub}" + (f" ({desc})" if desc else "")
    else:
        detail = str(state.get("title") or inp.get("description") or inp.get("filePath") or inp.get("path")
                     or inp.get("command") or inp.get("pattern") or "")
    return {"name": name, "status": status, "detail": detail[:140]}


def _error_message(data: dict) -> str:
    err = data.get("error")
    if not err:
        return ""
    if isinstance(err, str):
        return err
    if isinstance(err, dict):
        inner = err.get("data") if isinstance(err.get("data"), dict) else {}
        msg = inner.get("message") or err.get("message") or err.get("name") or ""
        status = inner.get("statusCode") or err.get("statusCode")
        return f"{msg}" + (f" (HTTP {status})" if status else "") if msg else json.dumps(err, ensure_ascii=False)[:300]
    return str(err)[:300]


def _build_live(conn, root_id: str) -> dict:
    sessions = _session_tree(conn, root_id)
    if not sessions:
        return None
    now = _now_ms()
    root = sessions[0]
    ids = [s["id"] for s in sessions]
    marks = ",".join("?" * len(ids))
    by_id = {s["id"]: s for s in sessions}

    parts = _rows(conn,
                  f"SELECT session_id, type, data, time_created FROM session_part "
                  f"WHERE session_id IN ({marks}) AND type IN ('text', 'tool', 'reasoning') "
                  f"ORDER BY time_created DESC LIMIT 500", tuple(ids))
    errors = _rows(conn,
                   f"SELECT session_id, data FROM session_message WHERE session_id IN ({marks}) "
                   f"AND type = 'assistant' AND data LIKE '%\"error\"%' ORDER BY seq DESC LIMIT 60", tuple(ids))

    latest_text: dict = {}
    tools: dict = collections.defaultdict(list)
    timeline = []
    for p in parts:
        sid = p["session_id"]
        data = _json(p.get("data"))
        agent = by_id.get(sid, {}).get("agent") or "?"
        ts = _int(p.get("time_created"))
        if p["type"] == "text":
            text = _part_text(data)
            if text:
                latest_text.setdefault(sid, text)
                if len(timeline) < 40:
                    timeline.append({"ts": ts, "agent": agent, "type": "text", "label": text[:160]})
        elif p["type"] == "tool":
            info = _tool_info(data)
            if len(tools[sid]) < 8:
                tools[sid].append(info)
            if len(timeline) < 40:
                label = f"{info['name']} {info['detail']}".strip() + (f" · {info['status']}" if info["status"] else "")
                timeline.append({"ts": ts, "agent": agent,
                                 "type": "delegation" if info["name"] == "task" else "tool", "label": label})
    timeline.reverse()

    error_msgs: dict = {}
    for e in errors:
        msg = _error_message(_json(e.get("data")))
        if msg and e["session_id"] not in error_msgs:
            error_msgs[e["session_id"]] = msg

    states = {s["id"]: session_state(s, now) for s in sessions}
    stalled = [s["id"] for s in sessions if is_stalled(s, now)]
    for sid in stalled:
        error_msgs.setdefault(sid, SUSPENDED_MESSAGE)
    for sid, msg in error_msgs.items():
        if states.get(sid) == "done":
            states[sid] = "error"

    # agrupa por agente (sessão mais recente de cada um)
    grouped: dict = collections.OrderedDict()
    for s in sessions:
        grouped.setdefault(s.get("agent") or "?", []).append(s)
    agents = []
    order = AGENT_IDS + [a for a in grouped if a not in AGENT_IDS]
    for agent_id in order:
        group = grouped.get(agent_id)
        if not group:
            continue
        latest = max(group, key=lambda s: _int(s.get("time_created")) or 0)
        group_states = [states[s["id"]] for s in group]
        status = "working" if "working" in group_states else ("error" if "error" in group_states else states[latest["id"]])
        created = _int(latest.get("time_created")) or now
        end = now if status == "working" else (_int(latest.get("time_updated")) or now)
        meta = AGENT_META.get(agent_id, {"label": agent_id, "icon": "agent"})
        agent_tools = []
        for s in group:
            agent_tools.extend(tools.get(s["id"], []))
        agents.append({
            "id": agent_id,
            "label": meta.get("label", agent_id),
            "icon": meta.get("icon", "agent"),
            "status": status,
            "model": _model_label(latest.get("model")),
            "duration_sec": round(max(0, end - created) / 1000, 1),
            "latest_text": (latest_text.get(latest["id"]) or "")[:400],
            "tools": [{"name": t["name"], "status": t["status"]} for t in agent_tools[:6]],
            "sessions": len(group),
        })

    alerts = []
    for s in sessions:
        if states[s["id"]] == "working":
            busy = _int(s.get("time_busy")) or _int(s.get("time_created")) or now
            if now - busy > WORKING_ALERT_MS:
                mins = int((now - busy) / 60000)
                alerts.append({"level": "warn", "message":
                               f"{s.get('agent') or 'Sessão'} em working há {mins} min: possível fila 503 ou travamento do provedor."})
    for s in sessions:
        sus = _suspended_at(s)
        if sus is not None and s["id"] not in stalled:
            secs = int(max(0, now - sus) / 1000)
            alerts.append({"level": "warn", "message":
                           f"{s.get('agent') or 'Sessão'}: o modelo do OpenCode não respondeu e ele está tentando "
                           f"de novo (há {secs} s). Se não voltar em {SUSPENDED_GRACE_MS // 60000} min, "
                           "o Pegasus encerra e avisa."})
    for sid, msg in error_msgs.items():
        alerts.append({"level": "error", "message": f"{by_id.get(sid, {}).get('agent') or 'Sessão'}: {msg}"})
    children = len(sessions) - 1
    if children >= LOOP_ALERT_CHILDREN:
        alerts.append({"level": "warn", "message":
                       f"{children} subagentes criados nesta sessão: possível loop dev/revisor."})

    root_state = states[root["id"]]
    if root_state != "working" and any(st == "working" for st in states.values()):
        root_state = "working"
    if root_state == "done" and root["id"] in error_msgs:
        root_state = "error"

    return {
        "session_id": root["id"],
        "title": root.get("title") or "",
        "status": root_state,
        "stalled": root["id"] in stalled,
        "started_at": _int(root.get("time_created")),
        "updated_at": max((_int(s.get("time_updated")) or 0) for s in sessions) or None,
        "agents": agents,
        "timeline": timeline,
        "alerts": alerts,
        "totals": {
            "tokens_in": sum(_int(s.get("tokens_input")) or 0 for s in sessions),
            "tokens_out": sum(_int(s.get("tokens_output")) or 0 for s in sessions),
            "tokens_reasoning": sum(_int(s.get("tokens_reasoning")) or 0 for s in sessions),
            "cost": round(sum(float(s.get("cost") or 0) for s in sessions), 6),
            "working_count": sum(1 for st in states.values() if st == "working"),
            "subagents": children,
        },
    }


def _public_run(r: dict) -> dict:
    return {
        "run_id": r["id"],
        "title": r.get("title"),
        "agent": r.get("agent"),
        "spec_path": r.get("spec_path"),
        "session_id": r.get("session_id"),
        "status": r.get("status"),
        "started_at": r.get("started_at"),
        "finished_at": r.get("finished_at"),
        "exit_code": r.get("exit_code"),
        "summary_path": r.get("summary_path"),
    }


def _refresh_run(conn, run: dict, live_state=None) -> dict:
    """Atualiza status de runs que não pertencem a um processo vivo deste servidor."""
    status = run.get("status")
    if _is_process_alive(run["id"]):
        if live_state == "working" and status != "working":
            chat_store.update_opencode_run(run["id"], status="working")
            run["status"] = "working"
        return run
    if status in ("starting", "running", "working"):
        if live_state in ("done", "error"):
            chat_store.update_opencode_run(run["id"], status=live_state, finished_at=run.get("finished_at") or _now_ms())
            run["status"] = live_state
        elif live_state is None and (_now_ms() - (_int(run.get("started_at")) or 0)) > 60 * 60 * 1000:
            chat_store.update_opencode_run(run["id"], status="unknown")
            run["status"] = "unknown"
    return run


def get_status(cfg: dict, run_id=None) -> dict:
    runs = chat_store.list_opencode_runs(20)
    target = None
    if run_id:
        target = chat_store.get_opencode_run(run_id)
        if not target:
            raise LookupError("Execução não encontrada.")
    elif runs:
        target = runs[0]

    live = None
    try:
        conn = _connect_ro(cfg)
    except sqlite3.Error as e:
        log.warning("opencode.db indisponível: %s", e)
        conn = None
    if conn is not None:
        try:
            if target and not target.get("session_id"):
                row = _find_session_for_run(conn, target)
                if row:
                    chat_store.update_opencode_run(target["id"], session_id=row["id"])
                    target["session_id"] = row["id"]
            if target and target.get("session_id"):
                live = _build_live(conn, target["session_id"])
                _stop_if_stalled(target, live)
            elif not target:
                latest = _rows(conn, "SELECT id FROM session_v2 WHERE parent_id IS NULL "
                                     "ORDER BY time_updated DESC LIMIT 1")
                if latest:
                    live = _build_live(conn, latest[0]["id"])
            if target:
                _refresh_run(conn, target, live["status"] if live else None)
        except sqlite3.Error as e:
            log.warning("Erro lendo opencode.db: %s", e)
        finally:
            conn.close()

    runs = chat_store.list_opencode_runs(20)
    if target and live is None and target.get("status") == "error" and target.get("output_tail"):
        live = {
            "session_id": None, "title": TITLE_PREFIX + (target.get("title") or ""), "status": "error",
            "agents": [], "timeline": [],
            "alerts": [{"level": "error", "message": target["output_tail"].strip()[-400:]}],
            "totals": {"tokens_in": 0, "tokens_out": 0, "working_count": 0},
        }
    return {"ok": True, "runs": [_public_run(r) for r in runs], "live": live}


# ======================================================================== resumo da entrega

def _final_texts(conn, root_id: str):
    sessions = _session_tree(conn, root_id)
    if not sessions:
        return None, [], {}
    root = sessions[0]
    final = _rows(conn, "SELECT data FROM session_part WHERE session_id = ? AND type = 'text' "
                        "ORDER BY time_created DESC LIMIT 20", (root["id"],))
    text = ""
    for row in final:
        text = _part_text(_json(row.get("data")))
        if text:
            break
    live = _build_live(conn, root_id) or {}
    return text, live.get("agents", []), live


def save_summary(cfg: dict, run_id: str) -> dict:
    if not run_id:
        raise ValueError("Informe o run_id.")
    run = chat_store.get_opencode_run(run_id)
    if not run:
        raise LookupError("Execução não encontrada.")
    vp = cfg["obsidian_vault_path"]
    final_text, agents, live = "", [], {}
    session_id = run.get("session_id") or _try_correlate(cfg, run_id)
    if session_id:
        conn = _connect_ro(cfg)
        if conn is not None:
            try:
                final_text, agents, live = _final_texts(conn, session_id)
            finally:
                conn.close()
    final_text = (final_text or "").strip()
    tail = (run.get("output_tail") or "").strip()
    if not final_text and not tail:
        raise ValueError("Ainda não há entrega para resumir: a sessão não produziu texto final.")

    status = (live or {}).get("status") or run.get("status") or "desconhecido"
    started, finished = _int(run.get("started_at")), _int(run.get("finished_at"))
    duration = f"{round(((finished or _now_ms()) - started) / 60000, 1)} min" if started else "—"
    totals = (live or {}).get("totals") or {}
    title = run.get("title") or "Projeto"

    lines = [f"# Entrega — {title}", "", "## Resumo Final", final_text or "_A sessão não registrou texto final; veja a saída do CLI abaixo._", ""]
    lines += ["## Execução",
              "| Campo | Valor |", "|---|---|",
              f"| Status | {status} |",
              f"| Agente inicial | {run.get('agent') or '—'} |",
              f"| Duração | {duration} |",
              f"| Tokens (entrada / saída) | {totals.get('tokens_in', 0)} / {totals.get('tokens_out', 0)} |",
              f"| Subagentes | {totals.get('subagents', 0)} |",
              f"| Código de saída do CLI | {run.get('exit_code') if run.get('exit_code') is not None else '—'} |",
              f"| Sessão OpenCode | `{session_id or '—'}` |", ""]
    if agents:
        lines.append("## Agentes Envolvidos")
        for a in agents:
            snippet = (a.get("latest_text") or "").replace("\n", " ")[:200]
            lines.append(f"- **{a.get('label')}** ({a.get('status')}, {a.get('model') or 'modelo n/d'})" + (f": {snippet}" if snippet else ""))
        lines.append("")
    alerts = (live or {}).get("alerts") or []
    if alerts:
        lines.append("## Alertas")
        lines += [f"- {a.get('message')}" for a in alerts]
        lines.append("")
    if not final_text and tail:
        lines += ["## Saída do CLI (final)", "```text", tail[-4000:].replace("```", "ʼʼʼ"), "```", ""]
    if run.get("spec_path"):
        lines += ["## SPEC de Origem", f"- {vault.wikilink(run['spec_path'])}"]
        try:
            spec_fm = vault.read_note(vp, run["spec_path"])["frontmatter"]
        except (ValueError, FileNotFoundError, OSError):
            spec_fm = {}
        origins = spec_fm.get("notas_origem") if isinstance(spec_fm.get("notas_origem"), list) else []
        for rel in vault.existing_note_paths(vp, origins):
            lines.append(f"- Nota de origem: {vault.wikilink(rel)}")
        lines.append("")

    fm = {
        "tipo": "entrega-opencode",
        "titulo": f"Entrega — {title}",
        "criado_em": vault.today(),
        "agente": run.get("agent") or "gerente",
        "status": "concluida" if status == "done" else str(status),
        "spec": run.get("spec_path") or "",
        "sessao": session_id or "",
    }
    content = vault.compose_note(fm, "\n".join(lines))
    rel = vault.create_note(vp, SPEC_FOLDER, title, content, slug_suffix="entrega")
    chat_store.update_opencode_run(run_id, summary_path=rel)
    return {"ok": True, "summary_path": rel}


# ======================================================================== chat contínuo (modo OpenCode)

_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07")


def _short_title(message: str) -> str:
    text = re.sub(r"\s+", " ", message).strip()
    if len(text) <= CHAT_TITLE_CHARS:
        return text or "Missão OpenCode"
    cut = text[:CHAT_TITLE_CHARS].rsplit(" ", 1)[0].rstrip(" ,.;:-")
    return (cut or text[:CHAT_TITLE_CHARS]) + "…"


def _clean_stdout(tail: str) -> str:
    """Saída do CLI sem códigos ANSI, como fallback quando o opencode.db não tem o texto final."""
    text = _ANSI_RE.sub("", tail or "").replace("\r\n", "\n").replace("\r", "\n")
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _turn_reply_text(conn, session_id: str, since_ms: int) -> str:
    """Texto completo do assistente na sessão raiz desde o início deste turno (última mensagem com texto)."""
    try:
        rows = conn.execute(
            "SELECT message_id, data FROM session_part "
            "WHERE session_id = ? AND type = 'text' AND time_created >= ? "
            "ORDER BY time_created ASC, ordinal ASC", (session_id, since_ms)).fetchall()
        has_msg_id = True
    except sqlite3.OperationalError:  # schema antigo sem message_id
        rows = conn.execute(
            "SELECT data FROM session_part WHERE session_id = ? AND type = 'text' "
            "AND time_created >= ? ORDER BY time_created ASC", (session_id, since_ms)).fetchall()
        has_msg_id = False
    texts = [(r["message_id"] if has_msg_id else None, _part_text(_json(r["data"]))) for r in rows]
    texts = [(mid, t) for mid, t in texts if t]
    if not texts:
        return ""
    last_mid = texts[-1][0]
    if has_msg_id and last_mid:
        return "\n\n".join(t for mid, t in texts if mid == last_mid).strip()
    return texts[-1][1].strip()


def _turn_state(conn, run: dict, session_id: str):
    """Estado da sessão relativo a ESTE turno (ignora o 'idle' antigo de turnos anteriores)."""
    rows = _rows(conn, "SELECT * FROM session_v2 WHERE id = ?", (session_id,))
    if not rows:
        return None
    row = rows[0]
    state = session_state(row)
    if state == "working":
        return "working"
    idle = _int(row.get("time_idle")) or _int(row.get("time_updated")) or 0
    return state if idle >= (_int(run.get("started_at")) or 0) else None


def finalize_chat_run(cfg: dict, run_id: str):
    """Grava a resposta completa do OpenCode como mensagem do assistente no chat vinculado (uma única vez)."""
    with _finalize_lock:
        run = chat_store.get_opencode_run(run_id)
        if not run or not run.get("chat_id") or run.get("reply_msg_id"):
            return None
        chat = chat_store.get_chat(run["chat_id"])
        if not chat:
            return None
        session_id = run.get("session_id") or _try_correlate(cfg, run_id)
        text = ""
        if session_id:
            try:
                conn = _connect_ro(cfg)
            except sqlite3.Error:
                conn = None
            if conn is not None:
                try:
                    text = _turn_reply_text(conn, session_id, _int(run.get("started_at")) or 0)
                except sqlite3.Error as e:
                    log.warning("Erro lendo resposta no opencode.db: %s", e)
                finally:
                    conn.close()
            chat_store.update_chat(chat["id"], opencode_session_id=session_id)
        if not text:
            text = _clean_stdout(run.get("output_tail") or "")
        if not text:
            text = "_O OpenCode terminou sem texto de resposta._"
        code = run.get("exit_code")
        if SUSPENDED_MESSAGE in text:
            detail = text.replace(SUSPENDED_MESSAGE, "").strip()
            text = f"> {SUSPENDED_MESSAGE}" + (f"\n\nÚltimas linhas do OpenCode:\n\n{detail}" if detail else "")
        elif run.get("status") == "error" or code not in (None, 0):
            text = f"> O OpenCode encerrou com erro (código {code if code is not None else 'n/d'}).\n\n{text}"
        msg = chat_store.add_message(chat["id"], "assistant", config.redact(text), mode="opencode",
                                     model=f"opencode/{run.get('agent') or CHAT_DEFAULT_AGENT}")
        chat_store.update_opencode_run(run_id, reply_msg_id=msg["id"])
        return msg


def _active_chat_run(chat_id: str):
    for r in chat_store.list_opencode_runs_for_chat(chat_id, 5):
        if r.get("status") in ("starting", "running", "working") and _is_process_alive(r["id"]):
            return r
    return None


def chat_turn(cfg: dict, payload: dict) -> dict:
    """Uma mensagem direta (sem SPEC) para o OpenCode, criando ou continuando a sessão do chat."""
    payload = payload or {}
    vp = cfg["obsidian_vault_path"]
    message = str(payload.get("message") or "").strip()
    if not message:
        raise ValueError("Escreva a mensagem para o OpenCode.")
    if len(message) > MAX_CHAT_CHARS:
        raise ValueError("Mensagem grande demais (máx. 20.000 caracteres).")
    agent = str(payload.get("agent") or "").strip() or CHAT_DEFAULT_AGENT
    agent = AGENT_ALIASES.get(agent, agent)
    validos = _agentes_validos(cfg)
    if agent not in validos:
        raise ValueError(f"Agente inválido. Use um destes: {', '.join(validos)}.")
    pinned = payload.get("pinned_notes") or []
    if not isinstance(pinned, list):
        raise ValueError("pinned_notes deve ser uma lista.")
    pedido = str(payload.get("workdir") or "").strip()
    workdir = Path(pedido).expanduser() if pedido else oc_paths.pasta_trabalho(cfg)
    if not workdir.is_dir():
        raise ValueError(f"Diretório de trabalho não encontrado: {workdir}")
    cli = oc_paths.achar_cli(cfg)
    if not cli:
        raise ValueError("Não achei o OpenCode neste PC. Instale o OpenCode Desktop ou ajuste OPENCODE_CLI_PATH no .env.")

    chat_id = str(payload.get("chat_id") or "").strip()
    if chat_id:
        chat = chat_store.get_chat(chat_id)
        if not chat:
            raise LookupError("Conversa não encontrada.")
        if chat.get("kind") != "opencode":
            raise ValueError("Esta conversa não é um projeto OpenCode.")
        if _active_chat_run(chat_id):
            raise ValueError("O OpenCode ainda está respondendo neste projeto. Aguarde a resposta para continuar.")
    else:
        chat = chat_store.create_chat(_short_title(message), kind="opencode", opencode_agent=agent)

    files = []
    for rel in pinned[:MAX_CHAT_FILES]:
        try:
            target = vault.resolve_note_path(vp, str(rel))
        except ValueError:
            continue
        if target.is_file():
            files.append(target)

    user_msg = chat_store.add_message(chat["id"], "user", message, mode="opencode")
    session_id = chat.get("opencode_session_id")
    if not session_id:  # turno anterior ainda sem correlação: tenta achar a sessão agora
        for r in chat_store.list_opencode_runs_for_chat(chat["id"], 5):
            session_id = r.get("session_id") or _try_correlate(cfg, r["id"])
            if session_id:
                break
    run_id = chat_store.create_opencode_run({
        "title": chat["title"], "agent": agent, "spec_path": None, "session_id": session_id,
        "status": "starting", "started_at": _now_ms(), "chat_id": chat["id"],
    })
    chat = chat_store.update_chat(chat["id"], opencode_agent=agent, opencode_run_id=run_id,
                                  **({"opencode_session_id": session_id} if session_id else {}))

    cmd = [str(cli), "run"]
    if session_id:
        cmd += ["--session", session_id]
    else:
        cmd += ["--title", f"{TITLE_PREFIX}{chat['title']}"]
    cmd += ["--agent", agent]
    for f in files:
        cmd += ["--file", str(f)]
    cmd += _flag_auto(cfg, workdir)
    # mensagem natural, sem embrulhar como SPEC; espaço inicial evita ser lida como flag
    # contexto do Vault vai DEPOIS da mensagem do usuário (mantém a pergunta como primeira linha)
    ctx = _vault_context(cfg)
    msg = message + ("\n\n" + ctx.rstrip() if ctx else "")
    cmd.append(" " + msg if msg.startswith("-") else msg)
    _spawn(cfg, run_id, cmd, workdir)
    log.info("OpenCode chat: run=%s chat=%s agente=%s sessao=%s", run_id, chat["id"], agent, session_id or "nova")
    return {"ok": True, "chat": chat, "user_message": user_msg, "run_id": run_id, "status": "working",
            "status_code": 202}


def get_chat_live(cfg: dict, chat_id: str) -> dict:
    """Estado ao vivo da última run do chat: working/done/error, prévia parcial, duração, tokens."""
    chat = chat_store.get_chat(chat_id)
    if not chat:
        raise LookupError("Conversa não encontrada.")
    runs = chat_store.list_opencode_runs_for_chat(chat_id, 1)
    if not runs:
        return {"ok": True, "chat_id": chat_id, "status": "idle", "run_id": None,
                "agent": chat.get("opencode_agent"), "reply_saved": True}
    run = runs[0]
    alive = _is_process_alive(run["id"])
    live, partial = None, ""
    try:
        conn = _connect_ro(cfg)
    except sqlite3.Error:
        conn = None
    if conn is not None:
        try:
            session_id = run.get("session_id")
            if not session_id:
                row = _find_session_for_run(conn, run)
                if row:
                    session_id = row["id"]
                    chat_store.update_opencode_run(run["id"], session_id=session_id)
                    chat_store.update_chat(chat_id, opencode_session_id=session_id)
                    run["session_id"] = session_id
            if session_id:
                live = _build_live(conn, session_id)
                _stop_if_stalled(run, live)
                partial = _turn_reply_text(conn, session_id, _int(run.get("started_at")) or 0)
                tail = run.get("output_tail") or ""
                if not alive and live and live.get("stalled") and not run.get("reply_msg_id") \
                        and SUSPENDED_MESSAGE not in tail:
                    # CLI de outra execução do servidor (já sem processo aqui): grava o motivo para o chat
                    tail = (tail.rstrip() + "\n" if tail.strip() else "") + SUSPENDED_MESSAGE
                    chat_store.update_opencode_run(run["id"], output_tail=tail)
                    run["output_tail"] = tail
                if not alive:
                    _refresh_run(conn, run, _turn_state(conn, run, session_id))
        except sqlite3.Error as e:
            log.warning("Erro lendo opencode.db: %s", e)
        finally:
            conn.close()

    status = run.get("status")
    if status in ("starting", "running", "working"):
        status = "working"
    if status != "working" and not run.get("reply_msg_id"):
        finalize_chat_run(cfg, run["id"])
        run = chat_store.get_opencode_run(run["id"]) or run
    conferindo = run["id"] in _verificando
    if conferindo:  # Fase 4: o OpenCode terminou e o Pegasus está conferindo os critérios de aceite
        status = "working"
        partial = partial or "O Pegasus está conferindo os critérios de aceite…"
    started = _int(run.get("started_at")) or _now_ms()
    end = _now_ms() if status == "working" else (_int(run.get("finished_at")) or _now_ms())
    totals = (live or {}).get("totals") or {}
    active = [a["label"] for a in (live or {}).get("agents", []) if a.get("status") == "working"]
    if not partial and status == "working":
        partial = _clean_stdout(run.get("output_tail") or "")
    return {
        "ok": True,
        "chat_id": chat_id,
        "run_id": run["id"],
        "status": status,
        "agent": run.get("agent"),
        "active_agents": active + (["Conferente do Pegasus"] if conferindo else []),
        "session_id": run.get("session_id"),
        "partial_text": config.redact(partial[-PARTIAL_TEXT_CHARS:]) if partial else "",
        "duration_sec": round(max(0, end - started) / 1000, 1),
        "tokens_in": totals.get("tokens_in", 0),
        "tokens_out": totals.get("tokens_out", 0),
        "alerts": (live or {}).get("alerts", [])[:4],
        "reply_saved": bool(run.get("reply_msg_id")),
        "reply_message_id": run.get("reply_msg_id"),
    }
