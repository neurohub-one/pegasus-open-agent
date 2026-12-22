"""Liberar uma pasta colando o caminho (maos/liberar.py) e o registro do que as mãos fizeram."""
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
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_liberar_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402
import server  # noqa: E402
from maos import liberar, permissoes, registro  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        config.ensure_env()
        self.antes = config.load_config()["maos_pastas"]
        self.addCleanup(lambda: config.save_config({"maos_pastas": self.antes, "maos": "auto"}))
        config.save_config({"maos_pastas": "", "maos": "auto"})
        self.tmp = Path(tempfile.mkdtemp(prefix="pegasus_proj_")).resolve()
        (self.tmp / "meu-projeto").mkdir()
        self.proj = self.tmp / "meu-projeto"


class TestNormalizar(Base):
    def test_formatos_que_o_windows_e_o_navegador_copiam(self):
        self.assertEqual(liberar.normalizar(f'"{self.proj}"'), self.proj)
        self.assertEqual(liberar.normalizar(str(self.proj) + "/"), self.proj)
        self.assertEqual(liberar.normalizar("file://" + str(self.proj).replace(" ", "%20")), self.proj)
        self.assertEqual(str(liberar.normalizar("file:///C:/Users/SEU_USUARIO/Projetos")).replace("\\", "/"),
                         "C:/Users/SEU_USUARIO/Projetos")
        self.assertEqual(str(liberar.normalizar("file://C:\\Users\\SEU_USUARIO\\Meus%20Projetos")).replace("\\", "/"),
                         "C:/Users/SEU_USUARIO/Meus Projetos")
        for ruim in ("", "   ", "pasta/relativa", "a\nb"):
            with self.assertRaises(liberar.LiberarErro):
                liberar.normalizar(ruim)


class TestLiberar(Base):
    def test_libera_e_entra_na_lista(self):
        out = liberar.liberar(f'"{self.proj}"')
        self.assertEqual(out, {"nome": "meu-projeto", "ja_estava": False})
        self.assertIn(str(self.proj), config.load_config()["maos_pastas"])
        self.assertEqual([r.nome for r in permissoes.raizes(config.load_config())], ["meu-projeto"])
        self.assertTrue(liberar.liberar(str(self.proj))["ja_estava"])
        self.assertEqual(config.load_config()["maos_pastas"].count(str(self.proj)), 1)
        self.assertEqual(registro.ultimos(5)[0]["evento"], "pasta_liberada")

    def test_recusa_pastas_perigosas_ou_inexistentes(self):
        for ruim, trecho in ((str(self.tmp / "nao-existe"), "não existe"), (str(Path.home()), "usuário inteira"),
                             (str(Path(config.DATA_DIR)), "dados do Pegasus"), (os.path.abspath(os.sep), "raiz")):
            Path(config.DATA_DIR).mkdir(parents=True, exist_ok=True)
            with self.assertRaises(liberar.LiberarErro) as e:
                liberar.liberar(ruim)
            self.assertIn(trecho, str(e.exception), ruim)
        arq = self.proj / "nota.txt"
        arq.write_text("x", encoding="utf-8")
        with self.assertRaises(liberar.LiberarErro):
            liberar.liberar(str(arq))

    def test_maos_desligadas(self):
        config.save_config({"maos": "desligado"})
        with self.assertRaises(liberar.LiberarErro):
            liberar.liberar(str(self.proj))

    def test_remover(self):
        liberar.liberar(str(self.proj))
        liberar.remover("meu-projeto")
        self.assertEqual(config.load_config()["maos_pastas"], "")
        with self.assertRaises(liberar.LiberarErro):
            liberar.remover("meu-projeto")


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
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", method=method,
                                   data=json.dumps(body).encode() if body is not None else None,
                                   headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=10) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_liberar_e_ver_no_registro(self):
        s, d = self.req("POST", "/api/maos/pastas", {"caminho": str(self.proj)})
        self.assertEqual((s, d["nome"]), (200, "meu-projeto"))
        s, d = self.req("GET", "/api/maos")
        self.assertEqual([p["nome"] for p in d["pastas"]], ["meu-projeto"])
        s, d = self.req("GET", "/api/maos/registro?limite=5")
        self.assertEqual(d["registro"][0]["evento"], "pasta_liberada")
        s, d = self.req("POST", "/api/maos/pastas", {"caminho": "relativo"})
        self.assertEqual(s, 400)
        self.assertEqual(self.req("DELETE", "/api/maos/pastas/meu-projeto")[0], 200)
        self.assertEqual(self.req("DELETE", "/api/maos/pastas/meu-projeto")[0], 404)


if __name__ == "__main__":
    unittest.main()
