"""Fase 4, parte 2: terminal real, editor e autoedição segura. Sem IA e sem rede."""
import asyncio
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_p2_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import chat_store  # noqa: E402
import config  # noqa: E402
import server  # noqa: E402
from maos import arquivos, ferramentas, permissoes  # noqa: E402

IS_POSIX = os.name != "nt"


def _git(cwd, *args):
    subprocess.run(["git", *args], cwd=str(cwd), check=True, capture_output=True)


class Base(unittest.TestCase):
    def setUp(self):
        chat_store.init()
        self.tmp = Path(tempfile.mkdtemp(prefix="p2_t_"))
        self.proj = self.tmp / "projeto"
        self.proj.mkdir()
        (self.proj / "a.py").write_text("x = 1\n", encoding="utf-8")
        self.cfg = dict(config.load_config(), maos="auto", maos_pastas=str(self.proj), maos_tempo_limite=20)


class TestEditor(Base):
    def test_abrir_e_salvar_com_conflito(self):
        a = arquivos.abrir(self.cfg, "projeto/a.py")
        self.assertEqual(a["conteudo"], "x = 1\n")
        r = arquivos.salvar_manual(self.cfg, "projeto/a.py", "x = 2\n", a["hash"])
        self.assertTrue(r["ok"])
        self.assertEqual((self.proj / "a.py").read_text(encoding="utf-8"), "x = 2\n")
        with self.assertRaises(arquivos.ArquivoErro):  # abriu com o hash antigo: o arquivo já mudou
            arquivos.salvar_manual(self.cfg, "projeto/a.py", "x = 3\n", a["hash"])
        novo = arquivos.salvar_manual(self.cfg, "projeto/novo.txt", "oi\n", None, criar=True)
        self.assertTrue((self.proj / "novo.txt").exists())
        self.assertTrue(novo["hash"])
        with self.assertRaises(permissoes.PermissaoNegada):
            arquivos.salvar_manual(self.cfg, "projeto/.env", "K=1", None, criar=True)
        with self.assertRaises(permissoes.PermissaoNegada):
            arquivos.abrir(self.cfg, "../fora.txt")

    def test_crlf_e_bom_preservados(self):
        (self.proj / "w.txt").write_bytes(b"\xef\xbb\xbfa\r\nb\r\n")
        a = arquivos.abrir(self.cfg, "projeto/w.txt")
        self.assertEqual(a["conteudo"], "a\nb\n")
        arquivos.salvar_manual(self.cfg, "projeto/w.txt", "a\nc\n", a["hash"])
        self.assertEqual((self.proj / "w.txt").read_bytes(), b"\xef\xbb\xbfa\r\nc\r\n")


@unittest.skipUnless(IS_POSIX, "usa bash e pty (no Windows o mesmo código usa pywinpty)")
class TestTerminal(Base):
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

    def _conectar(self, origin, pasta="projeto"):
        import websockets

        async def go():
            extra = {"Origin": origin} if origin else {}
            async with websockets.connect(f"ws://127.0.0.1:{self.port}/api/terminal/ws?pasta={pasta}",
                                          additional_headers=extra, open_timeout=10) as ws:
                await ws.send(json.dumps({"type": "input", "data": "echo $((6*7)) && pwd\n"}))
                acumulado = ""
                for _ in range(40):
                    acumulado += await asyncio.wait_for(ws.recv(), 10)
                    if "42" in acumulado and str(self.proj.resolve()) in acumulado.replace("\r", ""):
                        break
                return acumulado
        return asyncio.run(go())

    def test_terminal_so_para_a_propria_janela(self):
        import websockets
        with mock.patch.object(config, "load_config", return_value=self.cfg):
            for origin in (None, "http://evil.example", "http://127.0.0.1:1"):
                with self.assertRaises(Exception) as ctx:
                    self._conectar(origin)
                self.assertIsInstance(ctx.exception, (websockets.exceptions.InvalidStatus,
                                                      websockets.exceptions.ConnectionClosed), origin)
            saida = self._conectar(f"http://127.0.0.1:{self.port}")
        self.assertIn("42", saida)
        self.assertIn(str(self.proj.resolve()), saida.replace("\r", ""))  # começou na pasta permitida

    def test_sem_pastas_nao_abre(self):
        import websockets

        async def go():
            async with websockets.connect(f"ws://127.0.0.1:{self.port}/api/terminal/ws",
                                          additional_headers={"Origin": f"http://127.0.0.1:{self.port}"}) as ws:
                return json.loads(await asyncio.wait_for(ws.recv(), 10))
        with mock.patch.object(config, "load_config", return_value=dict(self.cfg, maos_pastas="")):
            msg = asyncio.run(go())
        self.assertEqual(msg["type"], "erro")


_IMPORTA_ISOLADO = r"""
import importlib, os, sys
raiz = os.path.normcase(os.path.abspath(sys.argv[1]))
base = list(sys.path)
falhas = []
for nome in sys.argv[2:]:
    for m in [m for m, mod in list(sys.modules.items())
              if os.path.normcase(getattr(mod, "__file__", None) or "").startswith(raiz)]:
        del sys.modules[m]
    sys.path[:] = [os.path.join(raiz, "tests")] + base
    sys.argv[:] = ["python -m unittest", "discover", "-s", "tests"]
    try:
        importlib.import_module(nome)
    except Exception as e:
        falhas.append(f"{nome}: {type(e).__name__}: {e}")
print("\n".join(falhas))
sys.exit(1 if falhas else 0)
"""


class TestSuiteComoNaAutoedicao(unittest.TestCase):
    def test_todo_arquivo_de_teste_importa_em_modo_isolado(self):
        raiz = Path(__file__).resolve().parent.parent
        nomes = sorted(p.stem for p in (raiz / "tests").glob("test_*.py"))
        with tempfile.TemporaryDirectory() as tmp:
            env = {k: v for k, v in os.environ.items() if not k.upper().startswith("PEGASUS_")}
            env.update(PEGASUS_DATA_DIR=str(Path(tmp) / "data"), PEGASUS_ENV_PATH=str(Path(tmp) / ".env"),
                       PYTHONIOENCODING="utf-8")
            r = subprocess.run([sys.executable, "-I", "-c", _IMPORTA_ISOLADO, str(raiz), *nomes], cwd=tmp,
                               env=env, capture_output=True, text=True, encoding="utf-8", timeout=180)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
