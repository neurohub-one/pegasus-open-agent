"""Testes da Camada 3: ponte OpenCode com opencode.db e CLI simulados (roda em Linux e Windows)."""
import json
import os
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="pegasus_oc_"))
os.environ["PEGASUS_DATA_DIR"] = str(TMP / "data")
os.environ["PEGASUS_ENV_PATH"] = str(TMP / ".env")
# Rodando o arquivo direto, o 1º argumento pode apontar outra instalação. Em `unittest discover` o
# sys.argv é do unittest (`discover`, `-s`...), então nunca é lido aqui.
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, sys.argv.pop(1) if __name__ == "__main__" and len(sys.argv) > 1
                else str(Path(__file__).resolve().parent.parent))

import chat_store  # noqa: E402
import config  # noqa: E402
import groq_client  # noqa: E402
import opencode_bridge as ob  # noqa: E402
import vault  # noqa: E402

DB = TMP / "opencode.db"
VAULT = TMP / "Vault"
WORK = TMP / "work"
AGENTS_DIR = TMP / "agents"
FAKE_CLI_PY = TMP / "fake_cli.py"

SCHEMA = """
CREATE TABLE session_v2 (id TEXT PRIMARY KEY, parent_id TEXT, title TEXT, agent TEXT, model TEXT, directory TEXT,
  time_created INTEGER, time_updated INTEGER, time_busy INTEGER, time_idle INTEGER, idle_outcome TEXT,
  tokens_input INTEGER, tokens_output INTEGER, tokens_reasoning INTEGER, cost REAL, time_archived INTEGER);
CREATE TABLE session_part (session_id TEXT, type TEXT, data TEXT, time_created INTEGER, time_updated INTEGER, ordinal INTEGER);
CREATE TABLE session_message (session_id TEXT, type TEXT, data TEXT, seq INTEGER);
"""

FAKE_CLI = r'''
import json, sqlite3, sys, time, os, uuid
args = sys.argv[1:]
files = [args[i + 1] for i, a in enumerate(args) if a == "--file"]
if not any(f.endswith("-spec.md") for f in files):
    # modo chat contínuo: mensagem natural, nova sessão (--title) ou continuação (--session)
    with open(os.environ["FAKE_OC_ARGS"], "a", encoding="utf-8") as fh:
        fh.write(json.dumps(args, ensure_ascii=False) + "\n")
    assert "--auto" in args and "--agent" in args, args
    msg = args[-1]
    agent = args[args.index("--agent") + 1]
    db = sqlite3.connect(os.environ["FAKE_OC_DB"])
    now = int(time.time() * 1000)
    if os.environ.get("FAKE_OC_SUSPEND"):
        # OpenCode desconectado: cria a sessão, suspende logo em seguida e o CLI fica parado para sempre
        sid = "ses_susp_" + uuid.uuid4().hex[:8]
        db.execute("INSERT INTO session_v2 (id, title, agent, model, directory, time_created, time_updated, time_busy, "
                   "time_suspended, tokens_input, tokens_output, tokens_reasoning, cost) "
                   "VALUES (?, ?, ?, NULL, ?, ?, ?, ?, ?, 0, 0, 0, 0)",
                   (sid, args[args.index("--title") + 1], agent, os.getcwd(), now, now, now, now + 1))
        db.commit()
        time.sleep(120)
        sys.exit(0)
    if "--session" in args:
        sid = args[args.index("--session") + 1]
        db.execute("UPDATE session_v2 SET time_busy = ?, time_updated = ? WHERE id = ?", (now, now, sid))
    else:
        sid = "ses_chat_" + uuid.uuid4().hex[:8]
        db.execute("INSERT INTO session_v2 VALUES (?, NULL, ?, ?, 'm', ?, ?, ?, ?, NULL, NULL, 10, 5, 0, 0, NULL)",
                   (sid, args[args.index("--title") + 1], agent, os.getcwd(), now, now, now))
    db.commit()
    print("pensando...", flush=True)
    time.sleep(float(os.environ.get("FAKE_OC_CHAT_SLEEP", "1.0")))
    now2 = int(time.time() * 1000)
    db.execute("INSERT INTO session_part VALUES (?, 'text', ?, ?, ?, 1)",
               (sid, json.dumps({"text": "Rascunho intermediario"}), now2, now2))
    db.execute("INSERT INTO session_part VALUES (?, 'text', ?, ?, ?, 2)",
               (sid, json.dumps({"text": "## Resposta\n\n| Item | Valor |\n|---|---|\n| pergunta | " + msg + " |"}), now2 + 1, now2 + 1))
    db.execute("UPDATE session_v2 SET time_idle = ?, idle_outcome = 'succeeded', time_updated = ? WHERE id = ?",
               (now2 + 2, now2 + 2, sid))
    db.commit()
    sys.exit(0)
title = args[args.index("--title") + 1]
agent = args[args.index("--agent") + 1]
spec = args[args.index("--file") + 1]
assert "--auto" in args and os.path.isfile(spec), args
db = sqlite3.connect(os.environ["FAKE_OC_DB"])
now = int(time.time() * 1000)
db.execute("INSERT INTO session_v2 VALUES ('ses_root', NULL, ?, ?, '{\"modelID\": \"nemotron-ultra\"}', ?, ?, ?, ?, NULL, NULL, 1200, 80, 0, 0, NULL)",
           (title, agent, os.getcwd(), now, now, now))
db.execute("INSERT INTO session_v2 VALUES ('ses_dev', 'ses_root', 'sub', 'dev', 'nemotron', '', ?, ?, ?, NULL, NULL, 300, 40, 0, 0, NULL)", (now, now, now))
db.execute("INSERT INTO session_part VALUES ('ses_root', 'tool', ?, ?, ?, 1)",
           (json.dumps({"tool": "task", "state": {"status": "completed", "input": {"subagent_type": "dev", "description": "implementar"}}}), now, now))
db.execute("INSERT INTO session_part VALUES ('ses_dev', 'text', ?, ?, ?, 1)", (json.dumps({"text": "Escrevendo server.py"}), now + 1, now + 1))
db.commit()
print("OpenCode fake: iniciando", flush=True)
time.sleep(float(os.environ.get("FAKE_OC_SLEEP", "1.5")))
now2 = int(time.time() * 1000)
db.execute("UPDATE session_v2 SET time_idle = ?, idle_outcome = 'succeeded', time_updated = ?", (now2, now2))
db.execute("INSERT INTO session_part VALUES ('ses_root', 'text', ?, ?, ?, 2)",
           (json.dumps({"text": "## Entrega\nMVP pronto: server.py criado. Teste com python server.py."}), now2, now2))
db.commit()
print("OpenCode fake: concluído gsk_SEGREDOVAZADO123456", flush=True)
'''


def make_cli() -> Path:
    FAKE_CLI_PY.write_text(FAKE_CLI, encoding="utf-8")
    if os.name == "nt":
        cli = TMP / "opencode-cli.cmd"
        cli.write_text(f'@"{sys.executable}" "{FAKE_CLI_PY}" %*\r\n', encoding="utf-8")
    else:
        cli = TMP / "opencode-cli.exe"
        cli.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{FAKE_CLI_PY}" "$@"\n', encoding="utf-8")
        cli.chmod(0o755)
    return cli


class TestBridge(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        WORK.mkdir(parents=True)
        AGENTS_DIR.mkdir()
        (AGENTS_DIR / "dev.md").write_text("---\nmodel: nvidia/nemotron-ultra\ndescription: Dev\n---\nCorpo", encoding="utf-8")
        sqlite3.connect(DB).executescript(SCHEMA)
        os.environ["FAKE_OC_DB"] = str(DB)
        # No Windows o stdout do CLI falso (Python) sairia em cp1252; o OpenCode real escreve UTF-8.
        os.environ["PYTHONIOENCODING"] = "utf-8"
        config.ensure_env()
        config.save_config({
            "obsidian_vault_path": str(VAULT), "opencode_db_path": str(DB), "opencode_cli_path": str(make_cli()),
            "opencode_agents_dir": str(AGENTS_DIR), "opencode_workdir": str(WORK),
        })
        chat_store.init()
        vault.ensure_vault(str(VAULT))
        cls.cfg = config.load_config()
        cls.cfg["groq_api_key"] = "gsk_TESTKEY000000000000"
        cls.idea = vault.quick_save_inbox(str(VAULT), "Gerador de propostas para clínicas", "Gerador de propostas")["path"]

    def test_1_agents(self):
        d = ob.list_agents(self.cfg)
        self.assertEqual([a["id"] for a in d["agents"]], ob.AGENT_IDS)
        dev = next(a for a in d["agents"] if a["id"] == "dev")
        self.assertEqual(dev["model"], "nvidia/nemotron-ultra")
        self.assertFalse(next(a for a in d["agents"] if a["id"] == "copy")["configured"])

    def test_2_prepare_spec(self):
        seen = {}

        def fake_chat(cfg, messages, temperature=0.3):
            seen["user"] = messages[-1]["content"]
            return {"text": "<think>x</think>```markdown\n# SPEC — MVP Propostas\n\n## Objetivo\nX\n```", "model": "m", "latency_ms": 1}

        orig = groq_client.chat_completion
        groq_client.chat_completion = fake_chat
        try:
            d = ob.prepare_spec(self.cfg, {"note_paths": [self.idea], "extra_instructions": "MVP em 48h"})
        finally:
            groq_client.chat_completion = orig
        self.assertEqual(d["suggested_title"], "MVP Propostas")
        self.assertEqual(d["suggested_agent"], "gerente")
        self.assertTrue(d["spec_markdown"].startswith("# SPEC — MVP Propostas"))
        self.assertIn("Gerador de propostas para clínicas", seen["user"])
        self.assertIn("MVP em 48h", seen["user"])
        with self.assertRaises(ValueError):
            ob.prepare_spec(self.cfg, {"note_paths": ["../../x.md"]})
        with self.assertRaises(ValueError):
            ob.prepare_spec(self.cfg, {"note_paths": []})

    def test_2b_spec_usa_modelo_forte_quando_existe(self):
        import providers
        from unittest import mock
        from providers.base import ChatResult
        cfg = dict(self.cfg, anthropic_api_key="sk-ant-" + "z" * 30)
        resp = ChatResult(text="# SPEC — Forte\n\n## Objetivo\nX", model="claude-sonnet-5-5", provider="claude")
        with mock.patch.object(providers, "chat", return_value=resp) as chat, \
                mock.patch.object(groq_client, "chat_completion", side_effect=AssertionError("Groq não deve ser usado")):
            d = ob.prepare_spec(cfg, {"note_paths": [self.idea]})
        self.assertEqual(d["suggested_title"], "Forte")
        self.assertEqual(chat.call_args.kwargs["role"], "especialista")
        self.assertEqual(chat.call_args.kwargs["chain"], ["claude"])
        self.assertIn("Gerador de propostas para clínicas", chat.call_args.kwargs["messages"][0]["content"])

    def test_3_validation(self):
        with self.assertRaises(ValueError):
            ob.start_run(self.cfg, {"title": "x", "agent": "hacker", "spec_markdown": "# a"})
        with self.assertRaises(ValueError):
            ob.start_run(self.cfg, {"title": "x", "agent": "dev", "spec_markdown": "# a", "workdir": str(TMP / "nope")})
        bad = dict(self.cfg, opencode_cli_path=str(TMP / "missing.exe"))
        with self.assertRaises(ValueError):
            ob.start_run(bad, {"title": "x", "agent": "dev", "spec_markdown": "# a"})

    def test_4_full_run(self):
        r = ob.start_run(self.cfg, {"title": "MVP Propostas", "agent": "gerente", "spec_markdown": "# SPEC — MVP\n\n## Objetivo\nX",
                                    "source_notes": [self.idea, "../fora.md"]})
        self.assertEqual(r["status_code"], 202)
        self.assertRegex(r["spec_path"], r"^04-Projetos-OpenCode/\d{4}-\d{2}-\d{2}-mvp-propostas-spec\.md$")
        spec = (VAULT / r["spec_path"]).read_text(encoding="utf-8")
        self.assertIn("tipo: projeto-opencode", spec)
        self.assertIn("status: enviado", spec)
        self.assertIn(f'  - "{self.idea}"', spec)
        self.assertNotIn("fora.md", spec)
        self.assertIn("## Contexto do Vault\n\nNotas de origem: " + vault.wikilink(self.idea), spec)

        saw_working = False
        deadline = time.time() + 15
        st = None
        while time.time() < deadline:
            st = ob.get_status(self.cfg, r["run_id"])
            live = st["live"]
            if live and live["status"] == "working":
                saw_working = True
                self.assertEqual(live["totals"]["working_count"], 2)
                self.assertEqual(live["totals"]["tokens_in"], 1500)
                ids = [a["id"] for a in live["agents"]]
                self.assertEqual(ids, ["gerente", "dev"])
                self.assertEqual(live["agents"][0]["model"], "nemotron-ultra")
                self.assertTrue(any("task" in t["label"] for t in live["timeline"]))
            run = st["runs"][0]
            if run["status"] in ("done", "error") and live and live["status"] == "done":
                break
            time.sleep(0.3)
        self.assertTrue(saw_working)
        run = st["runs"][0]
        self.assertEqual((run["status"], run["exit_code"], run["session_id"]), ("done", 0, "ses_root"))
        self.assertNotIn("gsk_SEGREDOVAZADO123456", chat_store.get_opencode_run(r["run_id"])["output_tail"])
        self.assertIn("concluído", chat_store.get_opencode_run(r["run_id"])["output_tail"])

        s = ob.save_summary(self.cfg, r["run_id"])
        self.assertRegex(s["summary_path"], r"^04-Projetos-OpenCode/\d{4}-\d{2}-\d{2}-mvp-propostas-entrega\.md$")
        txt = (VAULT / s["summary_path"]).read_text(encoding="utf-8")
        self.assertIn("MVP pronto: server.py criado.", txt)
        self.assertIn("tipo: entrega-opencode", txt)
        self.assertIn("## SPEC de Origem\n- " + vault.wikilink(r["spec_path"]), txt)
        self.assertIn("- Nota de origem: " + vault.wikilink(self.idea), txt)
        self.assertEqual(chat_store.get_opencode_run(r["run_id"])["summary_path"], s["summary_path"])
        # Modal também cria um projeto kind='opencode' com a resposta completa gravada no histórico
        chat = r["chat"]
        self.assertEqual(chat["kind"], "opencode")
        self.assertEqual(chat_store.get_chat(chat["id"])["opencode_session_id"], "ses_root")
        msgs = chat_store.get_messages(chat["id"])
        self.assertEqual([m["role"] for m in msgs], ["user", "assistant"])
        self.assertIn("MVP pronto: server.py criado.", msgs[1]["content"])
        self.assertEqual(msgs[1]["model"], "opencode/gerente")

    def test_5_alerts_and_readonly(self):
        now = int(time.time() * 1000)
        conn = sqlite3.connect(DB)
        conn.execute("INSERT INTO session_v2 VALUES ('ses_x', NULL, '[Pegasus] Outro', 'gerente', 'm', '', ?, ?, ?, NULL, NULL, 0, 0, 0, 0, NULL)",
                     (now - 600000, now, now - 600000))
        for i in range(8):
            conn.execute("INSERT INTO session_v2 VALUES (?, 'ses_x', 's', 'dev', 'm', '', ?, ?, NULL, ?, 'failed', 0, 0, 0, 0, NULL)",
                         (f"c{i}", now, now, now))
        conn.execute("INSERT INTO session_message VALUES ('c0', 'assistant', ?, 1)",
                     (json.dumps({"error": {"name": "APIError", "data": {"message": "Provider 503", "statusCode": 503}}}),))
        conn.commit()
        conn.close()
        rid = chat_store.create_opencode_run({"title": "Outro", "agent": "gerente", "spec_path": "x", "started_at": now - 600000})
        before = DB.stat().st_mtime_ns
        st = ob.get_status(self.cfg, rid)
        msgs = " | ".join(a["message"] for a in st["live"]["alerts"])
        self.assertIn("working há 10 min", msgs)
        self.assertIn("Provider 503 (HTTP 503)", msgs)
        self.assertIn("8 subagentes", msgs)
        self.assertEqual(DB.stat().st_mtime_ns, before)
        # mode=ro: escrita pela conexão da ponte deve falhar
        conn = ob._connect_ro(self.cfg)
        try:
            with self.assertRaises(sqlite3.OperationalError):
                conn.execute("INSERT INTO session_part VALUES ('a','text','{}',1,1,1)")
        finally:
            conn.close()
        with self.assertRaises(LookupError):
            ob.get_status(self.cfg, "run_inexistente")

    def test_6_chat_session_continuous(self):
        import server
        import threading
        import urllib.error
        import urllib.request
        args_log = TMP / "chat_args.jsonl"
        os.environ["FAKE_OC_ARGS"] = str(args_log)
        httpd = server.create_server(port=0)
        port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()

        def req(method, path, body=None):
            data = json.dumps(body).encode() if body is not None else None
            r = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, method=method,
                                       headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(r, timeout=10) as resp:
                    return resp.status, json.loads(resp.read().decode())
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read().decode())

        def wait_reply(chat_id):
            deadline = time.time() + 15
            live = None
            while time.time() < deadline:
                s, live = req("GET", f"/api/opencode/chat/{chat_id}/live")
                self.assertEqual(s, 200, live)
                if live["status"] != "working" and live["reply_saved"]:
                    return live
                time.sleep(0.25)
            self.fail(f"Resposta não gravada a tempo: {live}")

        try:
            # 1a mensagem: cria projeto kind='opencode' e sessão nova (--title), sem embrulhar como SPEC
            s, d = req("POST", "/api/opencode/chat", {"message": "Quais os 3 maiores concorrentes?",
                                                       "pinned_notes": [self.idea, "../fora.md"]})
            self.assertEqual(s, 202, d)
            chat = d["chat"]
            self.assertEqual((chat["kind"], chat["opencode_agent"], d["status"]), ("opencode", "pesquisador", "working"))
            self.assertEqual(d["user_message"]["mode"], "opencode")
            s, d = req("POST", "/api/opencode/chat", {"chat_id": chat["id"], "message": "outra"})
            self.assertEqual(s, 400)
            self.assertIn("ainda está respondendo", d["error"])
            live = wait_reply(chat["id"])
            self.assertEqual(live["status"], "done")
            sid = chat_store.get_chat(chat["id"])["opencode_session_id"]
            self.assertTrue(sid and sid.startswith("ses_chat_"), sid)
            s, d = req("GET", f"/api/chats/{chat['id']}")
            msgs = d["messages"]
            self.assertEqual([m["role"] for m in msgs], ["user", "assistant"])
            # a pergunta segue na 1a linha; o contexto do Vault vem DEPOIS dela (ver chat_turn).
            # No Windows o CLI falso é um .cmd, e o cmd.exe corta o argumento na 1a quebra de linha
            # (o OpenCode real é um .exe e recebe a mensagem inteira). Lá só dá para conferir a 1a linha.
            corta_linha = os.name == "nt"
            self.assertIn("| pergunta | Quais os 3 maiores concorrentes?", msgs[1]["content"])
            if not corta_linha:
                self.assertIn("| pergunta | Quais os 3 maiores concorrentes?\n\n[Contexto Pegasus]", msgs[1]["content"])
            self.assertNotIn("Rascunho", msgs[1]["content"])
            self.assertEqual((msgs[1]["mode"], msgs[1]["model"]), ("opencode", "opencode/pesquisador"))
            first = json.loads(args_log.read_text(encoding="utf-8").splitlines()[0])
            self.assertEqual(first[first.index("--title") + 1], "[Pegasus] Quais os 3 maiores concorrentes?")
            self.assertNotIn("--session", first)
            self.assertEqual(first.count("--file"), 1)
            # resolve(): no Windows a pasta temporária pode vir com nome curto (RUNNER~1) de um lado e longo do outro.
            self.assertEqual(Path(first[first.index("--file") + 1]).resolve(), (VAULT / self.idea).resolve())
            self.assertTrue(first[-1].startswith("Quais os 3 maiores concorrentes?"), first[-1])
            if not corta_linha:
                self.assertTrue(first[-1].startswith("Quais os 3 maiores concorrentes?\n\n[Contexto Pegasus]"), first[-1])
                self.assertIn(str(VAULT), first[-1])
            self.assertFalse(any("SPEC" in a for a in first))

            # 2a mensagem: continua a MESMA sessão com --session (e troca de agente)
            s, d = req("POST", "/api/opencode/chat", {"chat_id": chat["id"], "message": "E o preço deles?",
                                                       "agent": "estrategista"})
            self.assertEqual(s, 202, d)
            live = wait_reply(chat["id"])
            second = json.loads(args_log.read_text(encoding="utf-8").splitlines()[-1])
            self.assertEqual(second[second.index("--session") + 1], sid)
            self.assertNotIn("--title", second)
            self.assertEqual(second[second.index("--agent") + 1], "estrategista")
            msgs = chat_store.get_messages(chat["id"])
            self.assertEqual([m["role"] for m in msgs], ["user", "assistant", "user", "assistant"])
            self.assertIn("E o preço deles?", msgs[3]["content"])
            self.assertNotIn("concorrentes", msgs[3]["content"])  # só o texto deste turno
            self.assertEqual(msgs[3]["model"], "opencode/estrategista")
            self.assertEqual(live["reply_message_id"], msgs[3]["id"])
            c = chat_store.get_chat(chat["id"])
            self.assertEqual((c["opencode_session_id"], c["opencode_agent"]), (sid, "estrategista"))

            # validações
            s, _ = req("POST", "/api/opencode/chat", {"message": "x", "agent": "hacker"})
            self.assertEqual(s, 400)
            s, _ = req("POST", "/api/opencode/chat", {"message": "  "})
            self.assertEqual(s, 400)
            s, _ = req("POST", "/api/opencode/chat", {"chat_id": "chat_inexistente", "message": "x"})
            self.assertEqual(s, 404)
            normal = chat_store.create_chat("conversa groq")
            s, _ = req("POST", "/api/opencode/chat", {"chat_id": normal["id"], "message": "x"})
            self.assertEqual(s, 400)
            s, _ = req("GET", "/api/opencode/chat/chat_inexistente/live")
            self.assertEqual(s, 404)
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_7_stalled_session_is_stopped(self):
        # Sessão suspensa sem resposta (OpenCode sem conta/modelo): o Pegasus encerra o CLI e grava o aviso.
        conn = sqlite3.connect(DB)
        conn.execute("ALTER TABLE session_v2 ADD COLUMN time_suspended INTEGER")
        conn.commit()
        conn.close()
        os.environ["FAKE_OC_SUSPEND"] = "1"
        os.environ["FAKE_OC_ARGS"] = str(TMP / "stall_args.jsonl")
        old_grace = ob.SUSPENDED_GRACE_MS
        ob.SUSPENDED_GRACE_MS = 300
        try:
            d = ob.chat_turn(self.cfg, {"message": "Pesquise algo"})
            chat_id = d["chat"]["id"]
            started = time.time()
            live = None
            while time.time() - started < 20:
                live = ob.get_chat_live(self.cfg, chat_id)
                if live["status"] != "working" and live["reply_saved"]:
                    break
                time.sleep(0.3)
            self.assertEqual(live["status"], "error", live)
            self.assertTrue(live["reply_saved"], live)
            self.assertLess(time.time() - started, 20)
            msgs = chat_store.get_messages(chat_id)
            self.assertEqual([m["role"] for m in msgs], ["user", "assistant"])
            self.assertIn("suspendeu a sessão", msgs[1]["content"])
            self.assertIn("OpenCode Desktop", msgs[1]["content"])
            run = chat_store.get_opencode_run(live["run_id"])
            self.assertEqual(run["status"], "error")
            self.assertFalse(ob._is_process_alive(live["run_id"]))
        finally:
            ob.SUSPENDED_GRACE_MS = old_grace
            os.environ.pop("FAKE_OC_SUSPEND", None)

    def test_8_session_state_suspended(self):
        now = 1_000_000
        s = {"time_busy": now - 100, "time_suspended": now - 99, "time_idle": None}
        self.assertEqual(ob.session_state(s, now), "working")  # dentro do prazo: pode voltar
        self.assertEqual(ob.session_state(s, now + ob.SUSPENDED_GRACE_MS), "error")
        resumed = dict(s, time_busy=now - 10)  # voltou a trabalhar depois de suspensa
        self.assertEqual(ob.session_state(resumed, now + ob.SUSPENDED_GRACE_MS), "working")
        finished = dict(s, time_idle=now - 5, idle_outcome="succeeded")
        self.assertEqual(ob.session_state(finished, now + ob.SUSPENDED_GRACE_MS), "done")


if __name__ == "__main__":
    unittest.main(verbosity=2)
