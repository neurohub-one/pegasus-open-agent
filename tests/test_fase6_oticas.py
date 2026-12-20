"""Fase 6, PR 3: questionamento por óticas. Sem chamadas de IA reais."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_f6o_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import oticas  # noqa: E402
import vault  # noqa: E402

ESCOLHA = {"oticas": [
    {"nome": "Econômica", "por_que": "Precisa pagar as contas.",
     "perguntas": [{"pergunta": "Quanto você pode investir?", "tipo": "pessoa"},
                   {"pergunta": "Quantos apps de receitas existem no Brasil?", "tipo": "dados"}]},
    {"nome": "Cultural", "por_que": "Comida é cultura.",
     "perguntas": [{"pergunta": "Que tradição culinária você quer valorizar?", "tipo": "pessoa"}]},
]}


class Falso:
    def __init__(self, escolha=None):
        self.escolha = json.dumps(escolha or ESCOLHA)
        self.pedidos = []

    def __call__(self, cfg, sistema, pedido, temperatura=0.5):
        self.pedidos.append(pedido)
        if "Escolha de 2 a 5 óticas" in sistema:
            return "Aqui está:\n" + self.escolha
        return "## Veredito de viabilidade\nMinha leitura: viável com condições."


def esperar(sid, situacoes, limite=10):
    fim = time.time() + limite
    while time.time() < fim:
        s = oticas.sessao(sid)
        if s["situacao"] in situacoes:
            return s
        time.sleep(0.02)
    raise AssertionError("não terminou")


class TestOticas(unittest.TestCase):
    def setUp(self):
        self.vp = str(Path(tempfile.mkdtemp(prefix="pegasus_f6ov_")) / "Vault")
        vault.ensure_vault(self.vp)
        self.cfg = {"obsidian_vault_path": self.vp}
        self.nota = vault.create_note(self.vp, "01-Inbox", "App de receitas", "Receitas com o que tem em casa.")

    def test_normalizar(self):
        o = oticas.normalizar(ESCOLHA)
        self.assertEqual([x["nome"] for x in o], ["Econômica", "Cultural"])
        self.assertEqual(o[0]["perguntas"][1]["id"], "o1-p2")
        self.assertEqual(o[0]["perguntas"][1]["tipo"], "dados")
        with self.assertRaises(ValueError):  # uma ótica só não basta
            oticas.normalizar({"oticas": ESCOLHA["oticas"][:1]})
        muitas = {"oticas": [{"nome": f"O{i}", "perguntas": [{"pergunta": f"p{j}"} for j in range(9)]}
                             for i in range(8)]}
        o = oticas.normalizar(muitas)
        self.assertEqual((len(o), len(o[0]["perguntas"])), (oticas.OTICAS_MAX, oticas.PERGUNTAS_POR_OTICA))
        self.assertEqual(o[0]["perguntas"][0]["tipo"], "pessoa")  # tipo desconhecido = da pessoa

    def test_fluxo_completo(self):
        f = Falso()
        fonte = mock.Mock(id="S1", url="https://exemplo.org", titulo="Exemplo", dominio="exemplo.org")
        rel = mock.Mock(fontes={"u": fonte})
        rel.markdown.return_value = "# Relatório\n- Muitos apps [S1]"
        rel.meta.return_value = {"pergunta": "x"}
        rel.fonte_por_id.return_value = {"S1": fonte}
        pesquisadas = []

        def pesquisar(cfg, pergunta, **kw):
            pesquisadas.append(pergunta)
            return rel

        sid = oticas.iniciar(self.cfg, nota=self.nota, chamar=f, pesquisar=pesquisar)
        s = esperar(sid, ("esperando", "erro"))
        self.assertEqual(s["situacao"], "esperando", s["erro"])
        self.assertEqual(pesquisadas, ["Quantos apps de receitas existem no Brasil?"])  # só as de dados
        oticas.responder(sid, {"o1-p1": "Uns 2 mil reais.", "o1-p2": "tentando responder a de dados"})
        self.assertEqual(oticas.sessao(sid)["situacao"], "esperando")  # sem concluir, continua esperando
        oticas.responder(sid, {}, concluir=True)
        s = esperar(sid, ("pronto", "erro"))
        self.assertEqual(s["situacao"], "pronto", s["erro"])
        pedido = f.pedidos[-1]
        self.assertIn("você respondeu: Uns 2 mil reais.", pedido)
        self.assertIn("EM ABERTO (a pessoa não respondeu)", pedido)  # a cultural ficou sem resposta
        self.assertIn("Muitos apps [S1]", pedido)
        self.assertNotIn("tentando responder", pedido)  # a pessoa não sobrescreve pergunta de dados
        texto = vault.read_note(self.vp, s["caminho"])["content"]
        self.assertIn("- [x] Quanto você pode investir? (você)", texto)
        self.assertIn("- [ ] Que tradição culinária você quer valorizar? (você)", texto)
        self.assertIn("Minha leitura: viável com condições.", texto)
        self.assertIn("[S1] [Exemplo](https://exemplo.org)", texto)
        self.assertIn(s["caminho"][:-3], vault.read_note(self.vp, self.nota)["content"])

    def test_sem_perguntas_da_pessoa_conclui_direto(self):
        escolha = {"oticas": [{"nome": "A", "perguntas": [{"pergunta": "dado 1", "tipo": "dados"}]},
                              {"nome": "B", "perguntas": [{"pergunta": "dado 2", "tipo": "dados"}]}]}
        with mock.patch("brain.pesquisa_ativa_para", return_value=False):
            sid = oticas.iniciar(self.cfg, texto="Uma ideia qualquer de teste.", chamar=Falso(escolha))
            s = esperar(sid, ("pronto", "erro"))
        self.assertEqual(s["situacao"], "pronto", s["erro"])
        self.assertTrue(any("desligada" in a for a in s["avisos"]))

    def test_erros(self):
        with self.assertRaises(FileNotFoundError):
            oticas.sessao("nada")
        sid = oticas.iniciar(self.cfg, texto="Uma ideia qualquer de teste.", chamar=Falso({"oticas": []}))
        s = esperar(sid, ("erro",))
        self.assertIn("óticas", s["erro"])
        with self.assertRaises(ValueError):
            oticas.responder(sid, {})


if __name__ == "__main__":
    unittest.main()
