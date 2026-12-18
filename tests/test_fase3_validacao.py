"""Correções do teste da Fase 3: captura garantida, memória adaptativa, Groq gratuito (413) e logs sem org_id."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_valid_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import brain  # noqa: E402
import chat_store  # noqa: E402
import config  # noqa: E402
import vault  # noqa: E402
from providers import groq  # noqa: E402
from test_providers import CLAUDE_KEY, GROQ_KEY, FakeGroq, cfg_with  # noqa: E402


class BaseVault(unittest.TestCase):
    def setUp(self):
        self.vp = str(Path(tempfile.mkdtemp(prefix="pegasus_valid_vault_")) / "Vault")
        vault.ensure_vault(self.vp)
        chat_store.init()

    def cfg(self, **over):
        return cfg_with(obsidian_vault_path=self.vp, **over)

    def inbox(self):
        return sorted(p.name for p in (Path(self.vp) / "01-Inbox").glob("*.md"))


class TestCapturaGarantida(BaseVault):
    def test_pedido_de_captura(self):
        self.assertTrue(brain.pedido_de_captura("Anota essa ideia: app de receitas"))
        self.assertTrue(brain.pedido_de_captura("salva na inbox: curso de café"))
        self.assertTrue(brain.pedido_de_captura("registra esta ideia de podcast"))
        self.assertFalse(brain.pedido_de_captura("o que você acha da ideia de podcast?"))
        self.assertFalse(brain.pedido_de_captura("salva na memória que eu prefiro tópicos"))

    def test_modelo_nao_chama_ferramenta_sistema_grava(self):
        FakeGroq(self, [{"content": "Anotei sua ideia na Inbox!"}])
        out = brain.handle_chat(self.cfg(groq_api_key=GROQ_KEY),
                                {"message": "Anota essa ideia: assinatura de café especial para escritórios"})
        acts = [a for a in out["assistant_message"]["actions"] if a["type"] == "create_note"]
        self.assertEqual(len(acts), 1)
        self.assertTrue(acts[0]["path"].startswith("01-Inbox/"))
        texto = (Path(self.vp) / acts[0]["path"]).read_text(encoding="utf-8")
        self.assertIn("assinatura de café especial para escritórios", texto)
        self.assertIn("Ideia salva na Inbox pelo Pegasus", out["assistant_message"]["content"])
        self.assertEqual(len(self.inbox()), 1)

    def test_modelo_chama_ferramenta_sem_duplicar(self):
        FakeGroq(self, [
            {"content": "", "tool_calls": [("create_note", {"folder": "01-Inbox", "title": "Café para escritórios",
                                                             "body": "Ideia."})]},
            {"content": "Anotei na sua Inbox."},
        ])
        out = brain.handle_chat(self.cfg(groq_api_key=GROQ_KEY), {"message": "Anota essa ideia: café para escritórios"})
        self.assertEqual(len(self.inbox()), 1)
        self.assertNotIn("Pegasus:", out["assistant_message"]["content"])

    def test_falsa_confirmacao_sem_captura_explicita_ganha_aviso(self):
        FakeGroq(self, [{"content": "Pronto, salvei tudo no seu Vault."}])
        out = brain.handle_chat(self.cfg(groq_api_key=GROQ_KEY), {"message": "gostei disso"})
        self.assertIn("nada foi gravado no Vault", out["assistant_message"]["content"])
        self.assertEqual(self.inbox(), [])

    def test_prompt_tem_regra_de_honestidade(self):
        self.assertIn("nunca diga que salvou", brain.SYSTEM_PROMPT)


class TestMemoriaAdaptativa(BaseVault):
    def test_fato_entra_na_secao_e_vira_chip(self):
        r = brain.execute_actions(self.vp, [{"type": "update_memory", "secao": "Foco Atual e Critérios de Decisão",
                                             "append": "Prioriza ideias que dão dinheiro em até 30 dias."}])[0]
        self.assertEqual(r["type"], "update_memory")
        self.assertIn("Foco Atual e Critérios de Decisão: Prioriza ideias", r["title"])
        mem = vault.read_memory(self.vp, max_chars=None)
        secao = mem.split("## Foco Atual e Critérios de Decisão", 1)[1].split("\n## ", 1)[0]
        self.assertIn("- Prioriza ideias que dão dinheiro em até 30 dias.", secao)

    def test_secao_criada_em_memoria_antiga(self):
        Path(self.vp, vault.MEMORY_FILE).write_text("# Memória\n\n## Perfil e Estilo\n- Direto.\n", encoding="utf-8")
        vault.update_memory(self.vp, append="Valida ideias com 5 clientes antes.", secao="Como Pesquiso e Valido Ideias")
        mem = vault.read_memory(self.vp, max_chars=None)
        self.assertIn("## Como Pesquiso e Valido Ideias\n- Valida ideias com 5 clientes antes.", mem)

    def test_sem_repeticao_e_sem_segredo(self):
        vault.update_memory(self.vp, append="Prefere tópicos curtos.", secao="Como Compreendo e Prefiro Respostas")
        with self.assertRaises(ValueError):
            vault.update_memory(self.vp, append="prefere tópicos curtos", secao="Como Compreendo e Prefiro Respostas")
        with self.assertRaises(ValueError):
            vault.update_memory(self.vp, append="Minha chave é gsk_ABCDEF1234567890")
        with self.assertRaises(ValueError):
            vault.update_memory(self.vp, append="org_01abcdef123456 é a organização")
        self.assertEqual(vault.read_memory(self.vp, max_chars=None).count("tópicos curtos"), 1)

    def test_schema_tem_secoes(self):
        tool = next(t for t in brain.TOOLS if t["name"] == "update_memory")
        self.assertEqual(tool["input_schema"]["properties"]["secao"]["enum"], list(vault.MEMORY_SECTIONS))
        self.assertIsNone(brain.validar_entrada("update_memory", {"append": "x", "secao": "Decisões Permanentes"}))
        self.assertIsNotNone(brain.validar_entrada("update_memory", {"append": "x", "secao": "Outra"}))


class TestGroqGratuito(BaseVault):
    def test_redact_org_id(self):
        msg = "Rate limit reached in organization `org_01jabcXYZ987` on tokens per minute"
        self.assertNotIn("org_01jabcXYZ987", config.redact(msg))
        self.assertIn("org_••••", config.redact(msg))

    def test_413_faz_fallback(self):
        err = groq.GroqError("Request too large", upstream_status=413)
        self.assertTrue(groq._should_fallback(err))

    def test_saida_limitada_pelo_tpm(self):
        msgs = [{"role": "user", "content": "x" * 12000}]  # ~3.750 tokens de entrada
        teto = groq.max_saida(msgs, None, "longo")
        self.assertLessEqual(groq.estimar_tokens(msgs) + teto, groq.TPM_ALVO)
        self.assertEqual(groq.max_saida([{"role": "user", "content": "x" * 60000}], None, "longo"), groq.SAIDA_MINIMA)

    def test_modo_compacto_so_com_groq_ativo(self):
        self.assertTrue(brain.modo_compacto(self.cfg(groq_api_key=GROQ_KEY)))
        self.assertFalse(brain.modo_compacto(self.cfg(groq_api_key=GROQ_KEY, anthropic_api_key=CLAUDE_KEY)))

    def _vault_cheio(self):
        for i in range(12):
            vault.create_note(self.vp, "01-Inbox", f"Ideia {i}",
                              f"---\ntipo: inbox\n---\n# Ideia {i}\n\n" + ("texto longo da ideia " * 300))

    def _pedido_cabe(self, payload, sent):
        tokens = groq.estimar_tokens(sent["messages"], sent.get("tools"))
        self.assertLessEqual(tokens + sent["max_completion_tokens"], groq.TPM_ALVO, payload)

    def test_pensar_mais_esquema_e_avaliar_cabem(self):
        self._vault_cheio()
        cfg = self.cfg(groq_api_key=GROQ_KEY)
        pedidos = [
            {"message": "compare as ideias a fundo", "raciocinio": "longo"},
            {"message": "faz um esquema do fluxo dessas ideias", "visual": True},
            {"mode": "avaliar", "message": "Avalie as ideias da minha Inbox com Retorno, Velocidade e Esforço, "
                                           "compare as opções e grave as avaliações e a decisão no Vault."},
        ]
        for p in pedidos:
            fake = FakeGroq(self, [{"content": "ok"}])
            brain.handle_chat(cfg, p)
            sent = fake.sent[0]
            self._pedido_cabe(p, sent)
            nomes = {t["function"]["name"] for t in sent["tools"]}
            self.assertNotIn("pesquisar_web", nomes)  # SearXNG fora do ar no teste


if __name__ == "__main__":
    unittest.main()
