"""Pesquisa — cliente do SearXNG (busca na web), com limite por minuto, cache e revezamento de buscadores.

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


def ativa(cfg: dict) -> bool:
    """A ferramenta de pesquisa entra no chat? Só com PESQUISA=auto e o SearXNG respondendo."""
    if cfg.get("pesquisa", "auto") == "desligado" or not cfg.get("searxng_url"):
        return False
    return obter(cfg).disponivel()
