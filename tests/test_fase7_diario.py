"""Fase 7, parte 1: diário de sinais do espelho (perfil.py).

Só sinais, nunca o texto; banco local à parte (perfil.db em PEGASUS_DATA_DIR); desligado até a pessoa ligar;
nada vai para o Vault nem para o contexto da IA; apagar é de verdade.
"""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_perfil_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import brain  # noqa: E402
import chat_store  # noqa: E402
import config  # noqa: E402
import contexto  # noqa: E402
import perfil  # noqa: E402
import server  # noqa: E402
import vault  # noqa: E402
from test_providers import GROQ_KEY, FakeGroq  # noqa: E402

AGORA = datetime(2026, 12, 20, 9, 30).timestamp()  # domingo, 9h30


def _retrato(pasta):
    """O cofre, menos a nota da conversa (07-Conversas), que toda conversa grava de propósito."""
    raiz = Path(pasta)
    return sorted((str(p.relative_to(raiz)), p.read_bytes() if p.is_file() else b"") for p in raiz.rglob("*")
                  if p.relative_to(raiz).parts[0] != "07-Conversas")


class Base(unittest.TestCase):
    def setUp(self):
        perfil.apagar_tudo()
        self.addCleanup(perfil.apagar_tudo)
        self.tmp = Path(tempfile.mkdtemp(prefix="pegasus_perfil_vault_"))
        self.vp = str(self.tmp / "Vault")
        vault.ensure_vault(self.vp)
        chat_store.init()

    def cfg(self, **over):
        cfg = config.load_config()
        cfg.update({"obsidian_vault_path": self.vp, "busca_semantica": False, "groq_api_key": "",
                    "anthropic_api_key": "", "gemini_api_key": "", "chat_provedor": "auto",
                    "groq_reserva_conversa": False, "perfil_ativo": True})
        cfg.update(over)
        return cfg


class TestSinais(Base):
    def test_energia_pelas_palavras(self):
        self.assertEqual(perfil.energia("Tô cansado hoje, dormi pouco"), "cansado")
        self.assertEqual(perfil.energia("Travei no roteiro, não consigo avançar"), "travado")
        self.assertEqual(perfil.energia("Que ideia incrível, bora!"), "animado")
        self.assertEqual(perfil.energia("Estou ansioso com o lançamento"), "ansioso")
        self.assertEqual(perfil.energia("Resumo da reunião de terça"), "neutro")

    def test_temas_sem_palavras_comuns_nem_de_energia(self):
        self.assertEqual(perfil.temas("Travei no roteiro do curso de barbearia, roteiro difícil"),
                         ["roteiro", "curso", "barbearia", "dificil"])
        self.assertEqual(perfil.temas("Hoje estou cansado"), [])

    def test_desligado_nao_anota(self):
        self.assertIsNone(perfil.registrar(self.cfg(perfil_ativo=False), "Travei no roteiro"))
        self.assertEqual(perfil.listar(), [])
        self.assertFalse(config.load_config()["perfil_ativo"])  # padrão: desligado

    def test_anota_so_sinais_nunca_o_texto(self):
        s = perfil.registrar(self.cfg(), "Travei no roteiro do curso de barbearia secreto-xyz", modo="rapido",
                             chat_id="c1", executadas=[{"type": "create_note", "path": "01-Inbox/a.md"},
                                                       {"type": "create_note", "path": "03-Decisoes/b.md"},
                                                       {"type": "update_note", "path": "01-Inbox/a.md"}],
                             agora=AGORA)
        self.assertEqual((s["hora"], s["dia_semana"], s["energia"]), (9, 6, "travado"))
        self.assertEqual((s["comecou"], s["avancou"]), (1, 1))
        self.assertEqual(s["palavras"], 8)
        crus = perfil.db_path().read_bytes()
        self.assertNotIn(b"Travei no roteiro", crus)  # a frase nunca é guardada
        self.assertEqual(perfil.db_path().parent, config.DATA_DIR)

    def test_resumo_e_apagar(self):
        c = self.cfg()
        perfil.registrar(c, "Travei no roteiro", agora=AGORA)
        perfil.registrar(c, "Que ideia incrível para o roteiro", agora=AGORA + 3600 * 10)  # 19h30
        perfil.registrar(c, "Muito antigo", agora=AGORA - 86400 * 60)
        r = perfil.resumo(30, agora=AGORA + 3600 * 11)
        self.assertEqual(r["mensagens"], 2)
        self.assertEqual(r["energia"]["travado"], 1)
        self.assertEqual(r["energia"]["animado"], 1)
        self.assertEqual(r["faixas"], {"madrugada": 0, "manhã": 1, "tarde": 0, "noite": 1})
        self.assertEqual(r["dias_semana"]["dom"], 2)
        self.assertEqual(r["temas"][0], {"tema": "roteiro", "vezes": 2})
        um = perfil.listar(90, agora=AGORA + 3600 * 11)[0]
        self.assertTrue(perfil.apagar(um["id"]))
        self.assertFalse(perfil.apagar(um["id"]))
        self.assertEqual(perfil.apagar_tudo(), 2)
        self.assertEqual(perfil.listar(365), [])


class TestNaConversa(Base):
    def test_conversa_anota_e_nao_toca_no_vault_nem_no_contexto(self):
        FakeGroq(self, [{"content": "Vamos destravar por partes."}])
        perfil.registrar(self.cfg(), "Estou cansado e travado no roteiro")
        cfg = self.cfg(groq_api_key=GROQ_KEY)
        ctx = contexto.montar(cfg, "travei no roteiro", "rapido")
        self.assertNotIn("cansado", ctx.texto)  # o diário não entra no contexto da IA
        antes = _retrato(self.vp)
        out = brain.handle_chat(cfg, {"message": "Travei no roteiro de novo"})
        self.assertTrue(out["ok"])
        sinais = perfil.listar()
        self.assertEqual(len(sinais), 2)
        self.assertEqual((sinais[0]["energia"], sinais[0]["chat_id"]), ("travado", out["chat_id"]))
        self.assertEqual(_retrato(self.vp), antes)  # nada foi gravado no Vault

    def test_conversa_com_diario_desligado_nao_anota(self):
        FakeGroq(self, [{"content": "Ok."}])
        brain.handle_chat(self.cfg(groq_api_key=GROQ_KEY, perfil_ativo=False), {"message": "Travei no roteiro"})
        self.assertEqual(perfil.listar(), [])

    def test_falha_do_diario_nao_derruba_a_conversa(self):
        FakeGroq(self, [{"content": "Ok."}])
        original = perfil.registrar
        perfil.registrar = lambda *a, **k: (_ for _ in ()).throw(OSError("disco cheio"))
        self.addCleanup(setattr, perfil, "registrar", original)
        with self.assertLogs("pegasus.brain", level="WARNING"):
            out = brain.handle_chat(self.cfg(groq_api_key=GROQ_KEY), {"message": "Travei no roteiro"})
        self.assertTrue(out["ok"])


class TestApi(Base):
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
        data = json.dumps(body).encode() if body is not None else None
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, method=method,
                                   headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=10) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def test_ligar_ver_e_apagar_pela_api(self):
        st, cfg = self.req("GET", "/api/config")
        self.assertEqual((st, cfg["perfil_ativo"]), (200, False))
        st, _ = self.req("POST", "/api/config", {"perfil_ativo": True})
        self.addCleanup(config.save_config, {"perfil_ativo": False})
        self.assertEqual(st, 200)
        self.assertTrue(self.req("GET", "/api/config")[1]["perfil_ativo"])
        s = perfil.registrar(config.load_config(), "Que ideia incrível")
        st, d = self.req("GET", "/api/perfil?dias=7")
        self.assertEqual(st, 200)
        self.assertTrue(d["ativo"])
        self.assertEqual(d["resumo"]["mensagens"], 1)
        self.assertEqual(d["sinais"][0]["energia"], "animado")
        self.assertEqual(self.req("GET", "/api/perfil?dias=abc")[0], 400)
        self.assertEqual(self.req("DELETE", f"/api/perfil/sinais/{s['id']}")[0], 200)
        self.assertEqual(self.req("DELETE", f"/api/perfil/sinais/{s['id']}")[0], 404)
        perfil.registrar(config.load_config(), "outra")
        st, d = self.req("DELETE", "/api/perfil/sinais")
        self.assertEqual((st, d["apagados"]), (200, 1))


if __name__ == "__main__":
    unittest.main()
