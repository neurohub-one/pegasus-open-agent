"""Pesquisa de pessoas e perfis públicos (22/12/2026: "pesquisa o nome de alguém e não puxa nem o LinkedIn").

Tudo com dublês: sem buscador, sem páginas reais, sem chaves e sem chamadas de IA.
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_pessoas_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import brain  # noqa: E402
import providers  # noqa: E402
import roteador  # noqa: E402
from research import hyper, papeis, perfis  # noqa: E402
from test_pesquisa_hyper import FakeBuscador, FakeIA, cfg_base  # noqa: E402
from test_providers import Patch  # noqa: E402

NOME = "Maria Exemplo Silva"


def r(url, titulo, trecho=""):
    return {"url": url, "titulo": titulo, "trecho": trecho, "buscador": "ddgs"}


RESULTADOS = [
    r("https://br.linkedin.com/in/maria-exemplo-silva", "Maria Exemplo Silva - Engenheira de dados - Empresa X | LinkedIn",
      "Engenheira de dados na Empresa X. Formada pela Universidade Y. Contato: maria@exemplo.com"),
    r("https://www.instagram.com/mariaexemplosilva/", "Maria Silva (@mariaexemplosilva) • Instagram",
      "1.234 seguidores. Maria Exemplo Silva, dados e café."),
    r("https://www.linkedin.com/in/joao-outro", "João Outro - Vendedor | LinkedIn", "Sem relação com o nome."),
    r("https://github.com/mariaexemplo", "mariaexemplo (Maria Exemplo Silva) · GitHub", "12 repositórios."),
    r("https://empresax.com.br/equipe", "Equipe - Empresa X", "Conheça a equipe."),
]

PAGINA_EQUIPE = ("Maria Exemplo Silva lidera a área de dados da Empresa X desde 2023. "
                 "Telefone (65) 99999-1234 e CPF 123.456.789-00 não deveriam sair daqui. ") * 3


class TestPerfisFuncoes(unittest.TestCase):
    def test_parece_nome_e_nome_da_pergunta(self):
        self.assertTrue(perfis.parece_nome("Maria Silva"))
        self.assertTrue(perfis.parece_nome("João da Costa Neto"))
        self.assertFalse(perfis.parece_nome("qual a versão do fastapi"))
        self.assertFalse(perfis.parece_nome("Maria"))
        self.assertFalse(perfis.parece_nome("Python 3.13 Lançamento"))
        self.assertEqual(perfis.nome_da_pergunta("Quem é Maria Silva?"), "Maria Silva")
        self.assertEqual(perfis.nome_da_pergunta("pesquise sobre o LinkedIn de Ana Lima"), "Ana Lima")
        self.assertEqual(perfis.nome_da_pergunta("perfil público da Ana Lima"), "Ana Lima")

    def test_limpar_contato(self):
        t = perfis.limpar_contato("Fale com ana@x.com ou (65) 99999-1234, CPF 123.456.789-00; em 2024 ganhou")
        for proibido in ("ana@x.com", "99999", "123.456"):
            self.assertNotIn(proibido, t)
        self.assertIn("2024", t)  # ano não é contato

    def test_perfis_filtra_homonimo_e_ordena(self):
        achados = perfis.perfis(NOME, RESULTADOS)
        self.assertEqual([p["rede"] for p in achados], ["LinkedIn", "Instagram", "GitHub"])
        self.assertFalse(any("joao-outro" in p["url"] for p in achados))  # outro nome não entra
        self.assertNotIn("maria@exemplo.com", json.dumps(achados))
        self.assertEqual(perfis.rede("https://pt.linkedin.com/in/x"), "LinkedIn")
        self.assertIsNone(perfis.rede("https://notlinkedin.com/x"))

    def test_limite_por_rede(self):
        muitos = [r(f"https://www.linkedin.com/in/maria-exemplo-silva-{i}", f"Maria Exemplo Silva {i} | LinkedIn")
                  for i in range(6)]
        self.assertEqual(len(perfis.perfis(NOME, muitos)), perfis.MAX_POR_REDE)


class TestPesquisaDePessoa(unittest.TestCase):
    def rodar(self, pergunta=NOME, tipo="pessoa"):
        self.lidas = []

        def ler(urls):
            self.lidas.append(list(urls))
            return {u: {"url": u, "titulo": "Equipe", "texto": PAGINA_EQUIPE} for u in urls if "empresax" in u}

        self.buscador = FakeBuscador({"*": RESULTADOS})
        return hyper.pesquisar(cfg_base(), pergunta, modo="rapido", provider_forte="gemini", tipo=tipo,
                               buscador=self.buscador, ler_varias=ler)

    def ia(self):
        def filtro(user):
            if "empresax.com.br" in user:
                return {"relevante": True, "trechos": ["Maria Exemplo Silva lidera a área de dados da Empresa X desde 2023"]}
            return {"relevante": False, "trechos": []}

        def sintese(user):
            ids = sorted(set(__import__("re").findall(r"\[(S\d+)\]", user)))
            return {"achados": [{"texto": "Lidera a área de dados da Empresa X.", "fontes": ids[:1]}] if ids else [],
                    "lacunas": [], "contradicoes": []}
        return FakeIA(self, plano={"subperguntas": [{"pergunta": "trabalho atual", "consultas": ["Maria Exemplo Silva cargo"]}]},
                      filtro=filtro, sintese=sintese)

    def test_busca_perfis_e_monta_relatorio(self):
        ia = self.ia()
        rel = self.rodar()
        self.assertEqual((rel.tipo, rel.nome), ("pessoa", NOME))
        for q in (f'"{NOME}"', f'"{NOME}" linkedin', f'"{NOME}" instagram', f'"{NOME}" github'):
            self.assertIn(q, self.buscador.consultas)
        self.assertEqual([p["rede"] for p in rel.perfis], ["LinkedIn", "Instagram", "GitHub"])
        md = rel.markdown()
        self.assertIn("## Perfis públicos encontrados", md)
        self.assertIn("https://br.linkedin.com/in/maria-exemplo-silva", md)
        self.assertIn("homônimos", md)
        self.assertIn("Lidera a área de dados", md)
        # rede social não é aberta pelo leitor; a página comum é
        lidas = [u for lote in self.lidas for u in lote]
        self.assertIn("https://empresax.com.br/equipe", lidas)
        self.assertFalse(any(perfis.rede(u) for u in lidas))
        # contato pessoal não chega ao modelo
        tudo = json.dumps([e["messages"] for e in ia.enviados], ensure_ascii=False) + md
        for proibido in ("99999-1234", "123.456.789-00", "maria@exemplo.com"):
            self.assertNotIn(proibido, tudo)
        texto = hyper.resultado_para_modelo(rel, pode_repetir_forte=True)
        self.assertIn("homônimos", texto)
        self.assertIn("Não junte endereço", texto)
        self.assertEqual(rel.meta()["perfis"], 3)

    def test_tipo_pessoa_sozinho_quando_a_pergunta_e_um_nome(self):
        self.ia()
        rel = self.rodar(pergunta=f"Quem é {NOME}?", tipo=None)
        self.assertEqual((rel.tipo, rel.nome), ("pessoa", NOME))
        self.assertTrue(rel.perfis)

    def test_geral_nao_procura_perfis(self):
        self.ia()
        rel = self.rodar(pergunta="qual a versão mais nova do FastAPI", tipo=None)
        self.assertEqual(rel.tipo, "geral")
        self.assertFalse(any(q.endswith(" linkedin") for q in self.buscador.consultas))
        self.assertEqual(rel.perfis, [])

    def test_sem_fonte_mas_com_perfis_nao_diz_que_nada_achou(self):
        FakeIA(self, plano={"subperguntas": [{"pergunta": "x", "consultas": ["x"]}]},
               filtro=lambda u: {"relevante": False, "trechos": []},
               sintese=lambda u: {"achados": [], "lacunas": [], "contradicoes": []})
        rel = self.rodar()
        self.assertFalse(rel.fontes)
        texto = hyper.resultado_para_modelo(rel, pode_repetir_forte=False)
        self.assertNotIn("não trouxe nenhuma página", texto)
        self.assertIn("linkedin.com/in/maria-exemplo-silva", texto)

    def test_poucas_fontes_lista_outros_resultados(self):
        lidas = []
        # 1 página por consulta: a primeira é lida (e recusada pelo filtro); as outras nem chegam a ser lidas
        busc = FakeBuscador({"*": [r("https://a.com/1", "Página A", "Um trecho que o buscador mostrou sobre o assunto."),
                                   r("https://b.com/2", "Página B", "Outro trecho do buscador, com tel (65) 99999-1234."),
                                   r("https://c.com/3", "Página C", "Mais um trecho.")]})
        FakeIA(self, plano={"subperguntas": [{"pergunta": "x", "consultas": ["x"]}]},
               filtro=lambda u: {"relevante": False, "trechos": []},
               sintese=lambda u: {"achados": [], "lacunas": [], "contradicoes": []})
        rel = hyper.pesquisar(cfg_base(pesquisa_paginas_por_consulta=1), "assunto qualquer de teste", modo="profundo",
                              provider_forte="gemini", buscador=busc, ler_varias=lambda urls: lidas.extend(urls) or {})
        md = rel.markdown()
        self.assertTrue(rel.outros)
        self.assertTrue(all(o["url"] not in lidas for o in rel.outros))
        self.assertIn("## Outros resultados da busca", md)
        self.assertNotIn("a.com/1", md)  # lida (aqui, pelo trecho da busca) e recusada não volta
        self.assertNotIn("99999-1234", md)
        self.assertNotIn("não trouxe nenhuma página", hyper.resultado_para_modelo(rel, pode_repetir_forte=False))


class TestChatEPrivacidade(unittest.TestCase):
    def test_ferramenta_mantem_o_assunto_e_tem_tipo(self):
        desc = brain.PESQUISA_TOOL["description"]
        self.assertNotIn("SEM nomes", desc)
        self.assertIn("nome da pessoa", desc)
        self.assertEqual(brain.PESQUISA_TOOL["input_schema"]["properties"]["tipo"]["enum"], ["geral", "pessoa"])
        self.assertIn('`tipo` "pessoa"', brain.PESQUISA_INSTRUCTIONS)
        self.assertNotIn("reescreva-a sem nomes", brain.PESQUISA_INSTRUCTIONS)

    def test_rodar_pesquisa_repassa_o_tipo(self):
        visto = {}

        def falso(cfg, pergunta, **kw):
            visto.update(kw, pergunta=pergunta)
            return hyper.Relatorio(pergunta, "rapido", "auxiliar", "teste")
        Patch(self)(hyper, "pesquisar", falso)
        brain._rodar_pesquisa(cfg_base(), {"input": {"pergunta": NOME, "tipo": "pessoa"}}, "quem é", "gemini", [], {})
        self.assertEqual(visto["tipo"], "pessoa")
        brain._rodar_pesquisa(cfg_base(), {"input": {"pergunta": NOME, "tipo": "xyz"}}, "quem é", "gemini", [], {})
        self.assertIsNone(visto["tipo"])

    def test_roteador_sugere_pesquisa_para_pessoa(self):
        self.assertEqual(roteador.pesquisa(f"Quem é {NOME}?"), "rapido")
        self.assertEqual(roteador.pesquisa("acha o LinkedIn do João Souza"), "rapido")
        self.assertIsNone(roteador.pesquisa("quem é você?"))
        self.assertIsNone(roteador.pesquisa("oi, tudo bem?"))


class TestNvidiaNaPesquisa(unittest.TestCase):
    def test_nvidia_vira_auxiliar_da_pesquisa(self):
        cfg = cfg_base(groq_api_key="", nvidia_api_key="nvapi-" + "x" * 20)
        chain, role, obs = papeis.cadeia(cfg, "auxiliar", "gemini")
        self.assertEqual((chain[:2], role, obs), (["nvidia", "gemini"], "rapido", ""))
        cfg2 = cfg_base(nvidia_api_key="nvapi-" + "x" * 20)
        self.assertEqual(papeis.cadeia(cfg2, "auxiliar", "gemini")[0][:3], ["groq", "nvidia", "gemini"])

    def test_nvidia_le_a_chave_do_ambiente(self):
        Patch(self)(os, "environ", {**os.environ, "NVIDIA_API_KEY": "nvapi-" + "y" * 20})
        nv = providers.PROVIDERS["nvidia"]
        cfg = cfg_base(nvidia_api_key="")
        self.assertTrue(nv.is_configured(cfg))
        self.assertEqual(nv.base_url(cfg), "https://integrate.api.nvidia.com/v1")


if __name__ == "__main__":
    unittest.main()
