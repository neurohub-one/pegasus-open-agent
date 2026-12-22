"""Fase 2, PR 1: peças da pesquisa (segurança, limite, cache, SearXNG, leitor). Sem rede e sem chaves."""
import json
import os
import socket
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_pq_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402
from research import busca, cache, leitor, seguranca  # noqa: E402
from research.limite import Limitador, LimiteExcedido  # noqa: E402


def resolver_falso(mapa):
    """getaddrinfo falso: host -> ip (sem DNS de verdade)."""
    def resolver(host, port, *a, **k):
        if host not in mapa:
            raise socket.gaierror("sem DNS no teste")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (mapa[host], port))]
    return resolver


PUBLICOS = {"exemplo.com": "93.184.216.34", "outro.org": "151.101.1.69", "www.site.com.br": "200.147.67.142"}


class Relogio:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def dormir(self, s):
        self.t += s


class TestSeguranca(unittest.TestCase):
    def test_limpar_pergunta_tira_dados_pessoais(self):
        limpo = seguranca.limpar_pergunta(
            "Preço do plano para fulano@exemplo.com em C:\\Users\\SEU_USUARIO\\Desktop\\a.txt, "
            "tel (11) 98765-4321, CPF 123.456.789-00, chave gsk_ABCDEFGH12345678 e conta 12345678901")
        for proibido in ("@", "Users", "98765", "123.456", "gsk_", "12345678901"):
            self.assertNotIn(proibido, limpo)
        self.assertTrue(limpo.startswith("Preço do plano para"))

    def test_limpar_mantem_versoes_e_anos(self):
        q = "Diferenças do Python 3.11 3.12 3.13 entre 2020 2021 2022"
        self.assertEqual(seguranca.limpar_pergunta(q), q)

    def test_limpar_corta_tamanho(self):
        self.assertEqual(len(seguranca.limpar_pergunta("a" * 2000)), seguranca.MAX_PERGUNTA)

    def test_checar_url_publica(self):
        r = resolver_falso(PUBLICOS)
        self.assertEqual(seguranca.checar_url("https://exemplo.com/a?b=1", resolver=r), "https://exemplo.com/a?b=1")

    def test_checar_url_bloqueia_interno(self):
        r = resolver_falso({**PUBLICOS, "rebind.com": "127.0.0.1", "lan.com": "192.168.0.10",
                            "meta.com": "169.254.169.254", "v6.com": "::1"})
        for url in ("http://127.0.0.1:4790/api/config", "http://localhost/", "http://rebind.com/",
                    "http://lan.com/", "http://meta.com/latest", "http://v6.com/", "file:///etc/passwd",
                    "ftp://exemplo.com/", "http://user:senha@exemplo.com/", "http://impressora.local/",
                    "http://naoexiste.xyz/", "javascript:alert(1)", "http://[::ffff:127.0.0.1]/"):
            with self.assertRaises(seguranca.UrlBloqueada, msg=url):
                seguranca.checar_url(url, resolver=r)

    def test_dominio(self):
        self.assertEqual(seguranca.dominio("https://www.site.com.br/x"), "site.com.br")


class TestLimite(unittest.TestCase):
    def test_janela_deslizante(self):
        rel = Relogio()
        lim = Limitador(3, relogio=rel, dormir=rel.dormir)
        for _ in range(3):
            lim.adquirir()
        self.assertAlmostEqual(lim.espera_necessaria(), 60.0)
        rel.t += 30
        with self.assertRaises(LimiteExcedido):
            lim.adquirir(espera_max=10)  # faltam 30 s
        lim.adquirir(espera_max=40)  # espera a janela abrir (relógio falso)
        self.assertGreaterEqual(rel.t, 1060)


class TestCache(unittest.TestCase):
    def setUp(self):
        cache.limpar()

    def test_validade(self):
        cache.gravar("busca", "python", [{"url": "u"}], agora=1000)
        self.assertEqual(cache.ler("busca", "python", 1, agora=1000 + 3599), [{"url": "u"}])
        self.assertIsNone(cache.ler("busca", "python", 1, agora=1000 + 3601))
        self.assertIsNone(cache.ler("busca", "python", 0, agora=1000))  # 0 horas = cache desligado
        self.assertIsNone(cache.ler("pagina", "python", 1, agora=1000))  # tipo faz parte da chave
        self.assertTrue(cache.caminho().is_relative_to(config.DATA_DIR))


class FakeSearx:
    """SearXNG falso: responde JSON e anota cada chamada."""

    def __init__(self, respostas=None, status=200):
        self.chamadas = []
        self.respostas = list(respostas or [])
        self.status = status

    def __call__(self, url, timeout=15):
        self.chamadas.append(url)
        if url.endswith("/healthz"):
            return 200, b"OK"
        if self.status != 200:
            return self.status, b""
        resp = self.respostas.pop(0) if self.respostas else {"results": []}
        return 200, json.dumps(resp).encode()

    def motores(self, i):
        from urllib.parse import parse_qs, urlsplit
        return parse_qs(urlsplit(self.chamadas[i]).query)["engines"][0].split(",")


def resultado(url, titulo="T", engine="bing"):
    return {"url": url, "title": titulo, "content": "trecho " + titulo, "engine": engine}


class TestBusca(unittest.TestCase):
    def setUp(self):
        cache.limpar()
        self.rel = Relogio()

    def novo(self, fake, motores="google,bing,duckduckgo,brave", **k):
        return busca.Buscador("http://127.0.0.1:8888/", motores.split(","), http_get=fake, relogio=self.rel,
                              dormir=self.rel.dormir, **k)

    def test_resultados_normalizados_sem_repetidos(self):
        fake = FakeSearx([{"results": [resultado("https://a.com/x#topo"), resultado("https://a.com/x"),
                                       resultado("javascript:1"), resultado("https://b.com/", "B")]}])
        b = self.novo(fake)
        r = b.buscar("melhor framework  python")
        self.assertEqual([x["url"] for x in r], ["https://a.com/x#topo", "https://b.com/"])
        self.assertIn("format=json", fake.chamadas[0])
        self.assertIn("q=melhor+framework+python", fake.chamadas[0])

    def test_revezamento_entre_consultas(self):
        fake = FakeSearx([{"results": [resultado(f"https://s{i}.com/")]} for i in range(3)])
        b = self.novo(fake)
        for i in range(3):
            b.buscar(f"consulta {i}")
        self.assertEqual(fake.motores(0), ["google", "bing"])
        self.assertEqual(fake.motores(1), ["bing", "duckduckgo"])
        self.assertEqual(fake.motores(2), ["duckduckgo", "brave"])

    def test_bloqueado_vai_para_geladeira_e_tenta_outro_par(self):
        fake = FakeSearx([
            {"results": [], "unresponsive_engines": [["google", "CAPTCHA"], ["bing", "too many requests"]]},
            {"results": [resultado("https://ok.com/", engine="duckduckgo")]},
        ])
        b = self.novo(fake)
        r = b.buscar("algo")
        self.assertEqual(len(r), 1)
        self.assertEqual(sorted(b.na_geladeira()), ["bing", "google"])
        self.assertEqual(sorted(fake.motores(1)), ["brave", "duckduckgo"])
        # depois de 10 minutos, voltam
        self.rel.t += busca.GELADEIRA_S + 1
        self.assertEqual(b.na_geladeira(), [])

    def test_cache_evita_nova_busca(self):
        fake = FakeSearx([{"results": [resultado("https://a.com/")]}])
        b = self.novo(fake)
        b.buscar("Mesma Consulta")
        b.buscar("mesma consulta")
        self.assertEqual(len(fake.chamadas), 1)
        self.assertEqual(b.buscas_feitas, 1)

    def test_limite_por_minuto(self):
        fake = FakeSearx([{"results": [resultado(f"https://s{i}.com/")]} for i in range(3)])
        b = self.novo(fake, por_minuto=2, cache_horas=0)
        b.buscar("a")
        b.buscar("b")
        t0 = self.rel.t
        b.buscar("c")  # espera a janela abrir (relógio falso avança)
        self.assertGreater(self.rel.t, t0)

    def test_erros_amigaveis(self):
        b = self.novo(FakeSearx(status=403))
        with self.assertRaises(busca.BuscaErro) as e:
            b.buscar("x")
        self.assertEqual(e.exception.code, "searxng_json")

        def fora(url, timeout=15):
            raise ConnectionRefusedError()
        b = self.novo(fora)
        with self.assertRaises(busca.BuscaErro) as e:
            b.buscar("x")
        self.assertEqual(e.exception.code, "searxng_offline")
        self.assertFalse(b.disponivel())

    def test_ativa(self):
        cfg = {"pesquisa": "desligado", "searxng_url": "http://127.0.0.1:8888"}
        self.assertFalse(busca.ativa(cfg))
        cfg = {"pesquisa": "auto", "searxng_url": "http://127.0.0.1:1", "searxng_buscadores": "bing",
               "pesquisa_buscas_por_minuto": 5, "pesquisa_cache_horas": 1}
        with mock.patch.object(busca, "_http_get", side_effect=ConnectionRefusedError()):
            busca._instancias.clear()
            # SearXNG fora: entra a busca reserva (ddgs), a não ser que ela esteja desligada ou ausente.
            self.assertTrue(busca.ativa(cfg))
            self.assertEqual(busca.estado(cfg)["fonte"], "reserva")
            escolhido = busca.escolher(cfg)  # ddgs primeiro e, com chave do Gemini, o Google pelo Gemini
            self.assertIsInstance(escolhido, busca.BuscadorEmCadeia)
            self.assertIsInstance(escolhido.buscadores[0], busca.BuscadorReserva)
            self.assertFalse(busca.ativa({**cfg, "pesquisa_reserva": "desligado"}))
            busca._instancias.clear()
            with mock.patch.object(busca.BuscadorReserva, "instalada", return_value=False):
                e = busca.estado(cfg)
                self.assertFalse(e["ativa"])
                self.assertIn("uv sync", e["motivo"])
                with self.assertRaises(busca.BuscaErro):
                    busca.escolher(cfg)
        busca._instancias.clear()
        with mock.patch.object(busca, "_http_get", return_value=(200, b"OK")):
            self.assertTrue(busca.ativa(cfg))
            self.assertEqual(busca.estado(cfg)["fonte"], "searxng")
            self.assertIsInstance(busca.escolher(cfg), busca.Buscador)
        busca._instancias.clear()

    def test_reserva_normaliza_e_guarda_no_cache(self):
        chamadas = []

        def texto(consulta, n):
            chamadas.append((consulta, n))
            return [{"title": "A", "href": "https://a.example/x", "body": "trecho a"},
                    {"title": "A de novo", "href": "https://a.example/x#topo", "body": "repetido"},
                    {"title": "Sem link", "href": "javascript:alert(1)", "body": "x"},
                    {"title": "B", "href": "https://b.example/", "body": "trecho b"}]
        r = busca.BuscadorReserva(por_minuto=5, cache_horas=1, texto=texto, relogio=self.rel, dormir=self.rel.dormir)
        res = r.buscar("  reserva   sem docker  ", n=5)
        self.assertEqual([x["url"] for x in res], ["https://a.example/x", "https://b.example/"])
        self.assertEqual(res[0]["buscador"], "ddgs")
        self.assertEqual(chamadas, [("reserva sem docker", 8)])
        self.assertEqual(r.buscar("reserva sem docker"), res)  # cache: não chama de novo
        self.assertEqual(len(chamadas), 1)
        self.assertEqual(r.buscas_feitas, 1)

    def test_sem_nenhuma_fonte_a_skill_avisa(self):
        from research import hyper
        cfg = {"pesquisa": "auto", "searxng_url": "http://127.0.0.1:1", "searxng_buscadores": "bing",
               "pesquisa_buscas_por_minuto": 5, "pesquisa_cache_horas": 1, "pesquisa_reserva": "desligado"}
        busca._instancias.clear()
        with mock.patch.object(busca, "_http_get", side_effect=ConnectionRefusedError()):
            with self.assertRaises(hyper.PesquisaErro) as e:
                hyper.HyperResearch(cfg, chain=["groq"], role="rapido")
        self.assertIn("SearXNG", e.exception.message)
        busca._instancias.clear()

    def test_reserva_falha_vira_aviso(self):
        def bloqueado(consulta, n):
            raise RuntimeError("202 Ratelimit")
        r = busca.BuscadorReserva(texto=bloqueado, relogio=self.rel, dormir=self.rel.dormir)
        with self.assertRaises(busca.BuscaErro) as e:
            r.buscar("algo que ninguém pesquisou 123")
        self.assertEqual(e.exception.code, "reserva_falhou")


HTML = """<html><head><title> Guia de Teste </title><style>.x{}</style><script>var a=1;</script></head>
<body><nav>Menu Início Contato</nav><article><h1>Título principal</h1><p>Primeiro parágrafo com
conteúdo útil &amp; acentuação.</p><p>Segundo parágrafo.</p></article><footer>Rodapé</footer></body></html>"""


class TestLeitor(unittest.TestCase):
    def setUp(self):
        cache.limpar()
        self.dns = mock.patch("socket.getaddrinfo", resolver_falso(PUBLICOS))
        self.dns.start()
        self.cfg = {"pesquisa_cache_horas": 24, "pesquisa_leitor": "simples"}

    def tearDown(self):
        self.dns.stop()

    def test_html_para_texto(self):
        titulo, texto = leitor.html_para_texto(HTML)
        self.assertEqual(titulo, "Guia de Teste")
        self.assertIn("# Título principal", texto)
        self.assertIn("conteúdo útil & acentuação.", texto)
        for fora in ("Menu", "Rodapé", "var a", ".x{}"):
            self.assertNotIn(fora, texto)

    def test_ler_simples(self):
        p = leitor.ler_simples("https://exemplo.com/", baixar=lambda u: ("text/html", HTML.encode(), "utf-8"))
        self.assertEqual((p["titulo"], p["leitor"]), ("Guia de Teste", "simples"))

    def pagina(self, url):
        return {"url": url, "titulo": "P", "texto": "conteúdo " * 50, "leitor": "simples"}

    def test_ler_varias_bloqueia_interno_e_usa_cache(self):
        lidas = []

        def ler(url):
            lidas.append(url)
            if "outro" in url:
                raise leitor.LeituraErro("404")
            return self.pagina(url)

        urls = ["https://exemplo.com/a", "http://127.0.0.1:4790/api/config", "https://outro.org/x",
                "https://exemplo.com/a"]
        out = leitor.ler_varias(self.cfg, urls, ler_url=ler)
        self.assertEqual(list(out), ["https://exemplo.com/a"])
        self.assertNotIn("http://127.0.0.1:4790/api/config", lidas)
        self.assertEqual(lidas.count("https://exemplo.com/a"), 1)
        lidas.clear()
        out = leitor.ler_varias(self.cfg, ["https://exemplo.com/a"], ler_url=ler)
        self.assertEqual(lidas, [])  # veio do cache
        self.assertIn("https://exemplo.com/a", out)

    def test_pagina_curta_descartada(self):
        out = leitor.ler_varias(self.cfg, ["https://exemplo.com/"],
                                ler_url=lambda u: {"url": u, "titulo": "", "texto": "curta", "leitor": "simples"})
        self.assertEqual(out, {})

    def test_crawl4ai_com_reserva_no_simples(self):
        def crawl(urls):
            return {urls[0]: {**self.pagina(urls[0]), "leitor": "crawl4ai"}}

        out = leitor.ler_varias({**self.cfg, "pesquisa_leitor": "auto"},
                                ["https://exemplo.com/1", "https://outro.org/2"], ler_url=self.pagina, crawl=crawl)
        self.assertEqual(out["https://exemplo.com/1"]["leitor"], "crawl4ai")
        self.assertEqual(out["https://outro.org/2"]["leitor"], "simples")

        def quebrado(urls):
            raise RuntimeError("navegador ausente")
        cache.limpar()
        out = leitor.ler_varias(self.cfg, ["https://exemplo.com/1"], ler_url=self.pagina, crawl=quebrado)
        self.assertEqual(out["https://exemplo.com/1"]["leitor"], "simples")

    def test_redirecionamento_para_dentro_bloqueado(self):
        h = leitor._RedirecionamentoSeguro()
        with self.assertRaises(seguranca.UrlBloqueada):
            h.redirect_request(None, None, 302, "Found", {}, "http://127.0.0.1:4790/api/config")

    def test_markdown_do_crawl4ai(self):
        class MD(str):
            raw_markdown = "bruto"
            fit_markdown = ""

        class Res:
            markdown = MD("x")
        self.assertEqual(leitor._markdown(Res()), "bruto")


class TestConfigPesquisa(unittest.TestCase):
    def test_padroes_e_validacao(self):
        config.ensure_env()
        cfg = config.load_config()
        self.assertEqual(cfg["pesquisa"], "auto")
        self.assertEqual(cfg["pesquisa_buscas_por_minuto"], 15)
        self.assertEqual(cfg["searxng_url"], "http://127.0.0.1:8888")
        with self.assertRaises(ValueError):
            config.save_config({"searxng_url": "nada disso"})
        with self.assertRaises(ValueError):
            config.save_config({"pesquisa": "talvez"})
        cfg = config.save_config({"searxng_url": "http://127.0.0.1:9999/", "pesquisa_buscas_por_minuto": "999"})
        self.assertEqual(cfg["searxng_url"], "http://127.0.0.1:9999")
        self.assertEqual(cfg["pesquisa_buscas_por_minuto"], 120)  # teto
        config.save_config({"searxng_url": "http://127.0.0.1:8888", "pesquisa_buscas_por_minuto": "15"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
