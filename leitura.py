"""Pegasus — tratamento de leitura (Fase 5): transforma um livro, artigo, link ou anotação num RASCUNHO de
fonte da biblioteca (mapa + fichas), que o usuário revisa e aprova antes de entrar no acervo.

Passos (rodam uma vez por fonte, fora do dia a dia):

1. Guardar o original só no computador (`PEGASUS_DATA_DIR/conhecimento/originais`), nunca no Vault.
2. Ler o texto com o número de cada página (PDF) ou a seção (ePub) e dividir em capítulos: sumário do
   PDF, capítulos do ePub ou, sem sumário, blocos de páginas.
3. O modelo forte lê cada capítulo e devolve, em JSON: descrição, conceitos, palavras-chave, conceitos
   principais, sinais observáveis, perguntas de autoavaliação, limites e definições do autor.
4. O Python confere: toda citação precisa existir no texto do capítulo e na página indicada (o número da
   página vem do Python, não da IA). Citação que não confere sai do rascunho, com aviso.
5. O rascunho passa pelas regras do acervo (`conhecimento.normalizar`) e espera a aprovação.
"""
from __future__ import annotations

import json
import logging
import re
import secrets
import threading
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import conhecimento

log = logging.getLogger("pegasus.leitura")

EXTENSOES = (".pdf", ".epub", ".txt", ".md")
MAX_ORIGINAL = 100 * 1024 * 1024
MAX_TEXTO_ANOTACAO = 200_000
BLOCO_CHARS = 45_000        # texto por chamada ao modelo forte
PAGINAS_POR_BLOCO = 20      # sem sumário: capítulos artificiais de N páginas
MIN_CHARS_CAPITULO = 400    # capítulo menor que isso (folha de rosto, índice) é juntado ao próximo
# Paciência com o provedor: um livro inteiro passa da cota por minuto da camada gratuita.
ESPERAS_INSTAVEL = (30, 90, 180)  # s entre novas tentativas quando o provedor falha de passagem (504, 429)
ESPERA_COTA_MAX = 15 * 60          # espera total por trecho enquanto a cota por minuto ou a pausa seguram
_dormir = time.sleep               # trocado nos testes


class LeituraErro(ValueError):
    pass


class CotaDoDia(LeituraErro):
    """A cota do dia acabou: o tratamento para em vez de gerar fichas vazias."""


@dataclass
class Capitulo:
    numero: int
    titulo: str
    paginas: list = field(default_factory=list)  # [(rótulo da página, texto)]

    @property
    def texto(self) -> str:
        return "\n".join(t for _, t in self.paginas)

    @property
    def intervalo(self) -> str:
        if not self.paginas:
            return ""
        a, b = str(self.paginas[0][0]), str(self.paginas[-1][0])
        return a if a == b else f"{a}-{b}"


@dataclass
class Documento:
    titulo: str = ""
    autor: str = ""
    ano: str = ""
    capitulos: list = field(default_factory=list)
    com_paginas: bool = True  # PDF tem página; ePub e texto têm seção


# ------------------------------------------------------------------ 1. original só no computador

def _nome_seguro(nome: str) -> tuple[str, str]:
    base = Path(nome or "").name
    ext = Path(base).suffix.lower()
    if ext not in EXTENSOES:
        raise LeituraErro(f"Formato não suportado. Use {', '.join(EXTENSOES)}.")
    return conhecimento.vault.slugify(Path(base).stem, 60) or "fonte", ext


def guardar_original(nome: str, dados: bytes) -> str:
    if not dados:
        raise LeituraErro("Arquivo vazio.")
    if len(dados) > MAX_ORIGINAL:
        raise LeituraErro("Arquivo grande demais (máx. 100 MB).")
    stem, ext = _nome_seguro(nome)
    oid = f"{secrets.token_hex(4)}-{stem}{ext}"
    pasta = conhecimento.originais_dir()
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / oid).write_bytes(dados)
    return oid


def caminho_original(oid: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{8}-[a-z0-9\-]{1,60}\.(pdf|epub|txt|md)", oid or ""):
        raise LeituraErro("Arquivo inválido.")
    p = conhecimento.originais_dir() / oid
    if not p.is_file():
        raise FileNotFoundError("Arquivo não encontrado.")
    return p


# ------------------------------------------------------------------ 2. ler e dividir em capítulos

def _limpar(texto: str) -> str:
    texto = texto.replace("\u00ad", "").replace("\r", "")
    texto = re.sub(r"-\n(?=[a-zà-ú])", "", texto)  # hifenização de fim de linha
    texto = re.sub(r"[ \t]+", " ", texto)
    return re.sub(r"\n{3,}", "\n\n", texto).strip()


def ler_pdf(path: Path) -> Documento:
    import pymupdf
    try:
        doc = pymupdf.open(str(path))
    except Exception as e:
        raise LeituraErro("Não consegui abrir o PDF.") from e
    with doc:
        meta = doc.metadata or {}
        rotulos = []
        paginas = []
        for i, page in enumerate(doc):
            try:
                rotulo = page.get_label() or str(i + 1)
            except Exception:
                rotulo = str(i + 1)
            rotulos.append(rotulo)
            paginas.append((rotulo, _limpar(page.get_text("text") or "")))
        toc = [(lvl, t, p) for lvl, t, p, *_ in (doc.get_toc(simple=True) or [])]
    if not any(t for _, t in paginas):
        raise LeituraErro("O PDF não tem texto (talvez seja escaneado). Por ora, só PDFs com texto.")
    nivel = min((lvl for lvl, _, _ in toc), default=1)
    marcos = [(t.strip(), p - 1) for lvl, t, p in toc if lvl == nivel and 1 <= p <= len(paginas)]
    caps = []
    if len(marcos) >= 2:
        if marcos[0][1] > 0:
            marcos.insert(0, ("Início", 0))
        for j, (titulo, ini) in enumerate(marcos):
            fim = marcos[j + 1][1] if j + 1 < len(marcos) else len(paginas)
            if fim - ini > 2 * PAGINAS_POR_BLOCO:
                # Capítulo enorme (ex.: um diário inteiro numa seção só) viraria uma ficha só, rasa:
                # divide em partes de N páginas, cada uma com a própria ficha.
                for parte, k in enumerate(range(ini, fim, PAGINAS_POR_BLOCO), 1):
                    bloco = paginas[k:min(k + PAGINAS_POR_BLOCO, fim)]
                    caps.append(Capitulo(len(caps) + 1, f"{titulo[:180]} (parte {parte}, p. {bloco[0][0]} a "
                                                        f"{bloco[-1][0]})", bloco))
            elif fim > ini:
                caps.append(Capitulo(len(caps) + 1, titulo[:200], paginas[ini:fim]))
    else:
        for ini in range(0, len(paginas), PAGINAS_POR_BLOCO):
            bloco = paginas[ini:ini + PAGINAS_POR_BLOCO]
            caps.append(Capitulo(len(caps) + 1, f"Páginas {bloco[0][0]} a {bloco[-1][0]}", bloco))
    ano = re.search(r"(1[5-9]|20)\d\d", str(meta.get("creationDate") or ""))
    return Documento(titulo=str(meta.get("title") or "").strip(), autor=str(meta.get("author") or "").strip(),
                     ano=ano.group(0) if ano else "", capitulos=_juntar_pequenos(caps))


def ler_epub(path: Path) -> Documento:
    import ebooklib
    from ebooklib import epub

    from research.leitor import html_para_texto
    try:
        livro = epub.read_epub(str(path), options={"ignore_ncx": True})
    except Exception as e:
        raise LeituraErro("Não consegui abrir o ePub.") from e

    def meta(campo):
        v = livro.get_metadata("DC", campo)
        return str(v[0][0]).strip() if v else ""
    caps = []
    for item in livro.get_items_of_type(ebooklib.ITEM_DOCUMENT):
        titulo, texto = html_para_texto(item.get_content().decode("utf-8", errors="replace"))
        texto = _limpar(texto)
        if not texto:
            continue
        n = len(caps) + 1
        primeira = texto.split("\n", 1)[0].strip()
        titulo = (titulo or primeira or f"Seção {n}")[:200]
        # ePub não tem página fixa: a "página" é a seção (s. 3) e o parágrafo (s. 3.12).
        paragrafos = [p for p in re.split(r"\n\s*\n", texto) if p.strip()]
        caps.append(Capitulo(n, titulo, [(f"s. {n}.{k}", p) for k, p in enumerate(paragrafos, 1)]))
    if not caps:
        raise LeituraErro("O ePub não tem texto legível.")
    ano = re.search(r"(1[5-9]|20)\d\d", meta("date"))
    return Documento(titulo=meta("title"), autor=meta("creator"), ano=ano.group(0) if ano else "",
                     capitulos=_juntar_pequenos(caps), com_paginas=False)


def ler_texto(texto: str, titulo: str = "") -> Documento:
    """Anotações de leitura, artigo colado ou texto de um link. Divide pelos títulos Markdown (#, ##)."""
    texto = _limpar(texto or "")[:MAX_TEXTO_ANOTACAO]
    if not texto:
        raise LeituraErro("Texto vazio.")
    partes = re.split(r"(?m)^#{1,2}\s+(.+)$", texto)
    caps = []
    if len(partes) > 1:
        inicio = partes[0].strip()
        for j in range(1, len(partes), 2):
            corpo = partes[j + 1].strip() if j + 1 < len(partes) else ""
            if j == 1 and inicio:
                corpo = inicio + "\n\n" + corpo
            caps.append((partes[j].strip(), corpo))
    else:
        caps.append((titulo or "Texto", texto))
    out = []
    for t, corpo in caps:
        n = len(out) + 1
        paragrafos = [p for p in re.split(r"\n\s*\n", corpo) if p.strip()] or [corpo]
        out.append(Capitulo(n, t[:200], [(f"§{k}", p) for k, p in enumerate(paragrafos, 1)]))
    return Documento(titulo=titulo, capitulos=_juntar_pequenos(out), com_paginas=False)


def _juntar_pequenos(caps: list) -> list:
    out = []
    pendente = None
    for c in caps:
        if pendente:
            c.paginas = pendente.paginas + c.paginas
            pendente = None
        if len(c.texto) < MIN_CHARS_CAPITULO:
            pendente = c
            continue
        out.append(c)
    if pendente:
        if out:
            out[-1].paginas += pendente.paginas
        else:
            out.append(pendente)
    for i, c in enumerate(out, 1):
        c.numero = i
    return out


def ler_link(url: str) -> Documento:
    """Artigo ou página da web (endereço público; o mesmo leitor protegido da pesquisa)."""
    from research import leitor
    from research.seguranca import checar_url
    try:
        checar_url(url)
        pagina = leitor.ler_simples(url)
    except (leitor.LeituraErro, ValueError) as e:
        raise LeituraErro(f"Não consegui ler o link: {e}") from e
    return ler_texto(pagina.get("texto") or "", pagina.get("titulo") or "")


def ler_original(oid: str) -> Documento:
    p = caminho_original(oid)
    ext = p.suffix.lower()
    if ext == ".pdf":
        return ler_pdf(p)
    if ext == ".epub":
        return ler_epub(p)
    return ler_texto(p.read_text(encoding="utf-8", errors="replace"), p.stem)


def previa(doc: Documento) -> dict:
    """Ficha de origem sugerida, para o usuário confirmar (autor, ano, tipo, base)."""
    return {"titulo": doc.titulo, "autor": doc.autor, "ano": doc.ano, "com_paginas": doc.com_paginas,
            "capitulos": [{"numero": c.numero, "titulo": c.titulo, "paginas": c.intervalo,
                           "caracteres": len(c.texto)} for c in doc.capitulos]}


# ------------------------------------------------------------------ 3. o modelo forte lê cada capítulo

SISTEMA = """Você faz o tratamento de leitura de uma fonte para uma biblioteca pessoal curada. Leia o trecho e devolva \
APENAS um objeto JSON, sem cercas de código, neste formato:
{"descricao": "do que o capítulo trata, em uma frase",
 "conceitos": ["conceito-em-slug"],
 "palavras_chave": ["palavra"],
 "ideias": ["conceito principal do capítulo, em uma frase"],
 "sinais": ["sinal observável no comportamento de quem vive isso"],
 "perguntas": ["pergunta de autoavaliação"],
 "limites": ["quando a ideia não vale ou o que o autor não prova"],
 "definicoes": [{"conceito": "conceito-em-slug", "definicao": "o que ESTE autor diz do conceito, com suas palavras",
                 "citacao": "frase curta copiada LITERALMENTE do trecho (máx. 250 caracteres) ou vazio",
                 "posicao": "alinhada | amplia | diverge", "afastamento": "em que se afasta do sentido comum"}]}
Regras:
- O trecho vem com marcadores [[pág X]]. Não escreva números de página: o sistema acha a página pela citação.
- Citação só se for cópia exata de uma frase do trecho; nunca resuma dentro das aspas. No máximo 4 citações.
- "posicao" compara a definição do autor com o sentido comum (e com a definição padrão dada, se houver):
  alinhada (igual), amplia (acrescenta), diverge (contradiz; explique em "afastamento").
- Conceitos em slug curto, minúsculo, com hífen (ex.: "habito", "mentalidade-de-crescimento"). Reaproveite os
  conceitos já conhecidos quando forem o mesmo assunto.
- Máximo de 8 itens por lista. Português do Brasil. Nada de opinião sua: só o que o texto diz."""


def _bloco_texto(paginas: list) -> list[tuple[str, list]]:
    """Divide o capítulo em blocos que cabem numa chamada, com marcadores de página."""
    blocos, atual, tam = [], [], 0
    for rotulo, texto in paginas:
        if atual and tam + len(texto) > BLOCO_CHARS:
            blocos.append(atual)
            atual, tam = [], 0
        atual.append((rotulo, texto[:BLOCO_CHARS]))
        tam += len(texto)
    if atual:
        blocos.append(atual)
    return [("\n".join(f"[[pág {r}]]\n{t}" for r, t in b), b) for b in blocos]


def _json(texto: str) -> dict:
    texto = re.sub(r"^\s*```[a-z]*\s*|\s*```\s*$", "", texto or "").strip()
    try:
        dados = json.loads(texto[texto.find("{"): texto.rfind("}") + 1])
    except ValueError as e:
        raise LeituraErro("O modelo não devolveu JSON válido.") from e
    if not isinstance(dados, dict):
        raise LeituraErro("O modelo não devolveu um objeto JSON.")
    return dados


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").lower()
    s = re.sub(r"[“”«»\"']", "", s)
    return re.sub(r"\s+", " ", s).strip()


def achar_pagina(citacao: str, paginas: list) -> str | None:
    """Página onde a citação aparece LITERALMENTE (ignorando espaços, aspas e caixa). None = não confere."""
    alvo = _norm(citacao)
    if len(alvo) < 12:
        return None
    for rotulo, texto in paginas:
        if alvo in _norm(texto):
            return str(rotulo)
    for i in range(len(paginas) - 1):  # citação que atravessa a virada de página
        if alvo in _norm(paginas[i][1][-600:] + " " + paginas[i + 1][1][:600]):
            return str(paginas[i][0])
    return None


def _fundir(capitulo: dict, parte: dict) -> None:
    for k in ("conceitos", "palavras_chave", "ideias", "sinais", "perguntas", "limites"):
        for x in parte.get(k) or []:
            if isinstance(x, str) and x.strip() and x not in capitulo[k] and len(capitulo[k]) < 12:
                capitulo[k].append(x.strip())
    if not capitulo["descricao"] and isinstance(parte.get("descricao"), str):
        capitulo["descricao"] = parte["descricao"].strip()


def _espera_cota(cfg: dict) -> float | None:
    """Segundos até um modelo forte ter cota de novo; None se só volta amanhã (limite do dia)."""
    import cota
    import providers
    return cota.espera(cfg, [n for n in providers.chat_chain(cfg) if n in providers.STRONG])


def _chamar_paciente(cfg: dict, chamar, sistema: str, pedido: str, aviso=None) -> str:
    """Chama o modelo esperando a cota e repetindo falhas passageiras, em vez de pular o trecho."""
    instavel, esperado = 0, 0.0
    while True:
        try:
            return chamar(cfg, sistema, pedido)
        except Exception as e:
            if getattr(e, "code", "") == "cota_esgotada":
                seg = _espera_cota(cfg)
                if seg is None:
                    raise CotaDoDia("A cota do dia do modelo forte acabou no meio da leitura. O tratamento "
                                    "parou para não gerar fichas vazias: envie a fonte de novo quando a cota "
                                    "voltar.") from e
                if esperado >= ESPERA_COTA_MAX:
                    raise
                # Uma pausa longa (o provedor já avisou limite várias vezes) não pode prender a leitura
                # por uma hora: espera no máximo o que resta do orçamento do trecho.
                seg = min(max(float(seg), 5.0), max(ESPERA_COTA_MAX - esperado, 5.0))
                esperado += seg
            elif getattr(e, "retryable", False) and instavel < len(ESPERAS_INSTAVEL):
                seg = ESPERAS_INSTAVEL[instavel]
                instavel += 1
            else:
                raise
            if aviso:
                aviso(f"Esperando o provedor ({int(seg)} s)")
            _dormir(seg)


def tratar_capitulo(cfg: dict, cap: Capitulo, conhecidos: dict, chamar=None,
                    aviso=None) -> tuple[dict, list[str]]:
    """Lê um capítulo com o modelo forte. Devolve (capítulo do rascunho, avisos)."""
    chamar = chamar or _chamar_modelo
    saida = {"numero": cap.numero, "titulo": cap.titulo, "descricao": "", "paginas": cap.intervalo,
             "conceitos": [], "palavras_chave": [], "ideias": [], "sinais": [], "perguntas": [], "limites": [],
             "definicoes": []}
    avisos = []
    ref = "\n".join(f"- {c}: {d}" if d else f"- {c}" for c, d in list(conhecidos.items())[:60]) or "(nenhum ainda)"
    for texto, paginas in _bloco_texto(cap.paginas):
        pedido = (f"Conceitos já conhecidos na biblioteca (com a definição padrão, quando existe):\n{ref}\n\n"
                  f"Capítulo {cap.numero}: {cap.titulo}\n\n{texto}")
        try:
            parte = _json(_chamar_paciente(cfg, chamar, SISTEMA, pedido, aviso))
        except CotaDoDia:
            raise
        except Exception as e:  # um bloco ruim não derruba o livro: fica o aviso para revisar à mão
            msg = getattr(e, "message", None) or str(e) or type(e).__name__
            avisos.append(f"Capítulo {cap.numero}: não consegui ler um trecho ({msg[:200]}). Revise à mão.")
            continue
        _fundir(saida, parte)
        for d in parte.get("definicoes") or []:
            if not isinstance(d, dict) or not d.get("conceito") or not d.get("definicao"):
                continue
            citacao = str(d.get("citacao") or "").strip().strip("“”\"")[:conhecimento.CITACAO_MAX]
            pagina = ""
            if citacao:
                pagina = achar_pagina(citacao, paginas) or ""
                if not pagina:
                    avisos.append(f"Capítulo {cap.numero}: citação removida porque não foi achada no texto "
                                  f"(“{citacao[:80]}…”).")
                    citacao = ""
            posicao = d.get("posicao") if d.get("posicao") in conhecimento.POSICOES else "alinhada"
            afastamento = str(d.get("afastamento") or "").strip()
            if posicao == "diverge" and not afastamento:
                posicao = "amplia"
            saida["definicoes"].append({"conceito": str(d["conceito"]), "definicao": str(d["definicao"]).strip(),
                                        "citacao": citacao, "pagina": pagina, "posicao": posicao,
                                        "afastamento": afastamento})
    # Respeita o teto de citações por capítulo (direitos autorais): as primeiras ficam.
    total = 0
    for d in saida["definicoes"]:
        if total + len(d["citacao"]) > conhecimento.CITACOES_FICHA_MAX:
            d["citacao"], d["pagina"] = "", ""
        total += len(d["citacao"])
    saida["definicoes"] = saida["definicoes"][:conhecimento.ITENS_MAX]
    if not saida["descricao"]:
        saida["descricao"] = f"(revise) {cap.titulo}"
    return saida, avisos


def _chamar_modelo(cfg: dict, sistema: str, pedido: str) -> str:
    import providers  # import tardio: providers depende de config
    chain = [n for n in providers.chat_chain(cfg) if n in providers.STRONG]
    if not chain:
        raise LeituraErro("O tratamento de leitura precisa de um modelo forte (Claude ou Gemini) configurado.")
    r = providers.chat(cfg, system=sistema, messages=[{"role": "user", "content": pedido}], temperature=0,
                       reasoning="curto", role="especialista", chain=chain)
    return r.text


# ------------------------------------------------------------------ 4. tarefa em segundo plano

_tarefas: dict[str, dict] = {}
_lock = threading.Lock()


def _origem_ok(origem: dict) -> dict:
    origem = dict(origem or {})
    for k in ("titulo", "autor", "ano", "tipo", "base", "url"):
        origem[k] = str(origem.get(k) or "").strip()
    origem["tipo"] = origem["tipo"] or "livro"
    if origem["tipo"] not in conhecimento.TIPOS_FONTE:
        raise LeituraErro("Tipo de fonte inválido.")
    if origem["base"] not in conhecimento.BASES:
        raise LeituraErro("Escolha o nível de base: científica, mista, opinião (ou própria, para reflexão sua).")
    return origem


def tratar(cfg: dict, doc: Documento, origem: dict, chamar=None, progresso=None) -> dict:
    """Roda o tratamento inteiro e grava o rascunho. Devolve o rascunho (com os avisos)."""
    origem = _origem_ok(origem)
    conhecidos = {c["conceito"]: conhecimento.definicao_padrao(cfg, c["conceito"])
                  for c in conhecimento.conceitos(cfg)}
    capitulos, avisos = [], []
    for i, cap in enumerate(doc.capitulos, 1):
        if progresso:
            progresso(i - 1, len(doc.capitulos), f"Lendo o capítulo {i} de {len(doc.capitulos)}: {cap.titulo}")
        aviso = None
        if progresso:
            def aviso(texto, i=i, cap=cap):
                progresso(i - 1, len(doc.capitulos), f"Capítulo {i} de {len(doc.capitulos)}: {texto}")
        saida, av = tratar_capitulo(cfg, cap, conhecidos, chamar, aviso)
        capitulos.append(saida)
        avisos += av
        for d in saida["definicoes"]:
            conhecidos.setdefault(conhecimento.vault.slugify(d["conceito"], 60), "")
    if not doc.com_paginas and origem["tipo"] in ("livro", "artigo"):
        avisos.append("Este arquivo não tem páginas fixas: as citações usam a seção e o parágrafo (s. 3.12).")
    dados = {**origem, "titulo": origem["titulo"] or doc.titulo or "Sem título",
             "autor": origem["autor"] or doc.autor, "ano": origem["ano"] or doc.ano, "capitulos": capitulos,
             "origem": origem.get("arquivo") or origem.get("url") or "texto"}
    r = conhecimento.salvar_rascunho(dados)
    r["avisos"] = avisos
    if progresso:
        progresso(len(doc.capitulos), len(doc.capitulos), "Pronto para revisar")
    return r


def iniciar(cfg: dict, doc: Documento, origem: dict, chamar=None) -> str:
    """Começa o tratamento numa thread; a tela acompanha por `tarefa(tid)`."""
    _origem_ok(origem)  # erro de formulário aparece já, não no meio da tarefa
    tid = secrets.token_hex(6)
    estado = {"id": tid, "situacao": "rodando", "feito": 0, "total": len(doc.capitulos), "texto": "Começando",
              "rascunho": None, "avisos": [], "erro": "", "inicio": time.time()}
    with _lock:
        _tarefas[tid] = estado

    def progresso(feito, total, texto):
        with _lock:
            estado.update({"feito": feito, "total": total, "texto": texto})

    def rodar():
        try:
            r = tratar(cfg, doc, origem, chamar, progresso)
            with _lock:
                estado.update({"situacao": "pronto", "rascunho": r["id"], "avisos": r.get("avisos", []),
                               "erros": r.get("erros", [])})
        except Exception as e:
            log.warning("Tratamento de leitura falhou: %s", type(e).__name__)
            with _lock:
                estado.update({"situacao": "erro", "erro": getattr(e, "message", None) or str(e)[:300]})
    threading.Thread(target=rodar, daemon=True, name=f"leitura-{tid}").start()
    return tid


def tarefa(tid: str) -> dict:
    with _lock:
        t = _tarefas.get(tid)
        if not t:
            raise FileNotFoundError("Tratamento não encontrado.")
        return {k: v for k, v in t.items() if k != "inicio"}
