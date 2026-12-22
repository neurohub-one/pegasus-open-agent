"""Pegasus — curadoria dos agentes (Fase 4).

Cada agente e subagente ganha uma **ficha**: papel, modelo, instruções, ferramentas e permissões. A regra do
projeto: modelos fortes para quem decide e revisa (gerente, revisor, conferente); modelos baratos para quem busca
e resume (pesquisador, roteador, auxiliares da pesquisa). A ficha compara o que está configurado com o
recomendado e avisa quando não bate. O Pegasus não troca modelo de ninguém sozinho: só mostra.

Também guarda o desempenho de cada agente do OpenCode no ciclo de verificação (entregas aprovadas de primeira,
depois de devolução ou paradas), e os **especialistas salvos**: agentes que funcionaram bem e viram modelos para
reaproveitar. Um especialista salvo pode ser exportado para a pasta de agentes do OpenCode (só por clique da
pessoa) e aí passa a valer como agente nas execuções de SPEC.
"""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

import chat_store
import config
import vault

_lock = threading.Lock()

# Papéis: decide e revisa pedem modelo forte; busca e resume, barato; executa, qualquer um que dê conta.
PAPEIS = {"decide": "forte", "revisa": "forte", "executa": "qualquer", "busca": "barato", "resume": "barato",
          "regras": "nenhum"}  # Fase 2: "regras" = decisão feita pelo Python, sem modelo (o roteador)

FICHAS_OPENCODE = {
    "gerente": {"papel": "decide", "ferramentas": ["delegar a subagentes", "ler arquivos", "editar arquivos"],
                "permissoes": ["edita na pasta de trabalho", "comandos com confirmação"],
                "descricao": "Orquestra a entrega do SPEC e distribui o trabalho."},
    "estrategista": {"papel": "decide", "ferramentas": ["ler arquivos", "pesquisar"],
                     "permissoes": ["só leitura"], "descricao": "Estratégia e planejamento."},
    "copy": {"papel": "executa", "ferramentas": ["ler arquivos", "editar arquivos"],
             "permissoes": ["edita textos e roteiros na pasta de trabalho"],
             "descricao": "Textos, persuasão e roteiros de vídeo (o antigo agente Vídeo foi fundido aqui na Fase 2)."},
    "pesquisador": {"papel": "busca", "ferramentas": ["pesquisar na web", "ler arquivos"],
                    "permissoes": ["só leitura"], "descricao": "Busca fatos com fonte; não decide."},
    "dev": {"papel": "executa", "ferramentas": ["ler arquivos", "editar arquivos", "terminal"],
            "permissoes": ["edita código na pasta de trabalho", "comandos com confirmação"],
            "descricao": "Desenvolvimento."},
    "revisor": {"papel": "revisa", "ferramentas": ["ler arquivos", "terminal (testes)"],
                "permissoes": ["só leitura", "roda testes"], "descricao": "Revisão e qualidade."},
}

FICHAS_PEGASUS = [
    {"id": "orquestrador", "nome": "Orquestrador (conversa)", "papel": "decide", "chave": "claude_modelo_orquestrador",
     "descricao": "Conversa, decide, dá as notas da matriz e pede ações no computador.",
     "ferramentas": ["notas do Vault", "pesquisa na web", "arquivos e terminal (com aprovação)"],
     "permissoes": ["grava no Vault", "pede aprovação para escrever e rodar comando"]},
    {"id": "conferente", "nome": "Conferente e revisor", "papel": "revisa", "chave": "claude_modelo_especialista",
     "descricao": "Confere afirmações contra as fontes e julga os critérios [manual] dos SPECs.",
     "ferramentas": ["nenhuma"], "permissoes": ["só leitura"]},
    # Fase 2: a ficha antiga dizia que o roteador usava o Claude Haiku. Não usa: roteador.py decide raciocínio
    # curto ou longo (e a dica de pesquisa) com regras em Python, sem chamar modelo. O modelo rápido (Haiku) fica
    # com os resumos (importador de conversas) e é a reserva dos auxiliares da pesquisa.
    {"id": "roteador", "nome": "Roteador", "papel": "regras", "chave": None,
     "descricao": "Escolhe raciocínio curto ou longo e dá a dica de pesquisa com regras em Python (roteador.py), "
                  "sem chamar modelo e sem custo.",
     "ferramentas": ["nenhuma"], "permissoes": ["só lê a mensagem"]},
    {"id": "resumos", "nome": "Resumos (modelo rápido)", "papel": "resume", "chave": "claude_modelo_rapido",
     "descricao": "Resume conversas importadas de outros chats e é a reserva dos auxiliares da pesquisa.",
     "ferramentas": ["nenhuma"], "permissoes": ["só leitura"]},
    {"id": "auxiliar_pesquisa", "nome": "Auxiliares da pesquisa", "papel": "busca", "chave": "groq_chat_model",
     "descricao": "Leem páginas públicas e resumem com fonte (Hyper Research). Nunca recebem notas nem perfil.",
     "ferramentas": ["buscador (SearXNG)", "leitor de páginas"], "permissoes": ["só conteúdo público"]},
]

_FORTE_RE = re.compile(r"opus|sonnet|fable|gemini-[\d.]+-pro|\bpro\b|gpt-5(?!.*(mini|nano))|o3|o4(?!-mini)|deepseek-r", re.I)
_BARATO_RE = re.compile(r"haiku|flash|lite|mini|nano|groq|llama|qwen|gpt-oss|mistral|gemma|phi", re.I)


def classe_do_modelo(modelo: str | None) -> str:
    """forte, barato ou desconhecido, pelo nome do modelo."""
    m = str(modelo or "")
    if not m:
        return "desconhecido"
    if _BARATO_RE.search(m):
        return "barato"
    if _FORTE_RE.search(m):
        return "forte"
    return "desconhecido"


def _alertas(papel: str, modelo: str | None, configurado: bool = True) -> list[str]:
    out = []
    if not configurado:
        out.append("Arquivo do agente não encontrado na pasta de agentes do OpenCode.")
    recomendado = PAPEIS.get(papel, "qualquer")
    classe = classe_do_modelo(modelo)
    if not modelo and configurado:
        out.append("Sem modelo definido: usa o modelo padrão do OpenCode.")
    elif recomendado == "forte" and classe == "barato":
        out.append(f"Este agente {papel} e usa um modelo barato ({modelo}). Recomendado: modelo forte.")
    elif recomendado == "barato" and classe == "forte":
        out.append(f"Este agente só {papel} e usa um modelo forte ({modelo}). Um modelo barato basta e custa menos.")
    return out


# ------------------------------------------------------------------ arquivo do agente no OpenCode

def ler_arquivo_agente(agents_dir: str, agent_id: str) -> dict:
    """Lê `<agents_dir>/<id>.md` (formato do OpenCode): modelo, descrição, tools e permission do frontmatter."""
    path = Path(agents_dir or "") / f"{agent_id}.md"
    if not agents_dir or not path.is_file():
        return {"configurado": False}
    try:
        texto = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {"configurado": False}
    fm, body = vault.split_frontmatter(texto)
    blocos: dict[str, dict] = {}
    atual = None
    m = re.match(r"^---\s*\n(.*?)\n---", texto.lstrip("\ufeff"), re.S)
    for linha in (m.group(1).splitlines() if m else []):
        topo = re.match(r"^([A-Za-z_]+)\s*:\s*$", linha)
        if topo:
            atual = topo.group(1).lower()
            blocos[atual] = {}
            continue
        filho = re.match(r"^\s+([\w\-.*/ ]+?)\s*:\s*(.+?)\s*$", linha)
        if filho and atual in ("tools", "permission"):
            blocos[atual][filho.group(1)] = filho.group(2).strip("'\"")
        elif not linha.startswith(" "):
            atual = None
    return {
        "configurado": True,
        "modelo": str(fm.get("model") or fm.get("modelo") or "") or None,
        "descricao": str(fm.get("description") or fm.get("descricao") or "")[:300] or None,
        "ferramentas_arquivo": blocos.get("tools") or {},
        "permissoes_arquivo": blocos.get("permission") or {},
        "instrucoes": config.redact(body.strip())[:1500],
        "criado_pelo_pegasus": str(fm.get("criado_pelo") or "") == "pegasus",
    }


# ------------------------------------------------------------------ desempenho no ciclo de verificação

def desempenho() -> dict:
    """Por agente: entregas conferidas, aprovadas de primeira, aprovadas depois de devolução e paradas."""
    with chat_store._lock:
        conn = chat_store._connect()
        try:
            rows = conn.execute(
                "SELECT id, agent, tentativa, origem_run_id, verificacao_json FROM opencode_runs "
                "WHERE verificar = 1 AND verificacao_json IS NOT NULL").fetchall()
        finally:
            conn.close()
    por_origem: dict[str, dict] = {}
    for r in rows:
        try:
            dados = json.loads(r["verificacao_json"] or "{}")
        except ValueError:
            continue
        if "resumo" not in dados:
            continue
        origem = r["origem_run_id"] or r["id"]
        atual = por_origem.get(origem)
        tent = int(r["tentativa"] or 0)
        if atual is None or tent >= atual["tentativa"]:
            por_origem[origem] = {"agente": r["agent"], "tentativa": tent, "falhas": dados["resumo"].get("falhas", 0)}
    out: dict[str, dict] = {}
    for x in por_origem.values():
        d = out.setdefault(x["agente"] or "?", {"entregas": 0, "de_primeira": 0, "depois_de_devolver": 0, "paradas": 0})
        d["entregas"] += 1
        if x["falhas"]:
            d["paradas"] += 1
        elif x["tentativa"] == 0:
            d["de_primeira"] += 1
        else:
            d["depois_de_devolver"] += 1
    return out


# ------------------------------------------------------------------ especialistas salvos

def _arquivo_especialistas() -> Path:
    return config.DATA_DIR / "agentes" / "especialistas.json"


def listar_especialistas() -> list[dict]:
    try:
        dados = json.loads(_arquivo_especialistas().read_text(encoding="utf-8"))
        return [e for e in dados if isinstance(e, dict) and e.get("id")] if isinstance(dados, list) else []
    except (OSError, ValueError):
        return []


def _gravar_especialistas(itens: list[dict]) -> None:
    path = _arquivo_especialistas()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(itens, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _ids_fixos() -> set[str]:
    return set(FICHAS_OPENCODE)


def salvar_especialista(payload: dict) -> dict:
    nome = re.sub(r"\s+", " ", str(payload.get("nome") or "")).strip()[:60]
    if not nome:
        raise ValueError("Dê um nome ao especialista.")
    aid = vault.slugify(str(payload.get("id") or nome), 40)
    if not aid or aid in _ids_fixos():
        raise ValueError("Esse nome já é de um agente fixo. Escolha outro.")
    base = str(payload.get("base") or "dev")
    if base not in FICHAS_OPENCODE:
        raise ValueError("Agente base inválido.")
    papel = str(payload.get("papel") or FICHAS_OPENCODE[base]["papel"])
    if papel not in PAPEIS:
        raise ValueError("Papel inválido.")
    instrucoes = str(payload.get("instrucoes") or "").strip()
    if len(instrucoes) > 20_000:
        raise ValueError("Instruções longas demais (máx. 20.000 caracteres).")
    modelo = str(payload.get("modelo") or "").strip()[:120]
    if modelo and not re.fullmatch(r"[\w.\-/:]+", modelo):
        raise ValueError("Nome de modelo inválido.")
    item = {"id": aid, "nome": nome, "base": base, "papel": papel, "modelo": modelo,
            "descricao": str(payload.get("descricao") or "").strip()[:300], "instrucoes": config.redact(instrucoes),
            "criado_em": int(time.time() * 1000)}
    with _lock:
        itens = [e for e in listar_especialistas() if e["id"] != aid]
        itens.append(item)
        _gravar_especialistas(itens)
    return item


def apagar_especialista(aid: str) -> bool:
    with _lock:
        itens = listar_especialistas()
        novos = [e for e in itens if e["id"] != aid]
        if len(novos) == len(itens):
            return False
        _gravar_especialistas(novos)
    return True


def exportar_para_opencode(cfg: dict, aid: str) -> dict:
    """Grava `<pasta de agentes do OpenCode>/<id>.md`. Nunca sobrescreve um agente que não foi o Pegasus que criou."""
    esp = next((e for e in listar_especialistas() if e["id"] == aid), None)
    if esp is None:
        raise LookupError("Especialista não encontrado.")
    pasta = Path(str(cfg.get("opencode_agents_dir") or "")).expanduser()
    if not str(cfg.get("opencode_agents_dir") or "").strip() or not pasta.is_dir():
        raise ValueError("Pasta de agentes do OpenCode não encontrada. Ajuste OPENCODE_AGENTS_DIR no .env.")
    alvo = pasta / f"{esp['id']}.md"
    if alvo.exists() and not ler_arquivo_agente(str(pasta), esp["id"]).get("criado_pelo_pegasus"):
        raise ValueError(f"Já existe um agente {esp['id']} no OpenCode que não foi criado pelo Pegasus. Nada foi alterado.")
    fm = {"description": esp.get("descricao") or esp["nome"], "mode": "subagent", "criado_pelo": "pegasus"}
    if esp.get("modelo"):
        fm["model"] = esp["modelo"]
    corpo = esp.get("instrucoes") or f"Você é o especialista {esp['nome']}."
    alvo.write_text(vault.compose_note(fm, corpo), encoding="utf-8")
    return {"ok": True, "id": esp["id"]}


def ids_validos(cfg: dict) -> list[str]:
    """Agentes aceitos numa execução: os 6 fixos e os especialistas já exportados para o OpenCode."""
    extras = [e["id"] for e in listar_especialistas()
              if ler_arquivo_agente(str(cfg.get("opencode_agents_dir") or ""), e["id"]).get("criado_pelo_pegasus")]
    return list(FICHAS_OPENCODE) + extras


# ------------------------------------------------------------------ visão completa

def fichas(cfg: dict) -> dict:
    agents_dir = str(cfg.get("opencode_agents_dir") or "")
    perf = desempenho()
    import opencode_bridge  # import tardio: a ponte importa brain, que importa muita coisa
    opencode = []
    for meta in opencode_bridge.AGENTS:
        base = FICHAS_OPENCODE[meta["id"]]
        arq = ler_arquivo_agente(agents_dir, meta["id"])
        modelo = arq.get("modelo")
        opencode.append({
            "id": meta["id"], "nome": meta["label"], "onde": "opencode", "papel": base["papel"],
            "classe_recomendada": PAPEIS[base["papel"]], "modelo": modelo, "classe_atual": classe_do_modelo(modelo),
            "descricao": arq.get("descricao") or base["descricao"], "instrucoes": arq.get("instrucoes") or "",
            "ferramentas": base["ferramentas"], "permissoes": base["permissoes"],
            "ferramentas_arquivo": arq.get("ferramentas_arquivo") or {},
            "permissoes_arquivo": arq.get("permissoes_arquivo") or {},
            "configurado": arq.get("configurado", False),
            "alertas": _alertas(base["papel"], modelo, arq.get("configurado", False)),
            "desempenho": perf.get(meta["id"]),
        })
    pegasus = []
    for f in FICHAS_PEGASUS:
        item = {k: v for k, v in f.items() if k != "chave"}
        if not f["chave"]:  # regras em Python: não há modelo para comparar
            item.update({"onde": "pegasus", "modelo": None, "classe_recomendada": PAPEIS[f["papel"]],
                         "classe_atual": "nenhum", "configurado": True, "alertas": []})
            pegasus.append(item)
            continue
        modelo = cfg.get(f["chave"])
        if f["id"] == "orquestrador" and not cfg.get("anthropic_api_key") and cfg.get("gemini_api_key"):
            modelo = cfg.get("gemini_modelo")
        item.update({"onde": "pegasus", "modelo": modelo, "classe_recomendada": PAPEIS[f["papel"]],
                     "classe_atual": classe_do_modelo(modelo), "configurado": True,
                     "alertas": _alertas(f["papel"], modelo)})
        pegasus.append(item)
    especialistas = []
    for e in listar_especialistas():
        arq = ler_arquivo_agente(agents_dir, e["id"])
        especialistas.append({**e, "exportado": bool(arq.get("criado_pelo_pegasus")),
                              "classe_recomendada": PAPEIS.get(e.get("papel"), "qualquer"),
                              "classe_atual": classe_do_modelo(e.get("modelo")),
                              "alertas": [a for a in _alertas(e.get("papel", "executa"), e.get("modelo"))
                                          if not a.startswith("Sem modelo")],
                              "desempenho": perf.get(e["id"])})
    return {"ok": True, "pegasus": pegasus, "opencode": opencode, "especialistas": especialistas,
            "papeis": PAPEIS}
