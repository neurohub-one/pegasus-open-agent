import json
import os
import sqlite3
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="pegasus_test_"))
os.environ["PEGASUS_DATA_DIR"] = str(TMP / "data")
os.environ["PEGASUS_ENV_PATH"] = str(TMP / ".env")
# Rodando o arquivo direto, o 1º argumento pode apontar outra instalação. Em `unittest discover` o
# sys.argv é do unittest (`discover`, `-s`...), então nunca é lido aqui.
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, sys.argv.pop(1) if __name__ == "__main__" and len(sys.argv) > 1
                else str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402
import groq_client  # noqa: E402
import brain  # noqa: E402
import vault  # noqa: E402
import server  # noqa: E402

VAULT = TMP / "Vault"
DB = TMP / "opencode.db"
FAKE_KEY = "gsk_TESTSECRETKEY1234567890abcd"

CALLS = []
SCRIPT = {"replies": [], "fail_primary": None}


def fake_request(url, key, data=None, content_type=None, timeout=35, method=None):
    assert key == FAKE_KEY
    CALLS.append({"url": url, "data": data, "content_type": content_type})
    if url.endswith("/models"):
        return 200, {"data": [{"id": "x"}]}
    if url.endswith("/audio/transcriptions"):
        return 200, {"text": " Anota uma ideia de painel financeiro. "}
    payload = json.loads(data.decode("utf-8"))
    if SCRIPT["fail_primary"] and payload["model"] == "openai/gpt-oss-120b":
        raise groq_client.GroqError("x", status=502, code="groq_http_503", upstream_status=SCRIPT["fail_primary"])
    reply = SCRIPT["replies"].pop(0) if SCRIPT["replies"] else "Ok."
    return 200, {"choices": [{"message": {"content": reply}}]}


groq_client._request = fake_request


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        config.ensure_env()
        config.save_config({"obsidian_vault_path": str(VAULT), "opencode_db_path": str(DB),
                            "opencode_cli_path": str(TMP / "nope.exe"),
                            "opencode_workdir": str(TMP),  # workdir real: o teste 23 valida só a CLI
                            "busca_semantica": False,  # busca por significado: testada à parte (test_indice)
                            "local_ia_url": "desligado"})  # um Ollama aberto no PC não entra nos testes
        sqlite3.connect(DB).execute("CREATE TABLE IF NOT EXISTS session_v2 (id TEXT)").connection.commit()
        server.startup()
        cls.httpd = server.create_server(port=0)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def req(self, method, path, body=None, raw=None, headers=None):
        url = f"http://127.0.0.1:{self.port}{path}"
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        h = {"Content-Type": "application/json"} if raw is None else {}
        h.update(headers or {})
        r = urllib.request.Request(url, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(r, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode()), resp.headers
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode()), e.headers


class TestBackend(Base):
    def test_01_health_without_key(self):
        s, d, h = self.req("GET", "/api/health")
        self.assertEqual(s, 200)
        self.assertTrue(d["vault_ok"])
        self.assertFalse(d["groq_configured"])
        self.assertTrue(d["opencode_db_ok"])
        self.assertFalse(d["opencode_cli_ok"])
        self.assertEqual(h["Cache-Control"], "no-store")
        self.assertIn("charset=utf-8", h["Content-Type"])
        for f in vault.FOLDERS:
            self.assertTrue((VAULT / f).is_dir())

    def test_02_chat_without_key_is_friendly(self):
        s, d, _ = self.req("POST", "/api/chat", {"message": "oi"})
        self.assertEqual(s, 400)
        self.assertIn("Configurações", d["error"])

    def test_03_config_masks_key(self):
        s, d, _ = self.req("POST", "/api/config", {"groq_api_key": FAKE_KEY, "auto_send_voice": True})
        self.assertEqual(s, 200)
        self.assertEqual(d["groq_key_masked"], "gsk_••••abcd")
        self.assertTrue(d["auto_send_voice"])
        s, d, _ = self.req("GET", "/api/config")
        self.assertNotIn(FAKE_KEY, json.dumps(d, ensure_ascii=False))
        # máscara reenviada não sobrescreve
        self.req("POST", "/api/config", {"groq_api_key": "gsk_••••abcd"})
        self.assertEqual(config.load_config()["groq_api_key"], FAKE_KEY)
        s, d, _ = self.req("POST", "/api/config", {"groq_chat_model": "inexistente"})
        self.assertEqual(s, 400)
        s, d, _ = self.req("POST", "/api/config/test-groq", {})
        self.assertEqual((s, d["ok"]), (200, True))

    def test_04_path_traversal(self):
        for p in ["../../Windows/win.ini", "01-Inbox/../../x.md", "/etc/passwd", "C:/Windows/win.ini",
                  "01-Inbox/x.txt", ".obsidian/a.md", "outra/a.md"]:
            s, d, _ = self.req("GET", "/api/vault/note?path=" + urllib.request.quote(p))
            self.assertEqual(s, 400, p)
        s, _, _ = self.req("PUT", "/api/vault/note", {"path": "../evil.md", "content": "x"})
        self.assertEqual(s, 400)
        s, _, _ = self.req("DELETE", "/api/vault/note?path=..%2F..%2Fx.md")
        self.assertEqual(s, 400)

    def test_05_vault_crud_and_quick_save(self):
        s, d, _ = self.req("POST", "/api/vault/quick-save", {"content": "Ideia: app de café ☕ para padarias\nmais"})
        self.assertEqual(s, 201)
        p1 = d["path"]
        s, d2, _ = self.req("POST", "/api/vault/quick-save", {"content": "Ideia: app de café ☕ para padarias\nmais"})
        self.assertNotEqual(p1, d2["path"])
        self.assertTrue(d2["path"].endswith("-2.md"))
        s, note, _ = self.req("GET", "/api/vault/note?path=" + urllib.request.quote(p1))
        self.assertEqual(note["frontmatter"]["tipo"], "inbox")
        self.assertEqual(note["frontmatter"]["status"], "nova")
        self.assertEqual(note["title"], "Ideia: app de café ☕ para padarias")
        new = note["content"].replace("mais", "editado no drawer")
        s, _, _ = self.req("PUT", "/api/vault/note", {"path": p1, "content": new})
        self.assertEqual(s, 200)
        self.assertIn("editado no drawer", (VAULT / p1).read_text(encoding="utf-8"))
        s, d, _ = self.req("GET", "/api/vault/tree?q=padarias")
        inbox = d["folders"][0]
        self.assertEqual(inbox["count"], 2)
        s, d, _ = self.req("POST", "/api/vault/note", {"folder": "03-Decisoes", "title": "Ação ção", "content": "x"})
        self.assertEqual(s, 201)
        self.assertRegex(d["path"], r"^03-Decisoes/\d{4}-\d{2}-\d{2}-acao-cao\.md$")
        s, _, _ = self.req("POST", "/api/vault/note", {"folder": "../x", "title": "a", "content": "x"})
        self.assertEqual(s, 400)
        s, _, _ = self.req("DELETE", "/api/vault/note?path=" + urllib.request.quote(d2["path"]))
        self.assertEqual(s, 200)
        self.assertFalse((VAULT / d2["path"]).exists())

    def test_06_score_formula(self):
        r = brain.compute_score(8, 7, 4)
        self.assertEqual(r["score"], round(8 * .45 + 7 * .35 + 7 * .2, 2))
        self.assertEqual(r["score"], 7.45)
        self.assertEqual(r["recomendacao"], "Validar Antes")
        self.assertEqual(brain.compute_score(10, 10, 1)["recomendacao"], "Prioridade Alta (Executar)")
        self.assertEqual(brain.compute_score(2, 2, 9)["recomendacao"], "Congelar / Descartar")
        self.assertEqual(brain.compute_score(15, 0, "4")["retorno"], 10)

    def test_07_parser(self):
        t = brain.strip_think("<think>raciocínio</think>\nOlá!")
        self.assertEqual(t, "Olá!")
        self.assertEqual(brain.strip_think("pensando...</think>Resposta"), "Resposta")
        clean, acts, err = brain.extract_actions('Feito.\n```pegasus_action\n{"actions":[{"type":"create_note","title":"a",}]}\n```')
        self.assertEqual(clean, "Feito.")
        self.assertEqual(len(acts), 1)
        clean, acts, err = brain.extract_actions('Feito.\n```pegasus_action\n{quebrado\n```')
        self.assertEqual(clean, "Feito.")
        self.assertEqual(acts, [])
        self.assertIsNotNone(err)
        clean, acts, err = brain.extract_actions('Feito.\n```pegasus_action\n{"actions": [')
        self.assertEqual(clean, "Feito.")

    def test_08_chat_auto_capture(self):
        SCRIPT["replies"] = ['<think>hmm</think>Anotado na sua Inbox!\n\n```pegasus_action\n{"actions": [{"type": "create_note", "folder": "01-Inbox", "title": "Micro-SaaS de agendamentos para barbearias", "tags": ["saas"], "body": "## Resumo\\nAgenda online."}]}\n```']
        s, d, _ = self.req("POST", "/api/chat", {"message": "Anota essa ideia: criar um micro-SaaS de agendamentos para barbearias", "mode": "rapido"})
        self.assertEqual(s, 200, d)
        msg = d["assistant_message"]
        self.assertEqual(msg["content"], "Anotado na sua Inbox!")
        self.assertNotIn("pegasus_action", msg["content"])
        self.assertEqual(msg["actions"][0]["type"], "create_note")
        path = msg["actions"][0]["path"]
        self.assertTrue(path.startswith("01-Inbox/"))
        text = (VAULT / path).read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\ntipo: inbox\ntitulo: \"Micro-SaaS"))
        self.assertIn("tags: [ideia, saas]", text)
        self.assertEqual(d["chat_title"], "Anota essa ideia: criar um micro-SaaS de agendam...")
        # histórico persistido
        s, c, _ = self.req("GET", "/api/chats/" + d["chat_id"])
        self.assertEqual([m["role"] for m in c["messages"]], ["user", "assistant"])
        s, lst, _ = self.req("GET", "/api/chats")
        self.assertEqual(lst["chats"][0]["id"], d["chat_id"])
        self.__class__.inbox_path = path
        self.__class__.chat_id = d["chat_id"]

    def test_09_chat_reads_real_vault(self):
        (VAULT / "01-Inbox" / "2026-01-01-zebra-unica.md").write_text("# Zebra unica\n\nProjeto xilofone secreto.", encoding="utf-8")
        CALLS.clear()
        SCRIPT["replies"] = ["Você tem a nota do xilofone."]
        s, d, _ = self.req("POST", "/api/chat", {"chat_id": self.chat_id, "message": "o que eu anotei sobre xilofone?"})
        self.assertEqual(s, 200)
        sent = json.loads(CALLS[0]["data"])  # a 1a chamada é a conversa; depois vem o conferente (o outro modelo)
        system = sent["messages"][0]["content"]
        self.assertIn("Projeto xilofone secreto.", system)
        self.assertIn(self.inbox_path, system)
        self.assertLessEqual(len(system), 16000 + len(brain.SYSTEM_PROMPT) + len(brain.AVALIAR_INSTRUCTIONS) + 200)
        self.assertEqual(sent["messages"][1]["role"], "user")  # histórico
        self.assertEqual(sent["model"], "openai/gpt-oss-120b")
        self.assertNotIn(FAKE_KEY, system)

    def test_10_fallback(self):
        SCRIPT["fail_primary"] = 503
        SCRIPT["replies"] = ["Resposta do fallback"]
        s, d, _ = self.req("POST", "/api/chat", {"message": "oi"})
        SCRIPT["fail_primary"] = None
        self.assertEqual(s, 200)
        self.assertEqual(d["assistant_message"]["model"], "qwen/qwen3.8-27b")

    def test_11_avaliar_and_decide(self):
        SCRIPT["replies"] = ['Avaliei.\n```pegasus_action\n{"actions": ['
                             '{"type": "create_note", "folder": "02-Ideias-Avaliadas", "title": "Barbearias", "scores": {"retorno": 8, "velocidade": 7, "esforco": 4}, "body": "## Resumo da Oportunidade\\nBom.\\n\\n## Riscos e Próximo Passo\\nValidar."},'
                             '{"type": "update_note", "path": "' + self.inbox_path + '", "status": "avaliada"},'
                             '{"type": "create_note", "folder": "03-Decisoes", "title": "Comparativo", "matrix": [{"ideia": "A", "retorno": 5, "velocidade": 5, "esforco": 5}, {"ideia": "Barbearias", "retorno": 9, "velocidade": 8, "esforco": 3}], "body": "## Decisão Final e Justificativa\\nB."},'
                             '{"type": "create_note", "folder": "../../etc", "title": "x"}'
                             ']}\n```']
        s, d, _ = self.req("POST", "/api/chat", {"message": "avalia e decide", "mode": "avaliar"})
        self.assertEqual(s, 200, d)
        acts = d["assistant_message"]["actions"]
        self.assertEqual(acts[0]["score"], 7.45)
        txt = (VAULT / acts[0]["path"]).read_text(encoding="utf-8")
        self.assertIn("score: 7.45", txt)
        self.assertIn('recomendacao: "Validar Antes"', txt)
        self.assertLess(txt.index("## Pontuação"), txt.index("## Riscos"))
        self.assertIn("status: avaliada", (VAULT / self.inbox_path).read_text(encoding="utf-8"))
        dec = (VAULT / acts[2]["path"]).read_text(encoding="utf-8")
        self.assertIn('escolhida: "Barbearias"', dec)
        self.assertLess(dec.index("| Barbearias |"), dec.index("| A |"))
        self.assertEqual(acts[2]["score"], round(9 * .45 + 8 * .35 + 8 * .2, 2))
        self.assertEqual(acts[3]["type"], "error")
        fm, _ = vault.split_frontmatter(txt)
        self.assertEqual(fm["score"], 7.45)
        self.assertEqual(fm["tags"], ["ideia", "avaliada"])

    def test_12_transcribe(self):
        s, d, _ = self.req("POST", "/api/transcribe", raw=b"x" * 100, headers={"Content-Type": "audio/webm"})
        self.assertEqual(s, 400)
        self.assertIn("curta", d["error"])
        CALLS.clear()
        s, d, _ = self.req("POST", "/api/transcribe", raw=b"\x1a\x45" * 2000,
                           headers={"Content-Type": "audio/webm;codecs=opus", "X-Filename": "../gravacao.webm"})
        self.assertEqual(s, 200, d)
        self.assertEqual(d["text"], "Anota uma ideia de painel financeiro.")
        body = CALLS[-1]["data"]
        self.assertIn(b'name="language"\r\n\r\npt\r\n', body)
        self.assertIn(b'name="model"\r\n\r\nwhisper-large-v3-turbo', body)
        self.assertIn(b'filename="gravacao.webm"', body)
        s, d, _ = self.req("POST", "/api/transcribe", raw=b"x" * 600, headers={"Content-Type": "text/plain"})
        self.assertEqual(s, 415)

    def test_13_opencode_501_and_security(self):
        s, d, _ = self.req("GET", "/api/opencode/agents")
        self.assertEqual(s, 200)
        self.assertEqual([a["id"] for a in d["agents"]],
                         ["gerente", "estrategista", "copy", "pesquisador", "dev", "revisor"])  # Fase 2: video -> copy
        self.assertEqual(d["default_agent"], "gerente")
        s, d, _ = self.req("POST", "/api/vault/quick-save", {"content": "x"}, headers={"Origin": "http://evil.com"})
        self.assertEqual(s, 403)
        s, d, _ = self.req("GET", "/api/health", headers={"Host": "evil.com"})
        self.assertEqual(s, 403)
        s, d, _ = self.req("GET", "/api/nada")
        self.assertEqual(s, 404)
        s, d, _ = self.req("DELETE", "/api/chats/" + self.chat_id)
        self.assertEqual(s, 200)
        s, d, _ = self.req("GET", "/api/chats/" + self.chat_id)
        self.assertEqual(s, 404)

    def test_14_static_and_bind(self):
        r = urllib.request.urlopen(f"http://127.0.0.1:{self.port}/", timeout=5)
        self.assertIn("text/html", r.headers["Content-Type"])
        self.assertIn("Pegasus", r.read().decode())
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{self.port}/../config.py", timeout=5)
            self.fail()
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 404)
        self.assertEqual(self.httpd.server_address[0], "127.0.0.1")

    def test_15_no_secret_in_logs_or_vault(self):
        log_text = (TMP / "data" / "pegasus.log").read_text(encoding="utf-8")
        self.assertNotIn(FAKE_KEY, log_text)
        for p in VAULT.rglob("*.md"):
            self.assertNotIn(FAKE_KEY, p.read_text(encoding="utf-8"))
        import logging
        logging.getLogger("pegasus").warning("vazando %s", FAKE_KEY)
        self.assertNotIn(FAKE_KEY, (TMP / "data" / "pegasus.log").read_text(encoding="utf-8"))

    def test_16_restart_keeps_chats(self):
        import chat_store
        chat = chat_store.create_chat("persistente")
        self.assertTrue(any(c["id"] == chat["id"] for c in chat_store.list_chats()))
        env = (TMP / ".env").read_text(encoding="utf-8")
        self.assertIn("OBSIDIAN_VAULT_PATH=", env)

    def test_17_runs_interface(self):
        import chat_store
        rid = chat_store.create_opencode_run({"title": "T", "agent": "gerente", "spec_path": "04-Projetos-OpenCode/x.md"})
        chat_store.update_opencode_run(rid, status="working", session_id="ses_1", bogus=1)
        r = chat_store.get_opencode_run(rid)
        self.assertEqual((r["status"], r["session_id"]), ("working", "ses_1"))
        self.assertEqual(chat_store.list_opencode_runs()[0]["id"], rid)

    def test_18_memory_read_write_and_action(self):
        mem = VAULT / "MEMORIA.md"
        if mem.exists():
            mem.unlink()
        s, d, _ = self.req("GET", "/api/vault/memory")
        self.assertEqual((s, d["path"]), (200, "MEMORIA.md"))
        self.assertTrue(mem.is_file())
        self.assertIn("tipo: memoria", d["content"])
        edited = d["content"] + "\n- Prefiro respostas curtas.\n"
        s, d, _ = self.req("PUT", "/api/vault/memory", {"content": edited})
        self.assertEqual(s, 200)
        self.assertIn("Prefiro respostas curtas.", mem.read_text(encoding="utf-8"))
        s, _, _ = self.req("PUT", "/api/vault/memory", {"content": 123})
        self.assertEqual(s, 400)
        # leitura para contexto é limitada (~2.500 chars); leitura completa não
        vault.update_memory(str(VAULT), content=edited + ("x" * 5000))
        self.assertLessEqual(len(vault.read_memory(str(VAULT))), vault.MEMORY_CONTEXT_CHARS + 40)
        self.assertGreater(len(vault.read_memory(str(VAULT), max_chars=None)), 5000)
        vault.update_memory(str(VAULT), content=edited)
        # memória vai no contexto antes do <vault> e a ação update_memory acrescenta a linha
        CALLS.clear()
        SCRIPT["replies"] = ['Guardei na memória.\n```pegasus_action\n{"actions": [{"type": "update_memory", "append": "Trabalho melhor de manhã"}]}\n```']
        s, d, _ = self.req("POST", "/api/chat", {"message": "lembra que eu trabalho melhor de manhã"})
        self.assertEqual(s, 200, d)
        system = json.loads(CALLS[-1]["data"])["messages"][0]["content"]
        self.assertLess(system.index("<memoria>"), system.index("<vault>"))
        self.assertIn("Prefiro respostas curtas.", system)
        act = d["assistant_message"]["actions"][0]
        self.assertEqual((act["type"], act["path"]), ("update_memory", "MEMORIA.md"))
        text = mem.read_text(encoding="utf-8")
        self.assertIn("\n- Trabalho melhor de manhã\n", text)
        self.assertIn(f"atualizado_em: {vault.today()}", text)
        self.assertEqual(d["pending_updates"], [])

    def test_19_wikilinks(self):
        self.assertEqual(vault.wikilink("01-Inbox/2026-01-01-ideia.md"), "[[01-Inbox/2026-01-01-ideia]]")
        src = vault.quick_save_inbox(str(VAULT), "Clube de assinatura de café", "Clube de café")["path"]
        link = vault.wikilink(src)
        SCRIPT["replies"] = ['Avaliado.\n```pegasus_action\n{"actions": ['
                             '{"type": "create_note", "folder": "02-Ideias-Avaliadas", "title": "Clube de café", "scores": {"retorno": 7, "velocidade": 6, "esforco": 5}, "body": "## Resumo da Oportunidade\\nRecorrência."},'
                             '{"type": "create_note", "folder": "03-Decisoes", "title": "Decisão café", "source_notes": ["' + src + '", "../fora.md"], "matrix": [{"ideia": "Clube", "retorno": 7, "velocidade": 6, "esforco": 5}], "body": "## Decisão Final e Justificativa\\nIr."}'
                             ']}\n```']
        s, d, _ = self.req("POST", "/api/chat", {"message": "avalie a ideia fixada", "mode": "avaliar", "pinned_notes": [src]})
        self.assertEqual(s, 200, d)
        acts = d["assistant_message"]["actions"]
        ideia = (VAULT / acts[0]["path"]).read_text(encoding="utf-8")
        self.assertIn("## Referências\n- " + link, ideia)
        dec = (VAULT / acts[1]["path"]).read_text(encoding="utf-8")
        self.assertIn("## Referências", dec)
        self.assertEqual(dec.count(link), 1)
        self.assertNotIn("fora", dec)
        # Inbox simples não ganha referências
        SCRIPT["replies"] = ['Ok.\n```pegasus_action\n{"actions": [{"type": "create_note", "folder": "01-Inbox", "title": "Solta", "body": "x"}]}\n```']
        s, d, _ = self.req("POST", "/api/chat", {"message": "anota", "pinned_notes": [src]})
        self.assertNotIn("## Referências", (VAULT / d["assistant_message"]["actions"][0]["path"]).read_text(encoding="utf-8"))

    def test_20_update_body_needs_confirmation(self):
        rel = vault.quick_save_inbox(str(VAULT), "Texto original da nota", "Nota a reescrever")["path"]
        before = (VAULT / rel).read_text(encoding="utf-8")
        SCRIPT["replies"] = ['Reescrevi.\n```pegasus_action\n{"actions": ['
                             '{"type": "update_note", "path": "' + rel + '", "body": "Texto novo e melhorado."}]}\n```']
        s, d, _ = self.req("POST", "/api/chat", {"message": "reescreve a nota"})
        self.assertEqual(s, 200, d)
        self.assertEqual((VAULT / rel).read_text(encoding="utf-8"), before)  # nada gravado ainda
        self.assertEqual(len(d["pending_updates"]), 1)
        p = d["pending_updates"][0]
        self.assertEqual(set(p), {"type", "path", "title", "old_content", "new_content"})
        self.assertEqual((p["path"], p["old_content"]), (rel, before))
        self.assertIn("Texto novo e melhorado.", p["new_content"])
        self.assertIn("tipo: inbox", p["new_content"])
        self.assertNotIn("Texto original da nota", p["new_content"])
        # persistido no histórico da mensagem
        s, c, _ = self.req("GET", "/api/chats/" + d["chat_id"])
        self.assertEqual(c["messages"][-1]["actions"][0]["type"], "pending_update")
        # status/append continuam automáticos
        SCRIPT["replies"] = ['Ok.\n```pegasus_action\n{"actions": [{"type": "update_note", "path": "' + rel + '", "status": "avaliada", "append": "Mais um ponto."}]}\n```']
        s, d2, _ = self.req("POST", "/api/chat", {"message": "marca como avaliada"})
        self.assertEqual(d2["pending_updates"], [])
        after = (VAULT / rel).read_text(encoding="utf-8")
        self.assertIn("status: avaliada", after)
        self.assertIn("Mais um ponto.", after)
        # confirmação do usuário aplica via PUT /api/vault/note
        s, _, _ = self.req("PUT", "/api/vault/note", {"path": rel, "content": p["new_content"]})
        self.assertEqual(s, 200)
        self.assertIn("Texto novo e melhorado.", (VAULT / rel).read_text(encoding="utf-8"))

    def test_21_chats_migration(self):
        import chat_store
        old_dir = config.DATA_DIR
        config.DATA_DIR = TMP / "legacy"
        config.DATA_DIR.mkdir()
        try:
            conn = sqlite3.connect(config.DATA_DIR / "pegasus.db")
            conn.executescript(
                "CREATE TABLE chats (id TEXT PRIMARY KEY, title TEXT, created_at INTEGER, updated_at INTEGER);"
                "CREATE TABLE opencode_runs (id TEXT PRIMARY KEY, title TEXT, agent TEXT, spec_path TEXT, "
                "session_id TEXT, status TEXT, started_at INTEGER, finished_at INTEGER, exit_code INTEGER, output_tail TEXT);"
                "INSERT INTO chats VALUES ('chat_antigo', 'Antigo', 1, 1);")
            conn.commit()
            conn.close()
            chat_store.init()
            chat_store.init()  # idempotente
            conn = sqlite3.connect(config.DATA_DIR / "pegasus.db")
            cols = {r[1] for r in conn.execute("PRAGMA table_info(chats)")}
            run_cols = {r[1] for r in conn.execute("PRAGMA table_info(opencode_runs)")}
            conn.close()
            self.assertTrue({"kind", "pinned", "opencode_session_id", "opencode_agent", "opencode_run_id"} <= cols)
            self.assertTrue({"summary_path", "chat_id", "reply_msg_id"} <= run_cols)
            old = chat_store.get_chat("chat_antigo")
            self.assertEqual((old["kind"], old["pinned"], old["opencode_session_id"]), ("chat", False, None))
            oc = chat_store.create_chat("Projeto", kind="opencode", opencode_agent="pesquisador")
            self.assertEqual((oc["kind"], oc["opencode_agent"]), ("opencode", "pesquisador"))
            upd = chat_store.update_chat(oc["id"], opencode_session_id="ses_1", opencode_run_id="run_1", bogus=1)
            self.assertEqual((upd["opencode_session_id"], upd["opencode_run_id"]), ("ses_1", "run_1"))
        finally:
            config.DATA_DIR = old_dir

    def test_22_pin_unpin_and_rename(self):
        import chat_store
        a = chat_store.create_chat("A")
        b = chat_store.create_chat("B", kind="opencode")
        s, d, _ = self.req("PATCH", f"/api/chats/{a['id']}", {"pinned": True})
        self.assertEqual(s, 200)
        self.assertTrue(d["chat"]["pinned"])
        s, d, _ = self.req("GET", "/api/chats")
        self.assertEqual(d["chats"][0]["id"], a["id"])  # fixados no topo
        self.assertEqual(next(c for c in d["chats"] if c["id"] == b["id"])["kind"], "opencode")
        s, d, _ = self.req("POST", f"/api/chats/{b['id']}/pin", {})
        self.assertEqual((s, d["chat"]["pinned"]), (200, True))
        s, d, _ = self.req("POST", f"/api/chats/{b['id']}/pin", {"pinned": False})
        self.assertEqual((s, d["chat"]["pinned"]), (200, False))
        s, d, _ = self.req("PATCH", f"/api/chats/{a['id']}", {"pinned": False, "title": "  Renomeado  "})
        self.assertEqual((d["chat"]["pinned"], d["chat"]["title"]), (False, "Renomeado"))
        s, _, _ = self.req("PATCH", f"/api/chats/{a['id']}", {"pinned": "sim"})
        self.assertEqual(s, 400)
        s, _, _ = self.req("PATCH", f"/api/chats/{a['id']}", {})
        self.assertEqual(s, 400)
        s, _, _ = self.req("PATCH", "/api/chats/chat_nao_existe", {"pinned": True})
        self.assertEqual(s, 404)
        s, d, _ = self.req("GET", f"/api/chats/{a['id']}")
        self.assertEqual(d["chat"]["title"], "Renomeado")

    def test_23_opencode_chat_validation(self):
        s, d, _ = self.req("POST", "/api/opencode/chat", {"message": "oi"})
        self.assertEqual(s, 400)  # CLI inexistente neste ambiente
        self.assertIn("OpenCode", d["error"])
        s, d, _ = self.req("GET", "/api/opencode/chat/chat_x/live")
        self.assertEqual(s, 404)


class TestPreScorePrompt(unittest.TestCase):
    def test_prompt_pede_estimativa_inicial_sem_criar_avaliacao(self):
        prompt = brain.SYSTEM_PROMPT
        self.assertIn("Estimativa inicial: Retorno X/10", prompt)
        self.assertIn("Velocidade Y/10", prompt)
        self.assertIn("Esforço Z/10", prompt)
        self.assertIn("até o usuário confirmar", prompt)

    def test_static_sem_recursos_externos(self):
        static = Path(__file__).resolve().parent.parent / "static"
        for name in ("index.html", "app.js", "styles.css"):
            text = (static / name).read_text(encoding="utf-8")
            self.assertNotIn("https://cdn", text)
            self.assertNotIn("//fonts.googleapis", text)
        html = (static / "index.html").read_text(encoding="utf-8")
        for needle in ("btn-voice", "voice-live", "vault-summary", "note-pdf", "print-sheet"):
            self.assertIn(needle, html)


if __name__ == "__main__":
    unittest.main(verbosity=2)
