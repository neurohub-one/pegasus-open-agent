"""Status do Pegasus (diagnostico.py): cada peça diz se funciona, o que falta ou se está quebrada,
sem chamar a internet e sem mostrar o valor de nenhuma chave."""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_status_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402
import diagnostico  # noqa: E402
import server  # noqa: E402

CHAVE = "gsk_TESTSECRETKEY1234567890abcd"


def _por_id(out):
    return {i["id"]: i for i in out["itens"]}


class TestStatus(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="pegasus_status_vault_"))
        self.cfg = {**config.load_config(), "obsidian_vault_path": str(self.tmp), "anthropic_api_key": "",
                    "gemini_api_key": "", "groq_api_key": "", "busca_semantica": False, "maos_pastas": "",
                    "pesquisa": "desligado", "opencode_cli_path": "", "local_ia_url": "desligado", "nvidia_api_key": ""}

    def test_sem_chave_nenhuma_a_conversa_fica_quebrada_e_diz_o_que_falta(self):
        it = _por_id(diagnostico.geral(self.cfg))
        self.assertEqual(it["conversa"]["estado"], "quebrado")
        self.assertIn("GROQ_API_KEY", it["conversa"]["configuracao"])
        self.assertEqual(it["modelo_groq"]["estado"], "falta")
        self.assertIn("Configurações", it["modelo_groq"]["como"])
        self.assertEqual(it["ditado"]["estado"], "falta")
        self.assertEqual(it["pesquisa"]["estado"], "desligado")
        self.assertEqual(it["vault"]["estado"], "ok")
        self.assertEqual(it["indice"]["estado"], "desligado")

    def test_so_groq_conversa_e_diz_a_ordem(self):
        it = _por_id(diagnostico.geral({**self.cfg, "groq_api_key": CHAVE}))
        self.assertEqual(it["conversa"]["estado"], "ok")
        self.assertIn("Groq", it["conversa"]["detalhe"])
        self.assertEqual(it["ditado"]["estado"], "ok")

    def test_nunca_mostra_a_chave(self):
        out = json.dumps(diagnostico.geral({**self.cfg, "groq_api_key": CHAVE, "anthropic_api_key": "sk-ant-segredo123"}))
        self.assertNotIn(CHAVE, out)
        self.assertNotIn("segredo123", out)

    def test_vault_inexistente_e_quebrado(self):
        it = _por_id(diagnostico.geral({**self.cfg, "obsidian_vault_path": str(self.tmp / "nao-existe")}))
        self.assertEqual(it["vault"]["estado"], "quebrado")
        self.assertIn("OBSIDIAN_VAULT_PATH", it["vault"]["como"])

    def test_uma_peca_com_defeito_nao_derruba_as_outras(self):
        with mock.patch.object(diagnostico, "_vault", side_effect=RuntimeError("boom")):
            out = diagnostico.geral(self.cfg)
        it = _por_id(out)
        self.assertEqual(it["vault"]["estado"], "quebrado")
        self.assertIn("conversa", it)
        self.assertEqual(sum(out["resumo"].values()), len(out["itens"]))


class TestRota(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        config.ensure_env()
        # Vault temporário: sem isso o teste usaria o caminho de exemplo do .env.example e criaria
        # uma pasta com esse nome dentro do repositório.
        cls.vault_tmp = tempfile.mkdtemp(prefix="pegasus_status_rota_")
        cls.patch_cfg = mock.patch.object(
            config, "load_config",
            side_effect=lambda _orig=config.load_config: {**_orig(), "obsidian_vault_path": cls.vault_tmp})
        cls.patch_cfg.start()
        cls.httpd = server.create_server(port=0)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.patch_cfg.stop()

    def test_rota(self):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/diagnostico", timeout=20) as r:
            d = json.loads(r.read())
        self.assertIn("resumo", d)
        self.assertTrue(any(i["id"] == "conversa" for i in d["itens"]))


if __name__ == "__main__":
    unittest.main()
