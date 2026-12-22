"""Fase 4: curadoria dos agentes (fichas, alertas de modelo, desempenho e especialistas salvos)."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_agentes_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import agentes  # noqa: E402
import chat_store  # noqa: E402
import config  # noqa: E402
import opencode_bridge  # noqa: E402

REVISOR_MD = """---
description: Revisa entregas
model: groq/llama-3.3-70b-versatile
tools:
  write: false
  bash: true
permission:
  edit: deny
---
Você revisa o trabalho com cuidado.
"""


class TestAgentes(unittest.TestCase):
    def setUp(self):
        chat_store.init()
        self.tmp = Path(tempfile.mkdtemp(prefix="agentes_t_"))
        self.dir = self.tmp / "agents"
        self.dir.mkdir()
        (self.dir / "revisor.md").write_text(REVISOR_MD, encoding="utf-8")
        (self.dir / "pesquisador.md").write_text("---\nmodel: anthropic/claude-opus-5-5\n---\nBusca.\n", encoding="utf-8")
        (self.dir / "gerente.md").write_text("---\nmodel: anthropic/claude-opus-5-5\n---\nGerencia.\n", encoding="utf-8")
        self.cfg = dict(config.load_config(), opencode_agents_dir=str(self.dir),
                        claude_modelo_orquestrador="claude-opus-5-5", claude_modelo_rapido="claude-haiku-5-5",
                        groq_chat_model="openai/gpt-oss-120b")
        for e in agentes.listar_especialistas():
            agentes.apagar_especialista(e["id"])

    def test_classe_do_modelo(self):
        c = agentes.classe_do_modelo
        self.assertEqual(c("claude-opus-5-5"), "forte")
        self.assertEqual(c("anthropic/claude-sonnet-5-5"), "forte")
        self.assertEqual(c("claude-haiku-5-5"), "barato")
        self.assertEqual(c("gemini-3.8-flash"), "barato")
        self.assertEqual(c("openai/gpt-oss-120b"), "barato")
        self.assertEqual(c(""), "desconhecido")

    def test_fichas_e_alertas(self):
        f = agentes.fichas(self.cfg)
        oc = {x["id"]: x for x in f["opencode"]}
        self.assertEqual(len(oc), 6)  # Fase 2: o Vídeo foi fundido ao Copy
        rev = oc["revisor"]
        self.assertEqual((rev["papel"], rev["classe_recomendada"], rev["classe_atual"]), ("revisa", "forte", "barato"))
        self.assertTrue(any("modelo barato" in a for a in rev["alertas"]))
        self.assertEqual(rev["ferramentas_arquivo"], {"write": "false", "bash": "true"})
        self.assertEqual(rev["permissoes_arquivo"], {"edit": "deny"})
        self.assertIn("revisa o trabalho", rev["instrucoes"])
        self.assertTrue(any("modelo forte" in a and "basta" in a for a in oc["pesquisador"]["alertas"]))
        self.assertEqual(oc["gerente"]["alertas"], [])
        self.assertFalse(oc["dev"]["configurado"])
        peg = {x["id"]: x for x in f["pegasus"]}
        self.assertEqual(peg["orquestrador"]["alertas"], [])
        # Fase 2: o roteador é regra em Python (sem modelo); o modelo rápido ficou na ficha dos resumos.
        self.assertEqual((peg["roteador"]["modelo"], peg["roteador"]["classe_atual"]), (None, "nenhum"))
        self.assertEqual(peg["roteador"]["alertas"], [])
        self.assertEqual(peg["resumos"]["classe_atual"], "barato")

    def test_desempenho_no_ciclo(self):
        def run(agent, tentativa, falhas, origem=None):
            rid = chat_store.create_opencode_run({"agent": agent, "verificar": 1, "tentativa": tentativa,
                                                  "origem_run_id": origem,
                                                  "verificacao_json": json.dumps({"resumo": {"falhas": falhas}})})
            return rid
        run("video", 0, 0)                     # de primeira
        a = run("video", 0, 2)
        run("video", 1, 0, origem=a)           # depois de devolver
        b = run("video", 0, 1)
        run("video", 3, 1, origem=b)           # parada
        d = agentes.desempenho()["video"]
        self.assertEqual(d, {"entregas": 3, "de_primeira": 1, "depois_de_devolver": 1, "paradas": 1})

    def test_especialista_salvo_e_exportado(self):
        with self.assertRaises(ValueError):
            agentes.salvar_especialista({"nome": "revisor"})  # nome de agente fixo
        with self.assertRaises(ValueError):
            agentes.salvar_especialista({"nome": "X", "modelo": "rm -rf"})
        e = agentes.salvar_especialista({"nome": "Landing pages", "base": "dev", "modelo": "anthropic/claude-sonnet-5-5",
                                         "instrucoes": "Faça landing pages simples."})
        self.assertEqual(e["id"], "landing-pages")
        self.assertNotIn("landing-pages", agentes.ids_validos(self.cfg))  # ainda não exportado
        agentes.exportar_para_opencode(self.cfg, "landing-pages")
        texto = (self.dir / "landing-pages.md").read_text(encoding="utf-8")
        self.assertIn("criado_pelo: pegasus", texto)
        self.assertIn("Faça landing pages simples.", texto)
        self.assertIn("landing-pages", agentes.ids_validos(self.cfg))
        ids = [a["id"] for a in opencode_bridge.list_agents(self.cfg)["agents"]]
        self.assertIn("landing-pages", ids)
        # Nunca sobrescreve agente que o Pegasus não criou.
        (self.dir / "outro.md").write_text("---\nmodel: x\n---\nmeu\n", encoding="utf-8")
        agentes.salvar_especialista({"nome": "outro", "base": "copy"})
        with self.assertRaises(ValueError):
            agentes.exportar_para_opencode(self.cfg, "outro")
        self.assertIn("meu", (self.dir / "outro.md").read_text(encoding="utf-8"))
        self.assertTrue(agentes.apagar_especialista("outro"))
        self.assertFalse(agentes.apagar_especialista("outro"))


if __name__ == "__main__":
    unittest.main()
