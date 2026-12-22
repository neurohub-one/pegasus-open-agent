"""Pesquisa — leitor de páginas: abre a URL e devolve texto limpo para a IA.

- `crawl4ai`: usa o Crawl4AI (navegador sem janela; lida com páginas montadas por JavaScript). É opcional:
  instale com `uv sync --extra pesquisa` e depois `uv run crawl4ai-setup` (docs/PESQUISA.md).
- `simples`: só a biblioteca padrão do Python (HTML estático). É a reserva quando o Crawl4AI não está
  instalado ou falha numa página.
- `auto` (padrão): Crawl4AI se estiver instalado, senão o simples.
- `navegador` (Fase 6, reserva da reserva): o executor do OpenCode Navegador (`navegador_executor.py`, nível 1,
  só leitura pública). Só entra com `NAVEGADOR=ligado` e só para as páginas que os leitores acima não conseguiram
  ler (vazias ou curtas demais). Respeita o cache, o ritmo fixo (`NAVEGADOR_INTERVALO_S`) e o robots.txt; num
  bloqueio anti-robô (CAPTCHA, 403, 429) para na hora, sem dados daquela página e sem tentar as seguintes.
  Com `NAVEGADOR=desligado` (padrão) nada muda: o navegador nem é importado.

Toda URL passa por `seguranca.checar_url` antes de abrir (e cada redirecionamento do leitor simples
também): nada de localhost, rede local ou o próprio Pegasus.
"""
from __future__ import annotations

import asyncio
import concurrent.futures
import html.parser
import importlib.util
import logging
import re
import secrets
import time
import urllib.error
import urllib.request

from research import cache
from research.seguranca import UrlBloqueada, checar_url

log = logging.getLogger("pegasus.pesquisa")

TIMEOUT = 20
MAX_BYTES = 3 * 1024 * 1024
MAX_TEXTO = 20000
USER_AGENT = "Mozilla/5.0 (compatible; Pegasus/1.0; leitura local)"
TIPOS_OK = ("text/html", "application/xhtml+xml", "text/plain")
MIN_TEXTO = 200             # página com menos texto que isso conta como não lida
NAVEGADOR_MAX_PAGINAS = 3   # páginas por pesquisa que a reserva do navegador tenta (ritmo fixo: é devagar de propósito)


class LeituraErro(Exception):
    pass


# ------------------------------------------------------------------ texto limpo do HTML

class _Extrator(html.parser.HTMLParser):
    PULAR = {"script", "style", "noscript", "svg", "nav", "footer", "header", "aside", "form", "iframe",
             "template", "button", "select"}
    BLOCO = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article",
             "blockquote", "pre", "table", "ul", "ol", "dd", "dt"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.partes: list[str] = []
        self.titulo = ""
        self._pulando = 0
        self._no_titulo = False

    def handle_starttag(self, tag, attrs):
        if tag in self.PULAR:
            self._pulando += 1
        elif tag == "title":
            self._no_titulo = True
        elif tag in self.BLOCO:
            self.partes.append("\n")
        if tag in ("h1", "h2", "h3") and not self._pulando:
            self.partes.append("#" * int(tag[1]) + " ")

    def handle_endtag(self, tag):
        if tag in self.PULAR and self._pulando:
            self._pulando -= 1
        elif tag == "title":
            self._no_titulo = False
        elif tag in self.BLOCO:
            self.partes.append("\n")

    def handle_data(self, data):
        if self._no_titulo:
            self.titulo += data
        elif not self._pulando:
            self.partes.append(data)


def html_para_texto(conteudo: str) -> tuple[str, str]:
    """(título, texto) de um HTML, sem menus, rodapés, scripts e estilos."""
    p = _Extrator()
    try:
        p.feed(conteudo)
        p.close()
    except Exception:  # HTML quebrado: fica com o que deu para ler
        pass
    texto = "".join(p.partes)
    linhas = [re.sub(r"[ \t\r\f\v]+", " ", l).strip() for l in texto.split("\n")]
    texto = re.sub(r"\n{3,}", "\n\n", "\n".join(linhas)).strip()
    return " ".join(p.titulo.split())[:200], texto


# ------------------------------------------------------------------ leitor simples (stdlib)

class _RedirecionamentoSeguro(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        checar_url(newurl)  # levanta UrlBloqueada se o redirecionamento aponta para dentro
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _baixar(url: str) -> tuple[str, bytes, str]:
    opener = urllib.request.build_opener(_RedirecionamentoSeguro())
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,*/*;q=0.5",
                                               "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8"})
    try:
        with opener.open(req, timeout=TIMEOUT) as r:
            tipo = r.headers.get_content_type()
            if tipo not in TIPOS_OK:
                raise LeituraErro(f"Tipo de conteúdo não lido: {tipo}")
            corpo = r.read(MAX_BYTES + 1)[:MAX_BYTES]
            return tipo, corpo, r.headers.get_content_charset() or "utf-8"
    except urllib.error.HTTPError as e:
        raise LeituraErro(f"A página devolveu erro {e.code}.")
    except urllib.error.URLError as e:
        if isinstance(e.reason, UrlBloqueada):
            raise e.reason
        raise LeituraErro("Não foi possível abrir a página.")
    except (OSError, ValueError):
        raise LeituraErro("Não foi possível abrir a página.")


def ler_simples(url: str, baixar=None) -> dict:
    tipo, corpo, charset = (baixar or _baixar)(url)
    try:
        conteudo = corpo.decode(charset, errors="replace")
    except LookupError:
        conteudo = corpo.decode("utf-8", errors="replace")
    if tipo == "text/plain":
        titulo, texto = "", conteudo.strip()
    else:
        titulo, texto = html_para_texto(conteudo)
    return {"url": url, "titulo": titulo, "texto": texto[:MAX_TEXTO], "leitor": "simples"}


# ------------------------------------------------------------------ Crawl4AI (opcional)

def crawl4ai_instalado() -> bool:
    return importlib.util.find_spec("crawl4ai") is not None


def _markdown(res) -> str:
    md = getattr(res, "markdown", None)
    for attr in ("fit_markdown", "raw_markdown"):
        val = getattr(md, attr, None)
        if isinstance(val, str) and val.strip():
            return val
    return md if isinstance(md, str) else str(md or "")


async def _crawl4ai_varias(urls: list[str]) -> dict:
    from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig  # import tardio: é opcional

    out = {}
    run = CrawlerRunConfig(page_timeout=TIMEOUT * 1000, verbose=False)
    async with AsyncWebCrawler(config=BrowserConfig(headless=True, verbose=False)) as crawler:
        resultados = await crawler.arun_many(urls=urls, config=run)
        for res in resultados:
            url = getattr(res, "url", "")
            if not getattr(res, "success", False):
                continue
            titulo = str((getattr(res, "metadata", None) or {}).get("title") or "")[:200]
            out[url] = {"url": url, "titulo": titulo, "texto": _markdown(res)[:MAX_TEXTO], "leitor": "crawl4ai"}
    return out


# ------------------------------------------------------------------ navegador (reserva, Fase 6)

def navegador_ligado(cfg: dict) -> bool:
    """Só `navegador == "ligado"` no cfg (vem de NAVEGADOR no .env via `config.load_config`). Ausente: desligado."""
    return str((cfg or {}).get("navegador") or "").strip().lower() == "ligado"


def _texto_suficiente(pagina) -> bool:
    return bool(pagina) and len(str(pagina.get("texto") or "").strip()) >= MIN_TEXTO


def ler_com_navegador(urls: list[str], criar_executor=None) -> dict:
    """Lê até `NAVEGADOR_MAX_PAGINAS` páginas públicas, uma por vez, pelo executor só-leitura.

    Cada `abrir` passa pelo protocolo, pelo `checar_url`, pelo robots.txt e pelo ritmo fixo do executor. Bloqueio
    anti-robô: a página bloqueada não devolve nada e a reserva para (as próximas URLs não são abertas). Navegador
    desligado ou não instalado: devolve {} sem erro. `criar_executor` existe para os testes (driver falso)."""
    import navegador_executor as nx  # noqa: PLC0415 (só com NAVEGADOR=ligado)

    try:
        if criar_executor is not None:
            ex = criar_executor()
        else:
            sessao = f"pesquisa-{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(3)}"
            ex = nx.ExecutorNavegador(nx.PlaywrightDriver(), sessao=sessao)
    except (nx.NavegadorDesligado, nx.NavegadorIndisponivel) as e:
        log.info("Leitor navegador fora: %s", e)
        return {}
    except Exception as e:
        log.warning("Leitor navegador não abriu (%s).", type(e).__name__)
        return {}
    out: dict = {}
    with ex:
        for url in list(dict.fromkeys(urls))[:NAVEGADOR_MAX_PAGINAS]:
            aberta = ex.abrir(url, motivo="pesquisa: leitor de reserva")
            if aberta.desfecho == "bloqueado_anti_bot" or ex.bloqueio:
                log.info("Leitor navegador parou: o site barrou a automação (%s).", ex.bloqueio or "bloqueio")
                break
            if not aberta.ok:
                if ex.encerrado:
                    break
                continue
            lida = ex.ler()
            if lida.desfecho == "bloqueado_anti_bot" or ex.bloqueio:
                log.info("Leitor navegador parou: o site barrou a automação (%s).", ex.bloqueio or "bloqueio")
                break
            if lida.ok and isinstance(lida.dados, str):
                texto = re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t\r\f\v]+", " ", lida.dados)).strip()
                out[url] = {"url": url, "titulo": " ".join(str(lida.titulo or aberta.titulo or "").split())[:200],
                            "texto": texto[:MAX_TEXTO], "leitor": "navegador"}
            elif ex.encerrado:
                break
    return out


# ------------------------------------------------------------------ entrada principal

def _usar_crawl4ai(cfg: dict) -> bool:
    escolha = cfg.get("pesquisa_leitor") or "auto"
    if escolha == "simples":
        return False
    return crawl4ai_instalado()


def ler_varias(cfg: dict, urls: list[str], ler_url=None, crawl=None, navegador=None) -> dict:
    """Lê várias páginas. Devolve {url: {url, titulo, texto, leitor}} só das que deram certo.

    Ordem: cache > Crawl4AI > simples > navegador (só com `NAVEGADOR=ligado`, só para o que ficou vazio ou curto).
    `ler_url`, `crawl` e `navegador` existem para os testes (sem rede). `navegador` é só a implementação: com o
    navegador desligado no cfg ele NÃO é chamado, nem se for passado.
    """
    horas = float(cfg.get("pesquisa_cache_horas") or 0)
    out, faltam = {}, []
    for url in dict.fromkeys(urls):
        try:
            checar_url(url)
        except UrlBloqueada as e:
            log.info("Página não aberta (%s).", e)
            continue
        guardado = cache.ler("pagina", url, horas)
        if guardado:
            out[url] = guardado
        else:
            faltam.append(url)
    if not faltam:
        return out

    lidas: dict = {}
    if crawl is not None or _usar_crawl4ai(cfg):
        try:
            lidas = (crawl or (lambda us: asyncio.run(_crawl4ai_varias(us))))(faltam)
        except Exception as e:  # Crawl4AI quebrou (navegador ausente etc.): segue no leitor simples
            log.warning("Crawl4AI falhou (%s); usando o leitor simples.", type(e).__name__)
            lidas = {}
    resto = [u for u in faltam if u not in lidas]
    ler = ler_url or ler_simples
    if resto:
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            futuros = {pool.submit(ler, u): u for u in resto}
            for f in concurrent.futures.as_completed(futuros):
                try:
                    lidas[futuros[f]] = f.result()
                except (LeituraErro, UrlBloqueada) as e:
                    log.info("Página não lida (%s).", e)
                except Exception as e:
                    log.warning("Erro inesperado ao ler página: %s", type(e).__name__)
    insuficientes = [u for u in faltam if not _texto_suficiente(lidas.get(u))]
    if insuficientes and navegador_ligado(cfg):
        try:
            # Thread própria: o Playwright síncrono não roda dentro de um laço asyncio que já esteja ativo.
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                extras = pool.submit(navegador or ler_com_navegador, insuficientes).result()
        except Exception as e:
            log.warning("Leitor navegador falhou (%s).", type(e).__name__)
            extras = {}
        for url, pagina in (extras or {}).items():
            if url in insuficientes and _texto_suficiente(pagina):
                lidas[url] = pagina
    for url, pagina in lidas.items():
        if _texto_suficiente(pagina):
            out[url] = pagina
            cache.gravar("pagina", url, pagina)
    return out
