"""Higiene do repositório: todo arquivo do Git precisa caber no Windows, e o Vault nunca nasce num caminho relativo.

Um arquivo com nome inválido no Windows (como `C:\\Users\\...\\MEMORIA.md` criado no Linux) faz o `git pull`
do Windows parar no meio, com "invalid path".
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_higiene_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import vault  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
PROIBIDOS = re.compile(r'[<>:"\\|?*\x00-\x1f]')
RESERVADOS = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


def problema_no_windows(caminho: str) -> str | None:
    for parte in caminho.split("/"):
        if PROIBIDOS.search(parte):
            return "caractere proibido no Windows"
        if parte.endswith((".", " ")):
            return "termina com ponto ou espaço"
        if parte.split(".")[0].lower() in RESERVADOS:
            return "nome reservado do Windows"
    return None


class TestNomesNoWindows(unittest.TestCase):
    def test_regra(self):
        self.assertIsNone(problema_no_windows("docs/VOZ.md"))
        self.assertIsNotNone(problema_no_windows("C:\\Users\\SEU_USUARIO\\OneDrive\\Documentos\\Pegasus/MEMORIA.md"))
        self.assertIsNotNone(problema_no_windows("pasta/aux.txt"))
        self.assertIsNotNone(problema_no_windows("pasta/nota."))

    def test_arquivos_do_git_cabem_no_windows(self):
        if not shutil.which("git") or not (RAIZ / ".git").exists():
            self.skipTest("fora de um repositório Git")
        saida = subprocess.run(["git", "-c", "core.quotepath=off", "ls-files", "-z"], cwd=RAIZ,
                               capture_output=True, check=True).stdout.decode("utf-8")
        ruins = [f"{c} ({p})" for c in saida.split("\0") if c and (p := problema_no_windows(c))]
        self.assertEqual(ruins, [], "Arquivos que quebram o git pull no Windows:\n" + "\n".join(ruins))


class TestVaultCaminhoCompleto(unittest.TestCase):
    def test_caminho_relativo_nao_cria_nada(self):
        with tempfile.TemporaryDirectory() as tmp:
            antes = os.getcwd()
            os.chdir(tmp)
            try:
                rel = "C:\\Users\\SEU_USUARIO\\OneDrive\\Documentos\\Pegasus" if os.sep == "/" else "pasta-relativa"
                self.assertFalse(vault.ensure_vault(rel))
                with self.assertRaises(ValueError):
                    vault.read_memory(rel)
                self.assertEqual(list(Path(tmp).iterdir()), [])
            finally:
                os.chdir(antes)

    def test_caminho_completo_funciona(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(vault.ensure_vault(str(Path(tmp) / "cofre")))


class TestEnvNovoSemExemplo(unittest.TestCase):
    def test_env_novo_nao_copia_caminho_de_exemplo(self):
        import config
        with tempfile.TemporaryDirectory() as tmp:
            env = Path(tmp) / ".env"
            with unittest.mock.patch.object(config, "ENV_PATH", env):
                config.ensure_env()
                texto = env.read_text(encoding="utf-8")
                self.assertNotIn("SEU_USUARIO", texto)
                self.assertEqual(config.load_config()["obsidian_vault_path"], config.DEFAULTS["obsidian_vault_path"])


if __name__ == "__main__":
    unittest.main()
