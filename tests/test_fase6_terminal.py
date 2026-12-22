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
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import chat_store  # noqa: E402
import config  # noqa: E402
import projetos  # noqa: E402
import server  # noqa: E402
from maos import pty_terminal, registro, sessoes, vinculo  # noqa: E402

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


class SessaoFalsa:
    """Shell falso: `ler` devolve o que foi posto em `saidas`; None encerra."""
    abertas = 0

    def __init__(self, cwd, limite=None, shell=None):
        import queue
        self.cwd = cwd
        self.q = queue.Queue()
        self.escrito = []
        self.fechada = False
        SessaoFalsa.abertas += 1

    def ler(self):
        return self.q.get()

    def escrever(self, t):
        self.escrito.append(t)

    def redimensionar(self, l, c):
        self.tam = (l, c)

    def fechar(self):
        if not self.fechada:
            self.fechada = True
            self.q.put(None)


def _esperar(cond, limite=5):
    import time
    fim = time.time() + limite
    while time.time() < fim:
        if cond():
            return True
        time.sleep(0.01)
    return False


class TestGerenciador(Base):
    def setUp(self):
        super().setUp()
        self.agora = [1000.0]
        self.g = sessoes.Gerenciador(relogio=lambda: self.agora[0], fabrica=SessaoFalsa)
        self.cfg.update(terminal_max_sessoes=2, terminal_ocioso_min=60, terminal_buffer_kb=16)

    def tearDown(self):
        self.g.encerrar_todas("teste")

    def janela(self):
        recebidas = []
        return sessoes.Janela(recebidas.append), recebidas

    def test_reconectar_recebe_o_historico(self):
        sg, nova = self.g.obter_ou_abrir(self.cfg, "chat:a", "/tmp", "projeto")
        self.assertTrue(nova)
        j, rec = self.janela()
        sg.conectar(j)
        sg.sessao.q.put("marca\n")
        self.assertTrue(_esperar(lambda: rec == ["marca\n"]))
        sg.desconectar(j)
        sg2, nova = self.g.obter_ou_abrir(self.cfg, "chat:a", "/tmp", "projeto")
        self.assertIs(sg2, sg)
        self.assertFalse(nova)
        hist, escritor = sg.conectar(self.janela()[0])
        self.assertEqual((hist, escritor), ("marca\n", True))

    def test_buffer_guarda_so_o_final(self):
        sg, _ = self.g.obter_ou_abrir(self.cfg, "chat:b", "/tmp", "p")
        for i in range(40):
            sg.sessao.q.put(f"{i:04d}" + "x" * 1020)
        self.assertTrue(_esperar(lambda: sg.historico().startswith("0024") or len(sg.historico()) <= 16 * 1024
                                 and "0039" in sg.historico()))
        h = sg.historico()
        self.assertLessEqual(len(h), 16 * 1024)
        self.assertIn("0039", h)
        self.assertNotIn("0000", h)

    def test_limite_lista_os_abertos(self):
        self.g.obter_ou_abrir(self.cfg, "chat:1", "/tmp", "p1")
        self.g.obter_ou_abrir(self.cfg, "chat:2", "/tmp", "p2")
        with self.assertRaises(sessoes.LimiteTerminais) as e:
            self.g.obter_ou_abrir(self.cfg, "chat:3", "/tmp", "p3")
        self.assertIn("chat:1", str(e.exception))
        self.assertIn("sem janela", str(e.exception))

    def test_ociosidade_com_relogio_falso(self):
        sg, _ = self.g.obter_ou_abrir(self.cfg, "chat:o", "/tmp", "p")
        j, _ = self.janela()
        sg.conectar(j)
        self.agora[0] += 3 * 3600
        self.assertEqual(self.g.limpar_ociosas(self.cfg), [])  # com janela aberta não fecha
        sg.desconectar(j)
        self.agora[0] += 59 * 60
        self.assertEqual(self.g.limpar_ociosas(self.cfg), [])
        self.agora[0] += 61
        self.assertEqual(self.g.limpar_ociosas(self.cfg), ["chat:o"])
        self.assertTrue(sg.sessao.fechada)
        ev = [x for x in registro.ultimos(20) if x["evento"] == "terminal_fechado" and x.get("chave") == "chat:o"]
        self.assertEqual(ev[-1]["motivo"], "ocioso")

    def test_uma_janela_escreve_e_outra_assume(self):
        sg, _ = self.g.obter_ou_abrir(self.cfg, "chat:w", "/tmp", "p")
        a, rec_a = self.janela()
        b, rec_b = self.janela()
        self.assertTrue(sg.conectar(a)[1])
        self.assertFalse(sg.conectar(b)[1])
        self.assertFalse(sg.escrever(b, "ls\r"))
        self.assertTrue(sg.escrever(a, "pwd\r"))
        sg.assumir(b)
        self.assertIn({"type": "papel", "escritor": False}, rec_a)
        self.assertTrue(sg.escrever(b, "ls\r"))
        self.assertEqual(sg.sessao.escrito, ["pwd\r", "ls\r"])
        sg.desconectar(b)  # a escritora saiu: a que ficou passa a escrever
        self.assertIn({"type": "papel", "escritor": True}, rec_a)

    def test_encerrar_avisa_as_janelas_e_registra(self):
        sg, _ = self.g.obter_ou_abrir(self.cfg, "projeto:x", "/tmp", "p")
        j, rec = self.janela()
        sg.conectar(j)
        sg.escrever(j, "segredo-digitado\r")
        self.assertTrue(self.g.encerrar("projeto:x", "exclusao"))
        self.assertIn(None, rec)
        self.assertFalse(self.g.encerrar("projeto:x"))
        linhas = registro.caminho().read_text(encoding="utf-8")
        self.assertIn('"motivo": "exclusao"', linhas)
        self.assertNotIn("segredo-digitado", linhas)

    def test_shell_que_sai_sozinho(self):
        sg, _ = self.g.obter_ou_abrir(self.cfg, "chat:s", "/tmp", "p")
        sg.sessao.q.put(None)
        self.assertTrue(_esperar(lambda: self.g.obter("chat:s") is None))


@unittest.skipUnless(IS_POSIX, "usa bash e pty (no Windows o mesmo código usa pywinpty)")
class TestShellReal(Base):
    def test_ambiente_sem_chaves_nem_desvio_do_login(self):
        nomes = (*pty_terminal.VARIAVEIS_DESVIO, "GROQ_API_KEY", "GEMINI_API_KEY")
        with mock.patch.dict(os.environ, {n: "valor-secreto-" + n for n in nomes}):
            env = pty_terminal._ambiente()
        for n in nomes:
            self.assertNotIn(n, env)

    def test_encerrar_mata_os_filhos(self):
        import subprocess
        import time
        g = sessoes.Gerenciador()
        sg, _ = g.obter_ou_abrir(self.cfg, "chat:filhos", str(self.proj), "projeto")
        marca = f"{int(time.time() * 1000) % 100000 + 900000}"
        sg.sessao.escrever(f"sleep {marca} &\n")
        achou = _esperar(lambda: marca in subprocess.run(["ps", "-eo", "args"], capture_output=True, text=True).stdout)
        self.assertTrue(achou)
        g.encerrar("chat:filhos")
        self.assertTrue(_esperar(lambda: marca not in subprocess.run(["ps", "-eo", "args"], capture_output=True,
                                                                     text=True).stdout))


class TestRotas(Base):
    @classmethod
    def setUpClass(cls):
        config.ensure_env()
        cls.httpd = server.create_server(port=0)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        sessoes.gerenciador.encerrar_todas("teste")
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
                        m = json.loads(msg)
                        if m["type"] == "sessao":
                            continue
                        return m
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


@unittest.skipUnless(IS_POSIX, "usa bash e pty (no Windows o mesmo código usa pywinpty)")
class TestReconexao(TestRotas):
    def test_sair_e_voltar_mantem_o_shell(self):
        import websockets
        c = chat_store.create_chat("c", pasta="projeto")
        url = f"ws://127.0.0.1:{self.port}/api/terminal/ws?chave=chat:{c['id']}"
        hdr = {"Origin": f"http://127.0.0.1:{self.port}"}

        async def primeira():
            async with websockets.connect(url, additional_headers=hdr) as ws:
                ini = json.loads(await asyncio.wait_for(ws.recv(), 10))
                await ws.send(json.dumps({"type": "input", "data": "echo marca-$((40+2))\n"}))
                acc = ""
                while "marca-42" not in acc:
                    acc += await asyncio.wait_for(ws.recv(), 10)
                return ini

        async def segunda():
            async with websockets.connect(url, additional_headers=hdr) as ws:
                ini = json.loads(await asyncio.wait_for(ws.recv(), 10))
                hist = await asyncio.wait_for(ws.recv(), 10)
                await ws.send(json.dumps({"type": "encerrar"}))
                fim = ""
                while '"fim"' not in fim:
                    fim = await asyncio.wait_for(ws.recv(), 10)
                return ini, hist

        with mock.patch.object(config, "load_config", return_value=self.cfg):
            ini = asyncio.run(primeira())
            self.assertTrue(ini["nova"])
            self.assertEqual(sessoes.gerenciador.listar()[0]["chave"], f"chat:{c['id']}")
            ini2, hist = asyncio.run(segunda())
        self.assertFalse(ini2["nova"])
        self.assertIn("marca-42", hist)
        self.assertEqual(sessoes.gerenciador.listar(), [])
        eventos = [x["evento"] for x in registro.ultimos(30) if x.get("chave") == f"chat:{c['id']}"]
        for ev in ("terminal_aberto", "terminal_reconectado", "terminal_fechado"):
            self.assertIn(ev, eventos)

    def test_excluir_conversa_encerra_o_terminal(self):
        g = sessoes.gerenciador
        c = chat_store.create_chat("c", pasta="projeto")
        g.obter_ou_abrir(self.cfg, f"chat:{c['id']}", str(self.proj), "projeto")
        st, _ = self.req("DELETE", f"/api/chats/{c['id']}")
        self.assertEqual(st, 200)
        self.assertIsNone(g.obter(f"chat:{c['id']}"))


class TestClaudeCode(Base):
    def test_deteccao(self):
        from maos import claude_code
        bin_ = self.tmp / "bin"
        bin_.mkdir()
        falso = bin_ / ("claude.cmd" if not IS_POSIX else "claude")
        falso.write_text("#!/bin/sh\necho '{\"loggedIn\": true, \"authMethod\": \"claude.ai\"}'\n")
        falso.chmod(0o755)
        with mock.patch.dict(os.environ, {"PATH": str(bin_)}):
            achado, ok = claude_code.localizar(self.cfg)
            # No Windows o PATHEXT devolve a extensão em maiúsculas (claude.CMD): mesmo arquivo.
            self.assertEqual((os.path.normcase(achado), ok), (os.path.normcase(str(falso)), True))
            self.assertEqual(claude_code.comando(self.cfg, False), "claude\r")
            self.assertEqual(claude_code.comando(self.cfg, True), "claude --continue\r")
            if IS_POSIX:
                self.assertEqual(claude_code.status(self.cfg)["selo"], "assinatura")
        with mock.patch.dict(os.environ, {"PATH": str(self.tmp / "vazio")}):
            self.assertIsNone(claude_code.localizar(self.cfg))
            st = claude_code.status(self.cfg)
            self.assertEqual((st["instalado"], st["selo"]), (False, "nao_instalado"))
            cfg = dict(self.cfg, claude_code_caminho=str(falso))
            self.assertEqual(claude_code.localizar(cfg), (str(falso), False))
            self.assertNotIn("dangerously", claude_code.comando(cfg, True))
            self.assertIn(str(falso), claude_code.comando(cfg, False))  # fora do PATH: o caminho, entre aspas

    def test_selos(self):
        from maos import claude_code as cc
        self.assertEqual(cc.selo({"loggedIn": True, "authMethod": "claude.ai"})["selo"], "assinatura")
        self.assertEqual(cc.selo({"loggedIn": False, "authMethod": "none"})["selo"], "sem_login")
        self.assertEqual(cc.selo({"loggedIn": True, "authMethod": "api_key"})["selo"], "api")
        self.assertEqual(cc.selo({"loggedIn": True, "authMethod": "third_party", "apiProvider": "bedrock"})["selo"], "api")
        self.assertEqual(cc.selo(None)["selo"], "desconhecido")
        visto = {}

        def rodar(cmd, env):
            visto["env"] = env
            return 'texto antes {"loggedIn": true, "authMethod": "api_key_helper"}'
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-ant-x", "PATH": os.environ.get("PATH", "")}), \
                mock.patch.object(cc, "localizar", return_value=("claude", True)):
            self.assertEqual(cc.status(self.cfg, rodar=rodar)["selo"], "api")
        self.assertNotIn("ANTHROPIC_API_KEY", visto["env"])  # mesmo ambiente do terminal


class TestProtecoes(Base):
    def test_credenciais_e_configuracao_do_claude_code(self):
        from maos import permissoes
        (self.proj / ".claude").mkdir()
        (self.proj / ".claude" / "settings.json").write_text("{}")
        (self.proj / ".credentials.json").write_text("{}")
        (self.proj / "CLAUDE.md").write_text("# regras")
        with self.assertRaises(permissoes.PermissaoNegada):
            permissoes.resolver(self.cfg, "projeto/.credentials.json")
        permissoes.resolver(self.cfg, "projeto/.claude/settings.json")  # ler pode
        permissoes.resolver(self.cfg, "projeto/CLAUDE.md")
        for alvo in ("projeto/.claude/settings.json", "projeto/CLAUDE.md", "projeto/src/claude.md",
                     "projeto/.claude/novo.json"):
            with self.assertRaises(permissoes.PermissaoNegada, msg=alvo):
                permissoes.resolver(self.cfg, alvo, para_escrita=True)
        permissoes.resolver(self.cfg, "projeto/src/novo.py", para_escrita=True)

    def test_perfil_do_claude_nunca_e_pasta_permitida(self):
        from maos import permissoes
        casa = self.tmp / "casa"
        (casa / ".claude" / "projects").mkdir(parents=True)
        with mock.patch("pathlib.Path.home", return_value=casa):
            r = permissoes.raizes(dict(self.cfg, maos_pastas=f"{casa / '.claude'};{casa / '.claude' / 'projects'};{self.proj}"))
        self.assertEqual([x.nome for x in r], ["projeto"])

    def test_nenhuma_ferramenta_da_ia_chega_ao_terminal(self):
        import brain
        from maos import ferramentas
        nomes = {t["name"] for t in brain.TOOLS + [brain.PESQUISA_TOOL] + ferramentas.TOOLS}
        for n in nomes:
            self.assertNotIn("terminal", n)
            self.assertNotIn("claude", n)
        fonte = (Path(ferramentas.__file__)).read_text(encoding="utf-8") + Path(brain.__file__).read_text(encoding="utf-8")
        for proibido in ("sessoes", "pty_terminal", "claude_code"):
            self.assertNotIn(proibido, fonte)


@unittest.skipUnless(IS_POSIX, "usa bash e pty (no Windows o mesmo código usa pywinpty)")
class TestBotaoClaude(TestRotas):
    def test_botao_escreve_claude_e_registra(self):
        import websockets
        bin_ = self.tmp / "bin"
        bin_.mkdir()
        falso = bin_ / "claude"
        falso.write_text("#!/bin/sh\necho CLAUDE-FALSO \"$@\"\n")
        falso.chmod(0o755)
        c = chat_store.create_chat("c", pasta="projeto/src")
        url = f"ws://127.0.0.1:{self.port}/api/terminal/ws?chave=chat:{c['id']}"

        async def go():
            async with websockets.connect(url, additional_headers={"Origin": f"http://127.0.0.1:{self.port}"}) as ws:
                await asyncio.wait_for(ws.recv(), 10)
                await ws.send(json.dumps({"type": "claude", "continuar": True}))
                acc = ""
                while "CLAUDE-FALSO --continue" not in acc:
                    acc += await asyncio.wait_for(ws.recv(), 10)
                return acc

        with mock.patch.dict(os.environ, {"PATH": f"{bin_}:{os.environ.get('PATH', '')}"}), \
                mock.patch.object(config, "load_config", return_value=self.cfg):
            asyncio.run(go())
        ev = [x for x in registro.ultimos(20) if x["evento"] == "claude_code_iniciado"]
        self.assertEqual((ev[-1]["chave"], ev[-1]["pasta"], ev[-1]["continuar"]), (f"chat:{c['id']}", "projeto/src", True))

    def test_trecho_sai_sem_chaves(self):
        chave = "gsk_" + "a" * 40
        st, d = self.req("POST", "/api/terminal/trecho", {"texto": f"erro: {chave}"})
        self.assertEqual(st, 200)
        self.assertNotIn(chave, d["texto"])
