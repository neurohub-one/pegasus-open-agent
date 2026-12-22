"""Fase 3: projetos de verdade (instruções, arquivos e notas fixas que entram em toda conversa do projeto)."""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_projetos_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import brain  # noqa: E402
import chat_store  # noqa: E402
import config  # noqa: E402
import contexto  # noqa: E402
import projetos  # noqa: E402
import providers  # noqa: E402
import vault  # noqa: E402
from providers.base import ChatResult  # noqa: E402
from test_providers import GROQ_KEY, Patch  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.vp = str(Path(tmp.name) / "Vault")
        vault.ensure_vault(self.vp)
        chat_store.init()
        self.nota = vault.create_note(self.vp, "01-Inbox", "Público do podcast", "Ouvintes: devs que rodam IA local.")


class TestProjetos(Base):
    def test_cria_edita_e_lista(self):
        p = projetos.create_project(self.vp, {"name": "  Podcast   IA ", "instructions": "Tom leve.", "notes": [self.nota]})
        self.assertEqual(p["name"], "Podcast IA")
        self.assertEqual(p["notes"], [self.nota])
        p = projetos.update_project(self.vp, p["id"], {"instructions": "Tom leve e direto."})
        self.assertEqual(p["instructions"], "Tom leve e direto.")
        self.assertIn(p["id"], [x["id"] for x in projetos.list_projects()])

    def test_validacoes(self):
        with self.assertRaises(ValueError):
            projetos.create_project(self.vp, {"name": "  "})
        with self.assertRaises(ValueError):
            projetos.create_project(self.vp, {"name": "X", "notes": ["../fora.md"]})
        with self.assertRaises(ValueError):
            projetos.create_project(self.vp, {"name": "X", "instructions": "a" * (projetos.MAX_INSTRUCTIONS + 1)})
        p = projetos.create_project(self.vp, {"name": "X"})
        with self.assertRaises(ValueError):
            projetos.add_file(p["id"], {"name": "bin.dat", "content": "a\x00b"})
        with self.assertRaises(ValueError):
            projetos.add_file(p["id"], {"name": "vazio.txt", "content": "  "})
        with self.assertRaises(LookupError):
            projetos.update_project(self.vp, "proj_nao_existe", {"name": "Y"})

    def test_arquivos_e_exclusao_mantem_conversas(self):
        p = projetos.create_project(self.vp, {"name": "Loja"})
        p = projetos.add_file(p["id"], {"name": "../precos.csv", "content": "item,preco\ncafe,10"})
        self.assertEqual(p["files"][0]["name"], ".. precos.csv")  # sem barras: o nome não vira caminho
        self.assertNotIn("content", p["files"][0])
        fid = p["files"][0]["id"]
        chat = chat_store.create_chat("Conversa da loja", project_id=p["id"])
        self.assertEqual(projetos.get_project(p["id"])["chat_count"], 1)
        p = projetos.delete_file(p["id"], fid)
        self.assertEqual(p["files"], [])
        projetos.delete_project(p["id"])
        self.assertIsNone(projetos.get_project(p["id"]))
        self.assertIsNone(chat_store.get_chat(chat["id"])["project_id"])  # a conversa continua, fora do projeto


class TestContexto(Base):
    def cfg(self):
        cfg = config.load_config()
        cfg.update({"obsidian_vault_path": self.vp, "busca_semantica": False})
        return cfg

    def test_bloco_do_projeto_entre_memoria_e_vault(self):
        p = projetos.create_project(self.vp, {"name": "Podcast", "instructions": "Responda como produtor.", "notes": [self.nota]})
        projetos.add_file(p["id"], {"name": "roteiro.md", "content": "Episódio 1: abertura."})
        ctx = contexto.montar(self.cfg(), "como abrir o episódio?", "rapido",
                              projeto=projetos.get_project(p["id"], with_content=True))
        t = ctx.texto
        self.assertLess(t.index("</memoria>"), t.index('<projeto nome="Podcast">'))
        self.assertLess(t.index("</projeto>"), t.index("<vault>"))
        self.assertIn("Responda como produtor.", t)
        self.assertIn('tipo="arquivo" caminho="Podcast/roteiro.md"', t)
        self.assertIn(self.nota, ctx.included)  # nota fixa do projeto entra inteira
        self.assertEqual(ctx.citadas("Segundo o roteiro [N1].")[0]["tipo"], "arquivo")
        self.assertEqual(ctx.citadas("E o público [N2].")[0]["path"], self.nota)

    def test_conversa_nova_no_projeto(self):
        p = projetos.create_project(self.vp, {"name": "Podcast", "instructions": "Responda como produtor."})
        patch = Patch(self)
        enviados = []

        def chat(cfg, **kw):
            enviados.append(kw)
            return ChatResult(text="Combinado.", model="m", provider="groq", tool_calls=[],
                              usage={"input_tokens": 1, "output_tokens": 1})
        patch(providers, "chat", chat)
        cfg = self.cfg()
        cfg.update({"groq_api_key": GROQ_KEY, "anthropic_api_key": "", "gemini_api_key": "", "chat_provedor": "auto",
                    "conferente": "desligado", "pesquisa": "desligado"})
        out = brain.handle_chat(cfg, {"message": "ideia de pauta", "project_id": p["id"]})
        self.assertIn("Responda como produtor.", enviados[0]["system"])
        chat_id = out["chat_id"]
        self.assertEqual(chat_store.get_chat(chat_id)["project_id"], p["id"])
        # na segunda mensagem o projeto vem da conversa, mesmo sem project_id no pedido
        brain.handle_chat(cfg, {"message": "e outra?", "chat_id": chat_id})
        self.assertIn("Responda como produtor.", enviados[1]["system"])
        with self.assertRaises(LookupError):
            brain.handle_chat(cfg, {"message": "oi", "project_id": "proj_sumiu"})


class TestRotas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import server
        config.ensure_env()
        cls.httpd = server.create_server(port=0)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def req(self, method, path, body=None):
        raw = json.dumps(body).encode() if body is not None else None
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=raw, method=method,
                                   headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=10) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_crud_pela_api(self):
        s, d = self.req("POST", "/api/projects", {"name": "API"})
        self.assertEqual(s, 201)
        pid = d["project"]["id"]
        s, d = self.req("POST", f"/api/projects/{pid}/files", {"name": "a.txt", "content": "oi"})
        self.assertEqual((s, len(d["project"]["files"])), (201, 1))
        s, d = self.req("PATCH", f"/api/projects/{pid}", {"instructions": "Seja breve."})
        self.assertEqual(d["project"]["instructions"], "Seja breve.")
        s, d = self.req("POST", "/api/chats", {})
        cid = d["chat"]["id"]
        s, d = self.req("PATCH", f"/api/chats/{cid}", {"project_id": pid})
        self.assertEqual((s, d["chat"]["project_id"]), (200, pid))
        s, d = self.req("PATCH", f"/api/chats/{cid}", {"project_id": "proj_x"})
        self.assertEqual(s, 404)
        s, d = self.req("PATCH", f"/api/chats/{cid}", {"project_id": None})
        self.assertIsNone(d["chat"]["project_id"])
        s, d = self.req("GET", "/api/projects/nao_existe")
        self.assertEqual(s, 404)
        s, _ = self.req("DELETE", f"/api/projects/{pid}")
        self.assertEqual(s, 200)


if __name__ == "__main__":
    unittest.main()
