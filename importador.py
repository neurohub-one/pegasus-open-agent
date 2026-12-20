"""Pegasus — importador de conversas de outros chats (Fase 5): ChatGPT, Claude e Gemini.

Cada serviço permite exportar o histórico. O Pegasus lê o arquivo exportado (o `.zip` inteiro ou o `.json`
de dentro dele), mostra as conversas encontradas e, nas que o usuário escolher, grava uma nota por conversa
em `07-Conversas/<origem>/` no Vault. Opcionalmente, o modelo forte resume cada conversa e tira temas,
ideias e decisões, que ficam no topo da nota (e as ideias podem ir também para a Inbox, para avaliar).

Formatos lidos:

- **ChatGPT** (`conversations.json`): lista de conversas com `mapping` (árvore de mensagens); segue o ramo
  de `current_node` até a raiz, que é a conversa que a pessoa viu por último.
- **Claude** (`conversations.json`): lista de conversas com `chat_messages` (`sender` human/assistant).
- **Gemini** (Google Takeout, `MyActivity.json` de "Gemini Apps"): cada item é uma pergunta com a resposta
  em HTML; sem id de conversa, então as perguntas do mesmo dia viram uma conversa.

Regras: nada é gravado sem o usuário escolher; conversa já importada não é importada de novo (o id de
origem fica no frontmatter); a conversa só vai para modelos fortes (nível de privacidade forte).
"""
from __future__ import annotations

import datetime as _dt
import io
import json
import logging
import re
import secrets
import threading
import zipfile
from dataclasses import dataclass, field

import vault

log = logging.getLogger("pegasus.importador")

PASTA = vault.CONVERSAS_FOLDER  # "07-Conversas"
ORIGENS = ("chatgpt", "claude", "gemini")
NOMES = {"chatgpt": "ChatGPT", "claude": "Claude", "gemini": "Gemini", "pegasus": "Pegasus"}
MAX_ARQUIVO = 300 * 1024 * 1024
MAX_JSON = 200 * 1024 * 1024
MAX_MENSAGEM = 20_000
MAX_NOTA = 400_000
RESUMO_CHARS = 40_000  # texto da conversa mandado ao modelo para o resumo


class ImportErro(ValueError):
    pass


@dataclass
class Conversa:
    origem: str
    id: str
    titulo: str
    criada_em: str  # AAAA-MM-DD
    mensagens: list = field(default_factory=list)  # [(papel "usuario"/"ia", texto)]

    def resumo_curto(self) -> dict:
        return {"origem": self.origem, "id": self.id, "titulo": self.titulo, "criada_em": self.criada_em,
                "mensagens": len(self.mensagens)}


# ------------------------------------------------------------------ leitura dos arquivos exportados

def _data(valor) -> str:
    if valor in (None, ""):
        return ""
    try:
        if isinstance(valor, (int, float)):
            return _dt.datetime.fromtimestamp(float(valor)).strftime("%Y-%m-%d")
        d = _dt.datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
        return (d.astimezone() if d.tzinfo else d).strftime("%Y-%m-%d")  # data local, como o epoch acima
    except (ValueError, OSError, OverflowError):
        m = re.match(r"\d{4}-\d{2}-\d{2}", str(valor))
        return m.group(0) if m else ""


def _texto(v) -> str:
    return str(v or "").replace("\r", "").strip()[:MAX_MENSAGEM]


def _chatgpt(dados: list) -> list[Conversa]:
    out = []
    for c in dados:
        if not isinstance(c, dict) or not isinstance(c.get("mapping"), dict):
            continue
        mapa = c["mapping"]
        no = c.get("current_node") or next((k for k, v in mapa.items() if not (v or {}).get("children")), None)
        ramo, vistos = [], set()
        while no and no in mapa and no not in vistos:
            vistos.add(no)
            ramo.append(mapa[no])
            no = (mapa[no] or {}).get("parent")
        msgs = []
        for n in reversed(ramo):
            m = (n or {}).get("message") or {}
            papel = ((m.get("author") or {}).get("role") or "")
            if papel not in ("user", "assistant"):
                continue
            conteudo = m.get("content") or {}
            partes = [p if isinstance(p, str) else (p or {}).get("text", "") for p in conteudo.get("parts") or []]
            texto = _texto("\n".join(x for x in partes if x) or conteudo.get("text"))
            if texto:
                msgs.append(("usuario" if papel == "user" else "ia", texto))
        if msgs:
            out.append(Conversa("chatgpt", str(c.get("id") or c.get("conversation_id") or secrets.token_hex(6)),
                                _texto(c.get("title"))[:200] or "Conversa do ChatGPT", _data(c.get("create_time")), msgs))
    return out


def _claude(dados: list) -> list[Conversa]:
    out = []
    for c in dados:
        if not isinstance(c, dict) or not isinstance(c.get("chat_messages"), list):
            continue
        msgs = []
        for m in c["chat_messages"]:
            if not isinstance(m, dict):
                continue
            texto = m.get("text") or "\n".join(
                (b or {}).get("text", "") for b in m.get("content") or [] if (b or {}).get("type") == "text")
            texto = _texto(texto)
            if texto and m.get("sender") in ("human", "assistant"):
                msgs.append(("usuario" if m["sender"] == "human" else "ia", texto))
        if msgs:
            out.append(Conversa("claude", str(c.get("uuid") or secrets.token_hex(6)),
                                _texto(c.get("name"))[:200] or "Conversa do Claude", _data(c.get("created_at")), msgs))
    return out


def _gemini(dados: list) -> list[Conversa]:
    from research.leitor import html_para_texto
    por_dia: dict[str, Conversa] = {}
    for item in sorted((x for x in dados if isinstance(x, dict)), key=lambda x: str(x.get("time") or "")):
        if "gemini" not in str(item.get("header") or "").lower() and "bard" not in str(item.get("header") or "").lower():
            continue
        pergunta = re.sub(r"^(Prompted|Perguntou|Enviou o comando)\s*", "", _texto(item.get("title")), flags=re.I)
        resposta = "\n".join(html_para_texto((h or {}).get("html", ""))[1] for h in item.get("safeHtmlItem") or [])
        dia = _data(item.get("time")) or "sem-data"
        conv = por_dia.setdefault(dia, Conversa("gemini", f"gemini-{dia}", f"Gemini em {dia}", dia if dia != "sem-data" else ""))
        if pergunta:
            conv.mensagens.append(("usuario", pergunta))
        if resposta.strip():
            conv.mensagens.append(("ia", _texto(resposta)))
    return [c for c in por_dia.values() if c.mensagens]


def _json_do_arquivo(nome: str, dados: bytes) -> list:
    if len(dados) > MAX_ARQUIVO:
        raise ImportErro("Arquivo grande demais (máx. 300 MB).")
    if zipfile.is_zipfile(io.BytesIO(dados)):
        with zipfile.ZipFile(io.BytesIO(dados)) as z:
            candidatos = [i for i in z.infolist() if not i.is_dir() and
                          re.search(r"(^|/)(conversations|MyActivity|Minhaatividade|MinhaAtividade)\.json$", i.filename, re.I)]
            if not candidatos:
                raise ImportErro("Não achei conversations.json nem MyActivity.json dentro do .zip.")
            # Takeout: prefira o MyActivity da pasta do Gemini.
            candidatos.sort(key=lambda i: ("gemini" not in i.filename.lower(), i.filename))
            info = candidatos[0]
            if info.file_size > MAX_JSON:
                raise ImportErro("O JSON dentro do .zip é grande demais.")
            dados = z.read(info)
    try:
        valor = json.loads(dados.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError) as e:
        raise ImportErro("O arquivo não é um JSON válido de exportação.") from e
    if isinstance(valor, dict):  # alguns exportadores embrulham a lista
        valor = valor.get("conversations") or valor.get("items") or []
    if not isinstance(valor, list):
        raise ImportErro("Formato de exportação não reconhecido.")
    return valor


def detectar(dados: list) -> str:
    amostra = [x for x in dados[:20] if isinstance(x, dict)]
    if any("mapping" in x for x in amostra):
        return "chatgpt"
    if any("chat_messages" in x for x in amostra):
        return "claude"
    if any("safeHtmlItem" in x or "Gemini" in str(x.get("header", "")) for x in amostra):
        return "gemini"
    raise ImportErro("Não reconheci o formato. Use a exportação oficial do ChatGPT, do Claude ou do Gemini (Takeout).")


def ler(nome: str, dados: bytes) -> tuple[str, list[Conversa]]:
    lista = _json_do_arquivo(nome, dados)
    origem = detectar(lista)
    conversas = {"chatgpt": _chatgpt, "claude": _claude, "gemini": _gemini}[origem](lista)
    conversas.sort(key=lambda c: c.criada_em, reverse=True)
    return origem, conversas


# ------------------------------------------------------------------ o que já foi importado

def importadas(cfg: dict) -> set[str]:
    """Ids de origem já gravados (lidos do frontmatter das notas da pasta)."""
    vp = cfg["obsidian_vault_path"]
    return {f"{n['frontmatter'].get('origem')}:{n['frontmatter'].get('id_origem')}"
            for n in vault.list_notes(vp, [PASTA]) if n["frontmatter"].get("id_origem")}


# ------------------------------------------------------------------ resumo pelo modelo forte

SISTEMA = """Você organiza conversas antigas do usuário com outro assistente de IA. Leia a conversa e devolva APENAS \
um objeto JSON, sem cercas de código:
{"resumo": "2 a 4 frases sobre o que foi tratado",
 "temas": ["tema-curto"],
 "ideias": ["ideia ou projeto que o USUÁRIO trouxe, em uma frase"],
 "decisoes": ["decisão que o USUÁRIO tomou ou disse que ia tomar, em uma frase"]}
Regras: só o que está na conversa; nada de opinião sua. Ideias e decisões são do usuário, não sugestões do \
assistente que ele não adotou. Temas em minúsculas com hífen. No máximo 6 itens por lista. Português do Brasil."""


def _texto_conversa(c: Conversa, limite: int) -> str:
    linhas = [f"{'Usuário' if p == 'usuario' else 'Assistente'}: {t}" for p, t in c.mensagens]
    texto = "\n\n".join(linhas)
    if len(texto) <= limite:
        return texto
    metade = limite // 2  # começo e fim costumam ter o pedido e a conclusão
    return texto[:metade] + "\n\n[… trecho do meio omitido …]\n\n" + texto[-metade:]


def _chamar_modelo(cfg: dict, sistema: str, pedido: str) -> str:
    import providers
    chain = [n for n in providers.chat_chain(cfg) if n in providers.STRONG]
    if not chain:
        raise ImportErro("O resumo precisa de um modelo forte (Claude ou Gemini) configurado.")
    return providers.chat(cfg, system=sistema, messages=[{"role": "user", "content": pedido}], temperature=0,
                          reasoning="curto", role="rapido", chain=chain).text


def resumir(cfg: dict, c: Conversa, chamar=None) -> dict:
    bruto = (chamar or _chamar_modelo)(cfg, SISTEMA, _texto_conversa(c, RESUMO_CHARS))
    bruto = re.sub(r"^\s*```[a-z]*\s*|\s*```\s*$", "", bruto or "").strip()
    try:
        d = json.loads(bruto[bruto.find("{"): bruto.rfind("}") + 1])
    except ValueError as e:
        raise ImportErro("O modelo não devolveu JSON válido.") from e

    def lista(k, n=6, tam=300):
        return [str(x).strip()[:tam] for x in (d.get(k) or []) if isinstance(x, str) and x.strip()][:n]
    return {"resumo": str(d.get("resumo") or "").strip()[:1200], "temas": [vault.slugify(t, 40) for t in lista("temas")],
            "ideias": lista("ideias"), "decisoes": lista("decisoes")}


# ------------------------------------------------------------------ gravar no Vault

def nota(c: Conversa, extra: dict | None = None) -> str:
    fm = {"tipo": "conversa-importada", "titulo": c.titulo, "origem": c.origem, "id_origem": c.id,
          "criado_em": c.criada_em or vault.today(), "importado_em": vault.today(),
          "tags": ["conversa-importada", c.origem] + list((extra or {}).get("temas") or [])}
    nome = NOMES[c.origem]
    if c.origem == "pegasus":
        fm.update({"tipo": "conversa-guardada", "guardado_em": fm.pop("importado_em")})
        fm["tags"][0] = "conversa-guardada"
        intro = "Conversa do Pegasus guardada antes de ir para a lixeira"
    else:
        intro = f"Conversa importada do {nome}"
    partes = [f"# {c.titulo}", "", intro + (f", de {c.criada_em}" if c.criada_em else "") + "."]
    if extra:
        if extra.get("resumo"):
            partes += ["", "## Resumo", "", extra["resumo"]]
        for titulo, k in (("Temas", "temas"), ("Ideias", "ideias"), ("Decisões", "decisoes")):
            if extra.get(k):
                partes += ["", f"## {titulo}", ""] + [f"- {x}" for x in extra[k]]
        if extra.get("notas_ligadas"):
            partes += ["", "## Notas que a conversa criou ou mudou", ""] + \
                      [f"- [[{p[:-3] if p.endswith('.md') else p}]]" for p in extra["notas_ligadas"]]
    partes += ["", "## Conversa", ""]
    for papel, texto in c.mensagens:
        quem = "**Você:**" if papel == "usuario" else f"**{nome}:**"
        partes += [f"{quem} {texto}", ""]
    corpo = "\n".join(partes)
    if len(corpo) > MAX_NOTA:
        corpo = corpo[:MAX_NOTA].rstrip() + "\n\n…(conversa cortada: muito longa)\n"
    return vault.compose_note(fm, corpo)


def _nota_existente(cfg: dict, c: Conversa):
    """Nota já gravada desta mesma conversa (mesma origem e id), para regravar em vez de duplicar."""
    for n in vault.list_notes(cfg["obsidian_vault_path"], [PASTA]):
        fm = n["frontmatter"]
        if fm.get("origem") == c.origem and str(fm.get("id_origem")) == c.id:
            return vault._root(cfg["obsidian_vault_path"]) / n["path"]
    return None


def gravar(cfg: dict, c: Conversa, extra: dict | None = None, regravar: bool = False) -> str:
    vp = cfg["obsidian_vault_path"]
    pasta = vault._root(vp) / PASTA / c.origem
    pasta.mkdir(parents=True, exist_ok=True)
    alvo = _nota_existente(cfg, c) if regravar else None
    if alvo is None:
        base = f"{c.criada_em or vault.today()}-{vault.slugify(c.titulo, 50) or 'conversa'}"
        alvo = pasta / f"{base}.md"
        n = 2
        while alvo.exists():
            alvo = pasta / f"{base}-{n}.md"
            n += 1
    vault._atomic_write(alvo, nota(c, extra))
    return vault.rel_of(vp, alvo)


# ------------------------------------------------------------------ guardar uma conversa do Pegasus antes de apagar

def _notas_ligadas(mensagens: list) -> list[str]:
    """Notas do Vault que a conversa criou ou mudou (vêm das ações guardadas nas mensagens)."""
    vistas: list[str] = []
    for m in mensagens:
        for a in m.get("actions") or []:
            p = a.get("path") if isinstance(a, dict) else None
            if isinstance(p, str) and p.endswith(".md") and p not in vistas:
                vistas.append(p)
    return vistas[:50]


def conversa_do_pegasus(chat: dict, mensagens: list) -> Conversa:
    criada = _data(mensagens[0]["created_at"] / 1000) if mensagens and mensagens[0].get("created_at") else ""
    msgs = [("usuario" if m["role"] == "user" else "ia", _texto(m["content"]))
            for m in mensagens if m.get("role") in ("user", "assistant") and str(m.get("content") or "").strip()]
    return Conversa(origem="pegasus", id=chat["id"], titulo=chat.get("title") or "Conversa", criada_em=criada,
                    mensagens=msgs)


def guardar_conversa(cfg: dict, chat_id: str, resumir_com_ia: bool = True, ideias_na_inbox: bool = False,
                     chamar=None) -> dict:
    """Grava a conversa como nota em `07-Conversas/pegasus/` (resumo, temas, ideias, decisões e as notas
    ligadas), manda as ideias para a Inbox se pedido, recusa os pedidos de aprovação ainda pendentes e põe a
    conversa na lixeira. Sem modelo forte, grava sem resumo e avisa. Guardar de novo regrava a mesma nota."""
    import chat_store
    chat = chat_store.get_chat(chat_id, incluir_lixeira=True)
    if not chat:
        raise FileNotFoundError("Conversa não encontrada.")
    mensagens = chat_store.get_messages(chat_id)
    c = conversa_do_pegasus(chat, mensagens)
    avisos: list[str] = []
    extra: dict = {}
    if resumir_com_ia and c.mensagens:
        try:
            extra = resumir(cfg, c, chamar)
        except Exception as e:
            avisos.append(f"Guardei sem resumo: {getattr(e, 'message', None) or str(e)[:200]}")
            extra = {}
    ligadas = _notas_ligadas(mensagens)
    if ligadas:
        extra["notas_ligadas"] = ligadas
    rel = gravar(cfg, c, extra or None, regravar=True)
    ideias = 0
    if ideias_na_inbox:
        for ideia in extra.get("ideias") or []:
            vault.quick_save_inbox(cfg["obsidian_vault_path"], f"{ideia}\n\nVeio de [[{rel[:-3]}]].",
                                   source="conversa-guardada")
            ideias += 1
    recusados = _recusar_pendentes(chat_id)
    chat_store.mover_para_lixeira(chat_id)
    return {"nota": rel, "resumo": bool(extra.get("resumo")), "ideias_na_inbox": ideias,
            "pedidos_recusados": recusados, "notas_ligadas": ligadas, "avisos": avisos}


def _recusar_pendentes(chat_id: str) -> int:
    """Pedidos de aprovação da conversa que ainda esperam decisão: sem a conversa, ninguém os veria."""
    from maos import aprovacoes
    feitos = 0
    for a in aprovacoes.listar(chat_id=chat_id, status="pendente", limite=500):
        try:
            aprovacoes.recusar(a["id"])
            feitos += 1
        except aprovacoes.AprovacaoErro:
            pass  # decidido no meio do caminho
    return feitos


def apagar_conversa(chat_id: str) -> dict:
    """Põe a conversa na lixeira (sem guardar nota) e recusa os pedidos pendentes dela."""
    import chat_store
    if not chat_store.get_chat(chat_id):
        raise FileNotFoundError("Conversa não encontrada.")
    recusados = _recusar_pendentes(chat_id)
    chat_store.mover_para_lixeira(chat_id)
    return {"pedidos_recusados": recusados}


# ------------------------------------------------------------------ sessões de importação (em memória)

_sessoes: dict[str, dict] = {}
_lock = threading.Lock()


def abrir(cfg: dict, nome: str, dados: bytes) -> dict:
    """Lê o arquivo e guarda as conversas em memória até o usuário escolher. Devolve a prévia."""
    origem, conversas = ler(nome, dados)
    ja = importadas(cfg)
    sid = secrets.token_hex(6)
    with _lock:
        for velho in [k for k, v in _sessoes.items() if v["situacao"] != "rodando"][:-4]:
            _sessoes.pop(velho, None)  # guarda só as últimas
        _sessoes[sid] = {"conversas": conversas, "situacao": "escolhendo", "feito": 0, "total": 0, "texto": "",
                         "notas": [], "avisos": [], "erro": ""}
    return {"sessao": sid, "origem": origem,
            "conversas": [{**c.resumo_curto(), "ja_importada": f"{c.origem}:{c.id}" in ja} for c in conversas]}


def importar(cfg: dict, sid: str, ids: list[str], resumir_com_ia: bool = False, ideias_na_inbox: bool = False,
             chamar=None, em_segundo_plano: bool = True) -> dict:
    with _lock:
        s = _sessoes.get(sid)
        if not s:
            raise FileNotFoundError("Importação não encontrada. Envie o arquivo de novo.")
        if s["situacao"] == "rodando":
            raise ImportErro("Esta importação já está rodando.")
        escolhidas = [c for c in s["conversas"] if c.id in set(ids or [])]
        if not escolhidas:
            raise ImportErro("Escolha pelo menos uma conversa.")
        s.update({"situacao": "rodando", "feito": 0, "total": len(escolhidas), "texto": "Começando", "notas": [],
                  "avisos": [], "erro": ""})

    def rodar():
        ja = importadas(cfg)
        for i, c in enumerate(escolhidas, 1):
            with _lock:
                s.update({"feito": i - 1, "texto": f"Conversa {i} de {len(escolhidas)}: {c.titulo}"})
            if f"{c.origem}:{c.id}" in ja:
                s["avisos"].append(f"Já importada antes: {c.titulo}")
                continue
            extra = None
            if resumir_com_ia:
                try:
                    extra = resumir(cfg, c, chamar)
                except Exception as e:
                    s["avisos"].append(f"Sem resumo para “{c.titulo}”: {getattr(e, 'message', None) or str(e)[:200]}")
            try:
                rel = gravar(cfg, c, extra)
            except OSError as e:
                s["avisos"].append(f"Não consegui gravar “{c.titulo}”: {type(e).__name__}")
                continue
            s["notas"].append(rel)
            if extra and ideias_na_inbox:
                for ideia in extra.get("ideias") or []:
                    vault.quick_save_inbox(cfg["obsidian_vault_path"], f"{ideia}\n\nVeio de [[{rel[:-3]}]].",
                                           source=f"importado-{c.origem}")
        with _lock:
            s.update({"situacao": "pronto", "feito": len(escolhidas),
                      "texto": f"{len(s['notas'])} conversa(s) gravada(s) em {PASTA}"})

    def seguro():
        try:
            rodar()
        except Exception as e:
            log.warning("Importação falhou: %s", type(e).__name__)
            with _lock:
                s.update({"situacao": "erro", "erro": str(e)[:300]})
    if em_segundo_plano:
        threading.Thread(target=seguro, daemon=True, name=f"importar-{sid}").start()
    else:
        seguro()
    return andamento(sid)


def andamento(sid: str) -> dict:
    with _lock:
        s = _sessoes.get(sid)
        if not s:
            raise FileNotFoundError("Importação não encontrada.")
        return {k: (list(v) if isinstance(v, list) else v) for k, v in s.items() if k != "conversas"}
