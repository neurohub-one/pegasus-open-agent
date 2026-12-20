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
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import autoedicao  # noqa: E402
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


class TestAutoedicao(Base):
    def setUp(self):
        super().setUp()
        self.repo = self.tmp / "app"
        (self.repo / "tests").mkdir(parents=True)
        _git(self.tmp, "init", "-q", "-b", "main", str(self.repo))
        (self.repo / "tests" / "test_ok.py").write_text(
            "import unittest, pathlib\nclass T(unittest.TestCase):\n"
            "    def test_valor(self):\n"
            "        self.assertEqual(int(pathlib.Path(__file__).parent.parent.joinpath('valor.txt').read_text()), 1)\n"
            "if __name__ == '__main__':\n    unittest.main()\n", encoding="utf-8")
        (self.repo / "valor.txt").write_text("1\n", encoding="utf-8")
        (self.repo / ".gitignore").write_text("__pycache__/\n", encoding="utf-8")
        _git(self.repo, "add", "-A")
        _git(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "base")
        self.patches = [mock.patch.object(config, "ROOT_DIR", self.repo),
                        mock.patch.object(autoedicao, "agendar_reinicio", mock.Mock())]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)
        for d in autoedicao._carregar():
            if d["status"] == "ativa":
                autoedicao.descartar(d["id"])

    def test_ciclo_completo(self):
        s = autoedicao.iniciar("Mudar o valor")
        aid = s["id"]
        pasta = autoedicao._pasta(autoedicao.obter(aid))
        self.assertTrue((pasta / "valor.txt").exists())
        self.assertNotIn(str(self.tmp), json.dumps(s))  # nunca devolve caminho completo
        # A cópia entra nas pastas permitidas da IA, mesmo sem MAOS_PASTAS.
        cfg = dict(self.cfg, maos_pastas="")
        self.assertEqual([r.nome for r in permissoes.raizes(cfg)], [f"pegasus-{aid}"])
        # Sem mudanças e sem testes: não aplica.
        with self.assertRaises(autoedicao.AutoedicaoErro):
            autoedicao.aplicar(aid)
        # A IA propõe e a pessoa aprova uma edição na cópia (não na versão em uso).
        acao, txt, erro = ferramentas.executar(cfg, "c", "editar_arquivo", {
            "caminho": f"pegasus-{aid}/valor.txt", "trecho_antigo": "1", "trecho_novo": "2", "motivo": "m"})
        self.assertFalse(erro, txt)
        from maos import aprovacoes
        aprovacoes.aprovar(cfg, acao["id"])
        self.assertEqual((self.repo / "valor.txt").read_text(), "1\n")  # versão em uso intacta
        self.assertEqual((pasta / "valor.txt").read_text(), "2\n")
        self.assertIn("valor.txt", [a["caminho"] for a in autoedicao.publico(autoedicao.obter(aid))["arquivos"]])
        # Testes falham (o teste exige valor 1): não aplica.
        autoedicao.diff(aid)  # a pessoa vê as mudanças antes de testar
        autoedicao.rodar_testes(aid, sincrono=True)
        self.assertFalse(autoedicao.obter(aid)["testes"]["passou"])
        with self.assertRaises(autoedicao.AutoedicaoErro):
            autoedicao.aplicar(aid)
        # Conserta a cópia (valor volta a 1 e ganha um arquivo novo), testa, e os testes valem para ESTE estado.
        (pasta / "valor.txt").write_text("1\n")
        (pasta / "novo.txt").write_text("oi\n")
        autoedicao.diff(aid)  # a pessoa vê as mudanças antes de testar
        autoedicao.rodar_testes(aid, sincrono=True)
        t = autoedicao.obter(aid)["testes"]
        self.assertTrue(t["passou"], t["saida"])
        self.assertTrue(autoedicao.publico(autoedicao.obter(aid))["testes_validos"])
        # Mexeu depois de testar: os testes antigos não valem mais.
        (pasta / "novo.txt").write_text("mudou\n")
        self.assertFalse(autoedicao.publico(autoedicao.obter(aid))["testes_validos"])
        with self.assertRaises(autoedicao.AutoedicaoErro):
            autoedicao.aplicar(aid)
        autoedicao.diff(aid)  # a pessoa vê as mudanças antes de testar
        autoedicao.rodar_testes(aid, sincrono=True)
        antes = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(self.repo), capture_output=True, text=True).stdout.strip()
        r = autoedicao.aplicar(aid)
        self.assertTrue(r["reiniciando"])
        self.assertIn("abra um PR", r["mensagem"])
        autoedicao.agendar_reinicio.assert_called_once()
        self.assertEqual((self.repo / "novo.txt").read_text(), "mudou\n")
        self.assertFalse(pasta.exists())  # cópia limpa
        self.assertEqual(autoedicao.obter(aid)["status"], "aplicada")
        # Reverter volta ao commit de antes.
        autoedicao.reverter(aid)
        self.assertEqual(autoedicao.agendar_reinicio.call_count, 2)
        self.assertFalse((self.repo / "novo.txt").exists())
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(self.repo), capture_output=True, text=True).stdout.strip()
        self.assertEqual(head, antes)
        self.assertEqual(autoedicao.obter(aid)["status"], "revertida")

    def test_recusa_aplicar_se_a_versao_em_uso_mudou_ou_esta_suja(self):
        s = autoedicao.iniciar("Outra")
        aid = s["id"]
        pasta = autoedicao._pasta(autoedicao.obter(aid))
        (pasta / "extra.txt").write_text("x")
        autoedicao.diff(aid)  # a pessoa vê as mudanças antes de testar
        autoedicao.rodar_testes(aid, sincrono=True)
        self.assertTrue(autoedicao.obter(aid)["testes"]["passou"])
        (self.repo / "valor.txt").write_text("1\nsujo\n")  # mudança não commitada na versão em uso
        with self.assertRaises(autoedicao.AutoedicaoErro):
            autoedicao.aplicar(aid)
        _git(self.repo, "checkout", "--", "valor.txt")
        (self.repo / "outro.txt").write_text("y")
        _git(self.repo, "add", "-A")
        _git(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "avançou")
        with self.assertRaises(autoedicao.AutoedicaoErro) as ctx:  # não dá para avançar sem misturar
            autoedicao.aplicar(aid)
        self.assertIn("mudou", ctx.exception.message)
        self.assertFalse((self.repo / "extra.txt").exists())
        autoedicao.descartar(aid)
        self.assertEqual(autoedicao.obter(aid)["status"], "descartada")
        self.assertFalse(autoedicao._pasta(autoedicao.obter(aid)).exists())

    def test_testes_so_depois_de_ver_o_diff_e_alertas(self):
        aid = autoedicao.iniciar("Risco")["id"]
        self.addCleanup(autoedicao.descartar, aid)  # cópia ativa vira pasta permitida: não deixa sobrar
        pasta = autoedicao._pasta(autoedicao.obter(aid))
        (pasta / "tests" / "test_ok.py").write_text(
            (pasta / "tests" / "test_ok.py").read_text() + "\nimport subprocess  # rodaria algo\n", encoding="utf-8")
        with self.assertRaises(autoedicao.AutoedicaoErro) as ctx:
            autoedicao.rodar_testes(aid, sincrono=True)
        self.assertIn("Ver mudanças", ctx.exception.message)
        self.assertFalse(autoedicao.publico(autoedicao.obter(aid))["diff_visto"])
        d = autoedicao.diff(aid)
        self.assertIn("tests/test_ok.py: mexe nos testes (eles rodam quando você clica em Rodar testes)", d["alertas"])
        self.assertIn("tests/test_ok.py: roda programas", d["alertas"])
        self.assertTrue(autoedicao.publico(autoedicao.obter(aid))["diff_visto"])
        (pasta / "valor.txt").write_text("1\n\n", encoding="utf-8")  # mudou depois de ver: precisa ver de novo
        with self.assertRaises(autoedicao.AutoedicaoErro):
            autoedicao.rodar_testes(aid, sincrono=True)

    def test_aplicar_barra_chave_no_commit(self):
        aid = autoedicao.iniciar("Chave")["id"]
        self.addCleanup(autoedicao.descartar, aid)
        pasta = autoedicao._pasta(autoedicao.obter(aid))
        (pasta / "config_local.py").write_text('CHAVE = "gsk_' + "A1b2" * 10 + '"\n', encoding="utf-8")
        autoedicao.diff(aid)
        autoedicao.rodar_testes(aid, sincrono=True)
        self.assertTrue(autoedicao.obter(aid)["testes"]["passou"])
        with self.assertRaises(autoedicao.AutoedicaoErro) as ctx:
            autoedicao.aplicar(aid)
        self.assertIn("checagem de chaves", ctx.exception.message)
        self.assertNotIn("A1b2A1b2", ctx.exception.message)  # a chave não aparece na mensagem
        self.assertFalse((self.repo / "config_local.py").exists())  # nada foi aplicado
        autoedicao.agendar_reinicio.assert_not_called()

    def test_ia_nao_tem_ferramenta_de_testar_nem_aplicar(self):
        nomes = {t["name"] for t in ferramentas.TOOLS}
        self.assertIn("autoedicao_iniciar", nomes)
        self.assertFalse({n for n in nomes if "aplicar" in n or "testar" in n or "reverter" in n})


# Cada arquivo de teste é importado sozinho, como se fosse o primeiro, no mesmo jeito que a autoedição
# roda a suíte: `python -I` (sem a pasta atual nem PYTHONPATH no sys.path) e com o sys.argv do unittest.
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
