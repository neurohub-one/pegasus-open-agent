"""Regressões da auditoria de 22/12/2026: conversa na Groq, fontes, memória, mensagem salva e Parar.

Nada chama API de verdade."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_aud_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import brain  # noqa: E402
import chat_store  # noqa: E402
import contexto  # noqa: E402
import conversas  # noqa: E402
import roteador  # noqa: E402
import vault  # noqa: E402
from providers import base, groq  # noqa: E402
from providers.base import ProviderError  # noqa: E402

from test_providers import GROQ_KEY, FakeGroq, Patch, cfg_with  # noqa: E402


class TestCorteDaGroq(unittest.TestCase):
    def test_historico_recente_notas_e_instrucoes_sobrevivem(self):
        fontes = "".join(f'<fonte id="N{i}" tipo="nota" caminho="01-Inbox/{i}.md">\n' + "texto da nota. " * 150
                         + "\n</fonte>\n" for i in range(1, 6))
        indice = "\n".join(f"- 01-Inbox/{i}.md | Ideia {i} | resumo da ideia" for i in range(80))
        dinamico = (f"<memoria>\nprefiro tabelas\n</memoria>\n<vault>\n# Índice do Vault (todas as notas)\n"
                    f"## 01-Inbox (80 notas)\n{indice}\n{fontes}</vault>\nINSTRUCAO-ANEXADA")
        hist = [{"role": "user" if i % 2 == 0 else "assistant", "content": f"m{i} " + "x" * 900} for i in range(12)]
        system, msgs, _, cortou = groq.caber({}, "Regras." + base.SYSTEM_SPLIT + dinamico,
                                             hist + [{"role": "user", "content": "e agora?"}], brain.TOOLS, 1536)
        self.assertTrue(cortou)
        self.assertEqual([m["content"][:3] for m in msgs[:-1]], ["m8 ", "m9 ", "m10", "m11"])
        self.assertIn("prefiro tabelas", system)
        self.assertIn('<fonte id="N1"', system)
        self.assertIn('<fonte id="N2"', system)
        self.assertTrue(system.endswith("INSTRUCAO-ANEXADA"))


class TestFontesEMemoria(unittest.TestCase):
    def setUp(self):
        self.vp = str(Path(tempfile.mkdtemp(prefix="pegasus_aud_v_")) / "Vault")
        vault.ensure_vault(self.vp)
        chat_store.init()

    def test_resposta_da_ia_nao_volta_como_fonte(self):
        chat = chat_store.create_chat("Preço")
        chat_store.add_message(chat["id"], "user", "quanto cobrar?", "rapido")
        chat_store.add_message(chat["id"], "assistant", "Você decidiu cobrar R$ 97.", "rapido")
        rel = conversas.gravar({"obsidian_vault_path": self.vp}, chat)
        texto = contexto._sem_resposta_da_ia(rel, vault.read_note(self.vp, rel)["content"])
        self.assertIn("quanto cobrar?", texto)
        self.assertNotIn("R$ 97", texto)

    def test_pedido_de_memoria(self):
        for msg in ("lembra que eu acordo cedo", "salva isso na minha memória", "não esqueça que sou vegano",
                    "lembre-se de que prefiro tabelas"):
            self.assertTrue(brain.pediu_memoria(msg), msg)
        for msg in ("não me lembro onde anotei", "cria um lembrete para amanhã", "você lembra que ideia era?",
                    "quanta memória RAM o app usa?"):
            self.assertFalse(brain.pediu_memoria(msg), msg)

    def test_raciocinio_longo_so_em_pergunta(self):
        self.assertEqual(roteador.decidir("devo admitir que gostei")["raciocinio"], "curto")
        self.assertEqual(roteador.decidir("devo lançar agora?")["raciocinio"], "longo")


class TestMensagemSemResposta(unittest.TestCase):
    def setUp(self):
        chat_store.init()

    def cfg(self):
        return cfg_with(groq_api_key=GROQ_KEY, pesquisa="desligado")

    def test_falha_guarda_a_mensagem_e_repetir_nao_duplica(self):
        p = Patch(self)

        def cai(*a, **k):
            raise ProviderError("fora do ar", code="x")

        p(brain.providers, "chat", cai)
        with self.assertRaises(ProviderError) as erro:
            brain.handle_chat(self.cfg(), {"message": "ideia que não pode sumir"})
        chat_id = erro.exception.chat_id
        self.assertEqual([m["content"] for m in chat_store.get_messages(chat_id)], ["ideia que não pode sumir"])
        p.undo()
        FakeGroq(self, [{"content": "anotado mentalmente"}])
        brain.handle_chat(self.cfg(), {"message": "ideia que não pode sumir", "chat_id": chat_id})
        self.assertEqual([m["role"] for m in chat_store.get_messages(chat_id)], ["user", "assistant"])

    def test_resposta_cortada_no_teto_avisa(self):
        p = Patch(self)
        p(brain.providers, "chat", lambda *a, **k: base.ChatResult(
            text="1. primeiro", model="m", provider="groq", stop_reason="length"))
        saida = brain.handle_chat(self.cfg(), {"message": "trinta parágrafos"})
        self.assertIn("continue", chat_store.get_messages(saida["chat_id"])[-1]["content"])

    def test_historico_guarda_o_fim_da_ultima_resposta(self):
        historico = [{"role": "user", "content": "texto longo"},
                     {"role": "assistant", "content": "COMEÇO " + "x" * 9000 + " FIM"}]
        _, msgs = brain.build_prompt(historico, "continue", "rapido", "")
        self.assertTrue(msgs[1]["content"].startswith("COMEÇO"))
        self.assertTrue(msgs[1]["content"].endswith("FIM"))

    def test_parar_interrompe_e_guarda_a_mensagem(self):
        FakeGroq(self, [{"content": "resposta longa"}])
        chat = chat_store.create_chat("Parar")

        def parar(evento):
            raise brain.Cancelado()

        with self.assertRaises(brain.Cancelado):
            brain.handle_chat(self.cfg(), {"message": "pode parar", "chat_id": chat["id"]}, on_event=parar)
        self.assertEqual([m["content"] for m in chat_store.get_messages(chat["id"])], ["pode parar"])


if __name__ == "__main__":
    unittest.main()
