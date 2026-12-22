"""Pegasus — importador do Notion para um cofre do Obsidian (Fase 5, só leitura no Notion).

Lê tudo o que a integração do Notion enxerga (API oficial) e grava Markdown num cofre SEPARADO do
Obsidian, com a mesma estrutura do Notion (pastas por página-mãe e por banco de dados).

O que vem:
- Páginas e linhas de bancos de dados, com as propriedades no frontmatter (YAML).
- Blocos: títulos, listas, tarefas, citações, avisos, código, tabelas, colunas, toggles, equações,
  blocos sincronizados, links e menções entre páginas (viram `[[wikilinks]]`).
- Imagens e arquivos hospedados no Notion: baixados na mesma passada em que o bloco é lido (o link do
  Notion vale 1 hora). Se o link vencer, o bloco é lido de novo para pegar um link novo. O que ainda
  falhar fica na lista de pendências (`.notion/pendencias.json`) e a nota fica marcada.
- Comentários abertos de páginas e de blocos. A API do Notion não devolve comentários já resolvidos;
  por isso cada comentário visto é guardado para sempre em `.notion/comentarios/` e continua aparecendo
  na nota mesmo depois de resolvido no Notion.

Regras: só o conector escreve nesse cofre; o cofre do Notion nunca pode ser o cofre das ideias do Pegasus;
a chave vem do `.env` (NOTION_API_TOKEN) e nunca é impressa, registrada nem gravada; as atualizações
seguintes só refazem as páginas editadas desde a última vez (`--tudo` refaz todas).

Uso: python scripts/notion_para_obsidian.py [--contar] [--simular] [--tudo] [--limite N]
                                            [--so ÁREA] [--pular ÁREA] [--sem-comentarios-blocos]
`--so` e `--pular` aceitam o título exato de uma página ou banco (sem diferenciar maiúsculas) ou o seu id/link
do Notion, e valem para tudo o que está dentro dele. Podem ser repetidos.
"""
from __future__ import annotations

import datetime as _dt
import json
import logging
import os
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import vault

log = logging.getLogger("pegasus.notion")

API = "https://api.notion.com/v1"
VERSAO_API = "2022-06-28"
PASTA_ESTADO = ".notion"
PASTA_ANEXOS = "Anexos"
PASTA_SOLTAS = "Soltas"
PAUSA_PADRAO = 0.4  # ~2,5 pedidos por segundo: abaixo do limite de 3 por segundo
MAX_ANEXO = 200 * 1024 * 1024
PROFUNDIDADE_MAX = 20
TIPOS_COM_COMENTARIO = {
    "paragraph", "heading_1", "heading_2", "heading_3", "bulleted_list_item", "numbered_list_item",
    "to_do", "toggle", "quote", "callout", "code", "image", "file", "pdf", "video", "table",
}


class NotionErro(RuntimeError):
    pass


def _limpar(texto: str, token: str = "") -> str:
    texto = str(texto)
    if token and len(token) >= 8:
        texto = texto.replace(token, "ntn_••••")
    return re.sub(r"(ntn|secret)_[A-Za-z0-9]{8,}", "ntn_••••", texto)


# ---------------------------------------------------------------------------------------------
# Cliente da API (só leitura, com fila de ritmo e espera quando o Notion pede)
# ---------------------------------------------------------------------------------------------
class Cliente:
    def __init__(self, token: str, pausa: float = PAUSA_PADRAO, dormir=time.sleep, abrir=None):
        if not token:
            raise NotionErro("NOTION_API_TOKEN vazio no .env")
        self._token = token
        self.pausa = pausa
        self._dormir = dormir
        self._abrir = abrir or urllib.request.urlopen
        self._ultimo = 0.0
        self.pedidos = 0

    def _ritmo(self):
        espera = self.pausa - (time.monotonic() - self._ultimo)
        if espera > 0:
            self._dormir(espera)
        self._ultimo = time.monotonic()

    def _pedir(self, metodo: str, caminho: str, corpo: dict | None = None, tentativas: int = 6):
        url = caminho if caminho.startswith("http") else API + caminho
        dados = json.dumps(corpo).encode() if corpo is not None else None
        for n in range(tentativas):
            self._ritmo()
            self.pedidos += 1
            req = urllib.request.Request(url, data=dados, method=metodo, headers={
                "Authorization": f"Bearer {self._token}", "Notion-Version": VERSAO_API,
                "Content-Type": "application/json", "User-Agent": "pegasus-notion-sync"})
            try:
                with self._abrir(req, timeout=60) as r:
                    return json.loads(r.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                if e.code == 429 or e.code >= 500:
                    espera = float(e.headers.get("Retry-After") or 0) if e.headers else 0
                    self._dormir(max(espera, 2 ** n))
                    continue
                raise NotionErro(f"Notion respondeu {e.code} em {metodo} {caminho.split('?')[0]}") from None
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                if n == tentativas - 1:
                    raise NotionErro(_limpar(f"Falha de rede: {e}", self._token)) from None
                self._dormir(2 ** n)
        raise NotionErro("O Notion continuou limitando os pedidos; tente de novo mais tarde")

    def _paginas(self, metodo, caminho, corpo=None):
        cursor = None
        while True:
            c = dict(corpo or {})
            url = caminho
            if cursor:
                if metodo == "GET":
                    url += ("&" if "?" in url else "?") + "start_cursor=" + urllib.parse.quote(cursor)
                else:
                    c["start_cursor"] = cursor
            r = self._pedir(metodo, url, c if metodo != "GET" else None)
            yield from r.get("results", [])
            if not r.get("has_more"):
                return
            cursor = r.get("next_cursor")

    def buscar(self):
        yield from self._paginas("POST", "/search", {"page_size": 100})

    def filhos(self, bloco_id: str):
        yield from self._paginas("GET", f"/blocks/{bloco_id}/children?page_size=100")

    def bloco(self, bloco_id: str) -> dict:
        return self._pedir("GET", f"/blocks/{bloco_id}")

    def comentarios(self, bloco_id: str):
        yield from self._paginas("GET", f"/comments?block_id={bloco_id}&page_size=100")

    def usuario(self, user_id: str) -> dict:
        return self._pedir("GET", f"/users/{user_id}")

    def baixar(self, url: str) -> bytes:
        """Link assinado do Notion/S3: sem o cabeçalho de autorização."""
        self._ritmo()
        req = urllib.request.Request(url, headers={"User-Agent": "pegasus-notion-sync"})
        with self._abrir(req, timeout=120) as r:
            dados = r.read(MAX_ANEXO + 1)
        if len(dados) > MAX_ANEXO:
            raise NotionErro("anexo grande demais")
        return dados


# ---------------------------------------------------------------------------------------------
# Utilidades de texto e caminho
# ---------------------------------------------------------------------------------------------
def nome_seguro(texto: str, limite: int = 80) -> str:
    texto = re.sub(r'[\\/:*?"<>|#^\[\]\r\n\t]+', " ", texto or "").strip(" .")
    texto = re.sub(r"\s+", " ", texto)
    return (texto[:limite].strip(" .")) or "Sem título"


def _id8(i: str) -> str:
    return (i or "").replace("-", "")[:8]


def _titulo_rt(itens) -> str:
    return "".join(x.get("plain_text", "") for x in (itens or []))


def titulo_do_objeto(o: dict) -> str:
    if o.get("object") == "database":
        return _titulo_rt(o.get("title")) or "Banco sem título"
    for p in (o.get("properties") or {}).values():
        if p.get("type") == "title":
            return _titulo_rt(p.get("title")) or "Sem título"
    return "Sem título"


def yaml_valor(v) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return json.dumps(v)
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(yaml_valor(x) for x in v) + "]"
    return json.dumps(str(v), ensure_ascii=False)


def _chave_yaml(nome: str) -> str:
    c = re.sub(r"[^\w\- ]+", "", nome, flags=re.UNICODE).strip().replace(" ", "_")
    return c or "propriedade"


def propriedade_valor(p: dict):
    """Valor simples de uma propriedade de banco (ou None quando não há)."""
    t = p.get("type")
    v = p.get(t)
    if t in ("title",):
        return None
    if t == "rich_text":
        return _titulo_rt(v) or None
    if t in ("select", "status"):
        return (v or {}).get("name")
    if t == "multi_select":
        return [x.get("name") for x in v or []] or None
    if t == "date":
        if not v:
            return None
        return v.get("start") if not v.get("end") else f"{v['start']} → {v['end']}"
    if t == "people":
        return [x.get("name") or x.get("id") for x in v or []] or None
    if t == "files":
        return [x.get("name") for x in v or []] or None
    if t == "relation":
        return [f"{{{{notion:{x['id']}}}}}" for x in v or []] or None
    if t == "formula":
        return propriedade_valor({"type": (v or {}).get("type"), (v or {}).get("type"): (v or {}).get((v or {}).get("type"))}) \
            if v else None
    if t == "rollup":
        if not v:
            return None
        if v.get("type") == "array":
            return [propriedade_valor(i) for i in v.get("array", []) if propriedade_valor(i) is not None] or None
        return propriedade_valor({"type": v.get("type"), v.get("type"): v.get(v.get("type"))})
    if t in ("created_by", "last_edited_by"):
        return (v or {}).get("name") or (v or {}).get("id")
    if t == "unique_id":
        return f"{(v or {}).get('prefix') or ''}{(v or {}).get('number')}"
    if t in ("number", "checkbox", "url", "email", "phone_number", "created_time", "last_edited_time", "string",
             "boolean"):
        return v
    return None


# ---------------------------------------------------------------------------------------------
# Texto rico e blocos → Markdown
# ---------------------------------------------------------------------------------------------
def rich_text_md(itens) -> str:
    saida = []
    for x in itens or []:
        tipo = x.get("type")
        if tipo == "equation":
            saida.append(f"${(x.get('equation') or {}).get('expression', '')}$")
            continue
        if tipo == "mention":
            m = x.get("mention") or {}
            mt = m.get("type")
            if mt == "page":
                saida.append(f"{{{{notion:{m['page']['id']}}}}}")
                continue
            if mt == "database":
                saida.append(f"{{{{notion:{m['database']['id']}}}}}")
                continue
            if mt == "date":
                d = m.get("date") or {}
                saida.append(d.get("start", "") + (f" → {d['end']}" if d.get("end") else ""))
                continue
            if mt == "user":
                saida.append("@" + (m["user"].get("name") or "usuário"))
                continue
        txt = x.get("plain_text", "")
        if not txt:
            continue
        a = x.get("annotations") or {}
        nu = len(txt) - len(txt.lstrip())
        nf = len(txt) - len(txt.rstrip())
        miolo = txt.strip()
        if not miolo:
            saida.append(txt)
            continue
        if a.get("code"):
            miolo = f"`{miolo}`"
        if a.get("bold"):
            miolo = f"**{miolo}**"
        if a.get("italic"):
            miolo = f"*{miolo}*"
        if a.get("strikethrough"):
            miolo = f"~~{miolo}~~"
        href = x.get("href")
        if href and tipo != "mention":
            miolo = f"[{miolo}]({href})"
        saida.append(txt[:nu] + miolo + (txt[len(txt) - nf:] if nf else ""))
    return "".join(saida)


def _nome_arquivo(url: str, fallback: str) -> str:
    base = os.path.basename(urllib.parse.unquote(urllib.parse.urlparse(url).path)) or fallback
    return nome_seguro(base, 100) or fallback


class Anexador:
    """Baixa anexos para a pasta Anexos/ do cofre, com nova leitura do bloco se o link vencer."""

    def __init__(self, cliente, raiz: Path, simular: bool):
        self.cliente, self.raiz, self.simular = cliente, raiz, simular
        self.pendencias: list[dict] = []
        self.baixados = 0

    def tratar(self, bloco: dict, pagina_id: str) -> str:
        tipo = bloco["type"]
        obj = bloco[tipo]
        legenda = rich_text_md(obj.get("caption"))
        if obj.get("type") == "external":
            url = obj["external"]["url"]
            return f"![{legenda}]({url})" if tipo == "image" else f"[{legenda or url}]({url})"
        url = (obj.get("file") or {}).get("url")
        nome = obj.get("name") or _nome_arquivo(url or "", f"{tipo}-{_id8(bloco['id'])}")
        rel = f"{PASTA_ANEXOS}/{_id8(pagina_id)}/{_id8(bloco['id'])}-{nome_seguro(nome, 100)}"
        if self.simular:
            return f"![[{rel}]]" if tipo == "image" else f"[[{rel}]]"
        destino = self.raiz / rel
        if destino.exists() and destino.stat().st_size > 0:
            return f"![[{rel}]]" if tipo == "image" else f"[[{rel}]]"
        dados, erro = None, ""
        for n in range(3):
            try:
                dados = self.cliente.baixar(url)
                break
            except (NotionErro, urllib.error.URLError, OSError) as e:
                erro = _limpar(e)
                if n < 2:
                    try:  # link vencido: lê o bloco de novo para pegar um novo
                        novo = self.cliente.bloco(bloco["id"])
                        url = (novo[tipo].get("file") or {}).get("url") or url
                    except NotionErro:
                        pass
        if dados is None:
            self.pendencias.append({"pagina": pagina_id, "bloco": bloco["id"], "tipo": tipo, "nome": nome,
                                    "erro": erro})
            return f"> [!warning] Anexo pendente: {nome} (não foi possível baixar do Notion)"
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(dados)
        self.baixados += 1
        marca = f"![[{rel}]]" if tipo == "image" else f"[[{rel}]]"
        return marca + (f"\n\n*{legenda}*" if legenda else "")


class Conversor:
    def __init__(self, cliente, anexador: Anexador, comentarios_blocos: bool = True):
        self.cliente = cliente
        self.anexador = anexador
        self.comentarios_blocos = comentarios_blocos
        self.comentarios: list[tuple[str, dict]] = []  # (trecho do bloco, comentário)

    def _coletar_comentarios(self, bloco: dict, texto_bloco: str):
        if not self.comentarios_blocos or bloco["type"] not in TIPOS_COM_COMENTARIO:
            return
        try:
            for c in self.cliente.comentarios(bloco["id"]):
                self.comentarios.append((re.sub(r"\s+", " ", texto_bloco).strip()[:90], c))
        except NotionErro:
            pass  # sem a permissão "Ler comentários" a nota sai sem eles; o relatório avisa

    def blocos(self, bloco_id: str, pagina_id: str, nivel: int = 0, indent: str = "") -> list[str]:
        if nivel > PROFUNDIDADE_MAX:
            return []
        linhas: list[str] = []
        n_num = 0
        for b in self.cliente.filhos(bloco_id):
            n_num = n_num + 1 if b.get("type") == "numbered_list_item" else 0
            linhas += self._um(b, pagina_id, nivel, indent, n_num)
        return linhas

    def _filhos(self, b, pagina_id, nivel, indent_filho) -> list[str]:
        if not b.get("has_children"):
            return []
        return self.blocos(b["id"], pagina_id, nivel + 1, indent_filho)

    def _um(self, b: dict, pagina_id: str, nivel: int, indent: str, n: int) -> list[str]:
        t = b["type"]
        o = b.get(t) or {}
        txt = rich_text_md(o.get("rich_text"))
        sai: list[str] = []
        if t == "paragraph":
            sai = [indent + txt, ""] if txt else [""]
            sai += self._filhos(b, pagina_id, nivel, indent + "    ")
        elif t in ("heading_1", "heading_2", "heading_3"):
            nivel_h = int(t[-1])
            if o.get("is_toggleable") and b.get("has_children"):
                sai = [f"{indent}{'#' * nivel_h} {txt}", ""] + self._filhos(b, pagina_id, nivel, indent)
            else:
                sai = [f"{indent}{'#' * nivel_h} {txt}", ""]
        elif t == "bulleted_list_item":
            sai = [f"{indent}- {txt}"] + self._filhos(b, pagina_id, nivel, indent + "    ")
        elif t == "numbered_list_item":
            sai = [f"{indent}{n}. {txt}"] + self._filhos(b, pagina_id, nivel, indent + "    ")
        elif t == "to_do":
            sai = [f"{indent}- [{'x' if o.get('checked') else ' '}] {txt}"] + \
                self._filhos(b, pagina_id, nivel, indent + "    ")
        elif t == "toggle":
            sai = [f"{indent}<details><summary>{txt}</summary>", ""] + \
                self._filhos(b, pagina_id, nivel, indent) + [f"{indent}</details>", ""]
        elif t == "quote":
            corpo = [f"{indent}> {txt}"] + [f"{indent}> {x}" if x else f"{indent}>" for x in
                                            self._filhos(b, pagina_id, nivel, "")]
            sai = corpo + [""]
        elif t == "callout":
            ic = (o.get("icon") or {}).get("emoji", "")
            sai = [f"{indent}> [!note] {ic}".rstrip(), f"{indent}> {txt}"] + \
                [f"{indent}> {x}" if x else f"{indent}>" for x in self._filhos(b, pagina_id, nivel, "")] + [""]
        elif t == "code":
            lang = o.get("language") or ""
            lang = "" if lang == "plain text" else lang
            codigo = _titulo_rt(o.get("rich_text"))
            sai = [f"{indent}```{lang}"] + [indent + x for x in codigo.split("\n")] + [f"{indent}```", ""]
        elif t == "divider":
            sai = [f"{indent}---", ""]
        elif t == "equation":
            sai = [f"{indent}$$", indent + o.get("expression", ""), f"{indent}$$", ""]
        elif t in ("image", "file", "pdf", "video", "audio"):
            sai = [indent + self.anexador.tratar(b, pagina_id), ""]
        elif t in ("bookmark", "embed", "link_preview"):
            url = o.get("url", "")
            sai = [f"{indent}[{rich_text_md(o.get('caption')) or url}]({url})", ""]
        elif t == "child_page":
            sai = [f"{indent}- {{{{notion:{b['id']}}}}}"]
        elif t == "child_database":
            sai = [f"{indent}- {{{{notion:{b['id']}}}}}"]
        elif t == "link_to_page":
            alvo = o.get(o.get("type", ""), "")
            sai = [f"{indent}{{{{notion:{alvo}}}}}", ""] if isinstance(alvo, str) and alvo else []
        elif t == "synced_block":
            origem = (o.get("synced_from") or {}).get("block_id")
            sai = self.blocos(origem or b["id"], pagina_id, nivel + 1, indent)
        elif t in ("column_list", "column"):
            sai = self._filhos(b, pagina_id, nivel, indent)
        elif t == "table":
            sai = self._tabela(b, o, indent)
        elif t in ("table_of_contents", "breadcrumb", "unsupported", "template"):
            sai = []
        else:
            sai = [f"{indent}<!-- bloco do Notion não suportado: {t} -->", ""]
        self._coletar_comentarios(b, txt or t)
        return sai

    def _tabela(self, b, o, indent) -> list[str]:
        linhas = []
        for r in self.cliente.filhos(b["id"]):
            cel = [rich_text_md(c).replace("|", "\\|").replace("\n", " ") for c in r["table_row"]["cells"]]
            linhas.append(cel)
        if not linhas:
            return []
        largura = max(len(x) for x in linhas)
        linhas = [x + [""] * (largura - len(x)) for x in linhas]
        if not o.get("has_column_header"):
            linhas.insert(0, [""] * largura)
        saida = [indent + "| " + " | ".join(linhas[0]) + " |", indent + "|" + "---|" * largura]
        saida += [indent + "| " + " | ".join(x) + " |" for x in linhas[1:]]
        return saida + [""]


# ---------------------------------------------------------------------------------------------
# Sincronização
# ---------------------------------------------------------------------------------------------
def _normalizar(texto) -> str:
    return unicodedata.normalize("NFC", str(texto)).strip().casefold()


def _mmss(segundos: float) -> str:
    m, seg = divmod(int(segundos), 60)
    h, m = divmod(m, 60)
    return f"{h}h{m:02d}min" if h else f"{m}min{seg:02d}s"


def _agora() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _ler_json(p: Path, padrao):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return padrao


def _gravar(p: Path, texto: str):
    """Estado da sincronização (JSON em PASTA_ESTADO): só o Pegasus escreve. Atômico, com novas tentativas
    quando o OneDrive/Obsidian seguram o arquivo no Windows (vault.escrever_atomico)."""
    vault.escrever_atomico(p, texto)


class Sincronizador:
    def __init__(self, cliente, cofre: Path, vault_pegasus: str = "", simular: bool = False, tudo: bool = False,
                 limite: int = 0, comentarios_blocos: bool = True, aviso=print, so=(), pular=(),
                 contar: bool = False):
        self.cliente = cliente
        self.so = [t for t in (so or ()) if str(t).strip()]
        self.pular = [t for t in (pular or ()) if str(t).strip()]
        self.contar = contar
        self.raiz = Path(cofre).expanduser().resolve()
        self.simular, self.tudo, self.limite = simular, tudo, limite
        self.comentarios_blocos = comentarios_blocos
        self.aviso = aviso
        if vault_pegasus and Path(vault_pegasus).expanduser().resolve() == self.raiz:
            raise NotionErro("O cofre do Notion não pode ser o mesmo cofre das ideias do Pegasus")
        if self.raiz.exists() and not self.raiz.is_dir():
            raise NotionErro("NOTION_VAULT_PATH não é uma pasta")
        self.estado_dir = self.raiz / PASTA_ESTADO
        self.estado = _ler_json(self.estado_dir / "estado.json", {"paginas": {}})
        self.indice = _ler_json(self.estado_dir / "indice.json", {})  # id -> caminho relativo (sem .md)
        self.objetos: dict[str, dict] = {}
        self.anexador = Anexador(cliente, self.raiz, simular)
        self._nomes_usuarios: dict[str, str] = {}
        self.resumo = {"paginas": 0, "puladas": 0, "bancos": 0, "comentarios": 0, "erros": []}

    # --- caminhos ------------------------------------------------------------------------
    def _pasta_do_pai(self, o: dict, profundidade: int = 0) -> str:
        pai = o.get("parent") or {}
        tipo = pai.get("type")
        if tipo == "workspace":
            return ""
        pid = pai.get("page_id") or pai.get("database_id")
        if not pid and tipo == "block_id":  # banco dentro de coluna, aviso ou toggle: vale a página do bloco
            pid = self._pagina_do_bloco(pai.get("block_id", ""))
            pid = self._por_hex().get(pid.replace("-", "").lower(), pid)
        if pid and pid in self.objetos and profundidade < 30:
            return self._caminho(pid, profundidade + 1)
        return PASTA_SOLTAS

    def _caminho(self, oid: str, profundidade: int = 0) -> str:
        if oid in self.indice:
            return self.indice[oid]
        o = self.objetos[oid]
        pasta = self._pasta_do_pai(o, profundidade)
        nome = nome_seguro(titulo_do_objeto(o))
        rel = f"{pasta}/{nome}" if pasta else nome
        if rel.lower() in {u.lower() for u in self.indice.values()}:
            rel = f"{rel} ({_id8(oid)})"
        self.indice[oid] = rel
        return rel

    def _rel_nota(self, oid: str) -> str:
        """Nota de uma página: `Pasta/Título.md`; as filhas ficam em `Pasta/Título/`."""
        return self._caminho(oid) + ".md"

    def _wikilinks(self, texto: str) -> str:
        if "{{notion:" not in texto:
            return texto
        if not hasattr(self, "_por_id") or len(self._por_id) != len(self.objetos):
            self._por_id = {k.replace("-", ""): k for k in self.objetos}

        def troca(m):
            oid = self._por_id.get(m.group(1).replace("-", ""))
            if not oid:
                return "(página fora do acesso da integração)"
            rel = self._caminho(oid)
            nome = titulo_do_objeto(self.objetos[oid])
            return f"[[{rel}/_banco|{nome}]]" if self._eh_banco(oid) else f"[[{rel}|{nome}]]"
        return re.sub(r"\{\{notion:([0-9a-fA-F-]{32,36})\}\}", troca, texto)

    def _eh_banco(self, oid: str) -> bool:
        return self.objetos.get(oid, {}).get("object") == "database"

    # --- filtro por área ----------------------------------------------------------------
    def _ancestrais(self, oid: str) -> list[str]:
        """O próprio item e os seus pais visíveis, do item até o topo."""
        cadeia, atual = [], oid
        while atual in self.objetos and atual not in cadeia and len(cadeia) <= PROFUNDIDADE_MAX + 10:
            cadeia.append(atual)
            pai = self.objetos[atual].get("parent") or {}
            pid = pai.get("page_id") or pai.get("database_id")
            if not pid and pai.get("type") == "block_id":
                pid = self._pagina_do_bloco(pai.get("block_id", ""))
            if not pid:
                break
            atual = pid if pid in self.objetos else self._por_hex().get(pid.replace("-", ""), pid)
        return cadeia

    def _pagina_do_bloco(self, bloco_id: str) -> str:
        """Bancos dentro de colunas ou avisos têm um bloco como pai: sobe até a página (com cache)."""
        cache = self.__dict__.setdefault("_pais_de_bloco", {})
        if bloco_id in cache:
            return cache[bloco_id]
        achado, atual = "", bloco_id
        for _ in range(PROFUNDIDADE_MAX):
            try:
                pai = (self.cliente.bloco(atual) or {}).get("parent") or {}
            except NotionErro:
                break
            if pai.get("type") == "block_id":
                atual = pai.get("block_id", "")
                continue
            achado = pai.get("page_id") or pai.get("database_id") or ""
            break
        cache[bloco_id] = achado
        return achado

    def _por_hex(self) -> dict:
        if not hasattr(self, "_hex") or len(self._hex) != len(self.objetos):
            self._hex = {k.replace("-", "").lower(): k for k in self.objetos}
        return self._hex

    def _alvos(self, termos: list[str]) -> set[str]:
        """Ids dos itens cujo título ou id bate com algum termo. Avisa quando um termo não bate com nada."""
        achados: set[str] = set()
        for termo in termos:
            t = _normalizar(termo)
            hexes = re.findall(r"[0-9a-f]{32}", str(termo).replace("-", "").lower())
            ids = {self._por_hex()[h] for h in hexes[-1:] if h in self._por_hex()}
            ids |= {oid for oid, o in self.objetos.items() if _normalizar(titulo_do_objeto(o)) == t}
            if not ids:
                self.aviso(f"Aviso: nada com o título ou id \"{termo}\" na lista do Notion.")
            achados |= ids
        return achados

    def _no_escopo(self, oid: str, so: set[str], pular: set[str]) -> bool:
        if not self.so and not self.pular:
            return True
        cadeia = set(self._ancestrais(oid))
        if self.so and not (cadeia & so):
            return False
        return not (cadeia & pular)

    def _area(self, oid: str) -> str:
        cadeia = self._ancestrais(oid)
        topo = self.objetos[cadeia[-1]]
        nome = titulo_do_objeto(topo)
        if (topo.get("parent") or {}).get("type") != "workspace":
            return f"{nome} (pai fora do acesso)"
        return nome

    def _contagem(self, escopo: list[str]) -> dict:
        areas: dict[str, dict] = {}
        for oid in escopo:
            a = areas.setdefault(self._area(oid), {"paginas": 0, "bancos": 0})
            a["bancos" if self._eh_banco(oid) else "paginas"] += 1
        return dict(sorted(areas.items(), key=lambda kv: -(kv[1]["paginas"] + kv[1]["bancos"])))

    # --- comentários -------------------------------------------------------------------
    def _autor(self, c: dict) -> str:
        uid = (c.get("created_by") or {}).get("id", "")
        if not uid:
            return "alguém"
        if uid not in self._nomes_usuarios:
            try:
                self._nomes_usuarios[uid] = self.cliente.usuario(uid).get("name") or "alguém"
            except NotionErro:
                self._nomes_usuarios[uid] = "alguém"
        return self._nomes_usuarios[uid]

    def _comentarios_da_pagina(self, pid: str, vistos: list[tuple[str, dict]]) -> str:
        arq = self.estado_dir / "comentarios" / f"{_id8(pid)}.json"
        guardados = _ler_json(arq, {})
        try:
            for c in self.cliente.comentarios(pid):
                vistos.append(("", c))
        except NotionErro:
            pass
        mudou = False
        for trecho, c in vistos:
            if c["id"] not in guardados:
                guardados[c["id"]] = {"autor": self._autor(c), "em": c.get("created_time", ""),
                                      "texto": rich_text_md(c.get("rich_text")), "trecho": trecho,
                                      "anexos": [a.get("file", {}).get("name", "") for a in c.get("attachments", [])
                                                 if isinstance(a, dict)] if c.get("attachments") else [],
                                      "discussao": c.get("discussion_id", ""), "visto_em": _agora()}
                mudou = True
        if mudou and not self.simular:
            _gravar(arq, json.dumps(guardados, ensure_ascii=False, indent=1))
        self.resumo["comentarios"] += len(guardados)
        if not guardados:
            return ""
        saida, atual = ["", "## Comentários do Notion", ""], None
        ids_abertos = {c["id"] for _, c in vistos}
        for cid, g in sorted(guardados.items(), key=lambda kv: (kv[1]["trecho"], kv[1]["em"])):
            if g["trecho"] != atual:
                atual = g["trecho"]
                saida.append(f"> No trecho: *{atual}*" if atual else "**Na página**")
                saida.append("")
            resolvido = "" if cid in ids_abertos else " *(resolvido ou removido no Notion)*"
            saida.append(f"- **{g['autor']}** ({g['em'][:10]}){resolvido}: {g['texto']}")
        return "\n".join(saida) + "\n"

    # --- notas ----------------------------------------------------------------------------
    def _frontmatter(self, o: dict, extra: dict) -> str:
        fm = {"notion_id": o["id"], "notion_url": o.get("url", ""), "titulo": titulo_do_objeto(o),
              "criado_em": o.get("created_time", ""), "editado_em": o.get("last_edited_time", ""),
              "sincronizado_em": _agora(), "origem": "notion"}
        if o.get("archived") or o.get("in_trash"):
            fm["arquivada"] = True
        fm.update(extra)
        return "---\n" + "\n".join(f"{k}: {yaml_valor(v)}" for k, v in fm.items()) + "\n---\n\n"

    def _nota_pagina(self, o: dict) -> str:
        pid = o["id"]
        props = {}
        for nome, p in (o.get("properties") or {}).items():
            v = propriedade_valor(p)
            if v is not None and v != [] and v != "":
                props[_chave_yaml(nome)] = v
        pai = o.get("parent") or {}
        extra = {}
        if pai.get("type") in ("database_id", "data_source_id"):
            extra["banco"] = self._wikilinks("{{notion:%s}}" % (pai.get("database_id") or ""))
        if "icon" in o and o["icon"] and o["icon"].get("type") == "emoji":
            extra["icone"] = o["icon"]["emoji"]
        extra.update({f"p_{k}": v for k, v in props.items()})
        conv = Conversor(self.cliente, self.anexador, self.comentarios_blocos)
        corpo = "\n".join(conv.blocos(pid, pid)).rstrip() + "\n"
        com = self._comentarios_da_pagina(pid, conv.comentarios)
        texto = self._frontmatter(o, extra) + f"# {titulo_do_objeto(o)}\n\n" + corpo + com
        # propriedades de relação e menções viram wikilinks no frontmatter e no corpo
        return self._wikilinks(texto)

    def _nota_banco(self, o: dict) -> str:
        filhos = sorted((k for k, v in self.objetos.items() if v.get("object") == "page"
                         and ((v.get("parent") or {}).get("database_id") == o["id"]
                              or (v.get("parent") or {}).get("database_id", "").replace("-", "") ==
                              o["id"].replace("-", ""))),
                        key=lambda k: titulo_do_objeto(self.objetos[k]).lower())
        esquema = [f"- **{n}**: {p.get('type')}" for n, p in (o.get("properties") or {}).items()]
        linhas = [f"# {titulo_do_objeto(o)}", "", "Banco de dados do Notion.", "", "## Propriedades", ""] + esquema + \
            ["", f"## Linhas ({len(filhos)})", ""] + [f"- {{{{notion:{k}}}}}" for k in filhos]
        return self._wikilinks(self._frontmatter(o, {"tipo": "banco"}) + "\n".join(linhas) + "\n")

    # --- execução -------------------------------------------------------------------------
    def rodar(self) -> dict:
        self.aviso("Lendo a lista de páginas que a integração enxerga...")
        for o in self.cliente.buscar():
            if o.get("object") in ("page", "database"):
                self.objetos[o["id"]] = o
        self.aviso(f"{len(self.objetos)} itens encontrados.")
        if not self.objetos:
            self.aviso("Nada visível: conecte a integração às páginas de topo no Notion (aba Acesso da integração).")
            return self.resumo
        for oid in list(self.objetos):
            self._caminho(oid)
        so, pular = self._alvos(self.so), self._alvos(self.pular)
        escopo = [oid for oid in self.objetos if self._no_escopo(oid, so, pular)]
        if self.so or self.pular:
            self.aviso(f"{len(escopo)} itens dentro do filtro (--so/--pular).")
        if self.contar:
            self.resumo["areas"] = self._contagem(escopo)
            self.resumo["itens"] = len(escopo)
            self.resumo["pedidos"] = getattr(self.cliente, "pedidos", 0)
            return self.resumo
        total_paginas = sum(1 for oid in escopo if not self._eh_banco(oid))
        inicio, vistas, feitos = time.monotonic(), 0, 0
        for oid in escopo:
            o = self.objetos[oid]
            if self.limite and feitos >= self.limite:
                break
            try:
                if o["object"] == "database":
                    self.resumo["bancos"] += 1
                    if not self.simular:
                        self._gravar_nota(self.raiz / (self._caminho(oid) + "/_banco.md"), self._nota_banco(o))
                    continue
                vistas += 1
                editado = o.get("last_edited_time", "")
                rel = self._rel_nota(oid)
                if (not self.tudo and self.estado["paginas"].get(oid) == editado
                        and (self.raiz / rel).exists()):
                    self.resumo["puladas"] += 1
                    continue
                texto = self._nota_pagina(o)
                feitos += 1
                self.resumo["paginas"] += 1
                if not self.simular:
                    self._gravar_nota(self.raiz / rel, texto)
                    self.estado["paginas"][oid] = editado
                    if feitos % 10 == 0:
                        self._salvar_estado()
                if feitos % 10 == 0:
                    self.aviso(self._progresso(feitos, vistas, total_paginas, inicio))
            except NotionErro as e:
                self.resumo["erros"].append(f"{titulo_do_objeto(o)}: {_limpar(e)}")
        if not self.simular:
            self._salvar_estado()
        self.resumo["anexos_baixados"] = self.anexador.baixados
        self.resumo["anexos_pendentes"] = len(self.anexador.pendencias)
        self.resumo["pedidos"] = getattr(self.cliente, "pedidos", 0)
        self.resumo["minutos"] = round((time.monotonic() - inicio) / 60, 1)
        return self.resumo

    def _gravar_nota(self, p: Path, texto: str) -> None:
        """Nota de página ou de banco (Fase 2): compare-and-swap por hash, como as notas geradas do Pegasus.
        Se a pessoa editou a nota no Obsidian depois da última sincronização, a edição fica e a versão nova do
        Notion vai para "<nome> (versão do Pegasus).md", com aviso na tela e no resumo (nada some em silêncio)."""
        try:
            onde = vault.gravar_gerada(self.raiz, p, texto)
        except vault.NotaMudou as e:
            raise NotionErro(f"{p.name}: {e}") from None
        if onde != p:
            rel = onde.resolve().relative_to(self.raiz).as_posix()
            self.resumo.setdefault("conflitos", []).append(rel)
            self.aviso(f"  {p.name} foi editada no Obsidian e ficou como estava; a versão do Notion foi para {onde.name}.")

    def _progresso(self, feitos: int, vistas: int, total: int, inicio: float) -> str:
        gasto = time.monotonic() - inicio
        verbo = "lidas (simulação)" if self.simular else "feitas"
        linha = f"  {feitos} páginas {verbo} ({vistas} de {total} vistas)"
        pedidos = getattr(self.cliente, "pedidos", None)
        if isinstance(pedidos, int):
            linha += f", {pedidos} pedidos"
        linha += f", {_mmss(gasto)}"
        faltam = total - vistas
        if faltam > 0 and feitos:
            linha += f", no máximo uns {_mmss(gasto / feitos * faltam)} para o resto"
        return linha

    def _salvar_estado(self):
        _gravar(self.estado_dir / "estado.json", json.dumps(self.estado, ensure_ascii=False))
        _gravar(self.estado_dir / "indice.json", json.dumps(self.indice, ensure_ascii=False, indent=1))
        antigas = _ler_json(self.estado_dir / "pendencias.json", [])
        resolvidas = {(p["bloco"]) for p in antigas} - {p["bloco"] for p in self.anexador.pendencias}
        _gravar(self.estado_dir / "pendencias.json", json.dumps(
            [p for p in antigas if p["bloco"] not in resolvidas and p["bloco"] not in
             {x["bloco"] for x in self.anexador.pendencias}] + self.anexador.pendencias, ensure_ascii=False, indent=1))


def main(argv=None) -> int:
    import argparse
    import config
    ap = argparse.ArgumentParser(description="Importa o Notion (API, só leitura) para um cofre do Obsidian.")
    ap.add_argument("--simular", action="store_true", help="lê todas as páginas como na importação, sem gravar (lento: para só contar use --contar)")
    ap.add_argument("--tudo", action="store_true", help="refaz todas as páginas, não só as editadas")
    ap.add_argument("--limite", type=int, default=0, help="para de gravar depois de N páginas (teste)")
    ap.add_argument("--sem-comentarios-blocos", action="store_true",
                    help="só comentários da página, não os de cada bloco (bem mais rápido)")
    ap.add_argument("--contar", action="store_true",
                    help="só lista e conta por área, sem ler as páginas (cerca de um minuto; não grava nada)")
    ap.add_argument("--so", action="append", default=[], metavar="ÁREA",
                    help="só o que está dentro desta página ou banco (título exato ou id/link); pode repetir")
    ap.add_argument("--pular", action="append", default=[], metavar="ÁREA",
                    help="deixa de fora o que está dentro desta página ou banco (título ou id/link); pode repetir")
    a = ap.parse_args(argv)
    cfg = config.load_config()
    token = cfg.get("notion_api_token", "")
    cofre = (cfg.get("notion_vault_path") or "").strip()
    if not token or not cofre:
        print("Preencha NOTION_API_TOKEN e NOTION_VAULT_PATH no .env.")
        return 2
    try:
        s = Sincronizador(Cliente(token), Path(cofre), cfg.get("obsidian_vault_path", ""), a.simular, a.tudo,
                          a.limite, not a.sem_comentarios_blocos, so=a.so, pular=a.pular, contar=a.contar)
        r = s.rodar()
    except NotionErro as e:
        print("Erro:", _limpar(e, token))
        return 1
    print(json.dumps(r, ensure_ascii=False, indent=1))
    return 1 if r["erros"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
