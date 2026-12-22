"""Pesquisa e chat mais firmes (22/12/2026, ideias do Open Ultron; créditos em THIRD_PARTY_NOTICES.md).

1. Busca reserva em vários buscadores ao mesmo tempo (research/busca.py).
2. Pesquisa leve: 1 busca, páginas lidas e trechos escolhidos pelo Python, sem chamada de IA (research/hyper.py).
3. Pesquisa antecipada: pergunta sobre algo atual pesquisa antes do modelo (roteador.py + brain.py).
4. Chamada de ferramenta escrita como texto e o erro 400 "tool_use_failed" da Groq (providers/).

Tudo com dublês: sem rede, sem chave e sem chamada de IA de verdade.
"""
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
from pathlib import Path

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_firmes_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import brain  # noqa: E402
import chat_store  # noqa: E402
import providers  # noqa: E402
import roteador  # noqa: E402
import vault  # noqa: E402
from providers import base, groq  # noqa: E402
from providers.base import ChatResult  # noqa: E402
from research import busca, hyper  # noqa: E402
from test_pesquisa_hyper import FakeBuscador, cfg_base  # noqa: E402
from test_providers import Patch, cfg_with  # noqa: E402

GROQ_FAKE = "gsk_FAKEKEYFIRMES1234567890"


# ------------------------------------------------------------------ 1. buscadores em paralelo
class FakeDDGS:
    """Cada backend responde do seu jeito: lista, vazio, erro ou demora."""

    comportamento: dict = {}
    chamados: list = []

    def __init__(self, timeout=None):
        pass

    def text(self, consulta, region=None, safesearch=None, max_results=8, backend="auto"):
        FakeDDGS.chamados.append(backend)
        acao = FakeDDGS.comportamento.get(backend, "erro")
        if acao == "erro":
            raise RuntimeError("DDGSException: bloqueado")
        if acao == "vazio":
            return []
        if isinstance(acao, tuple) and acao[0] == "demora":
            time.sleep(acao[1])
            return [{"href": f"https://{backend}.invalid/", "title": backend, "body": "x"}]
        return [{"href": f"https://{backend}.invalid/a", "title": backend, "body": "resultado de " + backend}]


class TestBuscaParalela(unittest.TestCase):
    def setUp(self):
        FakeDDGS.chamados = []

    def test_fica_com_o_que_responde_quando_os_outros_bloqueiam(self):
        FakeDDGS.comportamento = {"auto": "erro", "bing": "erro", "google": "ok", "yahoo": "erro"}
        r = busca._ddgs_paralelo(FakeDDGS, "preço do café", 5,
                                 backends=(("auto", "br-pt"), ("bing", "br-pt"), ("google", "br-pt"), ("yahoo", "us-en")))
        self.assertEqual(r[0]["title"], "google")
        self.assertGreaterEqual(len(FakeDDGS.chamados), 3)  # não parou no primeiro que bloqueou

    def test_nao_espera_o_lento(self):
        FakeDDGS.comportamento = {"lento": ("demora", 3), "rapido": "ok"}
        t0 = time.monotonic()
        r = busca._ddgs_paralelo(FakeDDGS, "x", 5, backends=(("lento", "br-pt"), ("rapido", "br-pt")))
        self.assertLess(time.monotonic() - t0, 2)
        self.assertEqual(r[0]["title"], "rapido")

    def test_todos_falham_levanta_e_vazio_volta_vazio(self):
        FakeDDGS.comportamento = {"a": "erro", "b": "erro"}
        with self.assertRaises(RuntimeError):
            busca._ddgs_paralelo(FakeDDGS, "x", 5, backends=(("a", "br-pt"), ("b", "br-pt")))
        FakeDDGS.comportamento = {"a": "erro", "b": "vazio"}
        self.assertEqual(busca._ddgs_paralelo(FakeDDGS, "x", 5, backends=(("a", "br-pt"), ("b", "br-pt"))), [])

    def test_prazo_estourado(self):
        FakeDDGS.comportamento = {"lento": ("demora", 2)}
        with self.assertRaises(TimeoutError):
            busca._ddgs_paralelo(FakeDDGS, "x", 5, backends=(("lento", "br-pt"),), prazo=0.3)


# ------------------------------------------------------------------ 2. pesquisa leve
PAGINA = ("# Menu\nInício Contato Blog\n\n"
          "O dólar comercial fechou hoje a R$ 5,41 na venda, segundo o Banco Central.\n\n"
          "Receitas de bolo de cenoura com cobertura de chocolate para o fim de semana.\n\n"
          "A cotação do dólar subiu 0,3% no dia, puxada pelo exterior.\n\n" + "Rodapé. " * 30)


class TestPesquisaLeve(unittest.TestCase):
    def setUp(self):
        self.p = Patch(self)
        self.chamadas_ia = []
        self.p(providers, "chat", lambda *a, **k: self.chamadas_ia.append(1))

    def rodar(self, ler=None, pergunta="cotação do dólar hoje", tipo=None):
        buscador = FakeBuscador({"*": [
            {"url": "https://a.invalid/dolar", "titulo": "Dólar hoje", "trecho": "O dólar fechou em alta " * 3,
             "buscador": "bing"},
            {"url": "https://b.invalid/x", "titulo": "Câmbio", "trecho": "Trecho curto", "buscador": "bing"},
        ]})
        ler = ler or (lambda urls: {u: {"url": u, "titulo": "T", "texto": PAGINA} for u in urls if "a.invalid" in u})
        return hyper.pesquisar(cfg_base(), pergunta, modo="leve", provider_forte="gemini", buscador=buscador,
                               ler_varias=ler, tipo=tipo)

    def test_sem_chamada_de_ia_e_com_trechos_da_pergunta(self):
        rel = self.rodar()
        self.assertEqual(self.chamadas_ia, [])
        self.assertEqual((rel.modo, rel.chamadas, rel.buscas), ("leve", 0, 1))
        md = rel.markdown()
        self.assertIn("R$ 5,41", md)
        self.assertIn("subiu 0,3%", md)
        self.assertNotIn("bolo de cenoura", md)  # parágrafo que não fala da pergunta fica de fora
        self.assertIn("https://a.invalid/dolar", md)
        self.assertIn("trechos literais", md)
        self.assertFalse(rel.precisa_forte)
        self.assertIn("Pesquisa leve", hyper.resultado_para_modelo(rel, True))

    def test_pagina_que_nao_abre_usa_o_trecho_do_buscador(self):
        rel = self.rodar(ler=lambda urls: {})
        self.assertIn("O dólar fechou em alta", rel.markdown())
        self.assertEqual(len(rel.fontes), 1)  # o trecho curto demais não vira fonte

    def test_leitura_lenta_nao_segura_a_resposta(self):
        self.p(hyper, "LEVE_LEITURA_S", 0.3)
        parar = threading.Event()

        def lenta(urls):
            parar.wait(3)
            return {}
        t0 = time.monotonic()
        rel = self.rodar(ler=lenta)
        parar.set()
        self.assertLess(time.monotonic() - t0, 2)
        self.assertTrue(any("demoraram" in a for a in rel.avisos))
        self.assertIn("O dólar fechou em alta", rel.markdown())

    def test_melhores_trechos(self):
        t = hyper.melhores_trechos(PAGINA, "cotação do dólar", limite=200)
        self.assertLessEqual(len(t), 200)
        self.assertIn("dólar", t)


# ------------------------------------------------------------------ 3. pesquisa antecipada
class TestPesquisaAntecipada(unittest.TestCase):
    def setUp(self):
        self.vp = str(Path(tempfile.mkdtemp(prefix="pegasus_firmes_vault_")) / "Vault")
        vault.ensure_vault(self.vp)
        chat_store.init()
        self.p = Patch(self)
        self.p(brain, "pesquisa_ativa_para", lambda cfg: True)
        self.pedidos = []

        def pesquisar(cfg, pergunta, **kw):
            self.pedidos.append((pergunta, kw.get("modo")))
            rel = hyper.Relatorio(pergunta, kw.get("modo") or "leve", "auxiliar", "busca")
            sub = hyper.Sub(pergunta, [pergunta])
            sub.achados = [{"texto": "O dólar fechou a R$ 5,41.", "fontes": ["S1"]}]
            rel.subs = [sub]
            rel.fontes = {"https://a.invalid/": hyper.Fonte("S1", "https://a.invalid/", "Dólar")}
            return rel
        self.p(hyper, "pesquisar", pesquisar)
        self.enviados = []

        def chat(cfg, **kw):
            self.enviados.append(kw)
            return ChatResult(text="Fechou a R$ 5,41 [S1].", model="m", provider="groq", usage={})
        self.p(providers, "chat", chat)

    def test_sinal(self):
        for m in ("quanto custa o iPhone hoje?", "cotação do dólar", "quem ganhou o jogo ontem?",
                  "pesquisa o preço atual do iPhone", "Quem é Ada Lovelace?", "últimas notícias sobre IA"):
            self.assertTrue(roteador.pesquisa_antecipada(m), m)
        for m in ("o que eu tenho pra fazer hoje?", "anota que amanhã tenho dentista", "oi",
                  "faz uma pesquisa a fundo sobre LanceDB", "me lembra amanhã de ligar pro João",
                  "o que você acha da minha ideia de hoje?"):
            self.assertFalse(roteador.pesquisa_antecipada(m), m)

    def test_pergunta_atual_pesquisa_antes_do_modelo(self):
        out = brain.handle_chat(cfg_base(obsidian_vault_path=self.vp),
                                {"message": "pesquisa pra mim a cotação do dólar hoje"})
        self.assertEqual(self.pedidos, [("a cotação do dólar hoje", "leve")])
        primeira = self.enviados[0]
        self.assertIn("<pesquisa>", primeira["messages"][-1]["content"])
        self.assertIn("pesquisa leve na web já foi feita", primeira["system"])
        self.assertNotIn("Dica do roteador", primeira["system"])
        web = [s for s in out["sources"] if s.get("tipo") == "web"]
        self.assertEqual(web[0]["id"], "S1")

    def test_desligada_ou_mensagem_pessoal_nao_pesquisa(self):
        brain.handle_chat(cfg_base(obsidian_vault_path=self.vp, pesquisa_antecipada="desligado"),
                          {"message": "cotação do dólar hoje"})
        brain.handle_chat(cfg_base(obsidian_vault_path=self.vp), {"message": "o que eu tenho pra fazer hoje?"})
        self.assertEqual(self.pedidos, [])

    def test_pergunta_limpa_para_o_buscador(self):
        q = brain.pergunta_da_mensagem("Pegasus, procura pra mim notícias de IA, meu email é fulano@exemplo.com")
        self.assertNotIn("fulano@", q)
        self.assertTrue(q.startswith("notícias de IA"))


# ------------------------------------------------------------------ 4. chamada de ferramenta escrita como texto
NOMES = {"create_note", "pesquisar_web"}


class TestChamadaEmTexto(unittest.TestCase):
    def test_formatos(self):
        casos = {
            '<function=pesquisar_web>{"pergunta": "dólar"}</function>': ("pesquisar_web", {"pergunta": "dólar"}),
            'Vou ver. <tool_call>{"name": "pesquisar_web", "arguments": {"pergunta": "x"}}</tool_call>':
                ("pesquisar_web", {"pergunta": "x"}),
            '<function=create_note><parameter=titulo>Ideia</parameter><parameter=nota>8</parameter></function>':
                ("create_note", {"titulo": "Ideia", "nota": 8}),
        }
        for texto, (nome, args) in casos.items():
            resto, calls = base.chamadas_em_texto(texto, NOMES)
            self.assertEqual((calls[0]["name"], calls[0]["input"]), (nome, args), texto)
            self.assertNotIn("<function", resto)
            self.assertNotIn("tool_call", resto)

    def test_ferramenta_nao_oferecida_fica_como_texto(self):
        texto = '<function=apagar_tudo>{}</function>'
        self.assertEqual(base.chamadas_em_texto(texto, NOMES), (texto, []))
        self.assertEqual(base.chamadas_em_texto("texto normal", NOMES), ("texto normal", []))

    def test_providers_chat_transforma_em_chamada(self):
        p = Patch(self)
        p(providers.PROVIDERS["groq"], "chat", lambda cfg, **kw: ChatResult(
            text='Vou pesquisar.\n<function=pesquisar_web>{"pergunta": "dólar"}</function>', model="m", provider="groq"))
        tools = [{"name": "pesquisar_web", "description": "d", "input_schema": {"type": "object"}}]
        r = providers.chat(cfg_with(groq_api_key=GROQ_FAKE), system="s", messages=[{"role": "user", "content": "x"}],
                           tools=tools, chain=["groq"], nivel="publico")
        self.assertEqual(r.tool_calls[0]["name"], "pesquisar_web")
        self.assertEqual(r.text, "Vou pesquisar.")

    def test_stream_esconde_a_chamada(self):
        saida = []
        f = brain.StreamFilter(saida.append)
        for pedaco in ("Vou pesquisar. <func", 'tion=pesquisar_web>{"pergunta": "x"}</function> fim'):
            f.feed(pedaco)
        f.flush()
        self.assertEqual("".join(saida).strip(), "Vou pesquisar.")


def _erro_groq(corpo: dict, status: int = 400):
    return urllib.error.HTTPError("https://api.groq.com/x", status, "Bad Request", {},
                                  io.BytesIO(json.dumps(corpo).encode()))


class TestGroqToolUseFailed(unittest.TestCase):
    TOOLS = [{"name": "pesquisar_web", "description": "d", "input_schema": {"type": "object"}}]
    FALHA = {"error": {"message": "Failed to call a function. Please adjust your prompt.", "code": "tool_use_failed",
                       "failed_generation": '<function=pesquisar_web>{"pergunta": "dólar hoje"}</function>'}}

    def test_erro_vira_codigo_proprio_e_troca_de_modelo(self):
        err = groq._http_error(_erro_groq(self.FALHA))
        self.assertEqual(err.code, "groq_ferramenta")
        self.assertIn("pesquisar_web", err.geracao)
        self.assertTrue(groq._should_fallback(err))

    def test_aproveita_a_chamada_do_erro(self):
        p = Patch(self)

        def falha(*a, **k):
            raise groq._http_error(_erro_groq(self.FALHA))
        p(groq, "_call_chat", falha)
        r = groq.chat(cfg_with(groq_api_key=GROQ_FAKE), system="s", messages=[{"role": "user", "content": "x"}],
                      tools=self.TOOLS)
        self.assertEqual(r.tool_calls[0]["input"], {"pergunta": "dólar hoje"})

    def test_sem_chamada_aproveitavel_passa_para_o_outro_modelo(self):
        p = Patch(self)
        usados = []
        sem = {"error": {"message": "Failed to call a function.", "code": "tool_use_failed",
                         "failed_generation": "texto quebrado"}}

        def chamar(key, model, *a, **k):
            usados.append(model)
            if len(usados) == 1:
                raise groq._http_error(_erro_groq(sem))
            return "Resposta.", [], {"input_tokens": 1, "output_tokens": 1}, "stop"
        p(groq, "_call_chat", chamar)
        r = groq.chat(cfg_with(groq_api_key=GROQ_FAKE), system="s", messages=[{"role": "user", "content": "x"}],
                      tools=self.TOOLS)
        self.assertEqual(r.text, "Resposta.")
        self.assertEqual(len(usados), 2)
        self.assertNotEqual(usados[0], usados[1])


if __name__ == "__main__":
    unittest.main()
