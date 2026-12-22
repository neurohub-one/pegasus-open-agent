"""Fase 3: gráficos e esquemas das respostas salvos como notas em 05-Assets do Vault."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_assets_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import assets  # noqa: E402
import brain  # noqa: E402
import chat_store  # noqa: E402
import config  # noqa: E402
import providers  # noqa: E402
import vault  # noqa: E402
from providers.base import ChatResult  # noqa: E402
from test_providers import GROQ_KEY, Patch  # noqa: E402

RESPOSTA = """Placar:

```grafico
{"tipo": "barras", "titulo": "Placar das ideias", "eixo_x": ["A"], "series": [{"nome": "P", "dados": [7]}]}
```

```mermaid
flowchart LR
  A --> B
```

```grafico
{quebrado
```

```python
print("não é visual")
```
"""


class TestAssets(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.vp = self.tmp.name
        vault.ensure_vault(self.vp)

    def tearDown(self):
        self.tmp.cleanup()

    def test_extrai_so_blocos_visuais_validos(self):
        blocos = assets.extrair(RESPOSTA)
        self.assertEqual([b["formato"] for b in blocos], ["grafico", "esquema"])
        self.assertEqual(blocos[0]["titulo"], "Placar das ideias")

    def test_salva_notas_com_dados_e_origem(self):
        salvos = assets.salvar(self.vp, RESPOSTA, "chat_abc", "Comparar ideias")
        self.assertEqual(len(salvos), 2)
        self.assertTrue(all(s["type"] == "create_asset" for s in salvos))
        self.assertTrue(all(s["path"].startswith("05-Assets/") for s in salvos))
        nota = vault.read_note(self.vp, salvos[0]["path"])  # legível pela API (caminho permitido)
        self.assertEqual(nota["frontmatter"]["tipo"], "asset")
        self.assertEqual(nota["frontmatter"]["conversa_id"], "chat_abc")
        self.assertIn('"dados": [7]', nota["content"])
        esquema = vault.read_note(self.vp, salvos[1]["path"])["content"]
        self.assertIn("```mermaid\nflowchart LR", esquema)
        self.assertIn("Comparar ideias", esquema)

    def test_nao_sobrescreve_e_fica_fora_da_arvore(self):
        a = assets.salvar(self.vp, RESPOSTA, "c1", "X")
        b = assets.salvar(self.vp, RESPOSTA, "c2", "X")
        self.assertNotEqual(a[0]["path"], b[0]["path"])
        nomes = [f["name"] for f in vault.get_tree(self.vp)["folders"]]
        self.assertNotIn(vault.ASSETS_FOLDER, nomes)

    def test_resposta_sem_visual_nao_cria_nada(self):
        self.assertEqual(assets.salvar(self.vp, "Só texto.", "c", "t"), [])
        self.assertFalse((Path(self.vp) / vault.ASSETS_FOLDER).exists())

    def test_caminho_de_asset_continua_protegido(self):
        with self.assertRaises(ValueError):
            vault.resolve_note_path(self.vp, "05-Assets/../../fora.md")
        with self.assertRaises(ValueError):
            vault.resolve_note_path(self.vp, "06-Outra/x.md")


class TestAssetsNoChat(unittest.TestCase):
    def test_resposta_com_grafico_salva_asset_e_avisa(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        vp = str(Path(tmp.name) / "Vault")
        vault.ensure_vault(vp)
        chat_store.init()
        p = Patch(self)
        enviados = []

        def chat(cfg, **kw):
            enviados.append(kw)
            return ChatResult(text=RESPOSTA, model="m", provider="groq", tool_calls=[],
                              usage={"input_tokens": 1, "output_tokens": 1})
        p(providers, "chat", chat)
        cfg = config.load_config()
        cfg.update({"groq_api_key": GROQ_KEY, "anthropic_api_key": "", "gemini_api_key": "", "chat_provedor": "auto",
                    "busca_semantica": False, "conferente": "desligado", "obsidian_vault_path": vp, "pesquisa": "desligado"})
        eventos = []
        out = brain.handle_chat(cfg, {"message": "compare as ideias", "visual": True}, on_event=eventos.append)
        self.assertIn("```grafico", enviados[0]["system"])  # a tela nova pediu visual
        tipos = [a["type"] for a in out["assistant_message"]["actions"]]
        self.assertEqual(tipos.count("create_asset"), 2)
        self.assertTrue(any(e["type"] == "actions" and e["actions"][0]["type"] == "create_asset" for e in eventos))
        self.assertEqual(len(list((Path(vp) / vault.ASSETS_FOLDER).glob("*.md"))), 2)


if __name__ == "__main__":
    unittest.main()
