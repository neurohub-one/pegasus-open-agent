"""Controle de cota e limite de uso por provedor (Gemini incluído). Sem chamadas reais."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_cota_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import chat_store  # noqa: E402
import config  # noqa: E402
import cota  # noqa: E402
import custos  # noqa: E402
import providers  # noqa: E402
from providers import claude, gemini  # noqa: E402
from providers.base import ChatResult, ProviderError  # noqa: E402
from test_providers import CLAUDE_KEY, GEMINI_KEY, Patch  # noqa: E402

MSGS = [{"role": "user", "content": "x"}]


def limpar():
    chat_store.init()
    conn = custos._conn()
    conn.execute("DELETE FROM uso_ia")
    conn.commit()
    conn.close()
    cota.limpar_pausas()


def cfg_with(**over):
    cfg = config.load_config()
    cfg.update({"groq_api_key": "", "anthropic_api_key": CLAUDE_KEY, "gemini_api_key": GEMINI_KEY,
                "chat_provedor": "gemini", "groq_reserva_conversa": False, "limite_mensal_usd": "0",
                "modelos_reserva": "privados", "opencode_cli_path": "", "local_ia_url": "desligado", "nvidia_api_key": "",
                "cota_gemini_por_minuto": "0", "cota_gemini_por_dia": "0", "cota_gemini_tokens_dia": "0",
                "cota_claude_por_minuto": "0", "cota_claude_por_dia": "0", "cota_claude_tokens_dia": "0"})
    cfg.update(over)
    return cfg


def resposta(provider, model, tokens=10):
    return lambda cfg, **kw: ChatResult(text="ok", model=model, provider=provider,
                                        usage={"input_tokens": tokens, "output_tokens": tokens})


class TestCota(unittest.TestCase):
    def setUp(self):
        limpar()
        self.addCleanup(cota.limpar_pausas)
        p = Patch(self)
        p(claude, "chat", resposta("claude", "claude-opus-5-5"))
        p(gemini, "chat", resposta("gemini", "gemini-3.8-flash"))

    def test_gemini_primeiro_enquanto_tem_cota(self):
        cfg = cfg_with(cota_gemini_por_dia="2")
        self.assertEqual(providers.chat(cfg, system="s", messages=MSGS).provider, "gemini")
        self.assertEqual(providers.chat(cfg, system="s", messages=MSGS).provider, "gemini")
        # Terceira chamada: o Gemini bateu o limite do dia e a conversa segue no Claude.
        self.assertEqual(providers.chat(cfg, system="s", messages=MSGS).provider, "claude")
        e = cota.estado(cfg, "gemini")
        self.assertFalse(e["disponivel"])
        self.assertIn("chamadas por dia", e["motivo"])
        self.assertEqual(providers.status(cfg)["sem_cota"], {"gemini": e["motivo"]})
        # Subiu o limite: o Gemini volta sozinho.
        self.assertEqual(providers.chat({**cfg, "cota_gemini_por_dia": "10"}, system="s", messages=MSGS).provider,
                         "gemini")

    def test_limite_por_minuto_e_tokens(self):
        cfg = cfg_with(cota_gemini_por_minuto="1")
        providers.chat(cfg, system="s", messages=MSGS)
        self.assertIn("por minuto", cota.estado(cfg, "gemini")["motivo"])
        # Daqui a 61 s a janela do minuto já liberou.
        self.assertTrue(cota.estado(cfg, "gemini", agora=time.time() + 61)["disponivel"])
        cfg = cfg_with(cota_gemini_tokens_dia="20")
        self.assertIn("tokens por dia", cota.estado(cfg, "gemini")["motivo"])  # 1 chamada = 20 tokens

    def test_429_pausa_e_segue_no_proximo(self):
        chamadas = []

        def sem_cota(cfg, **kw):
            chamadas.append(1)
            raise ProviderError("Limite de uso do Gemini atingido.", code="gemini_http_429", upstream_status=429,
                                provider="gemini")
        Patch(self)(gemini, "chat", sem_cota)
        cfg = cfg_with()
        self.assertEqual(providers.chat(cfg, system="s", messages=MSGS).provider, "claude")
        self.assertEqual(len(chamadas), 1)
        # Em pausa: nem tenta o Gemini na próxima.
        self.assertEqual(providers.chat(cfg, system="s", messages=MSGS).provider, "claude")
        self.assertEqual(len(chamadas), 1)
        self.assertIn("volta em", cota.estado(cfg, "gemini")["motivo"])
        self.assertTrue(cota.estado(cfg, "gemini", agora=time.time() + 61)["disponivel"])

    def test_pausa_dobra_e_zera_com_resposta_boa(self):
        t = 1000.0
        self.assertEqual(cota.pausar("gemini", t), 60)
        self.assertEqual(cota.pausar("gemini", t), 120)
        self.assertEqual(cota.pausar("gemini", t), 240)
        for _ in range(10):
            dur = cota.pausar("gemini", t)
        self.assertEqual(dur, cota.PAUSA_MAXIMA)
        cota.liberar("gemini")
        self.assertEqual(cota.pausar("gemini", t), 60)

    def test_todos_sem_cota(self):
        cfg = cfg_with(cota_gemini_por_dia="1", cota_claude_por_dia="1")
        providers.chat(cfg, system="s", messages=MSGS)
        providers.chat(cfg, system="s", messages=MSGS)
        with self.assertRaises(ProviderError) as cm:
            providers.chat(cfg, system="s", messages=MSGS)
        self.assertEqual(cm.exception.code, "cota_esgotada")
        self.assertIn("Gemini", cm.exception.message)

    def test_zero_e_sem_limite(self):
        cfg = cfg_with()
        for _ in range(5):
            self.assertEqual(providers.chat(cfg, system="s", messages=MSGS).provider, "gemini")
        self.assertTrue(cota.estado(cfg, "gemini")["disponivel"])

    def test_config(self):
        saved = config.ENV_PATH
        config.ENV_PATH = Path(tempfile.mkdtemp()) / ".env"
        self.addCleanup(setattr, config, "ENV_PATH", saved)
        cfg = config.save_config({"cota_gemini_por_dia": "500"})
        self.assertEqual(cota.limites(cfg, "gemini")["por_dia"], 500)
        self.assertEqual(config.public_config(cfg)["cotas"]["gemini"]["por_dia"], "500")
        with self.assertRaises(ValueError):
            config.save_config({"cota_gemini_por_dia": "-1"})
        with self.assertRaises(ValueError):
            config.save_config({"cota_groq_por_minuto": "muito"})
        self.assertEqual(cota.limites({"cota_groq_por_dia": "xx"}, "groq")["por_dia"], 0)  # a Groq avisa o do dia


if __name__ == "__main__":
    unittest.main()
