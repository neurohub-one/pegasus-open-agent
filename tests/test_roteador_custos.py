"""Fase 1, PR 4: roteador (curto/longo), conferente e custo com limite mensal. Sem chamadas reais."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_rc_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import brain  # noqa: E402
import chat_store  # noqa: E402
import config  # noqa: E402
import conferente  # noqa: E402
import custos  # noqa: E402
import providers  # noqa: E402
import roteador  # noqa: E402
import vault  # noqa: E402
from providers import claude, gemini  # noqa: E402
from providers.base import ChatResult, ProviderError  # noqa: E402
from test_providers import CLAUDE_KEY, GEMINI_KEY, GROQ_KEY, FakeGroq, Patch  # noqa: E402


def cfg_with(vp, **over):
    cfg = config.load_config()
    cfg.update({"obsidian_vault_path": vp, "busca_semantica": False, "groq_api_key": "", "anthropic_api_key": "",
                "gemini_api_key": "", "chat_provedor": "auto", "groq_reserva_conversa": False,
                "conferente": "auto", "limite_mensal_usd": "10"})
    # A suíte inteira roda no mesmo processo e no mesmo banco: sem isso, a cota de 30 chamadas por minuto da
    # Groq estoura no meio dos testes (a cota tem testes próprios em test_cota.py).
    cfg.update({f"cota_{p}_{c}": "0" for p in ("groq", "gemini", "claude") for c in ("por_minuto", "por_dia", "tokens_dia")})
    cfg.update(over)
    return cfg


class TestRoteador(unittest.TestCase):
    def test_regras(self):
        d = roteador.decidir
        self.assertEqual(d("oi, tudo bem?")["raciocinio"], "curto")
        self.assertEqual(d("anota: app de café")["raciocinio"], "curto")
        self.assertEqual(d("Qual escolher entre as duas ideias?")["raciocinio"], "longo")
        self.assertEqual(d("vale a pena investir nisso?")["raciocinio"], "longo")
        self.assertEqual(d("Compare os riscos")["raciocinio"], "longo")
        self.assertEqual(d("oi", mode="avaliar")["raciocinio"], "longo")
        self.assertEqual(d("x" * 700)["raciocinio"], "longo")
        self.assertEqual(d("decide por mim", forcar="curto"), {"raciocinio": "curto", "motivo": "escolhido na tela"})
        self.assertEqual(d("oi", forcar="longo")["raciocinio"], "longo")
        # Perguntas casuais com "por que" ou "avalia" não pagam raciocínio longo (o botão cobre isso).
        self.assertEqual(d("por que o céu é azul?")["raciocinio"], "curto")
        self.assertEqual(d("avalia essa frase")["raciocinio"], "curto")


class TestCustos(unittest.TestCase):
    def setUp(self):
        chat_store.init()
        conn = custos._conn()
        conn.execute("DELETE FROM uso_ia")
        conn.commit()
        conn.close()

    def test_calculo_em_python(self):
        cfg = config.load_config()
        usage = {"input_tokens": 1_000_000, "output_tokens": 100_000, "cache_read_input_tokens": 500_000}
        # Opus 5.5: 500k sem cache x $4 + 500k de cache x $0,20 + 100k de saída x $20
        self.assertAlmostEqual(custos.custo(cfg, "claude", "claude-opus-5-5", usage), 2.0 + 0.1 + 2.0)
        # Escrita no cache: 1,25x o preço de entrada.
        escrita = {"input_tokens": 1_000_000, "output_tokens": 0, "cache_creation_input_tokens": 1_000_000}
        self.assertAlmostEqual(custos.custo(cfg, "claude", "claude-opus-5-5", escrita), 5.0)
        self.assertEqual(custos.custo(cfg, "groq", "openai/gpt-oss-120b", usage), 0.0)
        self.assertEqual(custos.custo({**cfg, "gemini_preco_entrada_usd": "0.5", "gemini_preco_saida_usd": "3"},
                                      "gemini", "gemini-3.8-flash", {"input_tokens": 2_000_000, "output_tokens": 0}), 1.0)
        self.assertIsNone(custos.preco(cfg, "claude", "modelo-desconhecido"))

    def test_registro_resumo_e_limite(self):
        p = Patch(self)
        p(claude, "chat", lambda cfg, **kw: ChatResult(text="ok", model="claude-opus-5-5", provider="claude",
                                                      usage={"input_tokens": 1_000_000, "output_tokens": 0}))
        p(gemini, "chat", lambda cfg, **kw: ChatResult(text="ok", model="gemini-3.8-flash", provider="gemini",
                                                      usage={"input_tokens": 10, "output_tokens": 5}))
        cfg = cfg_with("", anthropic_api_key=CLAUDE_KEY, gemini_api_key=GEMINI_KEY, limite_mensal_usd="5")
        msgs = [{"role": "user", "content": "x"}]
        r = providers.chat(cfg, system="s", messages=msgs)
        self.assertEqual((r.provider, r.usage["custo_usd"]), ("claude", 4.0))
        resumo = custos.resumo(cfg)
        self.assertEqual((resumo["total_usd"], resumo["limite_usd"], resumo["percentual"]), (4.0, 5.0, 80.0))
        providers.chat(cfg, system="s", messages=msgs)  # passa do limite: US$ 8
        self.assertTrue(custos.bloqueia_pagos(cfg))
        # Acima do limite: o Claude (pago) sai da cadeia; o Gemini sem preço configurado (gratuito) continua.
        self.assertEqual(providers.chat(cfg, system="s", messages=msgs).provider, "gemini")
        with self.assertRaises(ProviderError) as cm:
            providers.chat({**cfg, "gemini_api_key": ""}, system="s", messages=msgs)
        self.assertEqual(cm.exception.code, "limite_mensal")
        self.assertFalse(custos.bloqueia_pagos({**cfg, "limite_mensal_usd": "0"}))  # 0 = sem limite

    def test_config_limite(self):
        saved = config.ENV_PATH
        config.ENV_PATH = Path(tempfile.mkdtemp()) / ".env"
        self.addCleanup(setattr, config, "ENV_PATH", saved)
        self.assertEqual(config.save_config({"limite_mensal_usd": "12,5"})["limite_mensal_usd"], "12.5")
        with self.assertRaises(ValueError):
            config.save_config({"limite_mensal_usd": "-1"})
        with self.assertRaises(ValueError):
            config.save_config({"conferente": "talvez"})


class TestConferente(unittest.TestCase):
    def setUp(self):
        self.vp = str(Path(tempfile.mkdtemp(prefix="pegasus_conf_")) / "Vault")
        vault.ensure_vault(self.vp)
        (Path(self.vp) / "01-Inbox" / "cafe.md").write_text(
            "---\ntipo: inbox\n---\n# Clube do café\n\nRetorno estimado 6.\n", encoding="utf-8")
        chat_store.init()

    def test_quando_roda(self):
        import contexto
        cfg = cfg_with(self.vp)
        ctx = contexto.montar(cfg, "clube do café", "rapido")
        self.assertTrue(conferente.deve_conferir(cfg, "longo", "rapido", ctx))
        self.assertFalse(conferente.deve_conferir(cfg, "curto", "rapido", ctx))
        self.assertTrue(conferente.deve_conferir({**cfg, "conferente": "sempre"}, "curto", "rapido", ctx))
        self.assertFalse(conferente.deve_conferir({**cfg, "conferente": "desligado"}, "longo", "avaliar", ctx))
        vazio = contexto.montar(cfg, "assunto sem nota nenhuma", "rapido")
        self.assertFalse(conferente.deve_conferir(cfg, "longo", "rapido", vazio))

    def test_avisa_quando_nao_bate(self):
        fake = FakeGroq(self, [
            {"content": "Você deu Retorno 9 ao clube do café [N1]."},
            {"content": '{"ok": false, "problemas": [{"trecho": "Retorno 9", "motivo": "a nota diz 6"}]}'},
        ])
        cfg = cfg_with(self.vp, groq_api_key=GROQ_KEY)
        out = brain.handle_chat(cfg, {"message": "qual retorno eu dei ao clube do café?", "raciocinio": "longo"})
        content = out["assistant_message"]["content"]
        self.assertIn("**Conferente:**", content)
        self.assertIn("a nota diz 6", content)
        meta = chat_store.get_messages(out["chat_id"])[-1]["meta"]
        self.assertFalse(meta["conferente"]["ok"])
        self.assertEqual(meta["rota"], "escolhido na tela")
        # O conferente recebeu as fontes e a resposta, sem ferramentas.
        sent = fake.sent[1]
        self.assertNotIn("tools", sent)
        self.assertIn("Retorno estimado 6.", sent["messages"][-1]["content"])

    def test_resposta_que_bate_fica_igual(self):
        FakeGroq(self, [{"content": "Você estimou Retorno 6 [N1]."}, {"content": '{"ok": true, "problemas": []}'}])
        out = brain.handle_chat(cfg_with(self.vp, groq_api_key=GROQ_KEY),
                                {"message": "clube do café", "raciocinio": "longo"})
        self.assertEqual(out["assistant_message"]["content"], "Você estimou Retorno 6 [N1].")

    def test_conferente_quebrado_nao_derruba(self):
        FakeGroq(self, [{"content": "Resposta [N1]."}, {"content": "não sei responder em JSON"}])
        out = brain.handle_chat(cfg_with(self.vp, groq_api_key=GROQ_KEY),
                                {"message": "clube do café", "raciocinio": "longo"})
        self.assertEqual(out["assistant_message"]["content"], "Resposta [N1].")


if __name__ == "__main__":
    unittest.main(verbosity=2)
