"""Fase 6: terminal por conversa e por projeto (docs/TERMINAL_POR_CONVERSA.md). Sem IA e sem rede."""
import asyncio
import json
import os
import sqlite3
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_f6t_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import chat_store  # noqa: E402
import config  # noqa: E402
import projetos  # noqa: E402
import server  # noqa: E402
from maos import vinculo  # noqa: E402

IS_POSIX = os.name != "nt"


class Base(unittest.TestCase):
    def setUp(self):
        chat_store.init()
        self.tmp = Path(tempfile.mkdtemp(prefix="f6t_"))
        self.proj = self.tmp / "projeto"
        (self.proj / "src").mkdir(parents=True)
        (self.proj / "a.py").write_text("x = 1\n", encoding="utf-8")
        self.outra = self.tmp / "outra"
        self.outra.mkdir()
        self.fora = self.tmp / "fora"
        self.fora.mkdir()
        self.cfg = dict(config.load_config(), maos="auto", maos_pastas=f"{self.proj};{self.outra}")
        self.vp = str(self.tmp / "Vault")


class TestPastaVinculada(Base):
    def test_heranca(self):
        p = projetos.create_project(self.vp, {"name": "P"})
        projetos.update_project(self.vp, p["id"], {"pasta": "projeto/src"})
        c = chat_store.create_chat("c", project_id=p["id"])
        self.assertEqual(vinculo.efetiva(self.cfg, chat=c),
                         {"pasta": "projeto/src", "origem": "projeto", "vinculada": True, "erro": ""})
        c = chat_store.update_chat(c["id"], pasta="outra")
        self.assertEqual(vinculo.efetiva(self.cfg, chat=c)["pasta"], "outra")
        self.assertEqual(vinculo.efetiva(self.cfg, chat=c)["origem"], "conversa")
        solta = chat_store.create_chat("solta")
        e = vinculo.efetiva(self.cfg, chat=solta)
        self.assertEqual((e["pasta"], e["vinculada"], e["origem"]), ("projeto", False, "padrao"))
        self.assertEqual(vinculo.da_chave(self.cfg, f"projeto:{p['id']}")["pasta"], "projeto/src")
        with self.assertRaises(LookupError):
            vinculo.da_chave(self.cfg, "chat:nao_existe")
        with self.assertRaises(ValueError):
            vinculo.da_chave(self.cfg, "avulso:1;rm")

    def test_recusa_fora_das_pastas(self):
        self.assertEqual(vinculo.validar(self.cfg, "projeto\\src"), "projeto/src")
        self.assertEqual(vinculo.validar(self.cfg, ""), "")
        for ruim in ("projeto/../fora", str(self.fora), "fora", "~/x", "projeto/a.py", "projeto/nao-existe"):
            with self.assertRaises(ValueError, msg=ruim):
                vinculo.validar(self.cfg, ruim)
        if IS_POSIX:
            (self.proj / "atalho").symlink_to(self.fora, target_is_directory=True)
            with self.assertRaises(ValueError):
                vinculo.validar(self.cfg, "projeto/atalho")

    def test_pasta_que_saiu_da_lista(self):
        c = chat_store.create_chat("c", pasta="outra")
        cfg = dict(self.cfg, maos_pastas=str(self.proj))
        e = vinculo.efetiva(cfg, chat=c)
        self.assertEqual(e["pasta"], "outra")  # o vínculo continua guardado
        self.assertIn("saiu da lista", e["erro"])
        self.assertIn("Configure", vinculo.efetiva(dict(self.cfg, maos_pastas=""), chat=chat_store.create_chat("x"))["erro"])

    def test_migracao_de_banco_antigo(self):
        db = chat_store.db_path()
        conn = sqlite3.connect(db)
        try:
            cols = {r[1] for r in conn.execute("PRAGMA table_info(projects)")}
            self.assertIn("pasta", cols)
            cols = {r[1] for r in conn.execute("PRAGMA table_info(chats)")}
            self.assertIn("pasta", cols)
        finally:
            conn.close()
        chat_store.init()  # rodar de novo não quebra


class TestRotas(Base):
    @classmethod
    def setUpClass(cls):
        config.ensure_env()
        cls.httpd = server.create_server(port=0)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def req(self, method, path, body=None):
        import urllib.error
        import urllib.request
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", method=method,
                                   data=json.dumps(body).encode() if body is not None else None,
                                   headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=10) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_patch_conversa_e_projeto(self):
        c = chat_store.create_chat("c")
        with mock.patch.object(config, "load_config", return_value=self.cfg):
            st, d = self.req("PATCH", f"/api/chats/{c['id']}", {"pasta": "projeto/src"})
            self.assertEqual((st, d["chat"]["pasta"]), (200, "projeto/src"))
            st, d = self.req("PATCH", f"/api/chats/{c['id']}", {"pasta": "../fora"})
            self.assertEqual(st, 400)
            st, d = self.req("GET", f"/api/terminal/pasta?chave=chat:{c['id']}")
            self.assertEqual(d["pasta"], "projeto/src")
            p = projetos.create_project(self.vp, {"name": "P"})
            st, d = self.req("PATCH", f"/api/projects/{p['id']}", {"pasta": "outra"})
            self.assertEqual((st, d["project"]["pasta"]), (200, "outra"))
            self.assertEqual(self.req("PATCH", f"/api/projects/{p['id']}", {"pasta": str(self.fora)})[0], 400)

    @unittest.skipUnless(IS_POSIX, "usa bash e pty (no Windows o mesmo código usa pywinpty)")
    def test_terminal_abre_na_pasta_da_conversa(self):
        import websockets
        p = projetos.create_project(self.vp, {"name": "P"})
        projetos.update_project(self.vp, p["id"], {"pasta": "projeto/src"})
        c = chat_store.create_chat("c", project_id=p["id"])
        origem = f"http://127.0.0.1:{self.port}"

        async def go(chave, origin=origem):
            async with websockets.connect(f"ws://127.0.0.1:{self.port}/api/terminal/ws?chave={chave}",
                                          additional_headers={"Origin": origin}, open_timeout=10) as ws:
                await ws.send(json.dumps({"type": "input", "data": "pwd\n"}))
                acc = ""
                while str((self.proj / "src").resolve()) not in acc.replace("\r", ""):
                    msg = await asyncio.wait_for(ws.recv(), 10)
                    if msg.startswith('{"type"'):
                        return json.loads(msg)
                    acc += msg
                return acc

        with mock.patch.object(config, "load_config", return_value=self.cfg):
            saida = asyncio.run(go(f"chat:{c['id']}"))
            self.assertIsInstance(saida, str)
            with self.assertRaises(Exception):  # outra origem: recusado também com chave
                asyncio.run(go(f"chat:{c['id']}", "http://evil.example"))
            chat_store.update_chat(c["id"], pasta="outra")
        with mock.patch.object(config, "load_config", return_value=dict(self.cfg, maos_pastas=str(self.proj))):
            erro = asyncio.run(go(f"chat:{c['id']}"))
        self.assertEqual(erro["type"], "erro")
        self.assertIn("saiu da lista", erro["mensagem"])


if __name__ == "__main__":
    unittest.main()
