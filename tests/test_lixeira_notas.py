"""Auditoria PR 2: lixeira de notas do Vault e conferência do diff no servidor."""
import datetime as dt
import os
import sys
import tempfile
import unittest
from pathlib import Path

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_lixeira_notas_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import celular  # noqa: E402
import vault  # noqa: E402


class TestLixeiraNotas(unittest.TestCase):
    def setUp(self):
        self.vp = tempfile.mkdtemp(prefix="pegasus_cofre_")
        vault.ensure_vault(self.vp)
        self.rel = vault.create_note(self.vp, "01-Inbox", "Ideia do café", "Clube de assinatura.")

    def test_apagar_vai_para_a_lixeira_e_volta(self):
        vault.delete_note(self.vp, self.rel)
        self.assertFalse((Path(self.vp) / self.rel).exists())
        itens = vault.listar_lixeira_notas(self.vp)
        self.assertEqual([(i["path"], i["title"]) for i in itens], [(self.rel, "Ideia do café")])
        self.assertNotIn(self.rel, [n["path"] for f in vault.get_tree(self.vp)["folders"] for n in f["notes"]])
        self.assertEqual(vault.restaurar_nota(self.vp, itens[0]["id"]), self.rel)
        self.assertIn("Clube de assinatura.", (Path(self.vp) / self.rel).read_text(encoding="utf-8"))
        self.assertEqual(vault.listar_lixeira_notas(self.vp), [])

    def test_restaurar_sem_sobrescrever(self):
        vault.delete_note(self.vp, self.rel)
        (Path(self.vp) / self.rel).write_text("# Outra\n", encoding="utf-8")
        volta = vault.restaurar_nota(self.vp, vault.listar_lixeira_notas(self.vp)[0]["id"])
        self.assertTrue(volta.endswith("(restaurada).md"))
        self.assertEqual((Path(self.vp) / self.rel).read_text(encoding="utf-8"), "# Outra\n")

    def test_apagar_de_vez_e_limpeza_dos_30_dias(self):
        vault.delete_note(self.vp, self.rel)
        item = vault.listar_lixeira_notas(self.vp)[0]["id"]
        self.assertEqual(vault.limpar_lixeira_notas(self.vp), 0)
        futuro = dt.datetime.now() + dt.timedelta(days=vault.LIXEIRA_NOTAS_DIAS + 1)
        self.assertEqual(vault.limpar_lixeira_notas(self.vp, agora=futuro), 1)
        with self.assertRaises(FileNotFoundError):
            vault.apagar_da_lixeira(self.vp, item)
        rel2 = vault.create_note(self.vp, "01-Inbox", "Outra", "x")
        vault.delete_note(self.vp, rel2)
        self.assertTrue(vault.apagar_da_lixeira(self.vp, vault.listar_lixeira_notas(self.vp)[0]["id"]))
        self.assertEqual(vault.listar_lixeira_notas(self.vp), [])

    def test_id_invalido_e_caminho_da_lixeira_fechado(self):
        for ruim in ("../01-Inbox", "x", "20261220120000-zzzz"):
            with self.assertRaises(FileNotFoundError):
                vault.restaurar_nota(self.vp, ruim)
        with self.assertRaises(ValueError):
            vault.read_note(self.vp, ".lixeira/qualquer.md")

    def test_apagar_de_vez_so_no_pc(self):
        self.assertTrue(celular.bloqueado("DELETE", "/api/vault/lixeira/20261220120000-abcdef12"))
        self.assertFalse(celular.bloqueado("POST", "/api/vault/lixeira/20261220120000-abcdef12/restaurar"))


class TestDiffConferidoNoServidor(unittest.TestCase):
    def setUp(self):
        self.vp = tempfile.mkdtemp(prefix="pegasus_cofre_")
        vault.ensure_vault(self.vp)
        self.rel = vault.create_note(self.vp, "01-Inbox", "Plano", "Versão 1.")

    def test_base_igual_grava_e_diferente_recusa(self):
        base = (Path(self.vp) / self.rel).read_text(encoding="utf-8")
        (Path(self.vp) / self.rel).write_text(base + "Editado no Obsidian.\n", encoding="utf-8")
        with self.assertRaises(vault.NotaMudou):
            vault.update_note(self.vp, self.rel, "# Plano\n\nVersão 2.\n", base=base)
        self.assertIn("Editado no Obsidian.", (Path(self.vp) / self.rel).read_text(encoding="utf-8"))
        atual = (Path(self.vp) / self.rel).read_text(encoding="utf-8")
        vault.update_note(self.vp, self.rel, "# Plano\n\nVersão 2.\n", base=atual.replace("\n", "\r\n"))
        self.assertIn("Versão 2.", (Path(self.vp) / self.rel).read_text(encoding="utf-8"))
        vault.update_note(self.vp, self.rel, "# Plano\n\nVersão 3.\n")  # sem base: como antes

    def test_memoria_com_base(self):
        atual = vault.read_memory(self.vp, max_chars=None)
        with self.assertRaises(vault.NotaMudou):
            vault.update_memory(self.vp, content=atual + "- novo\n", base="outra coisa")
        vault.update_memory(self.vp, content=atual + "- novo\n", base=atual)
        self.assertIn("- novo", vault.read_memory(self.vp, max_chars=None))


if __name__ == "__main__":
    unittest.main()
