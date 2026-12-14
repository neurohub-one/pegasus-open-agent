"""Testes da varredura de segredos (scripts/check_secrets.py).

Os valores "reais" são montados em tempo de execução para que este arquivo
não contenha nenhum segredo literal e passe na própria varredura.
"""
import importlib.util
import random
import string
import unittest
from pathlib import Path

_SPEC = importlib.util.spec_from_file_location(
    "check_secrets", Path(__file__).resolve().parent.parent / "scripts" / "check_secrets.py")
cs = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(cs)

_rng = random.Random(42)


def _rand(n):
    return "".join(_rng.choice(string.ascii_letters + string.digits) for _ in range(n))


class TestCheckSecrets(unittest.TestCase):
    def kinds(self, text, path="x.py"):
        return [f[2] for f in cs.scan_text(path, text)]

    def test_detecta_chaves_reais(self):
        for prefix, n in (("gsk" + "_", 52), ("sk-" + "ant-api03-", 90), ("nv" + "api-", 64), ("AI" + "za", 35)):
            with self.subTest(prefix=prefix):
                self.assertTrue(self.kinds(f'KEY="{prefix}{_rand(n)}"'), prefix)

    def test_nao_imprime_chave_inteira(self):
        key = "gsk" + "_" + _rand(52)
        found = cs.scan_text("a.py", key)
        self.assertNotIn(key, found[0][3])

    def test_ignora_placeholders_e_testes(self):
        self.assertEqual(self.kinds("GROQ_API_KEY=gsk_coloque_sua_chave_aqui"), [])
        self.assertEqual(self.kinds('FAKE = "gsk_TESTSECRETKEY1234567890abcd"'), [])

    def test_caminho_pessoal(self):
        user = "fulano" + "123"
        self.assertEqual(self.kinds("C:\\Users\\" + user + "\\Documents"), ["caminho pessoal"])
        self.assertEqual(self.kinds("C:\\\\Users\\\\" + user + "\\\\x"), ["caminho pessoal"])
        self.assertEqual(self.kinds("C:\\Users\\SEU_USUARIO\\Documents"), [])
        self.assertEqual(self.kinds("%USERPROFILE%\\Documents"), [])

    def test_arquivos_proibidos(self):
        for p in (".env", "app/.env", ".env.lucas", "data/chats.db", "x.sqlite", "chave.pem", "logs/a.txt"):
            with self.subTest(p=p):
                self.assertTrue(cs.check_filename(p), p)
        for p in (".env.example", "config.py", "docs/SPEC.md"):
            with self.subTest(p=p):
                self.assertFalse(cs.check_filename(p), p)

    def test_marcador_de_excecao(self):
        line = "gsk" + "_" + _rand(52) + "  # " + cs.ALLOW_MARK
        self.assertEqual(self.kinds(line), [])


if __name__ == "__main__":
    unittest.main()
