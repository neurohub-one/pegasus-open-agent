"""Fase 5: executor do OpenCode Navegador, só leitura, preso às decisões do protocolo (navegador_executor.py).

Contrato em docs/INTENCAO_E_NAVEGADOR.md, seção 4. Os testes usam um driver falso: nenhum navegador de verdade abre."""
import io
import ipaddress
import json
import socket
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import navegador_executor as ex  # noqa: E402
import navegador_protocolo as nav  # noqa: E402
from research import seguranca  # noqa: E402

LIGADO = {"NAVEGADOR": "ligado"}


def _resolver_publico(host, port, proto=0):
    """DNS falso: nome vira um IP público; IP fica como está (127.0.0.1 continua interno)."""
    try:
        ipaddress.ip_address(host)
        ip = host
    except ValueError:
        ip = "93.184.216.34"
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))]


def _checar(url):
    return seguranca.checar_url(url, resolver=_resolver_publico)


class DriverFalso(ex.DriverLeitura):
    """Páginas em memória. Tem métodos de escrita de propósito: se o executor chamar um deles, o teste falha."""

    def __init__(self, paginas=None, sessao_da_pessoa=False, ao_abrir=None):
        self.paginas = paginas or {}
        self.sessao_da_pessoa = sessao_da_pessoa
        self.chamadas = []
        self.proibidas = []
        self._atual = ex.Pagina()
        self._texto = ""
        self._elementos = {}
        self.ao_abrir = ao_abrir
        self.fechado = False

    def abrir(self, url, timeout_s):
        self.chamadas.append(("abrir", url))
        if self.ao_abrir:
            self.ao_abrir(url)
        p = self.paginas.get(url, {})
        final = p.get("final", url)
        self._atual = ex.Pagina(url=final, titulo=p.get("titulo", "Página"), status=p.get("status", 200))
        self._texto = p.get("texto", "conteúdo público")
        self._elementos = p.get("elementos", {})
        self._depois_de_rolar = p.get("depois_de_rolar")
        return self._atual

    def estado(self):
        return self._atual

    def texto(self):
        return self._texto

    def rolar(self, pixels):
        self.chamadas.append(("rolar", pixels))
        if self._depois_de_rolar:
            self._texto = self._depois_de_rolar

    def esperar(self, segundos):
        self.chamadas.append(("esperar", segundos))

    def extrair(self, seletor, limite):
        self.chamadas.append(("extrair", seletor))
        return list(self._elementos.get(seletor, []))[:limite]

    def fechar(self):
        self.fechado = True

    # nunca podem ser chamados pelo executor
    def clicar(self, *a, **k):
        self.proibidas.append("clicar")

    def digitar(self, *a, **k):
        self.proibidas.append("digitar")

    def enviar_formulario(self, *a, **k):
        self.proibidas.append("enviar_formulario")

    def login(self, *a, **k):
        self.proibidas.append("login")


class Relogio:
    def __init__(self):
        self.t = 1000.0
        self.dormidas = []

    def __call__(self):
        return self.t

    def dormir(self, s):
        self.dormidas.append(round(s, 3))
        self.t += s


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self._tmp.name)
        self.relogio = Relogio()

    def tearDown(self):
        self._tmp.cleanup()

    def executor(self, driver, **kw):
        kw.setdefault("env", LIGADO)
        kw.setdefault("sessao", "teste")
        kw.setdefault("pasta_log", self.pasta)
        kw.setdefault("checar_destino", _checar)
        kw.setdefault("robots", lambda url: True)
        kw.setdefault("relogio", self.relogio)
        kw.setdefault("relogio_log", lambda: 1.0)
        kw.setdefault("dormir", self.relogio.dormir)
        return ex.ExecutorNavegador(driver, **kw)

    def log(self, e):
        return [json.loads(x) for x in e.arquivo_log.read_text(encoding="utf-8").splitlines()]


class TestDesligadoPorPadrao(Base):
    def test_sem_navegador_ligado_nao_cria_executor(self):
        for env in ({}, {"NAVEGADOR": "desligado"}, {"NAVEGADOR": "sim"}, {"NAVEGADOR": "1"}, {"NAVEGADOR": ""}):
            with self.assertRaises(ex.NavegadorDesligado, msg=env):
                ex.ExecutorNavegador(DriverFalso(), env=env, pasta_log=False)
        self.assertTrue(ex.navegador_ligado({"NAVEGADOR": " Ligado "}))
        self.assertFalse(ex.navegador_ligado({}))

    def test_env_example_vem_desligado(self):
        texto = (RAIZ / ".env.example").read_text(encoding="utf-8")
        self.assertIn("\nNAVEGADOR=desligado\n", texto)
        self.assertIn("\nNAVEGADOR_INTERVALO_S=2\n", texto)

    def test_ambiente_usa_o_env_quando_nao_ha_variavel(self):
        self.assertEqual(ex.ambiente({"A": "1"}), {"A": "1"})


class TestNivel1LeituraPublica(Base):
    def test_abrir_ler_rolar_esperar_extrair(self):
        url = "https://www.exemplo.org/tabela"
        d = DriverFalso({url: {"titulo": "Tabela", "texto": "linha 1\nlinha 2",
                               "elementos": {"td": ["a", "b", "c"]}}})
        e = self.executor(d)
        r = e.abrir(url)
        self.assertEqual((r.ok, r.nivel, r.desfecho, r.proximo, r.titulo), (True, 1, "aprovado", "executar", "Tabela"))
        self.assertEqual(e.ler().dados, "linha 1\nlinha 2")
        self.assertTrue(e.rolar(10_000).ok)
        self.assertTrue(e.esperar(99).ok)
        self.assertEqual(e.extrair("td").dados, ["a", "b", "c"])
        self.assertIn(("rolar", ex.MAX_ROLAGEM_PX), d.chamadas)       # rolagem limitada
        self.assertIn(("esperar", ex.MAX_ESPERA_S), d.chamadas)       # espera limitada
        self.assertEqual(d.proibidas, [])
        self.assertFalse(e.autenticada)

    def test_cada_acao_registra_a_decisao_antes_de_agir(self):
        url = "https://www.exemplo.org/"
        visto = []
        d = DriverFalso()
        e = self.executor(d)
        d.ao_abrir = lambda u: visto.append(json.loads(e.arquivo_log.read_text(encoding="utf-8").splitlines()[-1]))
        e.abrir(url)
        e.ler()
        # quando o driver foi chamado, a última linha do log já era a decisão aprovada
        self.assertEqual((visto[0]["v"], visto[0]["desfecho"], visto[0]["resultado"], visto[0]["nivel"]),
                         (2, "aprovado", "executar", 1))
        linhas = self.log(e)
        self.assertEqual([(x["passo"], x["resultado"]) for x in linhas],
                         [(1, "executar"), (1, "ok"), (2, "executar"), (2, "ok")])
        self.assertTrue(all(x["v"] == nav.VERSAO_REGISTRO for x in linhas))
        self.assertEqual(linhas[1]["estado"]["url"], url)
        self.assertEqual(len(linhas[1]["estado"]["hash"]), 16)
        self.assertEqual(e.linhas, e.arquivo_log.read_text(encoding="utf-8").splitlines())

    def test_ler_sem_pagina_aberta_e_negado(self):
        e = self.executor(DriverFalso())
        r = e.ler()
        self.assertEqual((r.ok, r.desfecho), (False, "negado"))
        self.assertIn("abrir", r.motivo)

    def test_endereco_interno_e_robots_e_lista_de_dominios(self):
        d = DriverFalso()
        e = self.executor(d, robots=lambda url: not url.endswith("/privado"), dominios_permitidos=("exemplo.org",))
        self.assertEqual(e.abrir("http://127.0.0.1:4790/api").desfecho, "negado")
        self.assertEqual(e.abrir("https://outro.net/").desfecho, "negado")
        e2 = self.executor(DriverFalso(), robots=lambda url: not url.endswith("/privado"))
        r = e2.abrir("https://www.exemplo.org/privado")
        self.assertEqual(r.desfecho, "negado")
        self.assertIn("robots.txt", r.motivo)
        self.assertEqual(d.chamadas, [])

    def test_redirecionamento_para_fora_da_lista_nao_devolve_nada(self):
        url = "https://www.exemplo.org/link"
        d = DriverFalso({url: {"final": "https://golpe.example/pagina", "texto": "outro site"}})
        e = self.executor(d, dominios_permitidos=("exemplo.org",))
        r = e.abrir(url)
        self.assertEqual((r.ok, r.desfecho, r.dados), (False, "negado", None))
        self.assertEqual(e.ler().desfecho, "negado")  # a página foi descartada: precisa abrir de novo

    def test_nivel1_configurado_como_confirmar_pausa_ate_o_sim(self):
        url = "https://www.exemplo.org/"
        d = DriverFalso()
        e = self.executor(d, politica=nav.Politica(nivel1="confirmar"))
        r = e.abrir(url)
        self.assertEqual((r.ok, r.desfecho, r.proximo, r.nivel), (False, "aguardando_confirmacao", "perguntar_a_pessoa", 1))
        self.assertEqual(d.chamadas, [])
        self.assertIn(r.assinatura, e.pendentes)
        # assinatura errada ou ação diferente: não vale
        self.assertEqual(e.confirmar("outra", True).desfecho, "negado")
        r2 = e.abrir(url)
        self.assertEqual(e.confirmar(r2.assinatura, True, acao={"acao": "abrir", "url": "https://x.example/"}).desfecho,
                         "negado")
        self.assertEqual(d.chamadas, [])
        # "não" da pessoa e "sim" que não é True
        r3 = e.abrir(url)
        self.assertEqual(e.confirmar(r3.assinatura, "sim").desfecho, "negado")
        self.assertEqual(d.chamadas, [])
        # "sim" com a assinatura exata: executa
        r4 = e.abrir(url)
        ok = e.confirmar(r4.assinatura, True)
        self.assertEqual((ok.ok, ok.desfecho), (True, "aprovado"))
        self.assertEqual(d.chamadas, [("abrir", url)])
        self.assertEqual(e.confirmar(r4.assinatura, True).desfecho, "negado")  # o "sim" vale uma vez só


class TestNivel2LeituraAutenticada(Base):
    def test_na_duvida_e_autenticada_e_fora_da_lista_e_negada(self):
        url = "https://www.exemplo-social.com/feed"
        for driver, autenticada in ((DriverFalso(sessao_da_pessoa=None), None),
                                    (DriverFalso(sessao_da_pessoa=None), False),
                                    (DriverFalso(sessao_da_pessoa=True), None),
                                    (DriverFalso(sessao_da_pessoa=False), True)):
            e = self.executor(driver, autenticada=autenticada)
            self.assertTrue(e.autenticada)
            r = e.abrir(url)
            self.assertEqual((r.ok, r.nivel, r.desfecho), (False, 2, "negado"))
            self.assertIn("NAVEGADOR_SITES_AUTENTICADOS", r.motivo)
            self.assertEqual(driver.chamadas, [])
            self.assertEqual(self.log(e)[-1]["desfecho"], "negado")

    def test_site_liberado_le_no_nivel2(self):
        url = "https://m.exemplo-social.com/feed"
        d = DriverFalso({url: {"texto": "posts"}}, sessao_da_pessoa=None)
        e = self.executor(d, env={**LIGADO, "NAVEGADOR_SITES_AUTENTICADOS": "exemplo-social.com"})
        self.assertEqual(e.politica.sites_autenticados, ("exemplo-social.com",))
        r = e.abrir(url)
        self.assertEqual((r.ok, r.nivel, r.desfecho), (True, 2, "aprovado"))
        self.assertEqual(e.ler().dados, "posts")
        self.assertEqual(e.abrir("https://banco.example/extrato").desfecho, "negado")


class TestNivel3NuncaExecuta(Base):
    def test_efeito_colateral_pausa_e_nao_executa_nem_com_sim(self):
        d = DriverFalso()
        e = self.executor(d)
        e.abrir("https://www.exemplo.org/post")
        antes = list(d.chamadas)
        for acao in ({"acao": "clicar", "alvo": {"seletor": "button", "texto_esperado": "Enviar"}},
                     {"acao": "publicar"}, {"acao": "enviar_formulario"}, {"acao": "comprar"},
                     {"acao": "baixar_arquivo", "url": "https://www.exemplo.org/a.zip"},
                     {"acao": "curtir"}, {"acao": "excluir"}):
            r = e.executar(acao)
            self.assertEqual((r.ok, r.nivel, r.desfecho, r.proximo), (False, 3, "aguardando_confirmacao",
                                                                       "perguntar_a_pessoa"), acao)
            sim = e.confirmar(r.assinatura, True)
            self.assertEqual((sim.ok, sim.desfecho), (False, "negado"), acao)
            self.assertIn("só lê", sim.motivo)
        self.assertEqual(d.chamadas, antes)
        self.assertEqual(d.proibidas, [])
        self.assertEqual(e.pendentes, {})

    def test_clique_de_leitura_e_digitacao_tambem_nao_rodam_na_fase5(self):
        d = DriverFalso()
        e = self.executor(d)
        e.abrir("https://www.exemplo.org/")
        for acao in ({"acao": "clicar", "alvo": {"seletor": "#aba-2", "texto_esperado": "Próxima página"}},
                     {"acao": "digitar", "alvo": {"seletor": "input[name=q]"}, "texto": "café"}):
            r = e.executar(acao)
            self.assertEqual((r.nivel, r.desfecho), (1, "negado"), acao)
        self.assertEqual(d.proibidas, [])

    def test_login_e_segredo_sao_negados(self):
        e = self.executor(DriverFalso())
        self.assertEqual(e.executar({"acao": "login"}).desfecho, "negado")
        r = e.executar({"acao": "digitar", "alvo": {"seletor": "input[type=password]"}, "texto": "x"})
        self.assertEqual(r.desfecho, "negado")
        self.assertNotIn('"texto": "x"', e.arquivo_log.read_text(encoding="utf-8"))


class TestBloqueioAntiRobo(Base):
    CASOS = {
        "403": ({"status": 403, "texto": "Forbidden"}, "acesso_negado"),
        "429": ({"status": 429, "texto": "Too Many Requests"}, "limite_do_site"),
        "captcha": ({"status": 200, "texto": "Resolva o reCAPTCHA para continuar"}, "captcha"),
        "humano": ({"status": 200, "titulo": "Just a moment", "texto": "Verify you are human"}, "verificacao_humana"),
        "login": ({"status": 200, "texto": "Faça login para continuar"}, "muro_de_login"),
    }

    def test_para_na_hora_sem_tentar_de_novo(self):
        for nome, (pagina, motivo) in self.CASOS.items():
            url = "https://www.exemplo.org/" + nome
            d = DriverFalso({url: pagina})
            e = self.executor(d)
            r = e.abrir(url)
            self.assertEqual((r.ok, r.desfecho, r.proximo, r.dados), (False, "bloqueado_anti_bot", "devolver_para_pessoa",
                                                                      None), nome)
            self.assertEqual(e.bloqueio, motivo, nome)
            self.assertEqual(self.log(e)[-1]["desfecho"], "bloqueado_anti_bot")
            # tudo o que vem depois é devolvido, sem chamar o navegador de novo (sem retry, sem outro site)
            for depois in (e.ler(), e.abrir(url), e.abrir("https://outro.example/"), e.rolar()):
                self.assertEqual(depois.desfecho, "bloqueado_anti_bot", nome)
            self.assertEqual(d.chamadas, [("abrir", url)], nome)

    def test_bloqueio_que_aparece_depois_de_rolar(self):
        url = "https://www.exemplo.org/lista"
        d = DriverFalso({url: {"texto": "itens", "depois_de_rolar": "unusual traffic from your computer"}})
        e = self.executor(d)
        self.assertTrue(e.abrir(url).ok)
        r = e.rolar()
        self.assertEqual(r.desfecho, "bloqueado_anti_bot")
        self.assertEqual(e.ler().desfecho, "bloqueado_anti_bot")

    def test_acao_pausada_nao_roda_depois_de_um_bloqueio(self):
        url = "https://www.exemplo.org/"
        d = DriverFalso({url: {"status": 200}, "https://www.exemplo.org/b": {"status": 429}})
        e = self.executor(d, politica=nav.Politica(nivel1="confirmar"))
        pausada = e.abrir(url)
        e2 = e.abrir("https://www.exemplo.org/b")
        e.confirmar(e2.assinatura, True)  # abre e encontra o 429
        self.assertEqual(e.confirmar(pausada.assinatura, True).desfecho, "bloqueado_anti_bot")
        self.assertEqual(d.chamadas, [("abrir", "https://www.exemplo.org/b")])


class TestRitmoEOrcamento(Base):
    def test_intervalo_fixo_so_para_mais_devagar(self):
        e = self.executor(DriverFalso(), intervalo_s=0.1)
        self.assertEqual(e.intervalo_s, nav.INTERVALO_MIN_S)
        e.abrir("https://www.exemplo.org/")
        e.ler()
        self.assertEqual(self.relogio.dormidas, [nav.INTERVALO_MIN_S])
        lento = self.executor(DriverFalso(), env={**LIGADO, "NAVEGADOR_INTERVALO_S": "5"})
        self.assertEqual(lento.intervalo_s, 5.0)
        self.assertEqual(ex.intervalo_do_ambiente({"NAVEGADOR_INTERVALO_S": "0"}), nav.INTERVALO_MIN_S)
        self.assertEqual(ex.intervalo_do_ambiente({"NAVEGADOR_INTERVALO_S": "abc"}), nav.INTERVALO_MIN_S)

    def test_paginas_por_minuto_por_dominio(self):
        e = self.executor(DriverFalso(), max_paginas_por_minuto=99)
        self.assertEqual(e.max_paginas_por_minuto, nav.MAX_PAGINAS_POR_MINUTO)
        for i in range(nav.MAX_PAGINAS_POR_MINUTO + 1):
            self.assertTrue(e.abrir(f"https://www.exemplo.org/{i}").ok)
        # 10 páginas em 18 s; a 11ª espera a janela de 1 minuto abrir (espera fixa, não aleatória)
        self.assertGreater(max(self.relogio.dormidas), nav.INTERVALO_MIN_S)

    def test_orcamento_de_passos(self):
        e = self.executor(DriverFalso(), max_passos=2)
        self.assertTrue(e.abrir("https://www.exemplo.org/").ok)
        self.assertTrue(e.ler().ok)
        r = e.ler()
        self.assertEqual(r.desfecho, "negado")
        self.assertIn("orçamento", r.motivo)
        self.assertEqual(self.executor(DriverFalso(), max_passos=999).max_passos, nav.MAX_PASSOS_POR_TAREFA)

    def test_erro_do_navegador_nao_repete(self):
        class Quebra(DriverFalso):
            def abrir(self, url, timeout_s):
                self.chamadas.append(("abrir", url))
                raise TimeoutError("demorou")
        d = Quebra()
        e = self.executor(d)
        r = e.abrir("https://www.exemplo.org/")
        self.assertFalse(r.ok)
        self.assertIn("demorou", r.motivo)
        self.assertEqual(d.chamadas, [("abrir", "https://www.exemplo.org/")])
        self.assertEqual(self.log(e)[-1]["resultado"], "erro")


class TestRobots(unittest.TestCase):
    def _abrir(self, corpo=None, erro=None):
        def abrir(url, timeout):
            if erro:
                raise erro
            return io.BytesIO(corpo.encode("utf-8"))
        return abrir

    def test_respeita_disallow(self):
        r = ex.Robots(abrir_url=self._abrir("User-agent: *\nDisallow: /privado\n"))
        self.assertFalse(r("https://www.exemplo.org/privado/x"))
        self.assertTrue(r("https://www.exemplo.org/publico"))

    def test_erros(self):
        e403 = urllib.error.HTTPError("u", 403, "x", {}, None)
        e404 = urllib.error.HTTPError("u", 404, "x", {}, None)
        self.assertFalse(ex.Robots(abrir_url=self._abrir(erro=e403))("https://a.example/"))
        self.assertTrue(ex.Robots(abrir_url=self._abrir(erro=e404))("https://a.example/"))
        self.assertTrue(ex.Robots(abrir_url=self._abrir(erro=OSError("rede")))("https://a.example/"))


class TestSoLeituraPorConstrucao(unittest.TestCase):
    def test_codigo_sem_escrita_sem_disfarce_sem_sessao(self):
        fonte = (RAIZ / "navegador_executor.py").read_text(encoding="utf-8")
        for proibido in (".click(", ".fill(", ".type(", ".press(", ".check(", "set_input_files", "select_option",
                         "add_cookies", "storage_state", "user_data_dir", "launch_persistent_context", "import playwright_stealth",
                         "from playwright_stealth", "stealth_sync", "Stealth(",
                         "proxy=", "user_agent=", "import random", "from random", "expect_download",
                         "dispatch_event", ".evaluate(", "connect_over_cdp"):
            self.assertFalse(proibido in fonte, proibido)
        self.assertEqual(ex.OPERACOES, ("abrir", "ler", "rolar", "esperar", "extrair"))
        metodos = {m for m in vars(ex.DriverLeitura) if not m.startswith("_") and callable(getattr(ex.DriverLeitura, m))}
        self.assertEqual(metodos, {"abrir", "estado", "texto", "rolar", "esperar", "extrair", "fechar"})

    def test_sem_playwright_avisa_como_instalar(self):
        try:
            import playwright  # noqa: F401
        except ImportError:
            with self.assertRaises(ex.NavegadorIndisponivel) as c:
                ex.PlaywrightDriver()
            self.assertIn("playwright install chromium", str(c.exception))
        else:
            self.skipTest("playwright instalado")

    def test_driver_real_usa_perfil_sem_sessao(self):
        self.assertIs(ex.PlaywrightDriver.sessao_da_pessoa, False)

    def test_driver_real_aborta_post_e_endereco_interno(self):
        class Req:
            def __init__(self, url, metodo="GET", navegacao=True):
                self.url, self.method, self._nav = url, metodo, navegacao

            def is_navigation_request(self):
                return self._nav

        class Rota:
            def __init__(self, req):
                self.request, self.feito = req, None

            def abort(self, codigo=None):
                self.feito = ("abort", codigo)

            def continue_(self):
                self.feito = ("continue", None)

        d = object.__new__(ex.PlaywrightDriver)
        d._checar = _checar
        casos = {("https://www.exemplo.org/", "GET", True): "continue",
                 ("https://www.exemplo.org/form", "POST", True): "abort",
                 ("http://127.0.0.1:4790/", "GET", True): "abort",
                 ("https://cdn.exemplo.org/api", "POST", False): "continue"}  # pedido da própria página, não navegação
        for (url, metodo, navegacao), esperado in casos.items():
            rota = Rota(Req(url, metodo, navegacao))
            d._filtrar(rota)
            self.assertEqual(rota.feito[0], esperado, (url, metodo))


if __name__ == "__main__":
    unittest.main()
