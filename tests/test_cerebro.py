"""O "cérebro": a conversa acha sozinha um modelo que responde (Groq, Gemini, NVIDIA, local, OpenCode).

Os dublês imitam o plano grátis da Groq como ele é em dez/2026 (console.groq.com/docs/rate-limits):
8 mil tokens por minuto e 10 pedidos por minuto por modelo; pedido sozinho maior que o limite volta 413.
Nenhum teste chama a internet.
"""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_cerebro_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402
import cota  # noqa: E402
import providers  # noqa: E402
from providers import base, gemini, groq  # noqa: E402
from providers import opencode as oc  # noqa: E402
from providers.base import ChatResult, ProviderError  # noqa: E402
from providers.compat import Local  # noqa: E402

GROQ_KEY = "gsk_FAKEKEYCEREBRO1234567890"
GEMINI_KEY = "AIzaFAKEKEYCEREBRO1234567890abcdef"
MSGS = [{"role": "user", "content": "oi"}]


def cfg_with(**over):
    cfg = config.load_config()
    cfg.update({"groq_api_key": "", "anthropic_api_key": "", "gemini_api_key": "", "nvidia_api_key": "",
                "chat_provedor": "auto", "groq_reserva_conversa": False, "modelos_reserva": "todos",
                "opencode_cli_path": "", "local_ia_url": "desligado", "limite_mensal_usd": "0", "groq_tpm": "8000",
                "groq_chat_model": "openai/gpt-oss-120b", "groq_fallback_model": "qwen/qwen3.8-27b"})
    cfg.update({f"cota_{p}_{c}": "0" for p in cota.PROVEDORES for c in cota.CAMPOS})
    cfg.update(over)
    return cfg


class Patch:
    def __init__(self, test):
        self.saved = []
        test.addCleanup(self.undo)

    def __call__(self, obj, name, value):
        self.saved.append((obj, name, getattr(obj, name)))
        setattr(obj, name, value)

    def undo(self):
        for obj, name, value in reversed(self.saved):
            setattr(obj, name, value)


class TestCadeia(unittest.TestCase):
    def setUp(self):
        cota.limpar_pausas()
        self.addCleanup(cota.limpar_pausas)

    def test_com_gemini_a_groq_continua_de_reserva(self):
        # Antes: com a chave do Gemini, a Groq saía da conversa; se o Gemini falhasse, nada respondia.
        cfg = cfg_with(groq_api_key=GROQ_KEY, gemini_api_key=GEMINI_KEY)
        self.assertEqual(providers.chat_chain(cfg), ["gemini", "groq"])
        self.assertEqual(providers.chat_chain({**cfg, "modelos_reserva": "privados"}), ["gemini"])

    def test_qualquer_erro_passa_para_o_proximo(self):
        p = Patch(self)
        p(gemini, "chat", lambda cfg, **kw: (_ for _ in ()).throw(
            ProviderError("Erro do Gemini: API key not valid", status=400, code="gemini_http_400",
                          upstream_status=400, provider="gemini", retryable=False)))
        p(groq, "chat", lambda cfg, **kw: ChatResult(text="oi da groq", model="m", provider="groq"))
        r = providers.chat(cfg_with(groq_api_key=GROQ_KEY, gemini_api_key=GEMINI_KEY), system="s", messages=MSGS)
        self.assertEqual((r.provider, r.used_fallback, r.text), ("groq", True, "oi da groq"))
        self.assertEqual([n for n, _ in r.falhas], ["gemini"])

    def test_erro_final_diz_o_que_houve_com_cada_um(self):
        p = Patch(self)

        def falha(nome):
            return lambda cfg, **kw: (_ for _ in ()).throw(ProviderError(f"{nome} caiu.", code=f"{nome}_x",
                                                                         provider=nome, retryable=False))
        p(gemini, "chat", falha("gemini"))
        p(groq, "chat", falha("groq"))
        with self.assertRaises(ProviderError) as cm:
            providers.chat(cfg_with(groq_api_key=GROQ_KEY, gemini_api_key=GEMINI_KEY), system="s", messages=MSGS)
        self.assertIn("Gemini: gemini caiu", cm.exception.message)
        self.assertIn("Groq: groq caiu", cm.exception.message)

    def test_429_usa_o_tempo_que_o_provedor_pediu(self):
        p = Patch(self)
        err = ProviderError("limite", code="groq_http_429", upstream_status=429, provider="groq")
        err.retry_after = 3.0
        p(groq, "chat", lambda cfg, **kw: (_ for _ in ()).throw(err))
        p(gemini, "chat", lambda cfg, **kw: ChatResult(text="ok", model="m", provider="gemini"))
        providers.chat(cfg_with(groq_api_key=GROQ_KEY, gemini_api_key=GEMINI_KEY, chat_provedor="groq"),
                       system="s", messages=MSGS)
        self.assertLessEqual(cota.estado(cfg_with(), "groq")["pausa_segundos"], 3)

    def test_todos_parados_por_pouco_tempo_espera_em_vez_de_dar_erro(self):
        p = Patch(self)
        cota.pausar("groq", segundos=2)
        dormiu = []
        p(providers, "_dormir", lambda s: (dormiu.append(s), cota.limpar_pausas()))
        p(groq, "chat", lambda cfg, **kw: ChatResult(text="ok", model="m", provider="groq"))
        r = providers.chat(cfg_with(groq_api_key=GROQ_KEY), system="s", messages=MSGS)
        self.assertEqual(r.provider, "groq")
        self.assertTrue(dormiu)


class FakeGroqHTTP:
    """Imita a API da Groq grátis: 413 se o pedido (entrada + saída pedida) passa de 8 mil tokens."""

    def __init__(self, tpm=8000, falha_modelo=None, limite_429=None):
        self.tpm, self.falha_modelo, self.limite_429 = tpm, falha_modelo, limite_429
        self.pedidos = []

    def __call__(self, url, key, data=None, content_type=None, timeout=0, method=None):
        body = json.loads(data)
        self.pedidos.append(body)
        tokens = len(json.dumps(body["messages"] + body.get("tools", []), ensure_ascii=False)) // 4
        if self.falha_modelo and body["model"] == self.falha_modelo:
            raise groq.GroqError("Erro da Groq: The model has been decommissioned", status=400,
                                 code="groq_http_400", upstream_status=404)
        if self.limite_429 is not None and len(self.pedidos) <= self.limite_429:
            e = groq.GroqError("Limite", code="groq_http_429", upstream_status=429)
            e.retry_after = 1.0
            raise e
        if tokens + body["max_completion_tokens"] > self.tpm:
            raise groq.GroqError("grande", status=400, code="groq_grande", upstream_status=413)
        return 200, {"choices": [{"message": {"content": "resposta"}, "finish_reason": "stop"}],
                     "usage": {"prompt_tokens": tokens, "completion_tokens": 5}}


class TestGroqNoLimite(unittest.TestCase):
    def test_contexto_grande_e_cortado_para_caber_em_8_mil_tokens(self):
        p = Patch(self)
        fake = FakeGroqHTTP()
        p(groq, "_request", fake)
        contexto = "<vault>" + ("nota longa sobre o projeto. " * 2500) + "</vault>"  # ~16 mil tokens
        system = "Regras fixas." + base.SYSTEM_SPLIT + contexto
        hist = [{"role": "user" if i % 2 == 0 else "assistant", "content": "x" * 3000} for i in range(10)]
        r = groq.chat(cfg_with(groq_api_key=GROQ_KEY), system=system, messages=hist + MSGS)
        self.assertEqual(r.text, "resposta")
        enviado = fake.pedidos[-1]
        self.assertEqual(enviado["messages"][-1]["content"], "oi")  # a pergunta nunca é cortada
        self.assertIn("Regras fixas.", enviado["messages"][0]["content"])

    def test_413_tenta_de_novo_com_metade(self):
        p = Patch(self)
        fake = FakeGroqHTTP(tpm=4000)  # a conta é menor do que o Pegasus acha (GROQ_TPM=8000)
        p(groq, "_request", fake)
        system = "R." + base.SYSTEM_SPLIT + ("contexto " * 4000)
        r = groq.chat(cfg_with(groq_api_key=GROQ_KEY), system=system, messages=MSGS)
        self.assertEqual(r.text, "resposta")
        self.assertGreaterEqual(len(fake.pedidos), 2)

    def test_modelo_aposentado_no_env_cai_nos_padroes(self):
        p = Patch(self)
        fake = FakeGroqHTTP(falha_modelo="llama3-70b-8192")
        p(groq, "_request", fake)
        r = groq.chat(cfg_with(groq_api_key=GROQ_KEY, groq_chat_model="llama3-70b-8192", groq_fallback_model=""),
                      system="s", messages=MSGS)
        self.assertEqual(r.model, "openai/gpt-oss-120b")

    def test_429_curto_espera_e_repete(self):
        p = Patch(self)
        fake = FakeGroqHTTP(limite_429=1)
        p(groq, "_request", fake)
        dormiu = []
        r = groq.chat(cfg_with(groq_api_key=GROQ_KEY), system="s", messages=MSGS, dormir=dormiu.append)
        self.assertEqual((r.text, r.model), ("resposta", "openai/gpt-oss-120b"))
        self.assertEqual(dormiu, [1.5])

    def test_http_413_vira_groq_grande_e_429_traz_retry_after(self):
        class H(dict):
            pass
        e413 = urllib.error.HTTPError("u", 413, "x", H(), None)
        e413.read = lambda: b'{"error": {"message": "Request too large for model on tokens per minute (TPM)"}}'
        self.assertEqual(groq._http_error(e413).code, "groq_grande")
        e429 = urllib.error.HTTPError("u", 429, "x", H({"retry-after": "7"}), None)
        e429.read = lambda: b"{}"
        self.assertEqual(groq._http_error(e429).retry_after, 7.0)


class _ServidorLocal(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, obj):
        raw = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self._json({"data": [{"id": "nomic-embed-text"}, {"id": "llama3.2:3b"}]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self._json({"choices": [{"message": {"content": f"<think>hmm</think>oi do {body['model']}"},
                                 "finish_reason": "stop"}], "usage": {"prompt_tokens": 3, "completion_tokens": 2}})


class TestLocalNvidiaOpenCode(unittest.TestCase):
    def test_modelo_local_achado_e_respondendo(self):
        httpd = HTTPServer(("127.0.0.1", 0), _ServidorLocal)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        url = f"http://127.0.0.1:{httpd.server_address[1]}/v1"
        local = Local()
        cfg = cfg_with(local_ia_url=url)
        self.assertTrue(local.is_configured(cfg))
        self.assertEqual(local.modelo(cfg), "llama3.2:3b")  # pula o modelo de embeddings
        r = local.chat(cfg, system="s", messages=MSGS)
        self.assertEqual((r.text, r.provider), ("oi do llama3.2:3b", "local"))
        self.assertFalse(Local().is_configured(cfg_with(local_ia_url="desligado")))

    def test_local_pode_receber_notas_e_entra_mesmo_com_reserva_privada(self):
        p = Patch(self)
        p(providers.PROVIDERS["local"], "is_configured", lambda cfg: True)
        cfg = cfg_with(groq_api_key=GROQ_KEY, modelos_reserva="privados")
        self.assertEqual(providers.chat_chain(cfg), ["local"])
        self.assertTrue(providers.pode_receber(cfg, "local", "perfil"))

    def test_nvidia_usa_a_chave_e_o_formato_openai(self):
        nv = providers.PROVIDERS["nvidia"]
        self.assertFalse(nv.is_configured(cfg_with()))
        cfg = cfg_with(nvidia_api_key="nvapi-FAKE1234567890")
        self.assertTrue(nv.is_configured(cfg))
        self.assertEqual(nv.base_url(cfg), "https://integrate.api.nvidia.com/v1")
        self.assertEqual(providers.chat_chain({**cfg, "groq_api_key": GROQ_KEY}), ["groq", "nvidia"])

    def test_opencode_como_ultimo_recurso(self):
        tmp = Path(tempfile.mkdtemp())
        cli = tmp / "opencode-cli.exe"
        cli.write_text("x")
        cfg = cfg_with(opencode_cli_path=str(cli), opencode_workdir=str(tmp / "nao-existe"))
        self.assertEqual(oc.achar_cli(cfg), cli)
        self.assertTrue(oc.pasta_trabalho(cfg).is_dir())  # pasta do Pegasus quando a do .env não existe
        vistos = []

        def rodar(cmd, **kw):
            vistos.append(cmd)
            return SimpleNamespace(returncode=0, stdout="\x1b[1mOlá!\x1b[0m Tudo certo.\n", stderr="")
        r = oc.chat(cfg, system="Regras", messages=MSGS, rodar=rodar)
        self.assertEqual((r.text, r.provider), ("Olá! Tudo certo.", "opencode"))
        self.assertEqual(vistos[0][1:4], ["run", "--agent", "plan"])  # agente que não mexe em arquivos
        self.assertIn("Usuário: oi", vistos[0][-1])
        self.assertEqual(providers.chat_chain({**cfg, "groq_api_key": GROQ_KEY}), ["groq", "opencode"])

    def test_opencode_acha_a_versao_nova_do_desktop(self):
        tmp = Path(tempfile.mkdtemp())
        for v in ("2.5.1-x64", "2.9.0-x64"):
            (tmp / "ai.opencode.desktop" / "cli" / v).mkdir(parents=True)
            (tmp / "ai.opencode.desktop" / "cli" / v / "opencode-cli.exe").write_text("x")
        os.utime(tmp / "ai.opencode.desktop" / "cli" / "2.5.1-x64" / "opencode-cli.exe", (1, 1))
        antigo = str(tmp / "ai.opencode.desktop" / "cli" / "1.0.0-x64" / "opencode-cli.exe")
        oc._cache.clear()
        self.addCleanup(oc._cache.clear)
        # Este teste é o da procura: liga ela e esconde o PATH, para um OpenCode de verdade no PC não atrapalhar.
        with mock.patch.dict(os.environ, {"APPDATA": str(tmp), "PEGASUS_OPENCODE_PROCURAR": "1"}), \
                mock.patch.object(oc.shutil, "which", return_value=None):
            self.assertEqual(oc.achar_cli(cfg_with(opencode_cli_path=antigo)).parent.name, "2.9.0-x64")

    def test_sem_procura_os_testes_nao_veem_o_opencode_do_pc(self):
        """PEGASUS_OPENCODE_PROCURAR=0 (o padrão da suíte): PATH e AppData não contam; o caminho dado conta."""
        oc._cache.clear()
        self.addCleanup(oc._cache.clear)
        tmp = Path(tempfile.mkdtemp())
        no_pc = tmp / "ai.opencode.desktop" / "cli" / "9.9.9-x64" / "opencode-cli.exe"
        no_pc.parent.mkdir(parents=True)
        no_pc.write_text("x")
        no_path = tmp / "bin" / "opencode-cli"
        no_path.parent.mkdir()
        no_path.write_text("x")
        with mock.patch.dict(os.environ, {"APPDATA": str(tmp), "PEGASUS_OPENCODE_PROCURAR": "0"}), \
                mock.patch.object(oc.shutil, "which", return_value=str(no_path)):
            self.assertIsNone(oc.achar_cli(cfg_with(opencode_cli_path="")))
            self.assertEqual(providers.chat_chain({**cfg_with(), "groq_api_key": GROQ_KEY}), ["groq"])
            dado = tmp / "dado" / "opencode-cli.exe"
            dado.parent.mkdir()
            dado.write_text("x")
            self.assertEqual(oc.achar_cli(cfg_with(opencode_cli_path=str(dado))), dado)
        with mock.patch.dict(os.environ, {"APPDATA": str(tmp), "PEGASUS_OPENCODE_PROCURAR": "1"}), \
                mock.patch.object(oc.shutil, "which", return_value=str(no_path)):
            self.assertEqual(oc.achar_cli(cfg_with(opencode_cli_path="")), no_path)  # no app, procura


class TestPesquisaComGroq(unittest.TestCase):
    def test_groq_na_frente_pagina_curta_um_por_vez_e_poucos_filtros(self):
        from research import hyper
        hr = hyper.HyperResearch(cfg_with(groq_api_key=GROQ_KEY), chain=["groq", "gemini"], role="rapido",
                                 buscador=SimpleNamespace(), ler_varias=lambda u: {})
        self.assertEqual((hr.texto_por_pagina, hr.trabalhadores, hr.max_filtros), (3000, 1, 6))
        tarefas = [(a, f"{a.pergunta}{i}", "t") for a in (SimpleNamespace(pergunta="a"), SimpleNamespace(pergunta="b"))
                   for i in range(5)]
        escolhidas = hyper._espalhar(tarefas, 6)
        self.assertEqual([t[1] for t in escolhidas], ["a0", "b0", "a1", "b1", "a2", "b2"])
        hr2 = hyper.HyperResearch(cfg_with(gemini_api_key=GEMINI_KEY), chain=["gemini"], role="rapido",
                                  buscador=SimpleNamespace(), ler_varias=lambda u: {})
        self.assertEqual((hr2.texto_por_pagina, hr2.trabalhadores, hr2.max_filtros), (hyper.TEXTO_POR_PAGINA,
                                                                                      hyper.TRABALHADORES, 0))

    def test_reserva_da_pesquisa_inclui_os_outros_modelos(self):
        from research import papeis
        cfg = cfg_with(groq_api_key=GROQ_KEY, gemini_api_key=GEMINI_KEY)
        chain, _, _ = papeis.cadeia(cfg, papeis.AUXILIAR, "groq")
        self.assertEqual(chain, ["groq", "gemini"])


if __name__ == "__main__":
    unittest.main()


class TestBuscaQuandoDdgsFalha(unittest.TestCase):
    """No PC do Lucas (20/12/2026) o ddgs deu DDGSException em toda busca: a pesquisa tem de seguir."""

    def _resp(self):
        web = lambda u, t: SimpleNamespace(web=SimpleNamespace(uri=u, title=t))  # noqa: E731
        sup = SimpleNamespace(segment=SimpleNamespace(text="Cuiabá terá máxima de 34 graus e pancadas de chuva à tarde."),
                              grounding_chunk_indices=[0])
        meta = SimpleNamespace(grounding_chunks=[web("https://clima.exemplo/cuiaba", "clima.exemplo")],
                               grounding_supports=[sup])
        return SimpleNamespace(candidates=[SimpleNamespace(grounding_metadata=meta)])

    def test_cadeia_cai_no_google_pelo_gemini(self):
        from research import busca
        ddgs = busca.BuscadorReserva(texto=lambda q, n: (_ for _ in ()).throw(RuntimeError("DDGSException")),
                                     cache_horas=0)
        gem = busca.BuscadorGemini({"gemini_api_key": GEMINI_KEY}, cache_horas=0, cliente=lambda m, q: self._resp())
        r = busca.BuscadorEmCadeia([ddgs, gem]).buscar("clima em Cuiabá hoje")
        self.assertEqual(r[0]["url"], "https://clima.exemplo/cuiaba")
        self.assertIn("34 graus", r[0]["trecho"])
        sem_chave = busca.BuscadorGemini({"gemini_api_key": ""}, cache_horas=0)
        with self.assertRaises(busca.BuscaErro):
            busca.BuscadorEmCadeia([ddgs, sem_chave]).buscar("clima em Cuiabá hoje")

    def test_estado_com_gemini_mesmo_sem_ddgs(self):
        from unittest import mock
        from research import busca
        with mock.patch.object(busca.BuscadorReserva, "instalada", staticmethod(lambda: False)):
            e = busca.estado(cfg_with(gemini_api_key=GEMINI_KEY, searxng_url=""))
        self.assertTrue(e["ativa"])
        self.assertIn("Gemini", e["motivo"])

    def test_pagina_que_nao_abre_usa_o_trecho_da_busca(self):
        from research import hyper
        trecho = "Cuiabá terá máxima de 34 graus e pancadas de chuva à tarde, segundo a previsão de hoje."
        buscador = SimpleNamespace(buscas_feitas=0, buscar=lambda q, n=8: [
            {"url": "https://clima.exemplo/cuiaba", "titulo": "Clima", "trecho": trecho}])
        hr = hyper.HyperResearch(cfg_with(gemini_api_key=GEMINI_KEY), chain=["gemini"], role="rapido",
                                 buscador=buscador, ler_varias=lambda urls: {})
        respostas = iter([
            json.dumps({"subperguntas": [{"pergunta": "clima hoje", "consultas": ["clima Cuiabá hoje"]}]}),
            json.dumps({"relevante": True, "trechos": ["máxima de 34 graus"]}),
            json.dumps({"achados": [{"texto": "Máxima de 34 graus.", "fontes": ["S1"]}], "lacunas": [],
                        "contradicoes": []}),
        ])
        p = Patch(self)
        p(providers, "chat", lambda cfg, **kw: ChatResult(text=next(respostas), model="m", provider="gemini"))
        rel = hr.executar("clima em Cuiabá hoje", "rapido", "auxiliar", "teste")
        self.assertEqual(len(rel.fontes), 1)
        self.assertEqual(rel.subs[0].achados[0]["fontes"], ["S1"])


class TestRodadaQueFalhaDepoisDaPesquisa(unittest.TestCase):
    def test_504_do_gemini_na_segunda_rodada_ainda_responde_pela_groq(self):
        import brain
        import chat_store
        from research import hyper
        chat_store.init()
        vp = Path(tempfile.mkdtemp()) / "Vault"
        vp.mkdir()
        p = Patch(self)
        p(brain, "pesquisa_ativa_para", lambda cfg: True)
        vazio = hyper.Relatorio("clima", "rapido", "auxiliar", "teste")
        p(hyper, "pesquisar", lambda cfg, pergunta, **kw: vazio)
        chamadas = []

        def gem(cfg, **kw):
            chamadas.append(("gemini", kw.get("tools") is not None))
            if len(chamadas) == 1:
                return ChatResult(text="", model="g", provider="gemini",
                                  tool_calls=[{"id": "t1", "name": "pesquisar_web", "input": {"pergunta": "clima"}}])
            raise ProviderError("O Gemini demorou demais.", status=504, code="gemini_http_504", upstream_status=504,
                                provider="gemini")
        p(gemini, "chat", gem)
        p(groq, "chat", lambda cfg, **kw: (chamadas.append(("groq", kw.get("tools") is not None)),
                                           ChatResult(text="Não consegui confirmar na web agora.", model="q",
                                                      provider="groq"))[1])
        out = brain.handle_chat(cfg_with(groq_api_key=GROQ_KEY, gemini_api_key=GEMINI_KEY, obsidian_vault_path=str(vp),
                                         busca_semantica=False, conferente="desligado"),
                                {"message": "pesquise o clima em Cuiabá hoje"})
        self.assertEqual(out["assistant_message"]["content"], "Não consegui confirmar na web agora.")
        self.assertEqual(chamadas[-1], ("groq", False))  # a última foi sem ferramentas, em outro modelo
        self.assertEqual(len([c for c in chamadas if c[0] == "gemini"]), 2)  # não esperou o Gemini de novo


class TestPastaLiberadaComGeminiFora(unittest.TestCase):
    def _rodar(self, gem_falha_depois_de_escrever=False):
        import brain
        import chat_store
        from maos import ferramentas as maos_ferramentas
        chat_store.init()
        vp = Path(tempfile.mkdtemp()) / "Vault"
        vp.mkdir()
        p = Patch(self)
        p(brain, "maos_ativas_para", lambda cfg: True)
        p(maos_ferramentas, "instrucoes", lambda cfg: "")
        vistos = []

        def gem(cfg, **kw):
            vistos.append(("gemini", [t["name"] for t in kw.get("tools") or []]))
            if gem_falha_depois_de_escrever and kw.get("on_text"):
                kw["on_text"]("Começando a resp")
            raise ProviderError("O Gemini está instável no momento.", status=502, code="gemini_http_503",
                                upstream_status=503, provider="gemini")

        def grq(cfg, **kw):
            vistos.append(("groq", [t["name"] for t in kw.get("tools") or []]))
            return ChatResult(text="ok", model="q", provider="groq")
        p(gemini, "chat", gem)
        p(groq, "chat", grq)
        cfg = cfg_with(groq_api_key=GROQ_KEY, gemini_api_key=GEMINI_KEY, obsidian_vault_path=str(vp),
                       busca_semantica=False, conferente="desligado")
        return brain.handle_chat(cfg, {"message": "responda só ok"}, on_event=lambda e: None), vistos

    def test_503_do_gemini_cai_na_groq_sem_as_ferramentas_de_arquivos(self):
        from maos import ferramentas as maos_ferramentas
        out, vistos = self._rodar()
        self.assertEqual(out["assistant_message"]["content"], "ok")
        self.assertEqual([v[0] for v in vistos], ["gemini", "groq"])
        self.assertTrue(set(vistos[0][1]) & maos_ferramentas.NOMES)  # o Gemini tinha as ferramentas de arquivos
        self.assertFalse(set(vistos[1][1]) & maos_ferramentas.NOMES)  # a Groq não recebe nenhuma

    def test_se_o_gemini_ja_escreveu_nao_troca(self):
        with self.assertRaises(ProviderError):
            self._rodar(gem_falha_depois_de_escrever=True)


class TestPesquisaProfunda(unittest.TestCase):
    def test_pesquisa_profunda_roda_antes_e_o_modelo_so_escreve(self):
        import brain
        import chat_store
        from research import hyper
        chat_store.init()
        vp = Path(tempfile.mkdtemp()) / "Vault"
        vp.mkdir()
        p = Patch(self)
        p(brain, "pesquisa_ativa_para", lambda cfg: True)
        pedidos = []

        def pesquisar(cfg, pergunta, **kw):
            pedidos.append((pergunta, kw.get("modo")))
            return hyper.Relatorio(pergunta, kw.get("modo"), "auxiliar", "teste")
        p(hyper, "pesquisar", pesquisar)
        vistos = []

        def gem(cfg, **kw):
            vistos.append(kw)
            return ChatResult(text="Resposta com base no relatório.", model="g", provider="gemini")
        p(gemini, "chat", gem)
        out = brain.handle_chat(cfg_with(gemini_api_key=GEMINI_KEY, obsidian_vault_path=str(vp),
                                         busca_semantica=False, conferente="desligado"),
                                {"message": "como anda o mercado de café em 2026?", "pesquisa_profunda": True})
        self.assertEqual(pedidos, [("como anda o mercado de café em 2026?", "profundo")])
        self.assertEqual(out["assistant_message"]["content"], "Resposta com base no relatório.")
        nomes = [t["name"] for t in (vistos[0].get("tools") or [])]
        self.assertNotIn("pesquisar_web", nomes)  # o modelo não pesquisa de novo
        self.assertIn("<pesquisa_profunda>", json.dumps(vistos[0].get("messages"), ensure_ascii=False))

    def test_sem_o_pedido_nada_roda_antes(self):
        import brain
        import chat_store
        from research import hyper
        chat_store.init()
        vp = Path(tempfile.mkdtemp()) / "Vault"
        vp.mkdir()
        p = Patch(self)
        p(brain, "pesquisa_ativa_para", lambda cfg: True)
        pedidos = []
        p(hyper, "pesquisar", lambda cfg, pergunta, **kw: pedidos.append(pergunta))
        p(gemini, "chat", lambda cfg, **kw: ChatResult(text="Oi!", model="g", provider="gemini"))
        brain.handle_chat(cfg_with(gemini_api_key=GEMINI_KEY, obsidian_vault_path=str(vp), busca_semantica=False,
                                   conferente="desligado"), {"message": "oi"})
        self.assertEqual(pedidos, [])


class TestBuscaPelaGroq(unittest.TestCase):
    """No PC do Lucas o ddgs falha e a cota grátis do Gemini acabou (429): a busca da Groq entra no meio."""

    def test_le_resultados_da_ferramenta_e_do_json(self):
        from research import busca
        data = {"choices": [{"message": {
            "content": 'Pronto. {"resultados": [{"url": "https://tempo.exemplo/cuiaba", "titulo": "Tempo", '
                       '"trecho": "Cuiabá: máxima de 35 graus hoje, com chance de chuva à tarde."}]}',
            "executed_tools": [{"type": "browser_search", "search_results": {"results": [
                {"url": "https://clima.exemplo/cuiaba", "title": "Clima", "content": "Previsão de hoje para Cuiabá."}]}}]}}]}
        r = busca.BuscadorGroq._resultados(data)
        self.assertEqual([x["url"] for x in r], ["https://clima.exemplo/cuiaba", "https://tempo.exemplo/cuiaba"])
        self.assertIn("35 graus", r[1]["trecho"])

    def test_cadeia_ddgs_falha_groq_acha_gemini_nem_e_chamado(self):
        from research import busca
        ddgs = busca.BuscadorReserva(texto=lambda q, n: (_ for _ in ()).throw(RuntimeError("DDGSException")),
                                     cache_horas=0)
        pedidos = []

        def enviar(modelo, q):
            pedidos.append(modelo)
            return {"choices": [{"message": {"content": "Veja https://tempo.exemplo/cuiaba 【1†L1-L3】"}}]}
        gq = busca.BuscadorGroq({"groq_api_key": GROQ_KEY}, cache_horas=0, enviar=enviar)
        gem = busca.BuscadorGemini({"gemini_api_key": GEMINI_KEY}, cache_horas=0,
                                   cliente=lambda m, q: self.fail("não precisava do Gemini"))
        r = busca.BuscadorEmCadeia([ddgs, gq, gem]).buscar("clima em Cuiabá hoje")
        self.assertEqual(r[0]["url"], "https://tempo.exemplo/cuiaba")
        self.assertEqual(pedidos, ["openai/gpt-oss-20b"])

    def test_groq_no_limite_cai_no_gemini(self):
        from research import busca
        from providers.groq import GroqError

        def limite(modelo, q):
            raise GroqError("Limite de uso da Groq atingido.", code="groq_http_429", upstream_status=429)
        gq = busca.BuscadorGroq({"groq_api_key": GROQ_KEY}, cache_horas=0, enviar=limite)
        gem = busca.BuscadorGemini({"gemini_api_key": GEMINI_KEY}, cache_horas=0, cliente=lambda m, q: SimpleNamespace(
            candidates=[SimpleNamespace(grounding_metadata=SimpleNamespace(
                grounding_chunks=[SimpleNamespace(web=SimpleNamespace(uri="https://g.exemplo/x", title="g"))],
                grounding_supports=[]))]))
        r = busca.BuscadorEmCadeia([gq, gem]).buscar("clima")
        self.assertEqual(r[0]["url"], "https://g.exemplo/x")
