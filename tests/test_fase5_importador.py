"""Fase 5: importador de conversas do ChatGPT, Claude e Gemini. Sem chamadas de IA."""
import io
import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_imp_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import importador as imp  # noqa: E402
import vault  # noqa: E402

CHATGPT = [{
    "id": "c1", "title": "Ideia de app de café", "create_time": 1767268800,  # 2026-01-01 12:00 UTC: mesma data em qualquer fuso do Brasil
    "current_node": "n3",
    "mapping": {
        "n0": {"message": None, "parent": None, "children": ["n1"]},
        "n1": {"message": {"author": {"role": "user"}, "content": {"parts": ["Quero um app de assinatura de café"]}},
               "parent": "n0", "children": ["n2", "n2b"]},
        "n2b": {"message": {"author": {"role": "assistant"}, "content": {"parts": ["Ramo abandonado"]}},
                "parent": "n1", "children": []},
        "n2": {"message": {"author": {"role": "assistant"}, "content": {"parts": ["Boa ideia, comece pequeno."]}},
               "parent": "n1", "children": ["n3"]},
        "n3": {"message": {"author": {"role": "user"}, "content": {"parts": ["Decidi testar no bairro."]}},
               "parent": "n2", "children": []},
    },
}]
CLAUDE = [{"uuid": "u1", "name": "Plano de estudos", "created_at": "2026-03-02T10:00:00Z",
           "chat_messages": [{"sender": "human", "text": "Me ajuda a estudar Python"},
                             {"sender": "assistant", "text": "", "content": [{"type": "text", "text": "Claro, comece por funções."}]}]}]
GEMINI = [
    {"header": "Gemini Apps", "title": "Prompted como fazer pão", "time": "2026-05-01T09:00:00Z",
     "safeHtmlItem": [{"html": "<p>Use <b>fermento</b> natural.</p>"}]},
    {"header": "Gemini Apps", "title": "Prompted e o tempo de forno?", "time": "2026-05-01T09:05:00Z",
     "safeHtmlItem": [{"html": "<p>40 minutos.</p>"}]},
    {"header": "Gemini Apps", "title": "Prompted outra coisa", "time": "2026-05-03T09:05:00Z"},
    {"header": "Pesquisa", "title": "não é do Gemini", "time": "2026-05-03T09:05:00Z"},
]


def zipar(nome, conteudo) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(nome, json.dumps(conteudo))
        z.writestr("outra/coisa.txt", "x")
    return buf.getvalue()


class TestImportador(unittest.TestCase):
    def setUp(self):
        self.vp = str(Path(tempfile.mkdtemp(prefix="pegasus_imp_v_")) / "Vault")
        vault.ensure_vault(self.vp)
        self.cfg = {"obsidian_vault_path": self.vp}

    def test_chatgpt_segue_o_ramo_atual(self):
        origem, cs = imp.ler("conversations.json", json.dumps(CHATGPT).encode())
        self.assertEqual(origem, "chatgpt")
        self.assertEqual(cs[0].mensagens, [("usuario", "Quero um app de assinatura de café"),
                                           ("ia", "Boa ideia, comece pequeno."), ("usuario", "Decidi testar no bairro.")])
        self.assertEqual(cs[0].criada_em, "2026-01-01")

    def test_claude_e_zip(self):
        origem, cs = imp.ler("export.zip", zipar("data/conversations.json", CLAUDE))
        self.assertEqual(origem, "claude")
        self.assertEqual(cs[0].mensagens[1], ("ia", "Claro, comece por funções."))
        self.assertEqual(cs[0].criada_em, "2026-03-02")

    def test_gemini_takeout_agrupa_por_dia(self):
        origem, cs = imp.ler("takeout.zip", zipar("Takeout/Minha atividade/Gemini Apps/MyActivity.json", GEMINI))
        self.assertEqual(origem, "gemini")
        self.assertEqual([c.criada_em for c in cs], ["2026-05-03", "2026-05-01"])
        dia1 = cs[1]
        self.assertEqual(dia1.mensagens[0], ("usuario", "como fazer pão"))
        self.assertIn("fermento", dia1.mensagens[1][1])
        self.assertEqual(len(dia1.mensagens), 4)

    def test_formatos_recusados(self):
        for dados in (b"nada", json.dumps([{"x": 1}]).encode(), zipar("leia.json", [])):
            with self.assertRaises(imp.ImportErro):
                imp.ler("a.json", dados)

    def test_importar_com_resumo_e_sem_repetir(self):
        prev = imp.abrir(self.cfg, "conversations.json", json.dumps(CHATGPT).encode())
        self.assertFalse(prev["conversas"][0]["ja_importada"])

        def chamar(cfg, sistema, pedido):
            self.assertIn("Usuário: Quero um app", pedido)
            return json.dumps({"resumo": "Ideia de assinatura de café.", "temas": ["Café", "negócio local"],
                               "ideias": ["App de assinatura de café"], "decisoes": ["Testar no bairro"]})
        a = imp.importar(self.cfg, prev["sessao"], ["c1"], resumir_com_ia=True, ideias_na_inbox=True,
                         chamar=chamar, em_segundo_plano=False)
        self.assertEqual(a["situacao"], "pronto")
        self.assertEqual(len(a["notas"]), 1)
        rel = a["notas"][0]
        self.assertTrue(rel.startswith("07-Conversas/chatgpt/2026-01-01-"))
        n = vault.read_note(self.vp, rel)
        self.assertEqual(n["frontmatter"]["id_origem"], "c1")
        self.assertIn("negocio-local", n["frontmatter"]["tags"])
        self.assertLess(n["content"].index("## Decisões"), n["content"].index("## Conversa"))
        self.assertNotIn("Ramo abandonado", n["content"])
        inbox = vault.list_notes(self.vp, ["01-Inbox"])
        self.assertEqual(len(inbox), 1)
        self.assertIn("07-Conversas/chatgpt", inbox[0]["content"])
        # De novo: marcada como já importada e não grava duas vezes.
        prev = imp.abrir(self.cfg, "conversations.json", json.dumps(CHATGPT).encode())
        self.assertTrue(prev["conversas"][0]["ja_importada"])
        a = imp.importar(self.cfg, prev["sessao"], ["c1"], em_segundo_plano=False)
        self.assertEqual(a["notas"], [])
        self.assertTrue(a["avisos"])

    def test_resumo_falha_nao_impede(self):
        prev = imp.abrir(self.cfg, "c.json", json.dumps(CLAUDE).encode())
        a = imp.importar(self.cfg, prev["sessao"], ["u1"], resumir_com_ia=True,
                         chamar=lambda *a: "sem json", em_segundo_plano=False)
        self.assertEqual(len(a["notas"]), 1)
        self.assertIn("Sem resumo", a["avisos"][0])
        with self.assertRaises(imp.ImportErro):
            imp.importar(self.cfg, prev["sessao"], [], em_segundo_plano=False)
        with self.assertRaises(FileNotFoundError):
            imp.andamento("nao-existe")


if __name__ == "__main__":
    unittest.main()
