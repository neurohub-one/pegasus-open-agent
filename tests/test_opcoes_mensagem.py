"""Menu "+" da caixa de mensagem: escolhas que valem só para uma mensagem."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_opcoes_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import brain  # noqa: E402


class OpcoesDaMensagem(unittest.TestCase):
    CFG = {"gemini_api_key": "x", "groq_api_key": "y", "anthropic_api_key": "", "chat_provedor": "auto"}

    def test_auto_ou_vazio_nao_muda_nada(self):
        for valor in (None, "", "auto"):
            self.assertIs(brain.opcoes_da_mensagem(self.CFG, {"provedor": valor}), self.CFG)
        self.assertIs(brain.opcoes_da_mensagem(self.CFG, {}), self.CFG)

    def test_escolhe_provedor_com_chave_sem_mexer_no_original(self):
        cfg = brain.opcoes_da_mensagem(self.CFG, {"provedor": "groq"})
        self.assertEqual(cfg["chat_provedor"], "groq")
        self.assertEqual(self.CFG["chat_provedor"], "auto")

    def test_provedor_sem_chave_ou_desconhecido_e_erro(self):
        with self.assertRaisesRegex(ValueError, "Claude está sem chave"):
            brain.opcoes_da_mensagem(self.CFG, {"provedor": "claude"})
        with self.assertRaises(ValueError):
            brain.opcoes_da_mensagem(self.CFG, {"provedor": "openai"})


if __name__ == "__main__":
    unittest.main()
