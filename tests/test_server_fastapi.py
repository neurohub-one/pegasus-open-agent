"""Fase 1, PR 1: servidor FastAPI no lugar do http.server, com as mesmas 28 rotas e o mesmo contrato."""
import http.client
import json
import os
import re
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

if "PEGASUS_DATA_DIR" not in os.environ:  # rodando sozinho: isola dados e .env num diretório temporário
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_fastapi_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402
import server  # noqa: E402

EXPECTED_ROUTES = {
    ("GET", "/api/health"), ("GET", "/api/config"), ("POST", "/api/config"), ("POST", "/api/config/test-groq"),
    ("POST", "/api/system/open-vault-folder"),
    ("GET", "/api/chats"), ("POST", "/api/chats"), ("GET", "/api/chats/{chat_id}"),
    ("DELETE", "/api/chats/{chat_id}"), ("PATCH", "/api/chats/{chat_id}"), ("POST", "/api/chats/{chat_id}/pin"),
    ("POST", "/api/chat"), ("POST", "/api/transcribe"),
    ("GET", "/api/vault/tree"), ("GET", "/api/vault/note"), ("POST", "/api/vault/note"),
    ("PUT", "/api/vault/note"), ("DELETE", "/api/vault/note"), ("GET", "/api/vault/memory"),
    ("PUT", "/api/vault/memory"), ("POST", "/api/vault/quick-save"),
    ("GET", "/api/opencode/chat/{chat_id}/live"), ("POST", "/api/opencode/chat"), ("GET", "/api/opencode/agents"),
    ("POST", "/api/opencode/prepare-spec"), ("POST", "/api/opencode/run"), ("GET", "/api/opencode/status"),
    ("POST", "/api/opencode/save-summary"),
}


# Rotas novas da Fase 1.
NEW_ROUTES = {("GET", "/api/vault/lixeira"), ("POST", "/api/vault/lixeira/{item_id}/restaurar"),
              ("DELETE", "/api/vault/lixeira/{item_id}"), 
              # Fase 2: aviso de conflito em nota gerada
              ("GET", "/api/vault/conflitos"), ("DELETE", "/api/vault/conflitos"),
              ("GET", "/api/diagnostico"),
              # biblioteca simples e chat geral
              ("GET", "/api/biblioteca"), ("POST", "/api/biblioteca"), ("PATCH", "/api/biblioteca/{fid}"),
              ("DELETE", "/api/biblioteca/{fid}"), ("POST", "/api/biblioteca/{fid}/insights"),
              ("POST", "/api/biblioteca/{fid}/ler"), ("POST", "/api/biblioteca/{fid}/vetores"),
              ("GET", "/api/chats/geral"), ("POST", "/api/chats/{chat_id}/virar-conversa"),
              ("GET", "/api/pesquisa"),
              ("POST", "/api/maos/pastas"), ("DELETE", "/api/maos/pastas/{nome}"),
              ("POST", "/api/celular/sair"),
              ("GET", "/api/celular"), ("POST", "/api/celular/senha"), ("POST", "/api/celular/encerrar"),
              ("POST", "/api/chat/stream"), ("POST", "/api/config/test-provider"), ("GET", "/api/custos"),
              # Fase 3: projetos de verdade
              ("GET", "/api/projects"), ("POST", "/api/projects"), ("GET", "/api/projects/{project_id}"),
              ("PATCH", "/api/projects/{project_id}"), ("DELETE", "/api/projects/{project_id}"),
              ("POST", "/api/projects/{project_id}/files"), ("DELETE", "/api/projects/{project_id}/files/{file_id}"),
              # Fase 4: mãos no computador
              ("GET", "/api/maos"), ("GET", "/api/maos/aprovacoes"), ("GET", "/api/maos/aprovacoes/{aid}"),
              ("POST", "/api/maos/aprovacoes/{aid}/aprovar"), ("POST", "/api/maos/aprovacoes/{aid}/recusar"),
              ("GET", "/api/maos/registro"),
              ("GET", "/api/agentes"), ("POST", "/api/agentes/especialistas"),
              ("DELETE", "/api/agentes/especialistas/{aid}"), ("POST", "/api/agentes/especialistas/{aid}/exportar"),
              # Fase 4 (parte 2): editor e autoedição (o terminal é uma rota WebSocket)
              ("GET", "/api/maos/pasta"), ("GET", "/api/maos/arquivo"), ("PUT", "/api/maos/arquivo"),
              # Fase 5: biblioteca de conhecimento
              ("GET", "/api/conhecimento"), ("GET", "/api/conhecimento/conceito"), ("PUT", "/api/conhecimento/conceito"),
              ("GET", "/api/conhecimento/uso"), ("GET", "/api/conhecimento/fontes/{fonte}"),
              ("POST", "/api/conhecimento/fontes/{fonte}/situacao"), ("POST", "/api/conhecimento/fontes/{fonte}/revisar"),
              ("GET", "/api/conhecimento/rascunhos/{rid}"), ("POST", "/api/conhecimento/rascunhos"),
              ("PUT", "/api/conhecimento/rascunhos/{rid}"), ("POST", "/api/conhecimento/rascunhos/{rid}/aprovar"),
              ("DELETE", "/api/conhecimento/rascunhos/{rid}"), ("POST", "/api/conhecimento/originais"),
              ("POST", "/api/conhecimento/tratar"), ("GET", "/api/conhecimento/tratar/{tid}"),
              ("GET", "/api/conhecimento/grafo"), ("GET", "/api/conhecimento/revisar"),
              ("POST", "/api/conhecimento/revisar"), ("POST", "/api/conhecimento/aplicar"),
              ("POST", "/api/conhecimento/aplicar/salvar"),
              ("POST", "/api/importar"), ("POST", "/api/importar/{sid}"), ("GET", "/api/importar/{sid}"),
              # Guardar e apagar conversas (lixeira de 30 dias) e sugestões para as lacunas
              ("POST", "/api/chats/{chat_id}/guardar"), ("GET", "/api/lixeira"),
              ("POST", "/api/lixeira/{chat_id}/restaurar"), ("DELETE", "/api/lixeira/{chat_id}"),
              ("GET", "/api/conhecimento/sugestoes"),
              # Fase 6: modos de conversa
              ("GET", "/api/modos"), ("POST", "/api/modos/{mid}/referencias"),
              ("POST", "/api/modos/{mid}/referencias/pesquisar"), ("PATCH", "/api/modos/{mid}/referencias/{rid}"),
              ("DELETE", "/api/modos/{mid}/referencias/{rid}"),
              ("GET", "/api/terminal/pasta"), ("GET", "/api/terminal/sessoes"),
              ("DELETE", "/api/terminal/sessoes/{chave}"),
              ("GET", "/api/terminal/claude"), ("POST", "/api/terminal/trecho"),
              # Fase 8: voz local (Kokoro)
              ("GET", "/api/voz"), ("POST", "/api/voz/falar"), ("POST", "/api/voz/baixar"),
              # Fase 7: diário de sinais do espelho
              ("GET", "/api/perfil"), ("DELETE", "/api/perfil/sinais"), ("DELETE", "/api/perfil/sinais/{sid}"),
              ("POST", "/api/perfil/retrato"),
              ("GET", "/api/evolucao"), ("POST", "/api/evolucao/sugestoes/{sid}/{acao}"),
              ("DELETE", "/api/evolucao/preferencias/{pid}"), ("POST", "/api/evolucao/lembretes/{lid}/feito"),
              ("DELETE", "/api/evolucao/lembretes/{lid}")}


class TestFastApiServer(unittest.TestCase):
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

    def req(self, method, path, raw=None, headers=None):
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=raw, method=method,
                                   headers=headers or {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=10) as resp:
                return resp.status, resp.read(), resp.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers

    def test_28_rotas(self):
        app = server.create_app().app
        routes = set()
        for route in app.routes:
            if getattr(route, "path", "").startswith("/api/") and hasattr(route, "methods"):
                for m in route.methods - {"HEAD"}:
                    routes.add((m, route.path))
        self.assertEqual(len(EXPECTED_ROUTES), 28)
        self.assertLessEqual(EXPECTED_ROUTES, routes)  # as 28 rotas antigas continuam
        self.assertEqual(routes - EXPECTED_ROUTES, NEW_ROUTES)

    def test_conflitos_do_cofre(self):
        # Fase 2: lista de notas geradas editadas fora do Pegasus (vazia aqui) e 404 ao dispensar o que não existe.
        s, body, _ = self.req("GET", "/api/vault/conflitos")
        self.assertEqual(s, 200)
        self.assertEqual(json.loads(body)["conflitos"], [])
        s, body, _ = self.req("DELETE", "/api/vault/conflitos?original=07-Conversas%2Fnada.md")
        self.assertEqual(s, 404)

    def test_barra_no_fim_e_head(self):
        s, body, h = self.req("GET", "/api/health/")
        self.assertEqual(s, 200)
        self.assertTrue(json.loads(body)["ok"])
        s, body, h = self.req("HEAD", "/")
        self.assertEqual((s, body), (200, b""))
        s, body, _ = self.req("HEAD", "/api/health")
        self.assertEqual((s, body), (200, b""))
        self.assertEqual(h["Cache-Control"], "no-store")

    def test_nova_interface_em_nova(self):
        """A tela React compilada (static/nova/) é a principal, no /; /nova continua; a antiga fica em /antiga."""
        for path in ("/", "/nova", "/nova/", "/nova/index.html"):
            s, body, h = self.req("GET", path)
            self.assertEqual(s, 200, path)
            self.assertIn("text/html", h["Content-Type"])
            self.assertIn(b'<div id="root">', body)
        html = self.req("GET", "/nova/")[1].decode("utf-8")
        for asset in re.findall(r'(?:src|href)="(/nova/assets/[^"]+)"', html):
            s, _, h = self.req("GET", asset)
            self.assertEqual(s, 200, asset)
            self.assertIn("charset=utf-8", h["Content-Type"])
        for path in ("/antiga", "/antiga/"):
            s, body, _ = self.req("GET", path)
            self.assertEqual(s, 200, path)
            self.assertNotIn(b'<div id="root">', body)
        s, _, _ = self.req("GET", "/nova/../server.py")
        self.assertEqual(s, 404)

    def test_metodos_e_rotas_desconhecidas(self):
        s, body, _ = self.req("POST", "/index.html", raw=b"{}")
        self.assertEqual(s, 405)
        s, body, h = self.req("PATCH", "/api/health", raw=b"{}")
        self.assertEqual(s, 404)
        self.assertEqual(json.loads(body), {"ok": False, "error": "Endpoint não encontrado."})
        self.assertEqual(h["X-Content-Type-Options"], "nosniff")
        s, _, _ = self.req("GET", "/api/chats/id%20com%20espaco")
        self.assertEqual(s, 404)

    def test_corpo_invalido_e_grande(self):
        s, body, _ = self.req("POST", "/api/vault/quick-save", raw=b"{quebrado")
        self.assertEqual((s, json.loads(body)["error"]), (400, "JSON inválido no corpo da requisição."))
        s, body, _ = self.req("POST", "/api/vault/quick-save", raw=b"[1, 2]")
        self.assertEqual(s, 400)
        # Content-Length acima do limite: 413 antes de ler o corpo (só cabeçalhos, sem corrida de envio).
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.putrequest("POST", "/api/vault/quick-save")
            conn.putheader("Content-Type", "application/json")
            conn.putheader("Content-Length", str(server.MAX_JSON_BYTES + 1))
            conn.endheaders()
            self.assertEqual(conn.getresponse().status, 413)
        finally:
            conn.close()

    def test_opencode_ausente_responde_501(self):
        saved = server.opencode_bridge
        server.opencode_bridge = None
        try:
            for method, path in (("GET", "/api/opencode/agents"), ("POST", "/api/opencode/run"),
                                 ("GET", "/api/opencode/qualquer")):
                s, body, _ = self.req(method, path, raw=b"{}" if method == "POST" else None)
                self.assertEqual(s, 501, path)
        finally:
            server.opencode_bridge = saved

    def test_erro_interno_nao_vaza_detalhes(self):
        saved = server.health

        def boom(cfg):
            raise RuntimeError("segredo gsk_TESTSECRETKEY1234567890abcd")
        server.health = boom
        try:
            s, body, _ = self.req("GET", "/api/health")
        finally:
            server.health = saved
        self.assertEqual(s, 500)
        self.assertNotIn(b"gsk_", body)


if __name__ == "__main__":
    unittest.main(verbosity=2)
