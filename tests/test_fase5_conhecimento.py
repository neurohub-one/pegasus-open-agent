"""Fase 5: biblioteca de conhecimento — conceitos em duas camadas e regras do acervo. Sem chamadas de IA."""
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_f5_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import chat_store  # noqa: E402
import conhecimento as ac  # noqa: E402
import vault  # noqa: E402


def livro(**over):
    base = {
        "titulo": "Hábitos de Teste", "autor": "Autora Exemplo", "ano": "2018", "tipo": "livro", "base": "mista",
        "capitulos": [
            {"numero": 1, "titulo": "O poder dos pequenos ganhos", "descricao": "Melhorias de 1% se acumulam.",
             "paginas": "11-30", "conceitos": ["habito"], "palavras_chave": ["rotina", "pequenos ganhos"],
             "ideias": ["Sistemas importam mais que metas."], "sinais": ["Desiste quando não vê resultado rápido."],
             "perguntas": ["Que hábito pequeno você mantém sem esforço?"], "limites": ["Não vale para crises agudas."],
             "definicoes": [{"conceito": "habito", "definicao": "Comportamento repetido até ficar automático.",
                             "citacao": "Hábitos são os juros compostos do autoaperfeiçoamento.", "pagina": "16",
                             "posicao": "alinhada"}]},
            {"numero": 2, "titulo": "Identidade", "descricao": "Mudar quem você é, não só o que faz.",
             "conceitos": ["identidade"], "palavras_chave": ["identidade"]},
        ],
    }
    base.update(over)
    return base


def opiniao():
    return {"titulo": "Força de Vontade", "autor": "Outro Autor", "tipo": "livro", "base": "opiniao",
            "capitulos": [{"numero": 1, "titulo": "Querer é poder", "descricao": "Hábito é questão de disciplina.",
                           "conceitos": ["habito"], "palavras_chave": ["disciplina"],
                           "definicoes": [{"conceito": "habito", "definicao": "Fruto da disciplina diária.",
                                           "posicao": "diverge", "afastamento": "Ignora o ambiente."}]}]}


class Base(unittest.TestCase):
    def setUp(self):
        self.vp = str(Path(tempfile.mkdtemp(prefix="pegasus_f5v_")) / "Vault")
        vault.ensure_vault(self.vp)
        self.cfg = {"obsidian_vault_path": self.vp}
        chat_store.init()
        for r in ac.listar_rascunhos():
            ac.descartar_rascunho(r["id"])

    def aprovar(self, dados):
        r = ac.salvar_rascunho(dados)
        self.assertEqual(r["erros"], [])
        return ac.aprovar(self.cfg, r["id"])["fonte"]


class TestRegras(Base):
    def test_direitos_autorais(self):
        _, erros = ac.normalizar(livro(capitulos=[{"numero": 1, "titulo": "x", "descricao": "y",
                                                   "definicoes": [{"conceito": "habito", "definicao": "d",
                                                                   "citacao": "a" * 400, "pagina": "1"}]}]))
        self.assertTrue(any("citação" in e and "longo demais" in e for e in erros))
        _, erros = ac.normalizar(livro(capitulos=[{"numero": 1, "titulo": "x", "descricao": "y",
                                                   "definicoes": [{"conceito": "habito", "definicao": "d",
                                                                   "citacao": "curta"}]}]))
        self.assertTrue(any("sem página" in e for e in erros))
        defs = [{"conceito": f"c{i}", "definicao": "d", "citacao": "b" * 290, "pagina": str(i)} for i in range(6)]
        _, erros = ac.normalizar(livro(capitulos=[{"numero": 1, "titulo": "x", "descricao": "y", "definicoes": defs}]))
        self.assertTrue(any("não o texto do livro" in e for e in erros))

    def test_formato(self):
        _, erros = ac.normalizar({"titulo": "", "tipo": "revista", "base": "achismo", "capitulos": []})
        self.assertGreaterEqual(len(erros), 4)
        _, erros = ac.normalizar(livro(base="propria"))
        self.assertTrue(any("reflexão própria" in e for e in erros))
        _, erros = ac.normalizar(livro(capitulos=[{"numero": 1, "titulo": "x", "descricao": "y",
                                                   "definicoes": [{"conceito": "habito", "definicao": "d",
                                                                   "posicao": "diverge"}]}]))
        self.assertTrue(any("afastamento" in e for e in erros))

    def test_aprovar_recusa_com_erro_e_rascunho_fica_fora_do_vault(self):
        r = ac.salvar_rascunho({"titulo": "Sem capítulos", "autor": "X", "base": "opiniao"})
        self.assertTrue(r["erros"])
        self.assertFalse((Path(self.vp) / ac.PASTA).exists())
        with self.assertRaises(ac.AcervoErro):
            ac.aprovar(self.cfg, r["id"])

    def test_peso(self):
        self.assertEqual(ac.peso({"base": "cientifica", "situacao": "aprovada"}), 3.0)
        self.assertEqual(ac.peso({"base": "cientifica", "situacao": "rebaixada"}), 1.5)
        self.assertEqual(ac.peso({"base": "opiniao", "situacao": "retirada"}), 0.0)
        self.assertEqual(ac.peso({"base": "mista"}), 0.0)  # sem situação = rascunho


class TestAcervo(Base):
    def test_aprovar_gera_mapa_fichas_e_conceitos(self):
        s = self.aprovar(livro())
        d = Path(self.vp) / ac.PASTA / s
        mapa = json.loads((d / "mapa.json").read_text(encoding="utf-8"))
        self.assertEqual(mapa["livro"], "Hábitos de Teste")
        self.assertEqual(mapa["capitulos"][0]["ficha"], f"{ac.PASTA}/{s}/cap-01.md")
        ficha = (d / "cap-01.md").read_text(encoding="utf-8")
        self.assertIn("## Sinais observáveis no comportamento", ficha)
        self.assertIn("(p. 16)", ficha)
        self.assertTrue((Path(self.vp) / ac.PASTA / ac.PASTA_CONCEITOS / "habito.md").is_file())
        self.assertIn("habito", ac.lacunas(self.cfg)["sem_padrao"])
        with self.assertRaises(ac.AcervoErro):  # mesmo nome de novo
            self.aprovar(livro())

    def test_duas_camadas_e_lentes(self):
        s1 = self.aprovar(livro())
        s2 = self.aprovar(opiniao())
        ac.definir_padrao(self.cfg, "habito", "Ação que se repete com pouca decisão consciente.")
        self.assertEqual(ac.definicao_padrao(self.cfg, "habito"), "Ação que se repete com pouca decisão consciente.")
        padrao = ac.conceito(self.cfg, "hábito")
        self.assertEqual(padrao["autores"], [])
        self.assertEqual(padrao["outros_angulos"], 2)
        comp = ac.conceito(self.cfg, "habito", "comparar")
        self.assertEqual([d["fonte"] for d in comp["autores"]], [s1, s2])  # mista (2) antes de opinião (1)
        self.assertTrue(comp["conflito"])
        self.assertEqual(comp["lados"], {"diverge": [s2], "alinha": [s1]})
        so = ac.conceito(self.cfg, "habito", f"fonte:{s2}")
        self.assertEqual([d["fonte"] for d in so["autores"]], [s2])
        self.assertEqual([c["conceito"] for c in ac.conflitos(self.cfg)], ["habito"])
        with self.assertRaises(ac.AcervoErro):
            ac.conceito(self.cfg, "habito", "qualquer")

    def test_reflexao_propria_separada(self):
        self.aprovar(livro())
        self.aprovar({"titulo": "Minhas conclusões sobre hábitos", "tipo": "reflexao-propria",
                      "capitulos": [{"numero": 1, "titulo": "O que vi em mim", "descricao": "Rotina de manhã funciona.",
                                     "conceitos": ["habito", "rotina-matinal"],
                                     "definicoes": [{"conceito": "habito", "definicao": "Para mim, é ambiente.",
                                                     "posicao": "amplia"}]}]})
        comp = ac.conceito(self.cfg, "habito", "comparar")
        self.assertEqual(len(comp["autores"]), 1)
        self.assertEqual(len(comp["proprias"]), 1)
        # Reflexão própria não conta como fonte de autor para tapar lacuna.
        self.assertIn("rotina-matinal", ac.lacunas(self.cfg)["sem_fonte"])

    def test_sugestoes_de_busca_para_as_lacunas(self):
        self.assertEqual(ac.sugestoes_de_busca(self.cfg), [])
        self.aprovar(opiniao())
        self.aprovar({"titulo": "Minhas manhãs", "tipo": "reflexao-propria",
                      "capitulos": [{"numero": 1, "titulo": "O que vi", "descricao": "Manhã boa.",
                                     "conceitos": ["rotina-matinal"]}]})
        vault.create_note(self.vp, "01-Inbox", "Manhãs", "Quero uma rotina matinal mais leve.")
        sug = ac.sugestoes_de_busca(self.cfg)
        self.assertEqual([x["conceito"] for x in sug], ["rotina-matinal", "habito"])  # o mais citado primeiro
        self.assertEqual(sug[0]["motivo"], "sem_fonte")
        self.assertEqual(sug[0]["mencoes"], 1)
        self.assertEqual(sug[1]["motivo"], "so_opiniao")
        self.assertIn("estudos revisados", sug[1]["pesquisa"])
        self.assertIn("rotina matinal", sug[0]["o_que_buscar"])

    def test_retirar_mostra_impacto_e_sai_das_respostas(self):
        s1 = self.aprovar(livro())
        s2 = self.aprovar(opiniao())
        vault.create_note(self.vp, "01-Inbox", "Ideia", f"Ver [[{ac.PASTA}/{s2}/cap-01]].")
        with self.assertRaises(ac.AcervoErro):
            ac.mudar_situacao(self.cfg, s2, "retirada")  # sem motivo
        info = ac.mudar_situacao(self.cfg, s2, "retirada", "superado por estudo novo")
        self.assertEqual(info["fichas"], [f"{ac.PASTA}/{s2}/cap-01.md"])
        self.assertEqual(len(info["notas"]), 1)
        self.assertEqual(info["conceitos_sem_fonte"], [])  # o livro 1 ainda cobre "habito"
        self.assertEqual(ac.ler_mapa(self.cfg, s2)["peso"], 0.0)
        self.assertFalse(ac.conceito(self.cfg, "habito", "comparar")["conflito"])
        self.assertTrue(all(a["fonte"] != s2 for a in ac.buscar(self.cfg, "disciplina e hábito")))
        # Retirar a última fonte de um conceito avisa.
        self.assertEqual(ac.impacto(self.cfg, s1)["conceitos_sem_fonte"], ["habito", "identidade"])
        # Ficha preservada ao mudar situação; reativar volta ao normal.
        ac.mudar_situacao(self.cfg, s2, "aprovada")
        self.assertTrue(ac.conceito(self.cfg, "habito", "comparar")["conflito"])
        ficha = (Path(self.vp) / ac.PASTA / s1 / "cap-01.md").read_text(encoding="utf-8")
        ac.mudar_situacao(self.cfg, s1, "rebaixada", "base fraca")
        self.assertEqual((Path(self.vp) / ac.PASTA / s1 / "cap-01.md").read_text(encoding="utf-8"), ficha)
        self.assertEqual(ac.ler_mapa(self.cfg, s1)["peso"], 1.0)

    def test_revisar_substitui_e_mantem_situacao(self):
        s = self.aprovar(livro())
        ac.mudar_situacao(self.cfg, s, "rebaixada", "base fraca")
        r = ac.revisar(self.cfg, s)
        dados = r["fonte"]
        dados["capitulos"] = dados["capitulos"][:1]
        r = ac.salvar_rascunho(dados, r["id"])
        self.assertEqual(r["revisa"], s)
        ac.aprovar(self.cfg, r["id"])
        self.assertFalse((Path(self.vp) / ac.PASTA / s / "cap-02.md").exists())
        self.assertEqual(ac.ler_mapa(self.cfg, s)["situacao"], "rebaixada")

    def test_busca_pelo_mapa_com_peso(self):
        s1 = self.aprovar(livro())
        s2 = self.aprovar(opiniao())
        achados = ac.buscar(self.cfg, "como criar um hábito de rotina?")
        self.assertEqual(achados[0]["fonte"], s1)
        self.assertEqual(achados[0]["capitulo"], 1)
        self.assertEqual(achados[0]["paginas"], "11-30")
        self.assertIn(s2, [a["fonte"] for a in achados])
        self.assertEqual(ac.buscar(self.cfg, "receita de bolo"), [])
        self.assertIn("Sistemas importam", ac.ler_ficha(self.cfg, achados[0]["ficha"]))
        with self.assertRaises(ac.AcervoErro):
            ac.ler_ficha(self.cfg, "01-Inbox/x.md")
        with self.assertRaises((ac.AcervoErro, FileNotFoundError)):
            ac.ler_ficha(self.cfg, f"{ac.PASTA}/../01-Inbox/x.md")

    def test_medir_uso(self):
        s = self.aprovar(livro())
        ac.registrar_uso([f"{ac.PASTA}/{s}/cap-01.md", f"{ac.PASTA}/{s}/cap-01.md"])
        u = ac.uso(self.cfg)
        self.assertEqual(u["usadas"][0]["vezes"], 2)
        self.assertEqual(u["nunca_usadas"], [f"{ac.PASTA}/{s}/cap-02.md"])
        res = ac.resumo(self.cfg)
        self.assertEqual(res["fontes"][0]["capitulos"], 2)


class TestPerguntarAoAcervo(Base):
    def test_fichas_no_contexto_com_livro_e_pagina(self):
        import brain
        import contexto
        from providers import claude
        from providers.base import ChatResult
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from test_providers import CLAUDE_KEY, Patch

        s1 = self.aprovar(livro())
        cfg = {**self.cfg, "busca_semantica": False}
        ctx = contexto.montar(cfg, "o que meus livros dizem sobre criar um hábito?", "rapido")
        self.assertIn("<biblioteca>", ctx.texto)
        fichas = [p for p in ctx.pecas if p.tipo == "ficha"]
        self.assertEqual(fichas[0].origem, f"{ac.PASTA}/{s1}/cap-01.md")
        self.assertEqual(fichas[0].titulo, "Hábitos de Teste, cap. 1, p. 11-30")
        self.assertEqual(ctx.citadas(f"Sistemas importam [{fichas[0].id}]")[0]["tipo"], "ficha")
        # Pergunta sem relação: a biblioteca fica de fora.
        self.assertNotIn("<biblioteca>", contexto.montar(cfg, "qual o clima hoje", "rapido").texto)

        import config
        full = {**config.load_config(), **cfg, "anthropic_api_key": CLAUDE_KEY, "gemini_api_key": "", "groq_api_key": "",
                "chat_provedor": "auto", "conferente": "desligado", "pesquisa": "desligado", "maos_pastas": "",
                "limite_mensal_usd": "0"}
        visto = {}

        def fake(cfg, system, messages, **kw):
            visto["system"] = system
            fid = re.search(r'<fonte id="(N\d+)" tipo="ficha"', system).group(1)
            return ChatResult(text=f"Segundo Hábitos de Teste, p. 16 [{fid}].", model="claude-opus-5-5",
                              provider="claude")
        Patch(self)(claude, "chat", fake)
        out = brain.handle_chat(full, {"message": "o que meus livros dizem sobre hábito e rotina?"})
        fontes = chat_store.get_messages(out["chat_id"])[-1]["meta"]["sources"]
        self.assertEqual([f["tipo"] for f in fontes], ["ficha"])
        self.assertIn("## Biblioteca", visto["system"])
        self.assertEqual(ac.uso(self.cfg)["usadas"][0]["ficha"], f"{ac.PASTA}/{s1}/cap-01.md")


class TestMapaRevisaoAplicar(Base):
    def test_grafo(self):
        s1 = self.aprovar(livro())
        s2 = self.aprovar(opiniao())
        vault.create_note(self.vp, "01-Inbox", "Rotina de manhã", "Quero criar o hábito de correr.")
        g = ac.grafo(self.cfg)
        ids = {n["id"]: n for n in g["nos"]}
        self.assertEqual(ids["conceito:habito"]["conflito"], True)
        self.assertIn(f"fonte:{s1}", ids)
        tipos = {(l["de"], l["para"], l["tipo"]) for l in g["ligacoes"]}
        self.assertIn((f"fonte:{s2}", "conceito:habito", "define"), tipos)
        nota = next(n for n in g["nos"] if n["tipo"] == "nota")
        self.assertIn((nota["id"], "conceito:habito", "cita"), tipos)
        diverge = [l for l in g["ligacoes"] if l["tipo"] == "define" and l["de"] == f"fonte:{s2}"]
        self.assertEqual(diverge[0]["posicao"], "diverge")
        ac.mudar_situacao(self.cfg, s2, "retirada", "teste")
        self.assertNotIn(f"fonte:{s2}", {n["id"] for n in ac.grafo(self.cfg)["nos"]})

    def test_revisao_espacada(self):
        import chat_store
        conn = chat_store._connect()
        conn.executescript(ac.SCHEMA_REVISAO)
        conn.execute("DELETE FROM revisao_acervo")
        conn.commit()
        conn.close()
        s = self.aprovar(livro())
        cs = ac.cartoes(self.cfg, hoje="2026-01-01")
        self.assertEqual(len(cs), 2)
        c1 = next(c for c in cs if c["capitulo"] == 1)
        self.assertEqual(c1["pergunta"], "Que hábito pequeno você mantém sem esforço?")
        self.assertEqual(c1["paginas"], "11-30")
        r = ac.registrar_revisao(self.cfg, c1["ficha"], True, hoje="2026-01-01")
        self.assertEqual((r["intervalo"], r["proxima"]), (1, "2026-01-02"))
        self.assertEqual(len(ac.cartoes(self.cfg, hoje="2026-01-01")), 1)  # a revisada saiu de hoje
        r = ac.registrar_revisao(self.cfg, c1["ficha"], True, hoje="2026-01-02")
        self.assertEqual((r["intervalo"], r["proxima"]), (2, "2026-01-04"))
        r = ac.registrar_revisao(self.cfg, c1["ficha"], False, hoje="2026-01-04")
        self.assertEqual((r["intervalo"], r["erros"]), (1, 1))
        self.assertEqual(len(ac.cartoes(self.cfg, fonte=s, hoje="2026-01-05")), 2)
        with self.assertRaises(ac.AcervoErro):
            ac.registrar_revisao(self.cfg, "01-Inbox/x.md", True)

    def test_aplicar_a_uma_ideia(self):
        s = self.aprovar(livro())
        rel = vault.create_note(self.vp, "01-Inbox", "App de rotina", "Um app para criar hábito de leitura.")
        pedidos = []

        def chamar(cfg, sistema, pedido):
            pedidos.append(pedido)
            return "## O que os livros dizem que se aplica\nSistemas importam mais que metas [F1]."
        r = ac.aplicar(self.cfg, rel, chamar=chamar)
        self.assertIn('<ficha id="F1"', pedidos[0])
        self.assertIn("App de rotina", pedidos[0])
        self.assertEqual(r["fontes"][0]["ficha"], f"{ac.PASTA}/{s}/cap-01.md")
        self.assertEqual(ac.uso(self.cfg)["usadas"][0]["ficha"], f"{ac.PASTA}/{s}/cap-01.md")
        antes = vault.read_note(self.vp, rel)["frontmatter"]
        ac.salvar_aplicacao(self.cfg, rel, r["texto"], r["fontes"])
        depois = vault.read_note(self.vp, rel)
        self.assertEqual(depois["frontmatter"], antes)  # placar e frontmatter intactos
        self.assertIn("## Pela ótica da biblioteca (Hábitos de Teste)", depois["content"])
        self.assertIn(f"[[{ac.PASTA}/{s}/cap-01|Hábitos de Teste, cap. 1, p. 11-30]]", depois["content"])
        # Livro escolhido que não bate por palavra: usa os primeiros capítulos dele.
        rel2 = vault.create_note(self.vp, "01-Inbox", "Viagem", "Planejar a viagem de férias.")
        r2 = ac.aplicar(self.cfg, rel2, fonte=s, chamar=lambda *a: "Nada se aplica.")
        self.assertEqual(len(r2["consultadas"]), 2)
        with self.assertRaises(ac.AcervoErro):
            ac.aplicar(self.cfg, rel2, chamar=lambda *a: "x")


class TestApi(Base):
    def test_fluxo_pela_api(self):
        import threading
        import urllib.error
        import urllib.request

        import config
        import server
        saved = config.load_config
        config.load_config = lambda: {**saved(), "obsidian_vault_path": self.vp}
        self.addCleanup(setattr, config, "load_config", saved)
        httpd = server.create_server(port=0)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)

        def req(method, path, body=None):
            data = json.dumps(body).encode() if body is not None else None
            r = urllib.request.Request(f"http://127.0.0.1:{httpd.server_address[1]}{path}", data=data, method=method,
                                       headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(r, timeout=10) as resp:
                    return resp.status, json.loads(resp.read())
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read())

        s, d = req("POST", "/api/conhecimento/rascunhos", livro())
        self.assertEqual(s, 201)
        rid = d["rascunho"]["id"]
        s, d = req("POST", f"/api/conhecimento/rascunhos/{rid}/aprovar", {})
        self.assertEqual(s, 200)
        fonte = d["fonte"]
        s, d = req("GET", "/api/conhecimento")
        self.assertEqual([f["slug"] for f in d["fontes"]], [fonte])
        s, d = req("PUT", "/api/conhecimento/conceito", {"nome": "habito", "definicao": "Ação repetida."})
        self.assertEqual(s, 200)
        s, d = req("GET", "/api/conhecimento/conceito?nome=habito&lente=comparar")
        self.assertEqual((d["padrao"], len(d["autores"])), ("Ação repetida.", 1))
        s, d = req("POST", f"/api/conhecimento/fontes/{fonte}/situacao", {"situacao": "retirada"})
        self.assertEqual(s, 400)  # sem motivo
        s, d = req("GET", "/api/conhecimento/rascunhos/ZZ..x")
        self.assertEqual(s, 400)
        s, d = req("GET", "/api/conhecimento/fontes/nao-existe")
        self.assertEqual(s, 404)


if __name__ == "__main__":
    unittest.main()
