"""Curadoria da resposta (curadoria.py) e conferente com modelo forte quando quem respondeu foi um fraco."""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path
from types import SimpleNamespace

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_curadoria_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import brain  # noqa: E402
import chat_store  # noqa: E402
import conferente  # noqa: E402
import curadoria  # noqa: E402
import vault  # noqa: E402
from test_providers import CLAUDE_KEY, GROQ_KEY, VAULT, FakeGroq, cfg_with  # noqa: E402


class TestRegras(unittest.TestCase):
    def test_citacao_sem_fonte_sai_do_texto(self):
        t, n = curadoria.limpar_citacoes("Isso está na nota [N1] e na [N9]. Fonte [S2] e [S7].", {"N1"}, {"S2"})
        self.assertEqual(t, "Isso está na nota [N1] e na. Fonte [S2] e.")
        self.assertEqual(n, 2)

    def test_disse_que_gravou(self):
        for sim in ("Anotei na sua Inbox.", "Pronto, salvei a ideia.", "Criei uma nota com isso.",
                    "Já está salva no Vault.", "Atualizei sua memória."):
            self.assertTrue(curadoria.disse_que_gravou(sim), sim)
        for nao in ("Quer que eu anote?", "Você pode salvar isso depois.", "Posso registrar na Inbox.",
                    "A nota fala de salvar dinheiro."):
            self.assertFalse(curadoria.disse_que_gravou(nao), nao)

    def test_disse_que_pesquisou(self):
        self.assertTrue(curadoria.disse_que_pesquisou("Pesquisei na internet e achei três opções."))
        self.assertTrue(curadoria.disse_que_pesquisou("Segundo a pesquisa, o preço caiu."))
        self.assertFalse(curadoria.disse_que_pesquisou("Quer que eu pesquise na web?"))
        self.assertFalse(curadoria.disse_que_pesquisou("Encontrei duas notas parecidas."))

    def test_revisar_so_avisa_quando_nao_fez(self):
        t, meta = curadoria.revisar("Anotei na Inbox.", validas_n=set(), validas_s=set(), gravou=True, pesquisou=False)
        self.assertEqual((t, meta["avisos"]), ("Anotei na Inbox.", []))
        t, meta = curadoria.revisar("Anotei na Inbox.", validas_n=set(), validas_s=set(), gravou=False, pesquisou=False)
        self.assertIn("nada foi salvo", t)
        self.assertEqual(meta["avisos"], ["acao_sem_gravacao"])


class TestConferente(unittest.TestCase):
    def setUp(self):
        self.ctx = SimpleNamespace(pecas=[SimpleNamespace(tipo="nota", id="N1")])

    def test_resposta_de_modelo_fraco_e_conferida_por_um_forte(self):
        cfg = cfg_with(groq_api_key=GROQ_KEY, anthropic_api_key=CLAUDE_KEY, conferente="auto")
        self.assertTrue(conferente.deve_conferir(cfg, "curto", "rapido", self.ctx, provider="groq"))
        self.assertEqual(conferente.cadeia(cfg, "groq"), ["claude"])
        self.assertFalse(conferente.deve_conferir(cfg, "curto", "rapido", self.ctx, provider="claude"))
        self.assertEqual(conferente.cadeia(cfg, "claude"), ["claude"])

    def test_so_groq_confere_com_o_outro_modelo(self):
        cfg = cfg_with(groq_api_key=GROQ_KEY, conferente="auto", groq_chat_model="openai/gpt-oss-120b",
                       groq_fallback_model="qwen/qwen3.8-27b")
        # só com a Groq, a conferência cruzada gasta pedido do limite diário: fica para o raciocínio longo
        self.assertFalse(conferente.deve_conferir(cfg, "curto", "rapido", self.ctx, provider="groq"))
        self.assertTrue(conferente.deve_conferir(cfg, "longo", "rapido", self.ctx, provider="groq"))
        self.assertEqual(conferente.cadeia(cfg, "groq"), ["groq"])
        self.assertEqual(conferente.outro_groq(cfg, "openai/gpt-oss-120b"), "qwen/qwen3.8-27b")
        self.assertEqual(conferente.outro_groq(cfg, "qwen/qwen3.8-27b"), "openai/gpt-oss-120b")
        vistos = []

        def fake_chat(cfg_, **kw):
            vistos.append((cfg_["groq_chat_model"], cfg_["groq_fallback_model"], kw["chain"]))
            return SimpleNamespace(text='{"ok": false, "problemas": [{"trecho": "x", "motivo": "y"}]}',
                                   model=cfg_["groq_chat_model"], usage={})
        ctx = SimpleNamespace(pecas=self.ctx.pecas, texto="FONTE", nivel="forte")
        with mock.patch.object(conferente.providers, "chat", fake_chat):
            out = conferente.conferir(cfg, "resposta", ctx, "groq", "openai/gpt-oss-120b")
        self.assertEqual(vistos, [("qwen/qwen3.8-27b", "", ["groq"])])  # o outro modelo, sem reserva
        self.assertFalse(out["ok"])

    def test_so_groq_com_um_modelo_so_nao_confere(self):
        cfg = cfg_with(groq_api_key=GROQ_KEY, conferente="auto", groq_chat_model="openai/gpt-oss-120b",
                       groq_fallback_model="")
        self.assertFalse(conferente.deve_conferir(cfg, "curto", "rapido", self.ctx, provider="groq"))
        ctx = SimpleNamespace(pecas=self.ctx.pecas, texto="FONTE", nivel="forte")
        self.assertIsNone(conferente.conferir(cfg, "resposta", ctx, "groq", "openai/gpt-oss-120b"))

    def test_temperatura_menor_na_groq(self):
        self.assertEqual(brain._temperatura("rapido", None, "groq"), 0.3)
        self.assertEqual(brain._temperatura("rapido", None, "claude"), 0.5)
        self.assertEqual(brain._temperatura("avaliar", None, "groq"), 0.3)
        self.assertEqual(brain._temperatura("rapido", SimpleNamespace(grupo="ampliar"), "groq"), 0.6)

    def test_desligado_vale(self):
        cfg = cfg_with(groq_api_key=GROQ_KEY, anthropic_api_key=CLAUDE_KEY, conferente="desligado")
        self.assertFalse(conferente.deve_conferir(cfg, "longo", "avaliar", self.ctx, provider="groq"))


class TestNoChat(unittest.TestCase):
    def setUp(self):
        vault.ensure_vault(str(VAULT))
        chat_store.init()

    def test_modelo_que_diz_que_anotou_sem_anotar(self):
        # mesmo depois do pedido para gravar de verdade, o modelo insiste e não chama a ferramenta
        FakeGroq(self, [{"content": "Anotei na sua Inbox, como está na nota [N42]."},
                        {"content": "Anotei na sua Inbox, como está na nota [N42]."}])
        out = brain.handle_chat(cfg_with(groq_api_key=GROQ_KEY, pesquisa="desligado"),
                                {"message": "anota: clube do livro"})
        texto = out["assistant_message"]["content"]
        self.assertNotIn("[N42]", texto)
        self.assertIn("nada foi salvo no Vault", texto)
        self.assertEqual(out["assistant_message"]["meta"]["curadoria"],
                         {"citacoes_removidas": 1, "avisos": ["acao_sem_gravacao"]})

    def test_disse_que_salvou_e_grava_de_verdade_na_segunda_chance(self):
        # Visto no PC do Lucas (21/12): o Gemini escreveu "Ideia capturada e salva no Inbox com sucesso!" sem
        # chamar a ferramenta. Agora o Pegasus pede uma vez que ele grave de verdade.
        fake = FakeGroq(self, [
            {"content": "Ideia capturada e salva no Inbox com sucesso!"},
            {"content": "Anotei no Inbox.", "tool_calls": [("create_note", {
                "folder": "01-Inbox", "title": "Curso de fermentação natural",
                "body": "Ideia: vender um curso online de fermentação natural."})]},
        ])
        out = brain.handle_chat(cfg_with(groq_api_key=GROQ_KEY, pesquisa="desligado"),
                                {"message": "ideia solta: curso online de fermentação natural"})
        texto = out["assistant_message"]["content"]
        self.assertEqual(texto, "Anotei no Inbox.")
        caminhos = [a.get("path") for a in out["assistant_message"]["actions"]]
        self.assertTrue(any(p and p.startswith("01-Inbox/") for p in caminhos), caminhos)
        self.assertIn("nenhuma ferramenta foi chamada", json.dumps(fake.sent[-1]["messages"], ensure_ascii=False))

    def test_resposta_honesta_fica_como_esta(self):
        FakeGroq(self, [{"content": "Ainda não tenho nada sobre isso nas suas notas."}])
        out = brain.handle_chat(cfg_with(groq_api_key=GROQ_KEY, pesquisa="desligado"), {"message": "o que eu sei de X?"})
        self.assertEqual(out["assistant_message"]["content"], "Ainda não tenho nada sobre isso nas suas notas.")
        self.assertNotIn("curadoria", out["assistant_message"].get("meta") or {})


if __name__ == "__main__":
    unittest.main()
