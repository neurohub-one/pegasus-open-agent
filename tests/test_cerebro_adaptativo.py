"""Cérebro adaptativo no Obsidian: perfil evolutivo no MEMORIA.md (topo da seção, sem corte, atualização sem
duplicar, sem segredos) e captura real em 01-Inbox (proativa, fluxo Inbox → 02 → 03, zero falsa confirmação).

Tudo roda num Vault temporário isolado: nenhum teste toca o Vault real do usuário."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_cerebro_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import brain  # noqa: E402
import chat_store  # noqa: E402
import vault  # noqa: E402
from test_providers import GROQ_KEY, FakeGroq, cfg_with  # noqa: E402

RESPOSTAS = "Como Compreendo e Prefiro Respostas"
TRABALHO = "Meu Jeito de Trabalhar e Produtividade"
PESQUISA = "Como Pesquiso e Valido Ideias"
FOCO = "Foco Atual e Critérios de Decisão"
DECISOES = "Decisões Permanentes"


class BaseVault(unittest.TestCase):
    def setUp(self):
        self.vp = str(Path(tempfile.mkdtemp(prefix="pegasus_cerebro_vault_")) / "Vault")
        vault.ensure_vault(self.vp)
        chat_store.init()

    def cfg(self):
        return cfg_with(obsidian_vault_path=self.vp, groq_api_key=GROQ_KEY)

    def pasta(self, nome):
        return sorted(p.name for p in (Path(self.vp) / nome).glob("*.md"))

    def memoria(self):
        return vault.read_memory(self.vp, max_chars=None)

    def secao(self, nome):
        return self.memoria().split(f"## {nome}\n", 1)[1].split("\n## ", 1)[0]


class TestPerfilEvolutivo(BaseVault):
    def test_memoria_nova_tem_as_secoes_do_perfil(self):
        mem = self.memoria()
        for nome in (RESPOSTAS, TRABALHO, PESQUISA, FOCO, DECISOES):
            self.assertIn(f"## {nome}", mem)
        self.assertEqual(vault.MEMORY_SECTIONS[:5], (RESPOSTAS, TRABALHO, PESQUISA, FOCO, DECISOES))

    def test_fato_novo_entra_no_topo_da_secao(self):
        vault.update_memory(self.vp, append="Usa o Obsidian para tudo.", secao=TRABALHO)
        vault.update_memory(self.vp, append="Trabalha em blocos de 50 minutos.", secao=TRABALHO)
        itens = [l for l in self.secao(TRABALHO).split("\n") if l.startswith("- ")]
        self.assertEqual(itens[:2], ["- Trabalha em blocos de 50 minutos.", "- Usa o Obsidian para tudo."])

    def test_recentes_nao_sao_cortados_acima_de_2500_chars(self):
        for i in range(30):  # memória grande e antiga em todas as seções
            for nome in (RESPOSTAS, TRABALHO, PESQUISA, FOCO, DECISOES):
                vault.update_memory(self.vp, append=f"Fato antigo {i} de {nome} com bastante texto para ocupar.",
                                    secao=nome)
        novos = {nome: f"Aprendizado mais recente sobre {nome.lower()}." for nome in
                 (RESPOSTAS, TRABALHO, PESQUISA, FOCO, DECISOES)}
        for nome, fato in novos.items():
            vault.update_memory(self.vp, append=fato, secao=nome)
        self.assertGreater(len(self.memoria()), 2500 * 3)
        ctx = vault.read_memory(self.vp)  # o que vai para o modelo
        self.assertLessEqual(len(ctx), vault.MEMORY_CONTEXT_CHARS)
        for fato in novos.values():
            self.assertIn(fato, ctx)
        self.assertIn("memória resumida", ctx)
        # Orçamento apertado (modo compacto do Groq): ainda assim o mais recente de cada seção fica.
        curto = vault.read_memory(self.vp, max_chars=750)
        self.assertLessEqual(len(curto), 750)
        for fato in novos.values():
            self.assertIn(fato, curto)

    def test_memoria_antiga_recebe_fato_na_secao_equivalente(self):
        Path(self.vp, vault.MEMORY_FILE).write_text(
            "# Memória\n\n## Perfil e Estilo\n- Direto.\n\n## Decisões Registradas\n- Só Groq gratuito.\n",
            encoding="utf-8")
        vault.update_memory(self.vp, append="Prefere exemplos práticos antes da teoria.", secao=RESPOSTAS)
        mem = self.memoria()
        self.assertIn("## Perfil e Estilo\n- Prefere exemplos práticos antes da teoria.\n- Direto.", mem)
        self.assertNotIn(f"## {RESPOSTAS}", mem)  # não cria seção duplicada nem renomeia a do usuário

    def test_preferencia_que_mudou_substitui_sem_duplicar(self):
        vault.update_memory(self.vp, append="Formato preferido: parágrafos longos.", secao=RESPOSTAS)
        r = brain.execute_actions(self.vp, [{"type": "update_memory", "secao": RESPOSTAS,
                                             "append": "Formato preferido: tópicos curtos."}])[0]
        self.assertEqual(r["type"], "update_memory")
        self.assertIn("(atualizado)", r["title"])
        self.assertEqual(r["substituidos"], ["- Formato preferido: parágrafos longos."])
        mem = self.memoria()
        self.assertNotIn("parágrafos longos", mem)
        self.assertEqual(mem.count("Formato preferido:"), 1)

    def test_substitui_pelo_texto_do_fato_antigo(self):
        vault.update_memory(self.vp, append="Foca no app de delivery de café.", secao=FOCO)
        brain.execute_actions(self.vp, [{"type": "update_memory", "secao": FOCO,
                                         "append": "Foca no Pegasus como produto principal.",
                                         "substitui": "Foca no app de delivery de café."}])
        itens = [l for l in self.secao(FOCO).split("\n") if l.startswith("- ")]
        self.assertEqual(itens, ["- Foca no Pegasus como produto principal."])

    def test_duplicado_e_segredo_sao_recusados(self):
        vault.update_memory(self.vp, append="Valida com 5 clientes antes de construir.", secao=PESQUISA)
        r = brain.execute_actions(self.vp, [
            {"type": "update_memory", "secao": PESQUISA, "append": "valida com 5 clientes antes de construir"},
            {"type": "update_memory", "secao": DECISOES, "append": "Token do GitHub ghp_abcdefghij1234567890"},
            {"type": "update_memory", "secao": DECISOES, "append": "Senha: minhasenha123"},
            {"type": "update_memory", "secao": DECISOES, "append": "Usar org_01abcdef123456 sempre"},
        ])
        self.assertEqual([a["type"] for a in r], ["error"] * 4)
        mem = self.memoria()
        self.assertEqual(mem.count("5 clientes"), 1)
        for segredo in ("ghp_", "minhasenha", "org_01"):
            self.assertNotIn(segredo, mem)

    def test_prompt_manda_calibrar_e_aprender_proativamente(self):
        p = brain.SYSTEM_PROMPT
        self.assertIn("calibrar ativamente", p)
        self.assertIn("Proativamente", p)
        self.assertIn("substitui", p)
        tool = next(t for t in brain.TOOLS if t["name"] == "update_memory")
        self.assertIn("substitui", tool["input_schema"]["properties"])
        self.assertIsNone(brain.validar_entrada("update_memory", {"append": "x", "secao": TRABALHO,
                                                                  "substitui": "y"}))


class TestCapturaNaInbox(BaseVault):
    IDEIA = "Tive uma ideia: app que conecta padarias a escritórios para café da manhã por assinatura"

    def test_ideia_concreta_e_capturada_sem_pedido(self):
        FakeGroq(self, [{"content": "Boa ideia! Dá para começar com 3 padarias do bairro."}])
        out = brain.handle_chat(self.cfg(), {"message": self.IDEIA})
        notas = self.pasta("01-Inbox")
        self.assertEqual(len(notas), 1)
        texto = (Path(self.vp) / "01-Inbox" / notas[0]).read_text(encoding="utf-8")
        self.assertIn("padarias a escritórios", texto)
        self.assertIn("Ideia capturada na Inbox pelo Pegasus", out["assistant_message"]["content"])
        self.assertEqual(self.pasta("02-Ideias-Avaliadas"), [])

    def test_mesma_ideia_nao_e_capturada_duas_vezes(self):
        FakeGroq(self, [{"content": "Boa."}, {"content": "Boa de novo."}])
        brain.handle_chat(self.cfg(), {"message": self.IDEIA})
        brain.handle_chat(self.cfg(), {"message": self.IDEIA})
        self.assertEqual(len(self.pasta("01-Inbox")), 1)

    def test_modelo_capturou_sistema_nao_duplica(self):
        FakeGroq(self, [
            {"content": "", "tool_calls": [("create_note", {"folder": "01-Inbox", "title": "Café nas padarias",
                                                             "body": "Ideia."})]},
            {"content": "Anotei na Inbox."},
        ])
        brain.handle_chat(self.cfg(), {"message": self.IDEIA})
        self.assertEqual(len(self.pasta("01-Inbox")), 1)

    def test_conversa_solta_nao_vira_nota(self):
        FakeGroq(self, [{"content": "Podcasts funcionam bem para nichos."}])
        out = brain.handle_chat(self.cfg(), {"message": "o que você acha de podcasts para nichos?"})
        self.assertEqual(self.pasta("01-Inbox"), [])
        self.assertNotIn("Atenção", out["assistant_message"]["content"])

    def test_nao_pula_para_02_sem_pedido(self):
        fake = FakeGroq(self, [
            {"content": "", "tool_calls": [("create_note", {
                "folder": "02-Ideias-Avaliadas", "title": "Café nas padarias", "body": "Avaliada.",
                "scores": {"retorno": 8, "velocidade": 7, "esforco": 4}})]},
            {"content": "Certo, deixei a ideia na Inbox. Quer que eu avalie?"},
        ])
        brain.handle_chat(self.cfg(), {"message": self.IDEIA})
        self.assertEqual(self.pasta("02-Ideias-Avaliadas"), [])
        self.assertEqual(len(self.pasta("01-Inbox")), 1)  # a captura garantida pôs na Inbox
        erros = [m for m in fake.sent[1]["messages"] if m.get("role") == "tool"]
        self.assertIn("só com pedido ou confirmação", erros[0]["content"])

    def test_02_permitido_quando_o_usuario_confirma(self):
        FakeGroq(self, [
            {"content": "", "tool_calls": [("create_note", {
                "folder": "02-Ideias-Avaliadas", "title": "Café nas padarias", "body": "Avaliada.",
                "scores": {"retorno": 8, "velocidade": 7, "esforco": 4}})]},
            {"content": "Avaliei e salvei."},
        ])
        brain.handle_chat(self.cfg(), {"message": "sim, pode avaliar e mover para avaliadas"})
        self.assertEqual(len(self.pasta("02-Ideias-Avaliadas")), 1)

    def test_falsa_confirmacao_de_memoria_ganha_aviso(self):
        FakeGroq(self, [{"content": "Memorizei que você prefere tópicos curtos."}])
        out = brain.handle_chat(self.cfg(), {"message": "prefiro respostas em tópicos curtos"})
        self.assertIn("nada foi gravado no Vault", out["assistant_message"]["content"])
        self.assertEqual(self.pasta("01-Inbox"), [])

    def test_falsa_confirmacao_com_ideia_grava_de_verdade(self):
        FakeGroq(self, [{"content": "Nota criada! Sua ideia está salva."}])
        out = brain.handle_chat(self.cfg(), {"message": "minha ideia é um curso online de café para baristas"})
        self.assertEqual(len(self.pasta("01-Inbox")), 1)
        self.assertNotIn("nada foi gravado", out["assistant_message"]["content"])

    def test_detectores(self):
        self.assertTrue(brain.ideia_concreta("Pensei em criar um SaaS de agenda para barbearias"))
        self.assertTrue(brain.ideia_concreta("e se eu montasse uma loja de café especial online?"))
        self.assertFalse(brain.ideia_concreta("qual ideia da Inbox tem maior score?"))
        self.assertFalse(brain.ideia_concreta("lembra que tive uma ideia: guarde na memória"))
        self.assertTrue(brain.pedido_de_avaliacao("avalia essa ideia", "rapido"))
        self.assertTrue(brain.pedido_de_avaliacao("qualquer coisa", "avaliar"))
        self.assertFalse(brain.pedido_de_avaliacao("tive uma ideia de app", "rapido"))


if __name__ == "__main__":
    unittest.main()
