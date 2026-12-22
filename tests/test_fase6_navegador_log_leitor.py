"""Fase 6 do navegador: rotação do log, trava de rede interna nos subrecursos, executor como leitor de reserva da
pesquisa e item no Status. Contrato em docs/INTENCAO_E_NAVEGADOR.md, seção 5.

Nenhum navegador de verdade abre: o executor usa o driver falso da Fase 5 e o PlaywrightDriver é testado só pelas
funções de filtro (rota e WebSocket), sem iniciar o Chromium."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import config  # noqa: E402
import diagnostico  # noqa: E402
import navegador_executor as ex  # noqa: E402
from research import cache, leitor  # noqa: E402
from test_fase5_navegador_executor import LIGADO, Base, DriverFalso, Relogio, _checar, _resolver_publico  # noqa: E402

TEXTO_LONGO = "Conteúdo público da página, lido pelo navegador. " * 20


# ---------------------------------------------------------------------------------------------------------------
# 1. Rotação do log
# ---------------------------------------------------------------------------------------------------------------

class TestRotacaoDoLog(Base):
    def test_limites_do_ambiente_ficam_na_faixa_segura(self):
        padrao = ex.limites_do_log({})
        self.assertEqual(padrao, {"max_bytes": 1024 * 1024, "max_arquivos": 200, "dias": 30})
        baixo = ex.limites_do_log({"NAVEGADOR_LOG_MAX_KB": "1", "NAVEGADOR_LOG_MAX_ARQUIVOS": "0",
                                   "NAVEGADOR_LOG_DIAS": "-5"})
        self.assertEqual(baixo, {"max_bytes": 16 * 1024, "max_arquivos": 10, "dias": 1})
        alto = ex.limites_do_log({"NAVEGADOR_LOG_MAX_KB": "999999", "NAVEGADOR_LOG_MAX_ARQUIVOS": "99999",
                                  "NAVEGADOR_LOG_DIAS": "9999"})
        self.assertEqual(alto, {"max_bytes": 10_240 * 1024, "max_arquivos": 2000, "dias": 365})
        self.assertEqual(ex.limites_do_log({"NAVEGADOR_LOG_MAX_KB": "abc"})["max_bytes"], 1024 * 1024)

    def test_gira_ao_passar_do_limite_sem_perder_linha_e_mantem_json_v2(self):
        e = self.executor(DriverFalso({"https://www.exemplo.org/": {"texto": TEXTO_LONGO}}), log_max_bytes=600)
        for _ in range(4):
            e.abrir("https://www.exemplo.org/")
            e.ler()
        arquivos = sorted(p.name for p in self.pasta.iterdir())
        self.assertIn("teste.jsonl", arquivos)
        self.assertIn("teste.jsonl.1", arquivos)
        self.assertTrue(set(arquivos) <= {"teste.jsonl", "teste.jsonl.1", "teste.jsonl.2", "teste.jsonl.3"})
        # Nenhuma linha perdida dentro do que a rotação guarda; formato v2 em todas.
        em_disco = []
        for nome in ("teste.jsonl.3", "teste.jsonl.2", "teste.jsonl.1", "teste.jsonl"):
            arq = self.pasta / nome
            if arq.exists():
                self.assertLessEqual(arq.stat().st_size, 600 + 400)  # uma linha a mais no máximo
                em_disco += arq.read_text(encoding="utf-8").splitlines()
        self.assertEqual(em_disco, e.linhas[-len(em_disco):])
        self.assertEqual(em_disco[-1], e.linhas[-1])  # a última linha escrita está no arquivo atual
        for linha in em_disco:
            d = json.loads(linha)
            self.assertEqual(d["v"], 2)
            for chave in ("ts", "sessao", "passo", "acao", "nivel", "desfecho", "resultado", "duracao_ms", "erro",
                          "estado"):
                self.assertIn(chave, d)

    def test_no_maximo_tres_rotacoes_por_sessao(self):
        e = self.executor(DriverFalso(), log_max_bytes=200)
        for _ in range(20):
            e.esperar(0) if e._url else e.abrir("https://www.exemplo.org/")
        nomes = {p.name for p in self.pasta.iterdir()}
        self.assertEqual(nomes, {"teste.jsonl", "teste.jsonl.1", "teste.jsonl.2", "teste.jsonl.3"})

    def test_linha_maior_que_o_limite_ainda_e_gravada(self):
        e = self.executor(DriverFalso(), log_max_bytes=50)
        e.abrir("https://www.exemplo.org/")
        self.assertTrue((self.pasta / "teste.jsonl").read_text(encoding="utf-8").strip())
        self.assertEqual(len(self.log(e)), 1)  # a última linha fica sozinha no arquivo atual

    def test_decisao_gravada_antes_do_driver_mesmo_girando(self):
        vistos = []

        def ao_abrir(url):
            vistos.append(self.log(e)[-1])  # a linha da decisão já está no disco quando o driver é chamado

        e = self.executor(DriverFalso(ao_abrir=ao_abrir), log_max_bytes=200)
        for _ in range(3):
            e.abrir("https://www.exemplo.org/")
        self.assertEqual(len(vistos), 3)
        for d in vistos:
            self.assertEqual((d["desfecho"], d["acao"]["acao"]), ("aprovado", "abrir"))
            self.assertEqual(d["resultado"], "executar")
        self.assertTrue((self.pasta / "teste.jsonl.1").exists())

    def test_rotacao_que_falha_nao_impede_a_escrita(self):
        e = self.executor(DriverFalso(), log_max_bytes=200)
        with mock.patch.object(ex, "girar_log", side_effect=PermissionError("arquivo travado")):
            for _ in range(5):
                e.abrir("https://www.exemplo.org/")
        self.assertEqual(len(self.log(e)), len(e.linhas))

    def test_limpeza_por_idade_e_quantidade_so_mexe_em_log(self):
        agora = time.time()
        for i in range(8):
            arq = self.pasta / f"velho{i}.jsonl"
            arq.write_text("{}\n", encoding="utf-8")
            os.utime(arq, (agora - i * 3600, agora - i * 3600))
        antigo = self.pasta / "antigo.jsonl.2"
        antigo.write_text("{}\n", encoding="utf-8")
        os.utime(antigo, (agora - 40 * 86_400, agora - 40 * 86_400))
        outro = self.pasta / "nao-e-log.txt"
        outro.write_text("fica", encoding="utf-8")
        os.utime(outro, (agora - 400 * 86_400, agora - 400 * 86_400))
        apagados = ex.limpar_logs(self.pasta, max_arquivos=5, dias=30, agora=agora, manter=[self.pasta / "velho7.jsonl"])
        nomes = {p.name for p in self.pasta.iterdir()}
        self.assertNotIn("antigo.jsonl.2", nomes)              # passou de 30 dias
        self.assertIn("nao-e-log.txt", nomes)                  # não é log: nunca sai
        self.assertIn("velho7.jsonl", nomes)                   # o que está sendo escrito fica
        self.assertEqual(len([n for n in nomes if n.endswith(".jsonl")]), 5)
        self.assertEqual({"velho0.jsonl", "velho1.jsonl", "velho2.jsonl", "velho3.jsonl"} - nomes, set())
        self.assertEqual(apagados, 4)  # 1 pela idade + 3 pela quantidade

    def test_executor_limpa_a_pasta_ao_comecar(self):
        agora = time.time()
        for i in range(15):
            arq = self.pasta / f"sessao{i:02d}.jsonl"
            arq.write_text("{}\n", encoding="utf-8")
            os.utime(arq, (agora - i, agora - i))
        e = self.executor(DriverFalso(), relogio_log=time.time, log_max_arquivos=10)
        e.abrir("https://www.exemplo.org/")
        self.assertEqual(len(ex.arquivos_de_log(self.pasta)), 10)
        self.assertTrue(e.arquivo_log.exists())

    def test_resumo_dos_logs(self):
        self.assertEqual(ex.resumo_logs(self.pasta / "nao-existe"), {"arquivos": 0, "bytes": 0})
        (self.pasta / "a.jsonl").write_text("x" * 10, encoding="utf-8")
        (self.pasta / "a.jsonl.1").write_text("x" * 5, encoding="utf-8")
        (self.pasta / "leia-me.txt").write_text("x" * 100, encoding="utf-8")
        self.assertEqual(ex.resumo_logs(self.pasta), {"arquivos": 2, "bytes": 15})


# ---------------------------------------------------------------------------------------------------------------
# 2. Trava de rede interna nos subrecursos
# ---------------------------------------------------------------------------------------------------------------

class _Req:
    def __init__(self, url, metodo="GET", navegacao=False, tipo="fetch"):
        self.url, self.method, self._nav, self.resource_type = url, metodo, navegacao, tipo

    def is_navigation_request(self):
        return self._nav


class _Rota:
    def __init__(self, req):
        self.request, self.feito = req, None

    def abort(self, codigo=None):
        self.feito = ("abort", codigo)

    def continue_(self):
        self.feito = ("continue", None)


class _WS:
    def __init__(self, url):
        self.url, self.feito = url, None

    def close(self, code=None, reason=None):
        self.feito = ("close", code)

    def connect_to_server(self):
        self.feito = ("connect", None)
        return self


def _driver(checar=_checar):
    d = object.__new__(ex.PlaywrightDriver)  # sem iniciar o Chromium
    d._checar = checar
    return d


class TestSubrecursos(unittest.TestCase):
    def test_subrecurso_interno_e_abortado_em_todo_tipo(self):
        d = _driver()
        internos = ("http://127.0.0.1:4790/api/config", "http://localhost:8000/", "http://192.168.0.1/admin",
                    "http://10.0.0.5/x.png", "http://[::1]:4790/", "http://169.254.169.254/latest/meta-data/",
                    "http://roteador.local/", "file:///C:/Windows/win.ini", "ftp://exemplo.org/a")
        for tipo in ("fetch", "xhr", "image", "script", "stylesheet", "font", "media", "other"):
            for url in internos:
                rota = _Rota(_Req(url, tipo=tipo))
                d._filtrar(rota)
                self.assertEqual(rota.feito, ("abort", "blockedbyclient"), (tipo, url))

    def test_subrecurso_publico_passa_e_data_blob_nao_saem(self):
        d = _driver()
        for url in ("https://cdn.exemplo.org/app.js", "https://img.exemplo.org/a.png", "data:image/png;base64,AAAA",
                    "blob:https://www.exemplo.org/123"):
            rota = _Rota(_Req(url, tipo="image"))
            d._filtrar(rota)
            self.assertEqual(rota.feito[0], "continue", url)
        rota = _Rota(_Req("https://api.exemplo.org/x", metodo="POST", tipo="xhr"))
        d._filtrar(rota)
        self.assertEqual(rota.feito[0], "continue")  # pedido público da própria página (não é envio de formulário)

    def test_travas_antigas_continuam(self):
        d = _driver()
        for url, metodo, esperado in (("https://www.exemplo.org/form", "POST", "abort"),
                                      ("https://www.exemplo.org/", "GET", "continue"),
                                      ("http://127.0.0.1:4790/", "GET", "abort")):
            rota = _Rota(_Req(url, metodo, navegacao=True, tipo="document"))
            d._filtrar(rota)
            self.assertEqual(rota.feito[0], esperado, (url, metodo))

    def test_websocket_interno_fecha_e_publico_conecta(self):
        d = _driver()
        for url, esperado in (("ws://127.0.0.1:4790/ws", "close"), ("wss://localhost/x", "close"),
                              ("wss://tempo-real.exemplo.org/socket", "connect")):
            ws = _WS(url)
            d._filtrar_ws(ws)
            self.assertEqual(ws.feito[0], esperado, url)

    def test_checagem_tem_validade_por_host(self):
        chamadas = []

        def checar(url):
            chamadas.append(url)
            return _checar(url)

        d = _driver(checar)
        for i in range(5):
            d._filtrar(_Rota(_Req(f"https://cdn.exemplo.org/{i}.png", tipo="image")))
        self.assertEqual(len(chamadas), 1)
        with mock.patch.object(ex.time, "monotonic", return_value=time.monotonic() + ex._DESTINO_TTL_S + 1):
            d._filtrar(_Rota(_Req("https://cdn.exemplo.org/9.png", tipo="image")))
        self.assertEqual(len(chamadas), 2)

    def test_erro_na_checagem_aborta(self):
        def quebra(url):
            raise RuntimeError("dns fora")

        rota = _Rota(_Req("https://cdn.exemplo.org/a.js", tipo="script"))
        _driver(quebra)._filtrar(rota)
        self.assertEqual(rota.feito[0], "abort")

    def test_driver_registra_rota_e_websocket_e_mantem_travas(self):
        fonte = (RAIZ / "navegador_executor.py").read_text(encoding="utf-8")
        for trecho in ('route("**/*", self._filtrar)', 'route_web_socket("**/*", self._filtrar_ws)',
                       "accept_downloads=False", 'service_workers="block"', 'd.dismiss()'):
            self.assertIn(trecho, fonte)


# ---------------------------------------------------------------------------------------------------------------
# 3. Executor como leitor de reserva da pesquisa
# ---------------------------------------------------------------------------------------------------------------

class TestLeitorDeReserva(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self._tmp.name)
        self._data = mock.patch.object(config, "DATA_DIR", self.pasta)
        self._data.start()
        self._dns = mock.patch("socket.getaddrinfo", _resolver_publico)  # sem rede: nomes viram IP público
        self._dns.start()
        self.relogio = Relogio()
        self.cfg = {"pesquisa_cache_horas": 24, "pesquisa_leitor": "simples"}
        self.curta = lambda u: {"url": u, "titulo": "", "texto": "curta", "leitor": "simples"}

    def tearDown(self):
        self._dns.stop()
        self._data.stop()
        self._tmp.cleanup()

    def criar(self, driver, **kw):
        def fabrica():
            kw.setdefault("env", LIGADO)
            kw.setdefault("sessao", "pesquisa-teste")
            kw.setdefault("pasta_log", self.pasta / "navegador")
            kw.setdefault("checar_destino", _checar)
            kw.setdefault("robots", lambda url: True)
            kw.setdefault("relogio", self.relogio)
            kw.setdefault("relogio_log", lambda: 1.0)
            kw.setdefault("dormir", self.relogio.dormir)
            self.executor = ex.ExecutorNavegador(driver, **kw)
            return self.executor
        return fabrica

    def test_desligado_nao_chama_o_navegador(self):
        chamado = []
        for cfg in (self.cfg, {**self.cfg, "navegador": "desligado"}, {**self.cfg, "navegador": "LIGADO?"}):
            out = leitor.ler_varias(cfg, ["https://www.exemplo.org/a"], ler_url=self.curta,
                                    navegador=lambda urls: chamado.append(urls) or {})
            self.assertEqual(out, {})
        self.assertEqual(chamado, [])
        self.assertFalse((self.pasta / "navegador").exists())

    def test_desligado_padrao_do_config(self):
        with mock.patch.dict(os.environ, {}):
            os.environ.pop("NAVEGADOR", None)  # o patch.dict devolve o ambiente como estava
            with mock.patch.object(config, "_read_env", return_value={}):
                self.assertEqual(config.load_config()["navegador"], "desligado")
            with mock.patch.object(config, "_read_env", return_value={"navegador": "ligado"}):
                self.assertEqual(config.load_config()["navegador"], "ligado")
        with mock.patch.object(config, "_read_env", return_value={"navegador": "ligado"}), \
                mock.patch.dict(os.environ, {"NAVEGADOR": "desligado"}):
            self.assertEqual(config.load_config()["navegador"], "desligado")
        # A tela não liga o navegador: a chave não é salva pelo save_config.
        self.assertNotIn("navegador", config.DEFAULTS)

    def test_ligado_so_para_o_que_ficou_curto_e_grava_no_cache(self):
        paginas = {"https://www.exemplo.org/js": {"texto": TEXTO_LONGO, "titulo": "Página JS"}}
        driver = DriverFalso(paginas)
        boas = lambda u: {"url": u, "titulo": "S", "texto": "simples " * 50, "leitor": "simples"}  # noqa: E731
        ler = lambda u: boas(u) if u.endswith("/ok") else self.curta(u)  # noqa: E731
        fabrica = self.criar(driver)
        cfg = {**self.cfg, "navegador": "ligado"}
        out = leitor.ler_varias(cfg, ["https://www.exemplo.org/ok", "https://www.exemplo.org/js"], ler_url=ler,
                                navegador=lambda urls: leitor.ler_com_navegador(urls, criar_executor=fabrica))
        self.assertEqual(out["https://www.exemplo.org/ok"]["leitor"], "simples")
        self.assertEqual(out["https://www.exemplo.org/js"]["leitor"], "navegador")
        self.assertEqual(out["https://www.exemplo.org/js"]["titulo"], "Página JS")
        self.assertEqual([c for c in driver.chamadas if c[0] == "abrir"], [("abrir", "https://www.exemplo.org/js")])
        self.assertTrue(driver.fechado)
        self.assertEqual(driver.proibidas, [])
        # Cache: a segunda pesquisa não abre o navegador.
        driver.chamadas.clear()
        out = leitor.ler_varias(cfg, ["https://www.exemplo.org/js"], ler_url=ler,
                                navegador=lambda urls: self.fail("navegador chamado com a página no cache"))
        self.assertEqual(out["https://www.exemplo.org/js"]["leitor"], "navegador")

    def test_bloqueio_anti_robo_encerra_sem_vazar_e_sem_abrir_as_proximas(self):
        segredo = "Verifique que você é humano. Resolva o CAPTCHA. Conteúdo que não pode sair."
        paginas = {"https://www.exemplo.org/1": {"texto": TEXTO_LONGO},
                   "https://www.bloqueia.org/2": {"titulo": "Just a moment...", "texto": segredo * 10, "status": 403},
                   "https://www.exemplo.org/3": {"texto": TEXTO_LONGO}}
        driver = DriverFalso(paginas)
        out = leitor.ler_com_navegador(list(paginas), criar_executor=self.criar(driver))
        self.assertEqual(list(out), ["https://www.exemplo.org/1"])
        self.assertNotIn("CAPTCHA", json.dumps(out, ensure_ascii=False))
        self.assertNotIn(("abrir", "https://www.exemplo.org/3"), driver.chamadas)
        self.assertEqual(self.executor.bloqueio, "acesso_negado")
        log = [json.loads(x) for x in self.executor.linhas]
        self.assertEqual(log[-1]["desfecho"], "bloqueado_anti_bot")
        self.assertNotIn("CAPTCHA", "".join(self.executor.linhas))
        self.assertTrue(driver.fechado)

    def test_bloqueio_429_pela_ler_varias_nao_grava_nada(self):
        driver = DriverFalso({"https://www.exemplo.org/a": {"texto": TEXTO_LONGO, "status": 429}})
        out = leitor.ler_varias({**self.cfg, "navegador": "ligado"}, ["https://www.exemplo.org/a"], ler_url=self.curta,
                                navegador=lambda urls: leitor.ler_com_navegador(urls, criar_executor=self.criar(driver)))
        self.assertEqual(out, {})
        self.assertIsNone(cache.ler("pagina", "https://www.exemplo.org/a", 24))
        self.assertEqual(self.executor.bloqueio, "limite_do_site")
        self.assertEqual([c for c in driver.chamadas if c[0] == "abrir"], [("abrir", "https://www.exemplo.org/a")])

    def test_robots_e_ritmo_do_executor_valem_na_reserva(self):
        driver = DriverFalso({u: {"texto": TEXTO_LONGO} for u in ("https://www.exemplo.org/a",
                                                                   "https://www.exemplo.org/proibida",
                                                                   "https://www.exemplo.org/b")})
        fabrica = self.criar(driver, robots=lambda url: not url.endswith("/proibida"), intervalo_s=5)
        out = leitor.ler_com_navegador(["https://www.exemplo.org/a", "https://www.exemplo.org/proibida",
                                        "https://www.exemplo.org/b"], criar_executor=fabrica)
        self.assertEqual(sorted(out), ["https://www.exemplo.org/a", "https://www.exemplo.org/b"])
        self.assertNotIn(("abrir", "https://www.exemplo.org/proibida"), driver.chamadas)
        self.assertTrue(self.relogio.dormidas)
        self.assertTrue(all(s <= 5 for s in self.relogio.dormidas))
        self.assertEqual(len(set(self.relogio.dormidas)), 1)  # ritmo fixo: sempre o mesmo intervalo

    def test_limite_de_paginas_por_pesquisa(self):
        urls = [f"https://www.exemplo.org/{i}" for i in range(6)]
        driver = DriverFalso({u: {"texto": TEXTO_LONGO} for u in urls})
        out = leitor.ler_com_navegador(urls, criar_executor=self.criar(driver))
        self.assertEqual(len(out), leitor.NAVEGADOR_MAX_PAGINAS)

    def test_navegador_ausente_ou_desligado_devolve_vazio(self):
        def indisponivel():
            raise ex.NavegadorIndisponivel("sem playwright")

        def desligado():
            raise ex.NavegadorDesligado("desligado")

        self.assertEqual(leitor.ler_com_navegador(["https://www.exemplo.org/"], criar_executor=indisponivel), {})
        self.assertEqual(leitor.ler_com_navegador(["https://www.exemplo.org/"], criar_executor=desligado), {})
        # E uma falha qualquer da reserva não derruba a pesquisa.
        out = leitor.ler_varias({**self.cfg, "navegador": "ligado"}, ["https://www.exemplo.org/"], ler_url=self.curta,
                                navegador=lambda urls: 1 / 0)
        self.assertEqual(out, {})

    def test_endereco_interno_nunca_chega_na_reserva(self):
        recebidas = []
        leitor.ler_varias({**self.cfg, "navegador": "ligado"}, ["http://127.0.0.1:4790/api/config"],
                          ler_url=self.curta, navegador=lambda urls: recebidas.append(urls) or {})
        self.assertEqual(recebidas, [])


# ---------------------------------------------------------------------------------------------------------------
# 4. Item no Status
# ---------------------------------------------------------------------------------------------------------------

class TestStatusDoNavegador(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def item(self, navegador, real):
        return diagnostico._navegador({"navegador": navegador}, pasta_logs=self.pasta, real=real)

    def test_desligado(self):
        it = self.item("desligado", {"playwright": False, "chromium": False})
        self.assertEqual((it["id"], it["estado"]), ("navegador", "desligado"))
        self.assertIn("NAVEGADOR=desligado", it["detalhe"])
        self.assertIn("Sem logs", it["detalhe"])
        self.assertIn("NAVEGADOR", it["configuracao"])

    def test_ligado_sem_playwright_ou_sem_chromium_falta(self):
        it = self.item("ligado", {"playwright": False, "chromium": False})
        self.assertEqual(it["estado"], "falta")
        self.assertIn("uv sync --extra navegador", it["como"])
        it = self.item("ligado", {"playwright": True, "chromium": False})
        self.assertEqual(it["estado"], "falta")
        self.assertIn("playwright install chromium", it["como"])

    def test_ligado_pronto_com_tamanho_dos_logs_sem_caminho_nem_conteudo(self):
        (self.pasta / "s.jsonl").write_text('{"segredo": "nao-aparece"}\n' * 100, encoding="utf-8")
        (self.pasta / "s.jsonl.1").write_text("x" * 2048, encoding="utf-8")
        it = self.item("ligado", {"playwright": True, "chromium": True})
        self.assertEqual(it["estado"], "ok")
        self.assertIn("2 arquivo(s)", it["detalhe"])
        self.assertIn("KB", it["detalhe"])
        texto = json.dumps(it, ensure_ascii=False)
        self.assertNotIn("nao-aparece", texto)
        self.assertNotIn(str(self.pasta), texto)
        it = self.item("ligado", {"playwright": True, "chromium": None})
        self.assertEqual(it["estado"], "ok")
        self.assertIn("não deu para confirmar", it["detalhe"])

    def test_navegador_real_olha_so_o_disco(self):
        nada = lambda nome: None  # noqa: E731
        self.assertEqual(ex.navegador_real(achar_modulo=nada), {"playwright": False, "chromium": False})
        tem = lambda nome: object()  # noqa: E731
        env = {"PLAYWRIGHT_BROWSERS_PATH": str(self.pasta)}
        self.assertEqual(ex.navegador_real(env, achar_modulo=tem), {"playwright": True, "chromium": False})
        (self.pasta / "chromium_headless_shell-1200").mkdir()
        self.assertEqual(ex.navegador_real(env, achar_modulo=tem), {"playwright": True, "chromium": True})
        self.assertEqual(ex.navegador_real({"PLAYWRIGHT_BROWSERS_PATH": "0"}, achar_modulo=tem)["chromium"], None)

    def test_entra_no_status_geral(self):
        cfg = {**config.load_config(), "obsidian_vault_path": str(self.pasta), "busca_semantica": False,
               "pesquisa": "desligado", "opencode_cli_path": "", "local_ia_url": "desligado", "maos_pastas": "",
               "groq_api_key": "", "anthropic_api_key": "", "gemini_api_key": "", "nvidia_api_key": "",
               "navegador": "desligado"}
        itens = {i["id"]: i for i in diagnostico.geral(cfg)["itens"]}
        self.assertEqual(itens["navegador"]["estado"], "desligado")


if __name__ == "__main__":
    unittest.main()
