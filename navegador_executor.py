"""Executor do OpenCode Navegador (Fase 5): SÓ LEITURA, desligado por padrão, preso às decisões do protocolo.

Contrato em docs/INTENCAO_E_NAVEGADOR.md, seção 4. O protocolo (`navegador_protocolo`) decide; este módulo só
executa o que foi aprovado, e só operações que não mudam nada fora do computador:

- permitidas: `abrir` (URL), `ler` (texto da página), `rolar`, `esperar` e `extrair` (texto de um seletor);
- proibidas, por construção: clicar, digitar, enviar formulário, baixar arquivo, entrar em conta ou mexer em
  sessão. O driver nem tem método para isso; uma ação dessas proposta pelo modelo é avaliada pelo protocolo (e
  registrada), pausa quando ele manda pausar, e nunca é executada, nem com o "sim" da pessoa.

Antes de QUALQUER passo: `avaliar()` e a linha do log `registro_da_decisao()` (JSON v2). Depois do passo:
`sinal_de_bloqueio()`. CAPTCHA, verificação humana, 401/403, 429 ou muro de login encerram a tarefa na hora e
devolvem para a pessoa: sem nova tentativa, sem proxy, sem trocar de navegador, sem disfarce, sem espera aleatória.
O ritmo é fixo (pelo menos `INTERVALO_MIN_S` entre ações) e só pode ser configurado para MAIS devagar.

Ligar: `NAVEGADOR=ligado` no `.env` (padrão `desligado`). Navegador real (opcional):
`uv sync --extra navegador` e `uv run playwright install chromium`. Os testes usam um driver falso.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from collections import deque
from dataclasses import asdict, dataclass
from pathlib import Path

import navegador_protocolo as nav

VERSAO = 1
ESTADOS = ("desligado", "ligado")
OPERACOES = nav.LEITURA  # abrir, ler, rolar, esperar, extrair: o executor não conhece outra
MAX_TEXTO = 200_000          # caracteres devolvidos por `ler`
MAX_ITENS_EXTRAIDOS = 200    # elementos devolvidos por `extrair`
MAX_ITEM_EXTRAIDO = 5_000    # caracteres por elemento extraído
MAX_ESPERA_S = 30.0
MAX_ROLAGEM_PX = 5_000
TIMEOUT_PAGINA_S = 30.0
AGENTE_ROBOTS = "PegasusNavegador"  # nome usado só para ler o robots.txt (o navegador não troca o user-agent)


class NavegadorDesligado(RuntimeError):
    """`NAVEGADOR` não está `ligado`: o executor não abre navegador nenhum."""


class NavegadorIndisponivel(RuntimeError):
    """O navegador real (Playwright) não está instalado neste computador."""


# ---------------------------------------------------------------------------------------------------------------
# Configuração
# ---------------------------------------------------------------------------------------------------------------

def ambiente(env=None) -> dict:
    """As chaves do `.env` (em maiúsculas) com as variáveis de ambiente por cima. `env` substitui tudo (testes)."""
    if env is not None:
        return dict(env)
    try:
        import config  # noqa: PLC0415 (o .env só é lido quando o executor é criado)
        arquivo = {str(k).upper(): v for k, v in config._read_env().items()}
    except Exception:  # sem config (teste isolado): só o ambiente
        arquivo = {}
    return {**arquivo, **os.environ}


def navegador_ligado(env=None) -> bool:
    """Só `NAVEGADOR=ligado` liga. Vazio, ausente ou qualquer outro valor: desligado."""
    return str(ambiente(env).get("NAVEGADOR") or "desligado").strip().lower() == "ligado"


def intervalo_do_ambiente(env=None) -> float:
    """`NAVEGADOR_INTERVALO_S`: segundos entre ações. Nunca menos que `INTERVALO_MIN_S`."""
    try:
        valor = float(str(ambiente(env).get("NAVEGADOR_INTERVALO_S") or 0).replace(",", "."))
    except ValueError:
        valor = 0.0
    return max(nav.INTERVALO_MIN_S, valor)


# ---------------------------------------------------------------------------------------------------------------
# Driver: a única porta para o navegador. Só tem métodos de leitura.
# ---------------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Pagina:
    url: str = ""
    titulo: str = ""
    status: int | None = None  # status HTTP da última navegação (None = sem página ou desconhecido)


class DriverLeitura:
    """Interface do driver. Qualquer driver (o Playwright abaixo, o falso dos testes) implementa só isto.

    `sessao_da_pessoa`: True se o navegador usa uma sessão que a pessoa abriu (cookies dela); False se é um perfil
    novo e vazio; None se não sabe. O executor trata None como True (na dúvida, leitura autenticada, nível 2)."""

    sessao_da_pessoa: bool | None = None

    def abrir(self, url: str, timeout_s: float) -> Pagina:
        raise NotImplementedError

    def estado(self) -> Pagina:
        raise NotImplementedError

    def texto(self) -> str:
        raise NotImplementedError

    def rolar(self, pixels: int) -> None:
        raise NotImplementedError

    def esperar(self, segundos: float) -> None:
        raise NotImplementedError

    def extrair(self, seletor: str, limite: int) -> list[str]:
        raise NotImplementedError

    def fechar(self) -> None:
        pass


class PlaywrightDriver(DriverLeitura):
    """Chromium sem janela, num perfil NOVO e vazio a cada vez (sem cookies, sem sessão, sem senha guardada).

    Sem disfarce: user-agent, impressão digital e rede são os do Chromium, sem proxy e sem plugin "stealth".
    Downloads recusados; caixas de diálogo da página fechadas; navegação por POST (envio de formulário) e
    navegação para endereço interno (`research/seguranca.checar_url`, SSRF) abortadas."""

    sessao_da_pessoa = False  # perfil novo: nunca é a sessão da pessoa

    def __init__(self, checar_destino=None):
        try:
            from playwright.sync_api import sync_playwright  # noqa: PLC0415 (dependência opcional)
        except ImportError as e:
            raise NavegadorIndisponivel("Navegador não instalado. No PC: `uv sync --extra navegador` e "
                                        "`uv run playwright install chromium`.") from e
        if checar_destino is None:
            from research.seguranca import checar_url as checar_destino  # noqa: PLC0415
        self._checar = checar_destino
        self._status: int | None = None
        self._pw = sync_playwright().start()
        try:
            self._browser = self._pw.chromium.launch(headless=True)
            self._ctx = self._browser.new_context(accept_downloads=False, service_workers="block")
            self._ctx.route("**/*", self._filtrar)
            self._page = self._ctx.new_page()
            self._page.on("dialog", lambda d: d.dismiss())
        except Exception:
            self._pw.stop()
            raise

    def _filtrar(self, route) -> None:
        req = route.request
        if req.is_navigation_request():
            if req.method.upper() not in ("GET", "HEAD"):
                return route.abort("blockedbyclient")
            try:
                self._checar(req.url)
            except Exception:
                return route.abort("blockedbyclient")
        return route.continue_()

    def abrir(self, url: str, timeout_s: float) -> Pagina:
        resp = self._page.goto(url, wait_until="domcontentloaded", timeout=int(timeout_s * 1000))
        self._status = resp.status if resp is not None else None
        return self.estado()

    def estado(self) -> Pagina:
        return Pagina(url=self._page.url, titulo=self._page.title(), status=self._status)

    def texto(self) -> str:
        return self._page.inner_text("body") if self._page.url != "about:blank" else ""

    def rolar(self, pixels: int) -> None:
        self._page.mouse.wheel(0, pixels)

    def esperar(self, segundos: float) -> None:
        self._page.wait_for_timeout(int(segundos * 1000))

    def extrair(self, seletor: str, limite: int) -> list[str]:
        return self._page.locator(seletor).all_inner_texts()[:limite]

    def fechar(self) -> None:
        for fn in (self._ctx.close, self._browser.close, self._pw.stop):
            try:
                fn()
            except Exception:
                pass


# ---------------------------------------------------------------------------------------------------------------
# robots.txt (respeitado antes de abrir; erro de rede = permitido, 401/403 = proibido, como o robotparser)
# ---------------------------------------------------------------------------------------------------------------

class _SemRedirecionar(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # o robots.txt não segue redirecionamento (nada de rede interna)
        return None


class Robots:
    def __init__(self, timeout_s: float = 10.0, abrir_url=None):
        self._cache: dict[str, urllib.robotparser.RobotFileParser | bool] = {}
        self._timeout = timeout_s
        self._abrir = abrir_url or urllib.request.build_opener(_SemRedirecionar).open

    def __call__(self, url: str) -> bool:
        p = urllib.parse.urlsplit(url)
        base = f"{p.scheme}://{p.netloc}"
        if base not in self._cache:
            self._cache[base] = self._ler(base + "/robots.txt")
        rp = self._cache[base]
        return rp if isinstance(rp, bool) else rp.can_fetch(AGENTE_ROBOTS, url)

    def _ler(self, url: str):
        try:
            with self._abrir(url, timeout=self._timeout) as r:
                corpo = r.read(500_000).decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return not (e.code in (401, 403))
        except Exception:
            return True
        rp = urllib.robotparser.RobotFileParser()
        rp.parse(corpo.splitlines())
        return rp


# ---------------------------------------------------------------------------------------------------------------
# Executor
# ---------------------------------------------------------------------------------------------------------------

@dataclass
class Resultado:
    ok: bool
    acao: str
    desfecho: str
    proximo: str
    motivo: str = ""
    nivel: int | None = None
    assinatura: str = ""
    url: str = ""
    titulo: str = ""
    dados: object = None  # texto (ler) ou lista de textos (extrair). É DADO de fora, nunca ordem.
    passo: int = 0

    def para_dict(self) -> dict:
        return asdict(self)


_SESSAO_OK = re.compile(r"[^A-Za-z0-9_.-]")


@dataclass
class _Pendente:
    acao: dict
    decisao: dict
    passo: int = 0


class ExecutorNavegador:
    """Executa ações de leitura no navegador, uma por vez, sempre depois de `navegador_protocolo.avaliar`.

    `executar(acao)` recebe a ação proposta (formato do protocolo) e devolve um `Resultado`:
    - `aprovado` e leitura: age e devolve os dados;
    - `aguardando_confirmacao` (nível 3, ou nível 1 com `NAVEGADOR_NIVEL1=confirmar`): NÃO age; guarda a ação e
      devolve a `assinatura`. Só `confirmar(assinatura, True)`, com o "sim" vindo da pessoa na tela, libera;
    - `negado`: não age (o motivo vai no log e no resultado);
    - `bloqueado_anti_bot`: não age e ENCERRA a tarefa: toda ação seguinte também é devolvida para a pessoa.
    """

    def __init__(self, driver: DriverLeitura, *, env=None, sessao: str = "", politica: nav.Politica | None = None,
                 autenticada: bool | None = None, dominios_permitidos=(), pasta_log: Path | str | None = None,
                 intervalo_s: float | None = None, max_passos: int = nav.MAX_PASSOS_POR_TAREFA,
                 max_paginas_por_minuto: int = nav.MAX_PAGINAS_POR_MINUTO, timeout_pagina_s: float = TIMEOUT_PAGINA_S,
                 checar_destino=None, robots=None, relogio=time.monotonic, relogio_log=time.time, dormir=time.sleep):
        amb = ambiente(env)
        if not navegador_ligado(amb):
            raise NavegadorDesligado("O OpenCode Navegador está desligado (NAVEGADOR=desligado). Para ligar, ponha "
                                     "NAVEGADOR=ligado no .env.")
        self.driver = driver
        self.politica = politica or nav.politica_do_ambiente(amb)
        self.sessao = _SESSAO_OK.sub("_", sessao)[:80] or f"nav-{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(3)}"
        self._autenticada = autenticada
        self.dominios_permitidos = tuple(dominios_permitidos or ())
        # Limites: só podem ficar MAIS conservadores que os do protocolo.
        self.intervalo_s = max(nav.INTERVALO_MIN_S, intervalo_do_ambiente(amb) if intervalo_s is None else intervalo_s)
        self.max_passos = max(1, min(int(max_passos), nav.MAX_PASSOS_POR_TAREFA))
        self.max_paginas_por_minuto = max(1, min(int(max_paginas_por_minuto), nav.MAX_PAGINAS_POR_MINUTO))
        self.timeout_pagina_s = max(1.0, min(float(timeout_pagina_s), TIMEOUT_PAGINA_S))
        if checar_destino is None:
            from research.seguranca import checar_url as checar_destino  # noqa: PLC0415
        self._checar_destino = checar_destino
        self._robots = robots if robots is not None else Robots()
        self._relogio, self._relogio_log, self._dormir = relogio, relogio_log, dormir
        if pasta_log is None:
            import config  # noqa: PLC0415
            pasta_log = Path(config.DATA_DIR) / "navegador"
        self.arquivo_log: Path | None = Path(pasta_log) / f"{self.sessao}.jsonl" if pasta_log is not False else None
        self.linhas: list[str] = []
        self._passo = 0
        self._executadas = 0
        self._ultima_acao: float | None = None
        self._paginas: dict[str, deque] = {}
        self._pendentes: dict[str, _Pendente] = {}
        self._url = ""
        self.bloqueio = ""        # motivo do bloqueio anti-robô (tarefa encerrada)
        self.encerrado = ""       # motivo do encerramento (bloqueio ou orçamento)

    # ------------------------------------------------------------------ atalhos (só leitura)
    def abrir(self, url: str, motivo: str = "") -> Resultado:
        return self.executar({"acao": "abrir", "url": url, "motivo": motivo})

    def ler(self) -> Resultado:
        return self.executar({"acao": "ler"})

    def rolar(self, pixels: int = 800) -> Resultado:
        return self.executar({"acao": "rolar", "pixels": pixels})

    def esperar(self, segundos: float = 1.0) -> Resultado:
        return self.executar({"acao": "esperar", "segundos": segundos})

    def extrair(self, seletor: str) -> Resultado:
        return self.executar({"acao": "extrair", "alvo": {"seletor": seletor}})

    @property
    def autenticada(self) -> bool:
        """Na dúvida, True: só é False se ninguém disse True E o driver garante perfil sem sessão da pessoa."""
        return self._autenticada is True or getattr(self.driver, "sessao_da_pessoa", None) is not False

    @property
    def pendentes(self) -> dict:
        return {a: dict(p.acao) for a, p in self._pendentes.items()}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.fechar()

    def fechar(self) -> None:
        self._pendentes.clear()
        self.driver.fechar()

    # ------------------------------------------------------------------ decisão
    def executar(self, acao: dict) -> Resultado:
        acao = dict(acao) if isinstance(acao, dict) else {}
        self._passo += 1
        passo = self._passo
        decisao = self._avaliar(acao)
        if decisao["desfecho"] == "aprovado":
            decisao = self._travas(acao, decisao)
        self._log_decisao(passo, acao, decisao)
        if decisao["desfecho"] == "aguardando_confirmacao":
            self._pendentes[decisao["assinatura"]] = _Pendente(acao=acao, decisao=decisao, passo=passo)
            return self._resultado(False, acao, decisao, passo)
        if decisao["desfecho"] != "aprovado":
            return self._resultado(False, acao, decisao, passo)
        return self._agir(passo, acao, decisao)

    def confirmar(self, assinatura: str, resposta: bool, acao: dict | None = None) -> Resultado:
        """Aplica o "sim" (só `True`) ou o "não" da PESSOA à ação pausada com essa `assinatura`.

        `acao`, quando vem, é a ação que a tela mostrou: se não for idêntica à pausada, o "sim" não vale.
        Nível 3 nunca roda aqui, nem com "sim": o executor da Fase 5 só lê."""
        self._passo += 1
        passo = self._passo
        pend = self._pendentes.pop(str(assinatura or ""), None)
        if pend is None:
            d = nav._decisao(nav.NIVEL_EFEITO_COLATERAL, "negado", "nenhuma ação aguardando com essa assinatura",
                             acao or {})
            self._log_decisao(passo, acao or {}, d)
            return self._resultado(False, acao or {}, d, passo)
        decisao = nav.confirmar(pend.decisao, pend.acao if acao is None else acao, resposta)
        decisao.setdefault("assinatura", pend.decisao["assinatura"])
        if decisao["desfecho"] == "aprovado":
            # O mundo pode ter mudado desde a pergunta (outra página, bloqueio): reavalia antes de agir.
            agora = self._avaliar(pend.acao)
            if agora["desfecho"] in ("negado", "bloqueado_anti_bot"):
                decisao = agora
            else:
                decisao = self._travas(pend.acao, decisao)
        self._log_decisao(passo, pend.acao, decisao)
        if decisao["desfecho"] != "aprovado":
            return self._resultado(False, pend.acao, decisao, passo)
        return self._agir(passo, pend.acao, decisao)

    def _avaliar(self, acao: dict) -> dict:
        d = nav.avaliar(acao, autenticada=self.autenticada, url_atual=self._url, politica=self.politica,
                        dominios_permitidos=self.dominios_permitidos, bloqueio=self.bloqueio)
        if d["desfecho"] in ("negado", "bloqueado_anti_bot"):
            return d
        if self.encerrado:
            return self._negar(d, f"tarefa encerrada: {self.encerrado}")
        if self._executadas >= self.max_passos:
            self.encerrado = f"chegou no limite de {self.max_passos} passos"
            return self._negar(d, f"orçamento: {self.encerrado}; devolva o que já foi lido")
        return d

    def _travas(self, acao: dict, decisao: dict) -> dict:
        """Travas do executor sobre uma decisão `aprovado` (ou um "sim" da pessoa), antes de agir."""
        tipo = str(acao.get("acao") or "")
        if tipo not in OPERACOES:
            return self._negar(decisao, f"o executor da Fase 5 só lê ({', '.join(OPERACOES)}); '{tipo}' não é "
                               "executado, nem com o \"sim\" da pessoa")
        if tipo in ("ler", "rolar", "esperar", "extrair") and not self._url:
            return self._negar(decisao, "nenhuma página aberta: use 'abrir' antes")
        if tipo == "abrir":
            url = str(acao.get("url") or "")
            try:
                self._checar_destino(url)
            except Exception as e:
                return self._negar(decisao, f"endereço recusado ({e})")
            try:
                permitido = bool(self._robots(url))
            except Exception:
                permitido = True
            if not permitido:
                return self._negar(decisao, "o robots.txt do site pede para robôs não lerem esta página")
        return decisao

    @staticmethod
    def _negar(decisao: dict, motivo: str) -> dict:
        return {**decisao, "desfecho": "negado", "requer_confirmacao": False, "proximo": "parar", "motivo": motivo}

    # ------------------------------------------------------------------ ação
    def _ritmo(self, tipo: str, url: str) -> None:
        """Ritmo FIXO: intervalo mínimo entre ações e no máximo N páginas por minuto por domínio. Nada aleatório."""
        if self._ultima_acao is not None:
            falta = self.intervalo_s - (self._relogio() - self._ultima_acao)
            if falta > 0:
                self._dormir(falta)
        if tipo == "abrir":
            host = (urllib.parse.urlsplit(url).hostname or "").lower()
            janela = self._paginas.setdefault(host, deque())
            agora = self._relogio()
            while janela and agora - janela[0] >= 60:
                janela.popleft()
            if len(janela) >= self.max_paginas_por_minuto:
                self._dormir(60 - (agora - janela[0]))
                janela.popleft()
            janela.append(self._relogio())
        self._ultima_acao = self._relogio()

    def _agir(self, passo: int, acao: dict, decisao: dict) -> Resultado:
        tipo = acao["acao"]
        self._ritmo(tipo, str(acao.get("url") or ""))
        self._executadas += 1
        inicio = self._relogio()
        dados = None
        try:
            if tipo == "abrir":
                self.driver.abrir(str(acao["url"]), self.timeout_pagina_s)
            elif tipo == "rolar":
                self.driver.rolar(_limitar_int(acao.get("pixels"), 800, -MAX_ROLAGEM_PX, MAX_ROLAGEM_PX))
            elif tipo == "esperar":
                self.driver.esperar(_limitar_float(acao.get("segundos"), 1.0, 0.0, MAX_ESPERA_S))
            elif tipo == "extrair":
                seletor = str((acao.get("alvo") or {}).get("seletor") or "")
                dados = [str(t)[:MAX_ITEM_EXTRAIDO] for t in self.driver.extrair(seletor, MAX_ITENS_EXTRAIDOS)]
                dados = dados[:MAX_ITENS_EXTRAIDOS]
            pagina = self.driver.estado()
            texto = str(self.driver.texto() or "")
        except Exception as e:  # erro do navegador ou da página: não repete em laço
            duracao = int((self._relogio() - inicio) * 1000)
            self._log(nav.registro(self.sessao, passo, acao, "erro", duracao_ms=duracao, erro=f"{type(e).__name__}: {e}",
                                   nivel=decisao["nivel"], desfecho="aprovado", relogio=self._relogio_log))
            return self._resultado(False, acao, {**decisao, "proximo": "parar", "motivo": f"o navegador falhou: {e}"},
                                   passo, resultado_ok=False)
        duracao = int((self._relogio() - inicio) * 1000)
        if tipo == "abrir" or pagina.url:
            self._url = pagina.url or self._url
        estado = {"url": pagina.url, "titulo": pagina.titulo[:200], "status": pagina.status,
                  "hash": hashlib.sha256(texto.encode("utf-8", "replace")).hexdigest()[:16]}
        motivo_bloqueio = nav.sinal_de_bloqueio(pagina.status, pagina.titulo, texto)
        if motivo_bloqueio:
            # Para a tarefa: nada do que a página mostrou volta como dado; a pessoa abre no navegador dela.
            self.bloqueio = self.encerrado = motivo_bloqueio
            bloqueada = nav._decisao(decisao["nivel"], "bloqueado_anti_bot",
                                     f"o site barrou a automação ({motivo_bloqueio}): devolva a página para a pessoa; "
                                     "não tente de novo nem contorne", acao)
            self._log(nav.registro(self.sessao, passo, acao, "devolver_para_pessoa", duracao_ms=duracao,
                                   erro=bloqueada["motivo"], estado=estado, nivel=decisao["nivel"],
                                   desfecho="bloqueado_anti_bot", relogio=self._relogio_log))
            return self._resultado(False, acao, bloqueada, passo, pagina=pagina)
        if tipo == "abrir":
            # Pós-condição: o redirecionamento não pode levar para fora do que foi permitido (lista ou nível 2).
            depois = nav.avaliar({"acao": "ler"}, autenticada=self.autenticada, url_atual=pagina.url,
                                 politica=self.politica, dominios_permitidos=self.dominios_permitidos)
            fora = _fora_da_lista(pagina.url, self.dominios_permitidos)
            if depois["desfecho"] == "negado" or fora:
                negada = self._negar(decisao, f"a página redirecionou para {nav._host(pagina.url) or '(sem endereço)'}, "
                                     "fora do que foi permitido: nada foi lido")
                self._log(nav.registro(self.sessao, passo, acao, "parar", duracao_ms=duracao, erro=negada["motivo"],
                                       estado=estado, nivel=decisao["nivel"], desfecho="negado",
                                       relogio=self._relogio_log))
                self._url = ""
                return self._resultado(False, acao, negada, passo, pagina=pagina)
        if tipo == "ler":
            dados = texto[:MAX_TEXTO]
        self._log(nav.registro(self.sessao, passo, acao, "ok", duracao_ms=duracao, estado=estado,
                               nivel=decisao["nivel"], desfecho="aprovado", relogio=self._relogio_log))
        return self._resultado(True, acao, decisao, passo, pagina=pagina, dados=dados)

    # ------------------------------------------------------------------ registro e resultado
    def _log_decisao(self, passo: int, acao: dict, decisao: dict) -> None:
        self._log(nav.registro_da_decisao(self.sessao, passo, acao, decisao, relogio=self._relogio_log))

    def _log(self, linha: str) -> None:
        self.linhas.append(linha)
        if self.arquivo_log is not None:
            self.arquivo_log.parent.mkdir(parents=True, exist_ok=True)
            with self.arquivo_log.open("a", encoding="utf-8") as f:
                f.write(linha + "\n")

    def _resultado(self, ok: bool, acao: dict, decisao: dict, passo: int, *, pagina: Pagina | None = None,
                   dados=None, resultado_ok: bool = True) -> Resultado:
        return Resultado(ok=ok and resultado_ok, acao=str(acao.get("acao") or ""), desfecho=decisao["desfecho"],
                         proximo=decisao["proximo"], motivo=decisao.get("motivo", ""), nivel=decisao.get("nivel"),
                         assinatura=decisao.get("assinatura", ""), url=(pagina.url if pagina else self._url),
                         titulo=(pagina.titulo if pagina else ""), dados=dados, passo=passo)


def _fora_da_lista(url: str, dominios) -> bool:
    if not dominios:
        return False
    host = nav._host(url)
    return not any(host == d or host.endswith("." + d) for d in dominios)


def _limitar_int(valor, padrao: int, minimo: int, maximo: int) -> int:
    try:
        n = int(valor)
    except (TypeError, ValueError):
        n = padrao
    return max(minimo, min(maximo, n))


def _limitar_float(valor, padrao: float, minimo: float, maximo: float) -> float:
    try:
        n = float(valor)
    except (TypeError, ValueError):
        n = padrao
    return max(minimo, min(maximo, n))


def main(argv=None) -> int:
    """Teste manual no PC: `uv run python navegador_executor.py https://exemplo.com [--extrair h1]`."""
    import argparse  # noqa: PLC0415
    p = argparse.ArgumentParser(description="OpenCode Navegador (só leitura): abre uma página pública e mostra o texto.")
    p.add_argument("url")
    p.add_argument("--extrair", default="", help="seletor CSS para extrair (opcional)")
    args = p.parse_args(argv)
    try:
        with ExecutorNavegador(PlaywrightDriver()) as ex:
            res = ex.abrir(args.url)
            if res.ok:
                res = ex.extrair(args.extrair) if args.extrair else ex.ler()
            saida = res.para_dict()
            if isinstance(saida.get("dados"), str):
                saida["dados"] = saida["dados"][:2000]
            print(json.dumps(saida, ensure_ascii=False, indent=2))
            print(f"\nLog: {ex.arquivo_log}")
            return 0 if res.ok else 1
    except (NavegadorDesligado, NavegadorIndisponivel) as e:
        print(e)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
