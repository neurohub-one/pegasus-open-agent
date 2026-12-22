"""Fase 7, parte 4: ciclo de evolução (observar, propor, aplicar com aprovação) e lembretes."""
import os
import sys
import tempfile
import time
import unittest
from datetime import date, timedelta
from pathlib import Path

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_evolucao_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import brain  # noqa: E402
import chat_store  # noqa: E402
import config  # noqa: E402
import evolucao  # noqa: E402
import perfil  # noqa: E402
import vault  # noqa: E402
from test_providers import GROQ_KEY, FakeGroq  # noqa: E402

DIA = 86400


class Base(unittest.TestCase):
    def setUp(self):
        perfil.apagar_tudo()
        evolucao.limpar()
        self.addCleanup(evolucao.limpar)
        self.tmp = Path(tempfile.mkdtemp(prefix="pegasus_evolucao_vault_"))
        self.vp = str(self.tmp / "Vault")
        vault.ensure_vault(self.vp)
        chat_store.init()
        conn = chat_store._connect()
        conn.execute("DELETE FROM messages")
        conn.commit()
        conn.close()

    def cfg(self, **over):
        c = config.load_config()
        c.update({"obsidian_vault_path": self.vp, "busca_semantica": False, "groq_api_key": "",
                  "anthropic_api_key": "", "gemini_api_key": "", "chat_provedor": "auto",
                  "groq_reserva_conversa": False, "perfil_ativo": True})
        c.update(over)
        return c

    def pedidos(self, texto, n=5, conversas=3):
        for i in range(n):
            chat_store.add_message(f"c{i % conversas}", "user", texto)

    def nota(self, pasta, titulo, dias_atras, status=None):
        criado = (date.today() - timedelta(days=dias_atras)).isoformat()
        p = Path(self.vp) / pasta / f"{criado}-{vault.slugify(titulo)}.md"
        st = f"status: {status}\n" if status else ""
        p.write_text(f"---\ntitulo: \"{titulo}\"\ncriado_em: {criado}\n{st}---\n# {titulo}\n", encoding="utf-8")


class TestObservarEPropor(Base):
    def test_pedido_repetido_vira_sugestao_e_so_vale_com_aprovacao(self):
        self.pedidos("Me dá um resumo disso?")
        cfg = self.cfg()
        self.assertEqual(evolucao.instrucoes(cfg), "")
        e = evolucao.estado(cfg)
        s = e["sugestoes"][0]
        self.assertIn("resumo em 5 mensagens de 3 conversas", s["texto"])
        self.assertEqual(evolucao.instrucoes(cfg), "")  # sugerir não muda nada
        evolucao.decidir(s["id"], True)
        self.assertIn("resumo de 2 ou 3 linhas", evolucao.instrucoes(cfg))
        self.assertEqual(evolucao.estado(cfg)["sugestoes"], [])  # aceita não volta
        pid = evolucao.estado(cfg)["preferencias"][0]["id"]
        self.assertTrue(evolucao.remover_preferencia(pid))
        self.assertEqual(evolucao.instrucoes(cfg), "")

    def test_poucas_conversas_nao_sugere_e_recusa_some(self):
        self.pedidos("resumo por favor", n=6, conversas=2)
        self.assertEqual(evolucao.estado(self.cfg())["sugestoes"], [])
        self.pedidos("faz em tópicos? em topicos", n=5, conversas=3)
        s = evolucao.estado(self.cfg())["sugestoes"][0]
        evolucao.decidir(s["id"], False)
        self.assertEqual(evolucao.estado(self.cfg())["sugestoes"], [])
        with perfil._db() as conn:  # a recusa foi há 61 dias
            conn.execute("UPDATE sugestoes SET decidida_em = decidida_em - ?", (61 * DIA * 1000,))
        self.assertEqual(len(evolucao.estado(self.cfg())["sugestoes"]), 1)  # volta após 60 dias
        with self.assertRaises(evolucao.EvolucaoErro):
            evolucao.decidir(s["id"], True)  # já decidida

    def test_desligado_nao_observa(self):
        self.pedidos("resumo")
        self.assertEqual(evolucao.estado(self.cfg(perfil_ativo=False))["sugestoes"], [])


class TestLembretes(Base):
    def test_ideias_paradas_viram_lembrete_semanal(self):
        self.nota("02-Ideias-Avaliadas", "Barbearia online", 20)
        self.nota("02-Ideias-Avaliadas", "Ideia nova", 3)
        self.nota("01-Inbox", "Podcast", 30, status="nova")
        p = evolucao.ideias_paradas(self.cfg())
        self.assertEqual(p, {"avaliadas": ["Barbearia online"], "inbox": ["Podcast"]})
        e = evolucao.estado(self.cfg())
        self.assertEqual(len(e["sugestoes"]), 2)
        sug = next(s for s in e["sugestoes"] if "Inbox" in s["texto"])
        agora = time.time()
        evolucao.decidir(sug["id"], True, agora=agora)
        self.assertEqual(evolucao.estado(self.cfg(), agora=agora)["vencidos"], [])
        venc = evolucao.estado(self.cfg(), agora=agora + 8 * DIA)["vencidos"]
        self.assertEqual(venc[0]["texto"], evolucao.LEMBRETE_TEXTO["lembrete:inbox"])
        self.assertTrue(evolucao.lembrete_feito(venc[0]["id"], agora=agora + 8 * DIA))
        self.assertEqual(evolucao.estado(self.cfg(), agora=agora + 9 * DIA)["vencidos"], [])

    def test_avaliada_com_decisao_nao_esta_parada(self):
        self.nota("02-Ideias-Avaliadas", "Barbearia online", 20)
        (Path(self.vp) / "03-Decisoes" / "d.md").write_text("# Decisão\n\nEscolhida: Barbearia online\n",
                                                            encoding="utf-8")
        self.assertEqual(evolucao.ideias_paradas(self.cfg())["avaliadas"], [])


class TestNaConversa(Base):
    def test_preferencia_aprovada_entra_no_pedido_menos_no_avaliar(self):
        self.pedidos("resumo")
        s = evolucao.estado(self.cfg())["sugestoes"][0]
        evolucao.decidir(s["id"], True)
        fake = FakeGroq(self, [{"content": "Ok."}, {"content": "Ok."}])
        brain.handle_chat(self.cfg(groq_api_key=GROQ_KEY), {"message": "fala da barbearia"})
        brain.handle_chat(self.cfg(groq_api_key=GROQ_KEY), {"message": "avalie a barbearia", "mode": "avaliar"})
        self.assertIn("resumo de 2 ou 3 linhas", fake.sent[0]["messages"][0]["content"])
        self.assertNotIn("resumo de 2 ou 3 linhas", fake.sent[1]["messages"][0]["content"])


if __name__ == "__main__":
    unittest.main()
