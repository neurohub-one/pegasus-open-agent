"""Fase 2, PR 2: skill Hyper Research, regra de decisores e auxiliares e a ferramenta no chat.

Tudo com dublês: sem SearXNG, sem páginas reais, sem chaves e sem chamadas de IA.
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_hr_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import brain  # noqa: E402
import chat_store  # noqa: E402
import config  # noqa: E402
import providers  # noqa: E402
import roteador  # noqa: E402
import vault  # noqa: E402
from providers.base import NIVEL_PUBLICO, ChatResult, ProviderError  # noqa: E402
from research import busca, hyper, papeis  # noqa: E402
from test_providers import CLAUDE_KEY, GEMINI_KEY, GROQ_KEY, Patch  # noqa: E402

PAGINA_A = ("O FastAPI 0.168 foi lançado em novembro de 2026 com suporte a streaming nativo. "
            "A versão traz melhorias de desempenho e correções. ") * 3
PAGINA_B = ("Segundo o blog oficial, o FastAPI exige Python 3.11 ou mais novo a partir da versão 0.160. "
            "Projetos antigos precisam migrar. ") * 3


def cfg_base(**over):
    cfg = config.load_config()
    cfg.update({"groq_api_key": GROQ_KEY, "anthropic_api_key": "", "gemini_api_key": GEMINI_KEY,
                "chat_provedor": "auto", "groq_reserva_conversa": False, "busca_semantica": False,
                "conferente": "desligado", "pesquisa_paginas_por_consulta": 2, "pesquisa_cache_horas": 0,
                "local_ia_url": "desligado", "opencode_cli_path": "", "nvidia_api_key": ""})
    cfg.update(over)
    return cfg


class FakeBuscador:
    def __init__(self, resultados=None, erro=None):
        self.resultados = resultados or {}
        self.erro = erro
        self.consultas = []
        self.buscas_feitas = 0

    def buscar(self, q, n=8):
        if self.erro:
            raise self.erro
        self.consultas.append(q)
        self.buscas_feitas += 1
        return self.resultados.get(q, self.resultados.get("*", []))[:n]


def res(url, titulo):
    return {"url": url, "titulo": titulo, "trecho": "", "buscador": "bing"}


class FakeIA:
    """Responde cada etapa pelo prompt de sistema e guarda tudo o que foi enviado."""

    def __init__(self, test, plano=None, filtro=None, sintese=None, provider="groq", model="openai/gpt-oss-120b"):
        self.enviados = []
        self.plano = plano
        self.filtro = filtro
        self.sintese = sintese
        self.provider = provider
        self.model = model
        Patch(test)(providers, "chat", self)

    def __call__(self, cfg, *, system, messages, **kw):
        self.enviados.append({"system": system, "messages": messages, **kw})
        user = messages[-1]["content"]
        if "quebrar a PERGUNTA" in system:
            out = self.plano(user) if callable(self.plano) else self.plano
        elif "copiar até" in system:
            out = self.filtro(user)
        else:
            out = self.sintese(user)
        texto = out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)
        return ChatResult(text=texto, model=self.model, provider=self.provider,
                          usage={"input_tokens": 10, "output_tokens": 5})


def filtro_padrao(user):
    if "fastapi.tiangolo.com" in user or "extra.com" in user:
        return {"relevante": True, "trechos": ["O FastAPI 0.168 foi lançado em novembro de 2026",
                                               "Trecho inventado que não está na página de jeito nenhum"]}
    if "blog.org" in user:
        return {"relevante": True, "trechos": ["o FastAPI exige Python 3.11 ou mais novo"]}
    return {"relevante": False, "trechos": []}


def sintese_padrao(user):
    ids = sorted(set(__import__("re").findall(r"\[(S\d+)\]", user)))
    return {"achados": [{"texto": "Fato com fonte.", "fontes": ids[:1]},
                        {"texto": "Fato inventado.", "fontes": ["S99"]}],
            "lacunas": [], "contradicoes": []}


class TestPapeis(unittest.TestCase):
    def test_executor(self):
        d = papeis.decidir_executor
        self.assertEqual(d("qual a versão do fastapi?", "versão atual do FastAPI")[0], "auxiliar")
        self.assertEqual(d("pesquisa você mesmo a versão do fastapi", "versão do FastAPI")[0], "forte")
        self.assertEqual(d("vc mesmo pesquisa isso", "x")[0], "forte")
        self.assertEqual(d("oi", "Taxa de juros do Tesouro Direto")[0], "forte")
        self.assertEqual(d("devo assinar esse contrato?", "cláusula de multa")[0], "forte")
        self.assertEqual(d("oi", "dosagem de remédio para dor")[0], "forte")
        ex, motivo = d("oi", "framework web", "forte")
        self.assertEqual(ex, "forte")
        self.assertIn("orquestrador", motivo)

    def test_cadeia(self):
        cfg = cfg_base()
        self.assertEqual(papeis.cadeia(cfg, "auxiliar", "gemini")[:2], (["groq", "gemini"], "rapido"))
        self.assertEqual(papeis.cadeia(cfg, "forte", "gemini")[:2], (["gemini"], "especialista"))
        chain, role, obs = papeis.cadeia(cfg_base(groq_api_key=""), "auxiliar", "gemini")
        self.assertEqual((chain, role), (["gemini"], "rapido"))
        self.assertIn("sem modelo gratuito", obs)
        self.assertEqual(papeis.cadeia(cfg_base(groq_api_key="", gemini_api_key=""), "forte", "gemini")[0], [])


class TestHyperResearch(unittest.TestCase):
    def rodar(self, cfg=None, pergunta="Qual a versão mais nova do FastAPI e o que ela exige?", modo="rapido",
              buscador=None, mensagem="", **k):
        self.progresso = []
        paginas = {"https://fastapi.tiangolo.com/release": {"titulo": "Release notes", "texto": PAGINA_A},
                   "https://blog.org/fastapi": {"titulo": "Blog", "texto": PAGINA_B},
                   "https://lixo.net/": {"titulo": "Nada", "texto": "irrelevante " * 40}}
        self.lidas = []

        def ler(urls):
            self.lidas.append(list(urls))
            out = {u: {"url": u, **paginas[u]} for u in urls if u in paginas}
            out.update({u: {"url": u, "titulo": "Extra", "texto": PAGINA_A} for u in urls if "extra.com" in u})
            return out

        self.buscador = buscador or FakeBuscador({"*": [res("https://fastapi.tiangolo.com/release", "Release"),
                                                        res("https://blog.org/fastapi", "Blog"),
                                                        res("https://lixo.net/", "Lixo")]})
        return hyper.pesquisar(cfg or cfg_base(), pergunta, modo=modo, mensagem_usuario=mensagem,
                               provider_forte="gemini", on_progress=self.progresso.append,
                               buscador=self.buscador, ler_varias=ler, **k)

    def test_rapido_com_travas(self):
        ia = FakeIA(self, plano={"subperguntas": [{"pergunta": "Qual a versão mais nova?", "consultas": ["fastapi release"]},
                                                  {"pergunta": "Que Python exige?", "consultas": ["fastapi python versão"]}]},
                    filtro=filtro_padrao, sintese=sintese_padrao)
        rel = self.rodar()
        self.assertEqual((rel.modo, rel.executor, rel.rodadas), ("rapido", "auxiliar", 1))
        # 22/12/2026: a pergunta como veio também vai ao buscador, junto da primeira subpergunta
        self.assertEqual(self.buscador.consultas, ["fastapi release", "Qual a versão mais nova do FastAPI e o que ela exige?",
                                                   "fastapi python versão"])
        self.assertTrue(all(len(lote) <= 8 for lote in self.lidas))
        # trava 1: trecho inventado foi recusado; trava 2: achado com fonte inexistente saiu
        self.assertGreaterEqual(rel.trechos_recusados, 1)
        self.assertGreaterEqual(rel.sem_fonte, 1)
        md = rel.markdown()
        self.assertIn("Fato com fonte. [S", md)
        self.assertNotIn("Fato inventado", md)
        self.assertIn("https://fastapi.tiangolo.com/release", md)
        self.assertNotIn("lixo.net", md)  # página irrelevante não vira fonte
        self.assertEqual(rel.modelos, ["groq/openai/gpt-oss-120b"])
        self.assertTrue(any("buscando" in p for p in self.progresso))
        # privacidade: tudo como nível público, papel rápido, cadeia groq -> modelo forte
        for env in ia.enviados:
            self.assertEqual(env["nivel"], NIVEL_PUBLICO)
            self.assertEqual((env["chain"], env["role"]), (["groq", "gemini"], "rapido"))
            self.assertNotIn("tools", env)
        self.assertEqual(rel.usage["input_tokens"], 10 * len(ia.enviados))

    def test_teto_de_chamadas_ao_modelo(self):
        # Fase 2: orçamento da pesquisa. Com teto 2, o plano e um filtro gastam tudo; o resto não chama o modelo.
        ia = FakeIA(self, plano={"subperguntas": [{"pergunta": "Qual a versão mais nova?", "consultas": ["fastapi release"]},
                                                  {"pergunta": "Que Python exige?", "consultas": ["fastapi python versão"]}]},
                    filtro=filtro_padrao, sintese=sintese_padrao)
        rel = self.rodar(cfg=cfg_base(pesquisa_max_chamadas=2))
        self.assertEqual(len(ia.enviados), 2)
        self.assertEqual((rel.chamadas, rel.meta()["chamadas"]), (2, 2))
        self.assertTrue(any("limite de 2 chamadas" in a for a in rel.avisos))
        self.assertEqual(hyper._max_chamadas(cfg_base(), hyper.MODOS["profundo"]), 150)
        self.assertEqual(hyper._max_chamadas(cfg_base(), hyper.MODOS["rapido"]), 40)

    def test_pergunta_limpa_e_mensagem_do_usuario_nao_sai(self):
        ia = FakeIA(self, plano={"subperguntas": [{"pergunta": "versão do fastapi", "consultas": ["fastapi"]}]},
                    filtro=filtro_padrao, sintese=sintese_padrao)
        self.rodar(pergunta="versão do FastAPI para fulano@exemplo.com em C:\\Users\\SEU_USUARIO\\proj",
                   mensagem="Minha nota secreta do Vault: projeto X vale 9")
        tudo = json.dumps([e["messages"] for e in ia.enviados], ensure_ascii=False)
        for proibido in ("fulano@", "Users", "nota secreta", "projeto X"):
            self.assertNotIn(proibido, tudo)

    def test_rapido_magro_ganha_uma_rodada_extra(self):
        # No PC do Lucas (21/12) a pesquisa rápida às vezes volta com 1 busca e uma subpergunta sem achado.
        def sintese(user):
            ids = sorted(set(__import__("re").findall(r"\[(S\d+)\]", user)))
            return {"achados": [], "lacunas": ["temperatura máxima de hoje"], "contradicoes": []} if not ids else \
                {"achados": [{"texto": "Algo.", "fontes": ids[:1]}], "lacunas": [], "contradicoes": []}
        FakeIA(self, plano={"subperguntas": [{"pergunta": "tempo em Cuiabá", "consultas": ["tempo cuiaba"]}]},
               filtro=lambda user: {"trechos": []}, sintese=sintese)
        rel = self.rodar()
        self.assertEqual(rel.rodadas, 2)  # 1 + 1 extra, só porque voltou sem achado
        pergunta = "Qual a versão mais nova do FastAPI e o que ela exige?"
        self.assertEqual(self.buscador.consultas, ["tempo cuiaba", pergunta, "tempo em Cuiabá"])  # de novo pela subpergunta

    def test_profundo_rodadas_extras_para_lacunas(self):
        chamadas = {"sintese": 0}

        def sintese(user):
            chamadas["sintese"] += 1
            ids = sorted(set(__import__("re").findall(r"\[(S\d+)\]", user)))
            return {"achados": [{"texto": "Algo.", "fontes": ids[:1]}] if ids else [],
                    "lacunas": [f"data exata do lançamento {chamadas['sintese']}"], "contradicoes": []}

        FakeIA(self, plano={"subperguntas": [{"pergunta": f"sub {i}", "consultas": [f"q{i}a", f"q{i}b"]}
                                             for i in range(3)]},
               filtro=filtro_padrao, sintese=sintese)

        class BuscadorNovo(FakeBuscador):  # cada consulta acha uma página nova
            def buscar(self, q, n=8):
                super().buscar(q, n)
                return [res(f"https://extra.com/{len(self.consultas)}", "Extra")]
        rel = self.rodar(modo="profundo", buscador=BuscadorNovo())
        self.assertEqual(rel.rodadas, 3)  # 1 + 2 extras (máximo)
        self.assertIn("data exata do lançamento 1", self.buscador.consultas)
        self.assertEqual(len(self.buscador.consultas), len(set(self.buscador.consultas)))  # nada repetido
        self.assertTrue(rel.precisa_forte)
        self.assertIn("## Lacunas", rel.markdown())
        texto = hyper.resultado_para_modelo(rel, pode_repetir_forte=True)
        self.assertIn('executor "forte"', texto)
        self.assertIn("<pesquisa>", texto)
        self.assertNotIn('executor "forte"', hyper.resultado_para_modelo(rel, pode_repetir_forte=False))

    def test_contradicoes_listadas_sem_resolver(self):
        FakeIA(self, plano={"subperguntas": [{"pergunta": "versão", "consultas": ["fastapi"]}]},
               filtro=filtro_padrao,
               sintese=lambda u: {"achados": [{"texto": "A.", "fontes": ["S1"]}], "lacunas": [],
                                  "contradicoes": [{"tema": "data de lançamento", "fontes": ["S1", "S2"]},
                                                   {"tema": "sem duas fontes", "fontes": ["S1"]}]})
        rel = self.rodar()
        self.assertEqual([c["tema"] for c in rel.contradicoes], ["data de lançamento"])
        self.assertIn("quem decide é o orquestrador", rel.markdown())
        self.assertTrue(rel.precisa_forte)

    def test_plano_quebrado_pesquisa_a_pergunta_inteira(self):
        FakeIA(self, plano="não sei fazer JSON", filtro=filtro_padrao, sintese=sintese_padrao)
        rel = self.rodar(pergunta="versão do fastapi")
        self.assertEqual([s.pergunta for s in rel.subs], ["versão do fastapi"])
        self.assertTrue(any("plano" in a for a in rel.avisos))

    def test_executor_forte_quando_o_usuario_pede(self):
        ia = FakeIA(self, plano={"subperguntas": [{"pergunta": "v", "consultas": ["fastapi"]}]},
                    filtro=filtro_padrao, sintese=sintese_padrao, provider="gemini", model="gemini-3.8-flash")
        rel = self.rodar(mensagem="pesquisa você mesmo a versão do fastapi")
        self.assertEqual(rel.executor, "forte")
        self.assertTrue(all(e["chain"] == ["gemini"] and e["role"] == "especialista" for e in ia.enviados))
        self.assertFalse(rel.precisa_forte)

    def test_searxng_fora_do_ar(self):
        FakeIA(self, plano={"subperguntas": [{"pergunta": "v", "consultas": ["fastapi"]}]},
               filtro=filtro_padrao, sintese=sintese_padrao)
        with self.assertRaises(hyper.PesquisaErro) as e:
            self.rodar(buscador=FakeBuscador(erro=busca.BuscaErro("fora", "searxng_offline")))
        self.assertEqual(e.exception.code, "searxng_offline")

    def test_limite_mensal_interrompe(self):
        def estoura(cfg, **kw):
            raise ProviderError("Limite mensal atingido.", status=400, code="limite_mensal", retryable=False)
        Patch(self)(providers, "chat", estoura)
        with self.assertRaises(hyper.PesquisaErro):
            self.rodar()

    def test_prazo_estourado_entrega_o_que_tem(self):
        FakeIA(self, plano={"subperguntas": [{"pergunta": "v", "consultas": ["a", "b"]}]},
               filtro=filtro_padrao, sintese=sintese_padrao)
        t = [0.0]

        def relogio():
            t[0] += 50  # cada consulta "gasta" 50 s
            return t[0]
        rel = self.rodar(relogio=relogio)
        self.assertTrue(any("Prazo" in a for a in rel.avisos))

    def test_ids_continuam_entre_pesquisas(self):
        FakeIA(self, plano={"subperguntas": [{"pergunta": "v", "consultas": ["fastapi"]}]},
               filtro=filtro_padrao, sintese=sintese_padrao)
        rel = self.rodar(primeiro_id=5)
        self.assertTrue(all(int(f.id[1:]) >= 5 for f in rel.fontes.values()))


class TestRoteadorPesquisa(unittest.TestCase):
    def test_dica(self):
        self.assertIsNone(roteador.pesquisa("anota essa ideia de app"))
        self.assertEqual(roteador.pesquisa("pesquisa o preço atual do iPhone"), "rapido")
        self.assertEqual(roteador.pesquisa("faz uma pesquisa a fundo sobre LanceDB"), "profundo")


class TestFerramentaNoChat(unittest.TestCase):
    def setUp(self):
        self.vp = str(Path(tempfile.mkdtemp(prefix="pegasus_hr_vault_")) / "Vault")
        vault.ensure_vault(self.vp)
        chat_store.init()
        self.p = Patch(self)

    def fake_chat(self, respostas):
        enviados = []

        def chat(cfg, **kw):
            enviados.append(kw)
            r = respostas.pop(0)
            return ChatResult(text=r.get("text", ""), model="gemini-3.8-flash", provider="gemini",
                              tool_calls=r.get("tool_calls", []), usage={"input_tokens": 100, "output_tokens": 20})
        self.p(providers, "chat", chat)
        return enviados

    def relatorio(self):
        rel = hyper.Relatorio("versão do fastapi", "rapido", "auxiliar", "busca de fatos")
        sub = hyper.Sub("versão", ["fastapi"])
        sub.achados = [{"texto": "0.168 saiu em novembro.", "fontes": ["S1"]}]
        rel.subs = [sub]
        rel.fontes = {"https://fastapi.tiangolo.com/r": hyper.Fonte("S1", "https://fastapi.tiangolo.com/r", "Release")}
        rel.usage = {"input_tokens": 50, "output_tokens": 10}
        return rel

    def test_pesquisa_vira_ferramenta_e_fontes_web(self):
        self.p(brain, "pesquisa_ativa_para", lambda cfg: True)
        pedidos = []

        def pesquisar(cfg, pergunta, **kw):
            pedidos.append((pergunta, kw))
            kw["on_progress"]("Pesquisa: buscando")
            return self.relatorio()
        self.p(hyper, "pesquisar", pesquisar)
        enviados = self.fake_chat([
            {"tool_calls": [{"id": "t1", "name": "pesquisar_web",
                             "input": {"pergunta": "versão atual do FastAPI", "modo": "rapido"}}]},
            {"text": "A versão 0.168 saiu em novembro [S1]."},
        ])
        eventos = []
        # caminho em que o próprio modelo chama a ferramenta (a pesquisa antecipada tem testes próprios)
        out = brain.handle_chat(cfg_base(obsidian_vault_path=self.vp, pesquisa_antecipada="desligado"),
                                {"message": "pesquisa a versão atual do fastapi"}, on_event=eventos.append)
        self.assertIn("pesquisar_web", [t["name"] for t in enviados[0]["tools"]])
        self.assertIn("Pesquisa na web", enviados[0]["system"])
        self.assertIn("Dica do roteador", enviados[0]["system"])
        pergunta, kw = pedidos[0]
        self.assertEqual((pergunta, kw["modo"], kw["provider_forte"]), ("versão atual do FastAPI", "rapido", "gemini"))
        self.assertEqual(kw["mensagem_usuario"], "pesquisa a versão atual do fastapi")  # só para a regra local
        resultado = enviados[1]["messages"][-1]
        self.assertEqual((resultado["role"], resultado["tool_call_id"]), ("tool", "t1"))
        self.assertIn("<pesquisa>", resultado["content"])
        self.assertIn("[S1]", resultado["content"])
        self.assertIn({"type": "status", "text": "Pesquisa: buscando"}, eventos)
        web = [s for s in out["sources"] if s.get("tipo") == "web"]
        self.assertEqual(web, [{"id": "S1", "url": "https://fastapi.tiangolo.com/r", "title": "Release", "tipo": "web"}])
        meta = chat_store.get_messages(out["chat_id"])[-1]["meta"]
        self.assertEqual(meta["pesquisa"][0]["fontes"][0]["id"], "S1")
        self.assertEqual(out["usage"]["input_tokens"], 250)  # 2 rodadas do modelo + pesquisa

    def test_pesquisa_vazia_e_modelo_mudo_ainda_respondem(self):
        # O que aconteceu no PC do Lucas (20/12): 1 busca, 0 páginas, e o modelo não escreveu nada depois,
        # e a tela mostrava "Não consegui gerar uma resposta agora".
        self.p(brain, "pesquisa_ativa_para", lambda cfg: True)
        vazio = hyper.Relatorio("clima em Cuiabá hoje", "rapido", "auxiliar", "busca de fatos")
        vazio.buscas = 1
        vazio.avisos = ["O buscador não devolveu nenhum resultado (pode ter bloqueado a busca)."]
        self.p(hyper, "pesquisar", lambda cfg, pergunta, **kw: vazio)
        enviados = self.fake_chat([
            {"tool_calls": [{"id": "t1", "name": "pesquisar_web", "input": {"pergunta": "clima em Cuiabá hoje"}}]},
            {"text": ""},
            {"text": "Não consegui confirmar na web agora; em dezembro costuma fazer calor e chover em Cuiabá."},
        ])
        out = brain.handle_chat(cfg_base(obsidian_vault_path=self.vp), {"message": "pesquise o clima em Cuiabá hoje"})
        self.assertIn("não trouxe nenhuma página", enviados[1]["messages"][-1]["content"])
        self.assertIsNone(enviados[2]["tools"])  # a última chamada é sem ferramentas
        self.assertIn("Resultados das ferramentas", enviados[2]["messages"][-1]["content"])
        self.assertTrue(out["assistant_message"]["content"].startswith("Não consegui confirmar na web agora"))

    def test_sem_searxng_a_ferramenta_nao_aparece(self):
        self.p(brain, "pesquisa_ativa_para", lambda cfg: False)
        enviados = self.fake_chat([{"text": "Oi!"}])
        brain.handle_chat(cfg_base(obsidian_vault_path=self.vp), {"message": "pesquisa o preço do café"})
        self.assertNotIn("pesquisar_web", [t["name"] for t in enviados[0]["tools"]])
        self.assertNotIn("Dica do roteador", enviados[0]["system"])

    def test_falha_da_pesquisa_volta_como_erro_da_ferramenta(self):
        self.p(brain, "pesquisa_ativa_para", lambda cfg: True)

        def quebra(cfg, pergunta, **kw):
            raise hyper.PesquisaErro("O SearXNG não respondeu.", "searxng_offline")
        self.p(hyper, "pesquisar", quebra)
        enviados = self.fake_chat([
            {"tool_calls": [{"id": "t1", "name": "pesquisar_web", "input": {"pergunta": "x y z"}}]},
            {"text": "Não consegui pesquisar agora."},
        ])
        out = brain.handle_chat(cfg_base(obsidian_vault_path=self.vp), {"message": "pesquisa x"})
        tool_msg = enviados[1]["messages"][-1]
        self.assertTrue(tool_msg["is_error"])
        self.assertIn("SearXNG", tool_msg["content"])
        self.assertEqual(out["assistant_message"]["content"], "Não consegui pesquisar agora.")

    def test_no_maximo_duas_pesquisas_por_mensagem(self):
        self.p(brain, "pesquisa_ativa_para", lambda cfg: True)
        contagem = []
        self.p(hyper, "pesquisar", lambda cfg, pergunta, **kw: contagem.append(1) or self.relatorio())
        chamada = {"tool_calls": [{"id": "t", "name": "pesquisar_web", "input": {"pergunta": "abc"}}]}
        enviados = self.fake_chat([dict(chamada), dict(chamada), dict(chamada), {"text": "fim [S1]"}])
        brain.handle_chat(cfg_base(obsidian_vault_path=self.vp, pesquisa_antecipada="desligado"),
                          {"message": "pesquisa abc"})
        self.assertEqual(len(contagem), 2)
        self.assertIn("Limite de pesquisas", enviados[3]["messages"][-1]["content"])

    def test_entrada_invalida(self):
        self.p(brain, "pesquisa_ativa_para", lambda cfg: True)
        enviados = self.fake_chat([
            {"tool_calls": [{"id": "t1", "name": "pesquisar_web", "input": {"modo": "turbo"}}]},
            {"text": "ok"},
        ])
        brain.handle_chat(cfg_base(obsidian_vault_path=self.vp), {"message": "oi"})
        self.assertIn("Entrada inválida", enviados[1]["messages"][-1]["content"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
