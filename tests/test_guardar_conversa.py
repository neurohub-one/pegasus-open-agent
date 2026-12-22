"""Guardar e apagar conversas: nota no Vault, lixeira de 30 dias e pedidos pendentes recusados. Sem IA."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_guardar_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import chat_store  # noqa: E402
import importador as imp  # noqa: E402
import vault  # noqa: E402
from maos import aprovacoes  # noqa: E402

DIA = 24 * 3600 * 1000


class TestGuardarConversa(unittest.TestCase):
    def setUp(self):
        self.vp = str(Path(tempfile.mkdtemp(prefix="pegasus_guardar_v_")) / "Vault")
        vault.ensure_vault(self.vp)
        self.cfg = {"obsidian_vault_path": self.vp}
        chat_store.init()
        self.chat = chat_store.create_chat("Plano da padaria")
        cid = self.chat["id"]
        chat_store.add_message(cid, "user", "Quero abrir uma padaria de fermentação natural.")
        chat_store.add_message(cid, "assistant", "Anotei a ideia.",
                               actions=[{"type": "create_note", "path": "01-Inbox/padaria.md", "title": "Padaria"}])
        chat_store.add_message(cid, "user", "Decidi começar vendendo na feira.")
        self.pedido = aprovacoes.criar(cid, "rodar_comando", "dir", {"comando": "dir"}, "teste")

    def test_guardar_grava_nota_recusa_pendentes_e_vai_para_lixeira(self):
        def chamar(cfg, sistema, pedido):
            self.assertIn("Usuário: Quero abrir uma padaria", pedido)
            return json.dumps({"resumo": "Plano de padaria.", "temas": ["padaria"],
                               "ideias": ["Padaria de fermentação natural"], "decisoes": ["Vender na feira"]})
        r = imp.guardar_conversa(self.cfg, self.chat["id"], ideias_na_inbox=True, chamar=chamar)
        self.assertTrue(r["nota"].startswith("07-Conversas/pegasus/"))
        self.assertEqual(r["pedidos_recusados"], 1)
        self.assertEqual(r["ideias_na_inbox"], 1)
        n = vault.read_note(self.vp, r["nota"])
        self.assertEqual(n["frontmatter"]["tipo"], "conversa-guardada")
        self.assertEqual(n["frontmatter"]["id_origem"], self.chat["id"])
        self.assertIn("[[01-Inbox/padaria]]", n["content"])
        self.assertIn("Vender na feira", n["content"])
        self.assertIn("**Pegasus:** Anotei a ideia.", n["content"])
        self.assertEqual(aprovacoes.obter(self.pedido["id"])["status"], "recusado")
        # Saiu da lista, mas está na lixeira e volta.
        self.assertIsNone(chat_store.get_chat(self.chat["id"]))
        self.assertNotIn(self.chat["id"], [c["id"] for c in chat_store.list_chats()])
        lix = {c["id"]: c for c in chat_store.listar_lixeira()}
        self.assertEqual(lix[self.chat["id"]]["mensagens"], 3)
        # Guardar de novo regrava a mesma nota, sem duplicar.
        r2 = imp.guardar_conversa(self.cfg, self.chat["id"], resumir_com_ia=False)
        self.assertEqual(r2["nota"], r["nota"])
        self.assertTrue(chat_store.restaurar(self.chat["id"]))
        self.assertEqual(len(chat_store.get_messages(self.chat["id"])), 3)

    def test_sem_modelo_guarda_sem_resumo(self):
        def falha(*_):
            raise imp.ImportErro("O resumo precisa de um modelo forte.")
        r = imp.guardar_conversa(self.cfg, self.chat["id"], chamar=falha)
        self.assertFalse(r["resumo"])
        self.assertIn("sem resumo", r["avisos"][0])
        self.assertTrue(vault.read_note(self.vp, r["nota"]))

    def test_apagar_e_limpeza_depois_de_30_dias(self):
        r = imp.apagar_conversa(self.chat["id"])
        self.assertEqual(r["pedidos_recusados"], 1)
        with self.assertRaises(FileNotFoundError):
            imp.apagar_conversa(self.chat["id"])
        agora = chat_store.now_ms()
        self.assertEqual(chat_store.limpar_lixeira(agora + 29 * DIA), 0)
        self.assertGreaterEqual(chat_store.limpar_lixeira(agora + 31 * DIA), 1)
        self.assertIsNone(chat_store.get_chat(self.chat["id"], incluir_lixeira=True))
        self.assertEqual(chat_store.get_messages(self.chat["id"]), [])


if __name__ == "__main__":
    unittest.main()
