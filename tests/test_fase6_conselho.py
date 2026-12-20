"""Fase 6, PR 2: Agente Conselho (ordem das etapas, isolamento do ampliar, pergunta essencial, parecer no
Obsidian). Sem chamadas de IA reais: `chamar` e `pesquisar` são falsos."""
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_f6c_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import conselho  # noqa: E402
import vault  # noqa: E402


class Falso:
    """Modelo falso: responde conforme a etapa e guarda o que cada modo viu."""

    def __init__(self, faltando=None, escolha='{"modos": ["critico", "criativo", "visionario"], "motivo": "teste"}',
                 verificar=None):
        self.faltando = faltando or []
        self.escolha = escolha
        self.verificar = verificar or []
        self.vistos = []
        self.lock = threading.Lock()

    def __call__(self, cfg, sistema, pedido, temperatura=0.5):
        m = __import__("re").search(r"## Modo de conversa: (.+)", sistema)
        nome = m.group(1).strip() if m else ("ESCOLHER" if "Escolha quais modos" in sistema else "OPINIAO")
        with self.lock:
            self.vistos.append((nome, pedido, temperatura))
        if nome == "ESCOLHER":
            return self.escolha
        if nome == "OPINIAO":
            return "## Em uma frase\nVale testar pequeno.\n## Recomendação\nMinha leitura: testar."
        if "Etapa: **Entender**" in sistema:
            import json
            return f"Leitura de {nome}.\n```json\n{json.dumps({'faltando': self.faltando})}\n```"
        if "Etapa: **Questionar**" in sistema:
            import json
            return f"Furo visto por {nome}.\n```json\n{json.dumps({'verificar': self.verificar})}\n```"
        return f"Ampliação de {nome}."

    def de(self, nome):
        return [p for n, p, _ in self.vistos if n == nome]


def esperar(rid, situacoes=("pronto", "erro", "esperando"), limite=10):
    fim = time.time() + limite
    while time.time() < fim:
        r = conselho.rodada(rid)
        if r["situacao"] in situacoes:
            return r
        time.sleep(0.02)
    raise AssertionError("a rodada não terminou")


class TestConselho(unittest.TestCase):
    def setUp(self):
        self.vp = str(Path(tempfile.mkdtemp(prefix="pegasus_f6cv_")) / "Vault")
        vault.ensure_vault(self.vp)
        self.cfg = {"obsidian_vault_path": self.vp}
        self.nota = vault.create_note(self.vp, "01-Inbox", "App de receitas",
                                      "Um app que sugere receitas com o que tem na geladeira.")

    def test_ordenar_respeita_as_etapas(self):
        self.assertEqual(conselho.ordenar(["critico", "criativo", "socratico", "livre", "zzz", "critico"]),
                         ["socratico", "criativo", "critico"])

    def test_estimativa(self):
        self.assertEqual(conselho.estimativa(3, True, True), {"chamadas_forte": 5, "pesquisas_max": 2})
        self.assertEqual(conselho.estimativa(2, False, False)["chamadas_forte"], 3)

    def test_rodada_completa_salva_parecer_ligado_a_origem(self):
        f = Falso()
        rid = conselho.iniciar(self.cfg, nota=self.nota, chamar=f, pesquisar=None)
        with mock.patch("brain.pesquisa_ativa_para", return_value=False):
            r = esperar(rid)
        self.assertEqual(r["situacao"], "pronto", r["erro"])
        # A escolha sem modo de entender ganha um (regra do Python), e a ordem é entender -> ampliar -> questionar.
        self.assertEqual(r["modos"], ["socratico", "criativo", "visionario", "critico"])
        # Ampliar: o Criativo não viu o Visionário, e vice-versa; ambos viram o Socrático.
        self.assertNotIn("Ampliação de Visionário", f.de("Criativo")[0])
        self.assertNotIn("Ampliação de Criativo", f.de("Visionário")[0])
        self.assertIn("Leitura de Socrático", f.de("Criativo")[0])
        # Questionar lê tudo o que veio antes.
        for t in ("Leitura de Socrático", "Ampliação de Criativo", "Ampliação de Visionário"):
            self.assertIn(t, f.de("Crítico")[0])
        self.assertIn("Furo visto por Crítico", f.de("OPINIAO")[0])
        # Ampliar roda mais solto.
        self.assertEqual({t for n, _, t in f.vistos if n == "Criativo"}, {0.8})
        texto = vault.read_note(self.vp, r["caminho"])["content"]
        self.assertTrue(r["caminho"].startswith("08-Conselho/"))
        self.assertIn("Minha leitura: testar.", texto)
        self.assertIn("> [!note]- Crítico (questionar)", texto)
        self.assertNotIn("```json", texto)
        self.assertIn(f"origem: \"[[{self.nota[:-3]}]]\"", texto.replace("'", '"'))
        origem = vault.read_note(self.vp, self.nota)["content"]
        self.assertIn("## Conselho", origem)
        self.assertIn(r["caminho"][:-3], origem)
        self.assertIn("Um app que sugere receitas", origem)  # a ideia continua lá

    def test_para_e_pergunta_quando_falta_o_essencial(self):
        f = Falso(faltando=["Para quem é o app?"])
        rid = conselho.iniciar(self.cfg, texto="Um app de receitas para a geladeira.",
                               escolhidos=["socratico", "critico"], chamar=f)
        r = esperar(rid)
        self.assertEqual(r["situacao"], "esperando")
        self.assertEqual(r["perguntas"], ["Para quem é o app?"])
        self.assertEqual(f.de("Crítico"), [])  # nada seguiu antes da resposta
        with self.assertRaises(ValueError):
            conselho.responder(rid, "  ")
        conselho.responder(rid, "Para estudantes que moram sozinhos.")
        with mock.patch("brain.pesquisa_ativa_para", return_value=False):
            r = esperar(rid, ("pronto", "erro"))
        self.assertEqual(r["situacao"], "pronto", r["erro"])
        self.assertIn("estudantes que moram sozinhos", f.de("Crítico")[0])
        self.assertEqual([n for n, _, _ in f.vistos].count("ESCOLHER"), 0)  # a pessoa escolheu os modos
        self.assertIn("Suas respostas", vault.read_note(self.vp, r["caminho"])["content"])
        with self.assertRaises(ValueError):
            conselho.responder(rid, "de novo")

    def test_seguir_sem_responder(self):
        f = Falso(faltando=["Qual o preço?"])
        rid = conselho.iniciar(self.cfg, texto="Um app de receitas para a geladeira.",
                               escolhidos=["estudo", "critico"], chamar=f)
        esperar(rid)
        conselho.seguir_sem_responder(rid)
        with mock.patch("brain.pesquisa_ativa_para", return_value=False):
            r = esperar(rid, ("pronto", "erro"))
        self.assertEqual(r["situacao"], "pronto")
        self.assertTrue(any("sem responder" in a for a in r["avisos"]))

    def test_busca_fatos_pela_pesquisa(self):
        f = Falso(verificar=["Quantos apps de receitas existem?", "Qual o custo de uma API de receitas?",
                             "terceira"])
        perguntas = []
        fonte = mock.Mock(id="S1", url="https://exemplo.org", titulo="Exemplo", dominio="exemplo.org")
        rel = mock.Mock(fontes={"https://exemplo.org": fonte})
        rel.markdown.return_value = "# Relatório\n- Há muitos apps [S1]"
        rel.meta.return_value = {"pergunta": "x"}
        rel.fonte_por_id.return_value = {"S1": fonte}

        def pesquisar(cfg, pergunta, **kw):
            perguntas.append(pergunta)
            return rel

        rid = conselho.iniciar(self.cfg, nota=self.nota, escolhidos=["socratico", "critico"], chamar=f,
                               pesquisar=pesquisar)
        r = esperar(rid, ("pronto", "erro"))
        self.assertEqual(r["situacao"], "pronto", r["erro"])
        self.assertEqual(len(perguntas), 2)  # no máximo 2
        self.assertIn("Há muitos apps [S1]", f.de("OPINIAO")[0])
        self.assertIn("[S1] [Exemplo](https://exemplo.org)", vault.read_note(self.vp, r["caminho"])["content"])

    def test_sem_pesquisa_avisa_o_que_ficou_sem_verificar(self):
        f = Falso(verificar=["Quantos apps existem?"])
        with mock.patch("brain.pesquisa_ativa_para", return_value=False):
            rid = conselho.iniciar(self.cfg, nota=self.nota, escolhidos=["socratico", "critico"], chamar=f)
            r = esperar(rid, ("pronto", "erro"))
        self.assertTrue(any("sem verificar" in a for a in r["avisos"]))

    def test_entradas_invalidas(self):
        with self.assertRaises(ValueError):
            conselho.iniciar(self.cfg, texto="curto", chamar=Falso())
        with self.assertRaises(ValueError):
            conselho.iniciar(self.cfg, nota=self.nota, escolhidos=["livre"], chamar=Falso())
        with self.assertRaises(FileNotFoundError):
            conselho.rodada("nao-existe")

    def test_erro_do_modelo_vira_erro_da_rodada(self):
        def quebra(*a):
            raise conselho.ConselhoErro("modelo fora")
        rid = conselho.iniciar(self.cfg, nota=self.nota, escolhidos=["critico"], chamar=quebra)
        r = esperar(rid, ("erro", "pronto"))
        self.assertEqual((r["situacao"], r["erro"]), ("erro", "modelo fora"))

    def test_link_na_secao_conselho(self):
        c = "# Ideia\n\ntexto\n\n## Conselho\n\n- [[a]]\n\n## Outra\n\nfim"
        out = conselho.com_link(c, "- [[b]]")
        self.assertLess(out.index("- [[b]]"), out.index("## Outra"))
        self.assertIn("- [[a]]\n- [[b]]", out)
        self.assertTrue(conselho.com_link("# X", "- [[b]]").endswith("## Conselho\n\n- [[b]]\n"))


if __name__ == "__main__":
    unittest.main()
