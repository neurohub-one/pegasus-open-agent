"""Pesquisa — cliente do SearXNG (busca na web), com limite por minuto, cache e revezamento de buscadores.

Sem o SearXNG rodando, entra a **reserva** (`PESQUISA_RESERVA=ddgs`, padrão): a biblioteca `ddgs`, que busca
direto no DuckDuckGo, Bing, Brave e outros, sem Docker e sem chave. É menos estável que o SearXNG (os
buscadores às vezes bloqueiam), mas deixa a pesquisa funcionando de primeira.

O SearXNG roda no Docker, só no 127.0.0.1 (docs/PESQUISA.md). Cada consulta usa 2 buscadores da lista
`SEARXNG_BUSCADORES`, em rodízio. Buscador que o SearXNG reporta como bloqueado (captcha, limite, acesso
negado, fora do ar) descansa 10 minutos na "geladeira", e os outros seguem.
"""
from __future__ import annotations

import json
import logging
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from research import cache
from research.limite import Limitador, LimiteExcedido

log = logging.getLogger("pegasus.pesquisa")

TIMEOUT = 15
GELADEIRA_S = 600
POR_CONSULTA = 2  # buscadores por consulta
ESPERA_MAX_S = 60  # espera no máximo uma janela inteira do limite
USER_AGENT = "Pegasus/1.0 (pesquisa local)"


class BuscaErro(Exception):
    """Falha da busca, com mensagem em português e sem segredos."""

    def __init__(self, message: str, code: str = "busca_erro"):
        super().__init__(message)
        self.message = message
        self.code = code


def _http_get(url: str, timeout: float = TIMEOUT) -> tuple[int, bytes]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    # O SearXNG é local: não passa por proxy do sistema.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as r:
            return r.status, r.read(5 * 1024 * 1024)
    except urllib.error.HTTPError as e:
        return e.code, e.read(64 * 1024) if e.fp else b""


class Buscador:
    def __init__(self, base_url: str, buscadores: list[str], por_minuto: int = 15, cache_horas: float = 24,
                 http_get=None, relogio=time.monotonic, dormir=time.sleep):
        self.base_url = (base_url or "").rstrip("/")
        self.buscadores = [b.strip() for b in buscadores if b and b.strip()] or ["duckduckgo"]
        self.cache_horas = cache_horas
        self.limitador = Limitador(por_minuto, relogio=relogio, dormir=dormir)
        self._http_get = http_get or _http_get
        self._relogio = relogio
        self._pos = 0
        self._geladeira: dict[str, float] = {}
        self._lock = threading.Lock()
        self._saude: tuple[float, bool] | None = None
        self.buscas_feitas = 0

    # -------------------------------------------------------------- revezamento
    def _escolher(self, evitar=()) -> list[str]:
        with self._lock:
            agora = self._relogio()
            livres = [b for b in self.buscadores if self._geladeira.get(b, 0) <= agora and b not in evitar]
            if not livres:  # todos na geladeira: usa o que sai primeiro
                livres = sorted(self.buscadores, key=lambda b: self._geladeira.get(b, 0))[:1]
            n = len(livres)
            escolha = [livres[(self._pos + i) % n] for i in range(min(POR_CONSULTA, n))]
            self._pos = (self._pos + 1) % max(len(self.buscadores), 1)
            return escolha

    def congelar(self, buscador: str, motivo: str = "") -> None:
        with self._lock:
            self._geladeira[buscador] = self._relogio() + GELADEIRA_S
        log.info("Buscador %s descansando %ss (%s).", buscador, GELADEIRA_S, motivo[:60])

    def na_geladeira(self) -> list[str]:
        agora = self._relogio()
        return [b for b, ate in self._geladeira.items() if ate > agora]

    # -------------------------------------------------------------- saúde
    def disponivel(self) -> bool:
        """O SearXNG responde? (resultado guardado por 60 s para não testar a cada mensagem)."""
        agora = self._relogio()
        if self._saude and agora - self._saude[0] < 60:
            return self._saude[1]
        try:
            status, _ = self._http_get(self.base_url + "/healthz", timeout=2)
            ok = status == 200
        except (OSError, ValueError):
            ok = False
        self._saude = (agora, ok)
        return ok

    # -------------------------------------------------------------- busca
    def _chamar(self, consulta: str, motores: list[str]) -> dict:
        params = urllib.parse.urlencode({"q": consulta, "format": "json", "engines": ",".join(motores),
                                         "language": "pt-BR", "safesearch": "0"})
        try:
            self.limitador.adquirir(espera_max=ESPERA_MAX_S)
        except LimiteExcedido as e:
            raise BuscaErro(str(e), "busca_limite")
        self.buscas_feitas += 1
        try:
            status, raw = self._http_get(f"{self.base_url}/search?{params}")
        except (OSError, ValueError) as e:
            self._saude = (self._relogio(), False)
            raise BuscaErro("O SearXNG não respondeu. Ele está rodando? Veja docs/PESQUISA.md.",
                            "searxng_offline") from e
        if status == 403:
            raise BuscaErro("O SearXNG recusou o formato JSON. Ative `formats: [html, json]` (docs/PESQUISA.md).",
                            "searxng_json")
        if status == 429:
            raise BuscaErro("O SearXNG limitou as buscas. Espere um pouco.", "busca_limite")
        if status != 200:
            raise BuscaErro(f"O SearXNG devolveu erro {status}.", "searxng_erro")
        try:
            data = json.loads(raw.decode("utf-8", errors="replace"))
        except ValueError:
            raise BuscaErro("O SearXNG devolveu algo que não é JSON.", "searxng_erro")
        return data if isinstance(data, dict) else {}

    def buscar(self, consulta: str, n: int = 8) -> list[dict]:
        """Lista de resultados {url, titulo, trecho, buscador}, sem repetidos. Usa o cache quando pode."""
        consulta = " ".join(str(consulta or "").split())[:300]
        if not consulta:
            return []
        guardado = cache.ler("busca", consulta.lower(), self.cache_horas)
        if guardado is not None:
            return guardado[:n]
        tentados: list[str] = []
        resultados: list[dict] = []
        for _ in range(2):  # se os 2 buscadores bloquearem, tenta outro par uma vez
            motores = self._escolher(evitar=tentados)
            tentados += motores
            data = self._chamar(consulta, motores)
            for item in data.get("unresponsive_engines") or []:
                if isinstance(item, (list, tuple)) and item:
                    self.congelar(str(item[0]), str(item[1]) if len(item) > 1 else "")
            resultados = _normalizar(data.get("results") or [])
            if resultados:
                break
            bloqueados = {str(i[0]) for i in data.get("unresponsive_engines") or [] if i}
            if not bloqueados.intersection(motores):
                break  # nenhum bloqueio: a busca só não achou nada
        if resultados:
            cache.gravar("busca", consulta.lower(), resultados)
        return resultados[:n]


def _normalizar(itens) -> list[dict]:
    vistos, out = set(), []
    for it in itens:
        if not isinstance(it, dict):
            continue
        url = str(it.get("url") or "").strip()
        if not url.startswith(("http://", "https://")):
            continue
        chave = url.split("#", 1)[0].rstrip("/")
        if chave in vistos:
            continue
        vistos.add(chave)
        out.append({"url": url, "titulo": str(it.get("title") or "")[:200],
                    "trecho": str(it.get("content") or "")[:500],
                    "buscador": str(it.get("engine") or "")})
    return out


# Buscadores que o ddgs consulta AO MESMO TEMPO; fica valendo o primeiro que devolver resultado. Antes era uma
# chamada só (backend "auto", que tenta um por vez): quando o primeiro bloqueava, a busca inteira falhava (no PC do
# Lucas, em 20/12/2026, DDGSException em toda busca). Ideia do Open Ultron (web_search em ultron_brain.py, Apache
# 2.0): cada buscador gratuito falha muito sozinho, mas é raro todos falharem juntos.
BACKENDS_PARALELOS = (("auto", "br-pt"), ("bing", "br-pt"), ("google", "br-pt"), ("yahoo", "us-en"),
                      ("brave", "br-pt"), ("yandex", "us-en"))
PRAZO_PARALELO_S = 12  # tempo máximo esperando o primeiro buscador que responder


def _ddgs_paralelo(ddgs_cls, consulta: str, n: int, backends=BACKENDS_PARALELOS,
                   prazo: float = PRAZO_PARALELO_S) -> list:
    """Pergunta aos buscadores ao mesmo tempo e devolve a lista do primeiro que achar algo.

    Se todos falham, levanta o último erro (a pesquisa avisa e o chat segue). Se algum respondeu vazio, devolve [].
    Os que ficaram para trás são abandonados (não seguram a resposta)."""
    import concurrent.futures as cf

    def um(backend: str, regiao: str):
        return ddgs_cls(timeout=TIMEOUT).text(consulta, region=regiao, safesearch="moderate", max_results=n,
                                             backend=backend) or []

    pool = cf.ThreadPoolExecutor(max_workers=len(backends), thread_name_prefix="busca")
    tarefas = {pool.submit(um, b, r): b for b, r in backends}
    erro, respondeu = None, False
    try:
        for t in cf.as_completed(tarefas, timeout=prazo):
            try:
                achados = t.result()
            except Exception as e:  # este buscador bloqueou ou caiu; outro pode responder
                erro = e
                log.info("Busca reserva: %s falhou (%s).", tarefas[t], type(e).__name__)
                continue
            respondeu = True
            if achados:
                log.info("Busca reserva: resposta de %s.", tarefas[t])
                return achados
    except cf.TimeoutError:
        erro = erro or TimeoutError(f"nenhum buscador respondeu em {prazo:g} s")
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    if erro is not None and not respondeu:
        raise erro
    return []


class BuscadorReserva:
    """Reserva sem Docker: a biblioteca `ddgs`. Mesmo jeito de usar do Buscador (buscar, disponivel)."""

    fonte = "reserva"

    def __init__(self, por_minuto: int = 15, cache_horas: float = 24, texto=None, relogio=time.monotonic,
                 dormir=time.sleep):
        self.cache_horas = cache_horas
        self.limitador = Limitador(por_minuto, relogio=relogio, dormir=dormir)
        self._texto = texto
        self.buscas_feitas = 0

    @staticmethod
    def instalada() -> bool:
        try:
            import ddgs  # noqa: F401
        except ImportError:
            return False
        return True

    def disponivel(self) -> bool:
        return self._texto is not None or self.instalada()

    def na_geladeira(self) -> list[str]:
        return []

    def _ddgs(self, consulta: str, n: int) -> list[dict]:
        if self._texto is not None:
            return self._texto(consulta, n)
        try:
            from ddgs import DDGS
        except ImportError as e:
            raise BuscaErro("A busca reserva (ddgs) não está instalada. Rode `uv sync` na pasta do Pegasus.",
                            "reserva_ausente") from e
        return _ddgs_paralelo(DDGS, consulta, n)

    def buscar(self, consulta: str, n: int = 8) -> list[dict]:
        consulta = " ".join(str(consulta or "").split())[:300]
        if not consulta:
            return []
        guardado = cache.ler("busca", consulta.lower(), self.cache_horas)
        if guardado is not None:
            return guardado[:n]
        try:
            self.limitador.adquirir(espera_max=ESPERA_MAX_S)
        except LimiteExcedido as e:
            raise BuscaErro(str(e), "busca_limite")
        self.buscas_feitas += 1
        try:
            brutos = self._ddgs(consulta, max(n, 8))
        except BuscaErro:
            raise
        except Exception as e:  # bloqueio, rede, mudança no site: a pesquisa avisa e o chat segue
            from config import redact
            log.warning("Busca reserva falhou: %s: %s", type(e).__name__, redact(str(e))[:300])
            raise BuscaErro("A busca na web não respondeu agora (os buscadores podem ter bloqueado). "
                            "Tente de novo em instantes; com o SearXNG ligado fica mais estável.",
                            "reserva_falhou") from e
        resultados = _normalizar([{"url": r.get("href") or r.get("url"), "title": r.get("title"),
                                   "content": r.get("body") or r.get("snippet"), "engine": "ddgs"}
                                  for r in brutos if isinstance(r, dict)])
        if resultados:
            cache.gravar("busca", consulta.lower(), resultados)
        return resultados[:n]


class BuscadorGemini:
    """Busca pelo Google, através do Gemini ("google_search" da API). Entra quando a busca reserva falha
    (no PC do Lucas, em 20/12/2026, o ddgs dava DDGSException em toda busca). Precisa da GEMINI_API_KEY.
    Só a pergunta limpa da pesquisa vai para o Google; nada das notas."""

    fonte = "gemini"
    MODELOS = ("gemini-3.5-flash-lite", "gemini-3.8-flash")  # o lite tem cota separada e mais folgada

    def __init__(self, cfg: dict, cache_horas: float = 24, cliente=None):
        self.cfg = cfg
        self.cache_horas = cache_horas
        self._cliente = cliente
        self.buscas_feitas = 0

    def disponivel(self) -> bool:
        return bool((self.cfg.get("gemini_api_key") or "").strip())

    def na_geladeira(self) -> list[str]:
        return []

    def _gerar(self, modelo: str, consulta: str):
        if self._cliente is not None:
            return self._cliente(modelo, consulta)
        from google import genai
        from google.genai import types
        cli = genai.Client(api_key=self.cfg["gemini_api_key"], http_options=types.HttpOptions(timeout=30_000))
        conf = types.GenerateContentConfig(tools=[types.Tool(google_search=types.GoogleSearch())], temperature=0)
        return cli.models.generate_content(model=modelo, contents=f"Pesquise na web e resuma com fatos: {consulta}",
                                           config=conf)

    @staticmethod
    def _resultados(resp) -> list[dict]:
        cand = (getattr(resp, "candidates", None) or [None])[0]
        meta = getattr(cand, "grounding_metadata", None) if cand is not None else None
        chunks = list(getattr(meta, "grounding_chunks", None) or [])
        trechos: dict[int, list[str]] = {}
        for sup in getattr(meta, "grounding_supports", None) or []:
            texto = getattr(getattr(sup, "segment", None), "text", "") or ""
            for i in getattr(sup, "grounding_chunk_indices", None) or []:
                trechos.setdefault(int(i), []).append(texto)
        out = []
        for i, ch in enumerate(chunks):
            web = getattr(ch, "web", None)
            url = str(getattr(web, "uri", "") or "")
            if not url.startswith(("http://", "https://")):
                continue
            out.append({"url": url, "titulo": str(getattr(web, "title", "") or "")[:200],
                        "trecho": " ".join(trechos.get(i, []))[:2000], "buscador": "google (Gemini)"})
        return out

    def buscar(self, consulta: str, n: int = 8) -> list[dict]:
        consulta = " ".join(str(consulta or "").split())[:300]
        if not consulta:
            return []
        if not self.disponivel():
            raise BuscaErro("Sem chave do Gemini para buscar pelo Google.", "gemini_sem_chave")
        guardado = cache.ler("busca-gemini", consulta.lower(), self.cache_horas)
        if guardado is not None:
            return guardado[:n]
        ultimo = None
        for modelo in self.MODELOS:
            self.buscas_feitas += 1
            try:
                resultados = self._resultados(self._gerar(modelo, consulta))
            except Exception as e:  # limite, rede, modelo: tenta o próximo
                from config import redact
                ultimo = e
                log.warning("Busca pelo Gemini (%s) falhou: %s: %s", modelo, type(e).__name__, redact(str(e))[:200])
                continue
            if resultados:
                cache.gravar("busca-gemini", consulta.lower(), resultados)
            return resultados[:n]
        raise BuscaErro("A busca pelo Google (Gemini) também não respondeu agora.", "gemini_falhou") from ultimo


class BuscadorGroq:
    """Busca pela ferramenta "browser_search" da Groq (feita no servidor da Groq, nos modelos gpt-oss).
    Usa a GROQ_API_KEY que o Pegasus já tem. Entra quando o ddgs falha; vem antes do Gemini porque a cota
    grátis do Gemini acaba rápido (no PC do Lucas, em 20/12/2026, dava 429 nos dois modelos)."""

    fonte = "groq"
    MODELOS = ("openai/gpt-oss-20b", "openai/gpt-oss-120b")
    PROMPT = ("Busque na web: {q}\n\nDepois responda SOMENTE com JSON, sem texto fora dele: "
              '{{"resultados": [{{"url": "endereço da página", "titulo": "título", '
              '"trecho": "trecho copiado da página que responde à busca"}}]}} com até 6 páginas diferentes.')

    def __init__(self, cfg: dict, cache_horas: float = 24, enviar=None):
        self.cfg = cfg
        self.cache_horas = cache_horas
        self._enviar = enviar
        self.buscas_feitas = 0

    def disponivel(self) -> bool:
        return bool((self.cfg.get("groq_api_key") or "").strip())

    def na_geladeira(self) -> list[str]:
        return []

    def _pedir(self, modelo: str, consulta: str) -> dict:
        if self._enviar is not None:
            return self._enviar(modelo, consulta)
        from providers import groq
        body = json.dumps({"model": modelo, "messages": [{"role": "user", "content": self.PROMPT.format(q=consulta)}],
                           "tools": [{"type": "browser_search"}], "tool_choice": "required", "temperature": 0.2,
                           "max_completion_tokens": 2048, "reasoning_effort": "low"},
                          ensure_ascii=False).encode("utf-8")
        _, data = groq._request(f"{groq.API_BASE}/chat/completions", self.cfg["groq_api_key"], data=body,
                                content_type="application/json", timeout=60)
        return data

    @staticmethod
    def _resultados(data: dict) -> list[dict]:
        try:
            msg = data["choices"][0]["message"]
        except (KeyError, IndexError, TypeError):
            return []
        brutos = []
        # 1) o que a própria ferramenta devolveu (quando a Groq manda os resultados junto)
        for t in msg.get("executed_tools") or []:
            sr = t.get("search_results") if isinstance(t, dict) else None
            for r in (sr or {}).get("results") or [] if isinstance(sr, dict) else []:
                if isinstance(r, dict):
                    brutos.append({"url": r.get("url"), "title": r.get("title"), "content": r.get("content")})
        # 2) o JSON que o modelo escreveu
        import re
        texto = msg.get("content") or ""
        m = re.search(r"\{.*\}", texto, re.S)
        if m:
            try:
                dados = json.loads(m.group(0))
            except ValueError:
                dados = {}
            for r in dados.get("resultados") or [] if isinstance(dados, dict) else []:
                if isinstance(r, dict):
                    brutos.append({"url": r.get("url"), "title": r.get("titulo"), "content": r.get("trecho")})
        # 3) endereços soltos no texto, se nada acima veio
        if not brutos:
            for u in re.findall(r"https?://[^\s)\]>\"'】]+", texto)[:6]:
                brutos.append({"url": u.rstrip(".,;"), "title": "", "content": ""})
        out = _normalizar([{**b, "engine": "groq"} for b in brutos])
        conteudo = {}
        for b in brutos:  # trecho maior que o padrão: pode virar o texto da página que não abrir
            u = str(b.get("url") or "").strip()
            if b.get("content") and len(str(b["content"])) > len(conteudo.get(u, "")):
                conteudo[u] = str(b["content"])
        for o in out:
            o["trecho"] = conteudo.get(o["url"], o["trecho"])[:2000]
        return out

    def buscar(self, consulta: str, n: int = 8) -> list[dict]:
        consulta = " ".join(str(consulta or "").split())[:300]
        if not consulta:
            return []
        if not self.disponivel():
            raise BuscaErro("Sem chave da Groq para buscar.", "groq_sem_chave")
        guardado = cache.ler("busca-groq", consulta.lower(), self.cache_horas)
        if guardado is not None:
            return guardado[:n]
        ultimo = None
        for modelo in self.MODELOS:
            self.buscas_feitas += 1
            try:
                resultados = self._resultados(self._pedir(modelo, consulta))
            except Exception as e:  # limite, rede, modelo: tenta o próximo
                from config import redact
                ultimo = e
                log.warning("Busca pela Groq (%s) falhou: %s: %s", modelo, type(e).__name__,
                            redact(getattr(e, "message", str(e)))[:200])
                continue
            if resultados:
                cache.gravar("busca-groq", consulta.lower(), resultados)
                return resultados[:n]
            log.warning("Busca pela Groq (%s) não trouxe nenhum endereço.", modelo)
        if ultimo:
            raise BuscaErro("A busca pela Groq também não respondeu agora.", "groq_falhou") from ultimo
        return []


class BuscadorEmCadeia:
    """Tenta cada buscador em ordem; se um falha ou não acha nada, passa para o próximo."""

    fonte = "reserva"

    def __init__(self, buscadores: list):
        self.buscadores = buscadores

    @property
    def buscas_feitas(self) -> int:
        return sum(b.buscas_feitas for b in self.buscadores)

    def disponivel(self) -> bool:
        return any(b.disponivel() for b in self.buscadores)

    def na_geladeira(self) -> list[str]:
        return []

    def buscar(self, consulta: str, n: int = 8) -> list[dict]:
        erro = None
        for b in self.buscadores:
            if not b.disponivel():
                continue
            try:
                r = b.buscar(consulta, n)
            except BuscaErro as e:
                erro = e
                continue
            if r:
                return r
        if erro:
            raise erro
        return []


_instancias: dict[tuple, Buscador] = {}
_inst_lock = threading.Lock()


def obter(cfg: dict) -> Buscador:
    """Buscador compartilhado (o limite por minuto e a geladeira valem para o app inteiro)."""
    chave = (cfg.get("searxng_url"), cfg.get("searxng_buscadores"), cfg.get("pesquisa_buscas_por_minuto"),
             cfg.get("pesquisa_cache_horas"))
    with _inst_lock:
        b = _instancias.get(chave)
        if b is None:
            b = Buscador(cfg.get("searxng_url") or "", str(cfg.get("searxng_buscadores") or "").split(","),
                         por_minuto=int(cfg.get("pesquisa_buscas_por_minuto") or 15),
                         cache_horas=float(cfg.get("pesquisa_cache_horas") or 0))
            _instancias.clear()
            _instancias[chave] = b
        return b


_reserva: dict[tuple, BuscadorReserva] = {}


def reserva(cfg: dict) -> BuscadorReserva:
    chave = (cfg.get("pesquisa_buscas_por_minuto"), cfg.get("pesquisa_cache_horas"))
    with _inst_lock:
        r = _reserva.get(chave)
        if r is None:
            r = BuscadorReserva(por_minuto=int(cfg.get("pesquisa_buscas_por_minuto") or 15),
                                cache_horas=float(cfg.get("pesquisa_cache_horas") or 0))
            _reserva.clear()
            _reserva[chave] = r
        return r


def cadeia_reserva(cfg: dict):
    """ddgs primeiro (sem chave); se falhar ou não achar nada, a busca da Groq e depois o Google pelo Gemini."""
    horas = float(cfg.get("pesquisa_cache_horas") or 0)
    return BuscadorEmCadeia([reserva(cfg), BuscadorGroq(cfg, cache_horas=horas), BuscadorGemini(cfg, cache_horas=horas)])


def estado(cfg: dict) -> dict:
    """Qual fonte a pesquisa usa agora e, se nenhuma, o que falta. Nunca mostra chave nem endereço externo."""
    if cfg.get("pesquisa", "auto") == "desligado":
        return {"ativa": False, "fonte": None, "motivo": "Pesquisa desligada em Configurações (PESQUISA=desligado)."}
    if cfg.get("searxng_url") and obter(cfg).disponivel():
        return {"ativa": True, "fonte": "searxng", "motivo": "SearXNG respondendo neste PC."}
    sx = "SearXNG não está rodando (docs/PESQUISA.md)"
    if cfg.get("pesquisa_reserva", "ddgs") == "desligado":
        return {"ativa": False, "fonte": None, "motivo": sx + " e a busca reserva está desligada (PESQUISA_RESERVA)."}
    gemini = bool((cfg.get("gemini_api_key") or "").strip())
    groq_ok = bool((cfg.get("groq_api_key") or "").strip())
    if not BuscadorReserva.instalada() and not gemini and not groq_ok:
        return {"ativa": False, "fonte": None, "motivo": sx + " e a busca reserva não está instalada: rode `uv sync`."}
    outros = [n for n, ok in (("a busca da Groq", groq_ok), ("o Google pelo Gemini", gemini)) if ok]
    extra = (" e, se ela falhar, " + " ou ".join(outros)) if outros else ""
    return {"ativa": True, "fonte": "reserva", "motivo": sx + f"; usando a busca reserva (ddgs){extra}, sem Docker."}


def escolher(cfg: dict):
    """O buscador que a pesquisa usa agora: SearXNG quando responde, senão a reserva."""
    e = estado(cfg)
    if e["fonte"] == "searxng":
        return obter(cfg)
    if e["fonte"] == "reserva":
        return cadeia_reserva(cfg)
    raise BuscaErro("Pesquisa na web indisponível: " + e["motivo"], "busca_indisponivel")


def ativa(cfg: dict) -> bool:
    """A ferramenta de pesquisa entra no chat? Com PESQUISA=auto e o SearXNG ou a reserva disponível."""
    return estado(cfg)["ativa"]
