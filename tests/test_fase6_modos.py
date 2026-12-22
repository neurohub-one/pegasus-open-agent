"""Fase 6, PR 1: modos de conversa (molde, referências aprovadas, placar travado). Sem chamadas de IA reais."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_f6_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import brain  # noqa: E402
import chat_store  # noqa: E402
import config  # noqa: E402
import conhecimento  # noqa: E402
import modos  # noqa: E402
import providers  # noqa: E402
import vault  # noqa: E402
from providers.base import ChatResult  # noqa: E402

CLAUDE_KEY = "sk-ant-" + "t" * 30


def _limpar_refs():
    p = modos._arquivo()
    if p.exists():
        p.unlink()


class TestMolde(unittest.TestCase):
    def test_os_oito_modos_seguem_o_molde(self):
        todos = modos.todos()
        self.assertEqual(list(todos)[:8], list(modos.ORDEM))
        for m in todos.values():
            self.assertTrue(m.proposito and m.formato and m.resumo, m.id)
            self.assertGreaterEqual(len(m.perguntas), 3, m.id)
            self.assertTrue(m.limites, m.id)
            self.assertTrue(m.temas_referencia, m.id)
            self.assertIn(m.grupo, modos.GRUPOS)

    def test_molde_incompleto_e_recusado(self):
        d = Path(tempfile.mkdtemp())
        p = d / "teste.md"
        p.write_text("---\nid: teste\nnome: T\ngrupo: ampliar\n---\n## Propósito\nX\n## Perguntas-guia\n- a\n",
                     encoding="utf-8")
        with self.assertRaises(modos.ModoErro) as e:
            modos.ler_modo(p)
        self.assertIn("formato", str(e.exception))
        p.write_text("---\nid: outro\ngrupo: ampliar\n---\n", encoding="utf-8")
        with self.assertRaises(modos.ModoErro):
            modos.ler_modo(p)

    def test_modo_desconhecido(self):
        self.assertIsNone(modos.obter(None))
        with self.assertRaises(ValueError):
            modos.obter("inexistente")

    def test_bloqueio_do_placar(self):
        self.assertIsNotNone(modos.bloqueio_placar({"folder": "01-Inbox", "scores": {}}))
        self.assertIsNotNone(modos.bloqueio_placar({"path": "x.md", "matrix": []}))
        self.assertIsNotNone(modos.bloqueio_placar({"folder": "03-Decisoes", "title": "t", "body": "b"}))
        self.assertIsNone(modos.bloqueio_placar({"folder": "01-Inbox", "title": "t", "body": "b"}))
        self.assertIsNone(modos.bloqueio_placar({"path": "01-Inbox/x.md", "append": "mais"}))


class TestReferencias(unittest.TestCase):
    def setUp(self):
        _limpar_refs()
        self.vp = str(Path(tempfile.mkdtemp(prefix="pegasus_f6v_")) / "Vault")
        vault.ensure_vault(self.vp)
        self.cfg = {"obsidian_vault_path": self.vp}

    def test_sugerida_nao_entra_no_prompt_ate_aprovar(self):
        novas = modos.adicionar_referencias("critico", [{"titulo": "Livro dos Vieses", "autor": "Fulana"}], "hyper")
        self.assertEqual(novas[0]["situacao"], "sugerida")
        m = modos.obter("critico")
        self.assertNotIn("Livro dos Vieses", modos.instrucoes(m))
        modos.atualizar_referencia("critico", novas[0]["id"], "aprovada")
        texto = modos.instrucoes(m)
        self.assertIn("Livro dos Vieses, Fulana", texto)
        self.assertIn(m.proposito[:40], texto)
        self.assertIn("Leitura crítica:", texto)

    def test_hyper_nunca_aprova_sozinha_e_nao_duplica(self):
        modos.adicionar_referencias("estudo", [{"titulo": "A", "aprovar": True}], "hyper")
        self.assertEqual(modos.referencias("estudo")[0]["situacao"], "sugerida")
        self.assertEqual(modos.adicionar_referencias("estudo", [{"titulo": "a"}], "manual"), [])
        manual = modos.adicionar_referencias("estudo", [{"titulo": "B", "aprovar": True}], "manual")
        self.assertEqual(manual[0]["situacao"], "aprovada")

    def test_validacoes(self):
        with self.assertRaises(modos.ModoErro):
            modos.adicionar_referencias("estudo", [{"titulo": ""}])
        with self.assertRaises(modos.ModoErro):
            modos.adicionar_referencias("estudo", [{"titulo": "X", "url": "javascript:alert(1)"}])
        r = modos.adicionar_referencias("estudo", [{"titulo": "Y"}])[0]
        with self.assertRaises(modos.ModoErro):
            modos.atualizar_referencia("estudo", r["id"], "talvez")
        with self.assertRaises(modos.ModoErro):  # fonte que não está na biblioteca
            modos.atualizar_referencia("estudo", r["id"], fonte="nao-existe", cfg=self.cfg)
        self.assertTrue(modos.remover_referencia("estudo", r["id"]))
        self.assertFalse(modos.remover_referencia("estudo", r["id"]))

    def test_fonte_ligada_vira_fonte_do_modo(self):
        rasc = conhecimento.salvar_rascunho({
            "titulo": "Narrativas", "autor": "Autor", "tipo": "livro", "base": "mista",
            "capitulos": [{"numero": 1, "titulo": "Jornada do herói", "descricao": "Estrutura de histórias.",
                           "conceitos": ["narrativa"], "palavras_chave": ["herói", "jornada"]}]})
        slug = conhecimento.aprovar(self.cfg, rasc["id"])["fonte"]
        r = modos.adicionar_referencias("literario", [{"titulo": "Narrativas", "autor": "Autor"}])[0]
        modos.atualizar_referencia("literario", r["id"], fonte=slug, cfg=self.cfg)
        self.assertEqual(modos.fontes_do_modo("literario"), [])  # ainda não aprovada
        modos.atualizar_referencia("literario", r["id"], "aprovada")
        self.assertEqual(modos.fontes_do_modo("literario"), [slug])

    def test_pesquisa_descarta_referencia_sem_fonte(self):
        fonte = mock.Mock(url="https://exemplo.org/livro")
        rel = mock.Mock()
        rel.fonte_por_id.return_value = {"S1": fonte}
        rel.markdown.return_value = "# Relatório"
        rel.meta.return_value = {"fontes": []}
        resposta = json.dumps({"referencias": [
            {"titulo": "Com fonte", "autor": "A", "tipo": "livro", "base": "cientifica", "fonte": "S1"},
            {"titulo": "Inventada", "autor": "B", "fonte": "S9"},
            {"titulo": "Sem id", "autor": "C"}]})
        out = modos.pesquisar_referencias(self.cfg, "visionario", pesquisar=lambda *a, **k: rel,
                                          chamar=lambda *a: "```json\n" + resposta + "\n```")
        self.assertEqual([r["titulo"] for r in out["novas"]], ["Com fonte"])
        self.assertEqual(out["descartadas"], 2)
        self.assertEqual(out["novas"][0]["url"], "https://exemplo.org/livro")
        self.assertEqual(out["novas"][0]["situacao"], "sugerida")

    def test_pesquisa_sem_fontes(self):
        rel = mock.Mock()
        rel.fonte_por_id.return_value = {}
        with self.assertRaises(modos.ModoErro):
            modos.pesquisar_referencias(self.cfg, "visionario", pesquisar=lambda *a, **k: rel, chamar=lambda *a: "")


class TestConversa(unittest.TestCase):
    def setUp(self):
        _limpar_refs()
        chat_store.init()
        self.vp = str(Path(tempfile.mkdtemp(prefix="pegasus_f6c_")) / "Vault")
        vault.ensure_vault(self.vp)
        self.cfg = config.load_config()
        self.cfg.update({"obsidian_vault_path": self.vp, "busca_semantica": False, "anthropic_api_key": CLAUDE_KEY,
                         "groq_api_key": "", "gemini_api_key": "", "chat_provedor": "auto",
                         "conferente": "desligado", "pesquisa": "desligado", "maos": "desligado"})

    def test_modo_entra_no_prompt_e_trava_o_placar(self):
        vistos = []
        respostas = [
            ChatResult(text="", model="m", provider="claude", tool_calls=[
                {"id": "t1", "name": "create_note", "input": {"folder": "02-Ideias-Avaliadas", "title": "X",
                 "body": "b", "scores": {"retorno": 9, "velocidade": 9, "esforco": 1}}}]),
            ChatResult(text="Leitura crítica: o furo é o custo.", model="m", provider="claude"),
        ]

        def fake_chat(cfg_, *, system, messages, tools=None, temperature=None, **kw):
            vistos.append({"system": system, "messages": [dict(m) for m in messages], "temperature": temperature})
            return respostas.pop(0)

        with mock.patch.object(providers, "chat", side_effect=fake_chat):
            out = brain.handle_chat(self.cfg, {"message": "critica minha ideia", "mode": "avaliar",
                                               "modo_conversa": "critico"})
        self.assertIn("Modo de conversa: Crítico", vistos[0]["system"])
        self.assertNotIn("Modo atual: Avaliar", vistos[0]["system"])
        recusa = vistos[1]["messages"][-1]
        self.assertEqual(recusa["role"], "tool")
        self.assertTrue(recusa["content"].startswith("Recusado"))
        self.assertEqual(vault.list_notes(self.vp, ["02-Ideias-Avaliadas"]), [])
        self.assertEqual(out["assistant_message"]["meta"]["modo_conversa"], "critico")
        self.assertEqual(vistos[0]["temperature"], 0.5)

    def test_modo_ampliar_mais_solto_e_sem_modo_igual_antes(self):
        temps = []

        def fake_chat(cfg_, *, system, temperature=None, **kw):
            temps.append((temperature, "Modo de conversa" in system))
            return ChatResult(text="ok", model="m", provider="claude")

        with mock.patch.object(providers, "chat", side_effect=fake_chat):
            brain.handle_chat(self.cfg, {"message": "oi", "modo_conversa": "criativo"})
            brain.handle_chat(self.cfg, {"message": "oi"})
        self.assertEqual(temps, [(0.8, True), (0.5, False)])

    def test_modo_invalido_da_erro(self):
        with self.assertRaises(ValueError):
            brain.handle_chat(self.cfg, {"message": "oi", "modo_conversa": "zzz"})


if __name__ == "__main__":
    unittest.main()


class TestRotas(unittest.TestCase):
    def test_rotas_dos_modos(self):
        import threading
        import urllib.error
        import urllib.request

        import server
        _limpar_refs()
        config.ensure_env()
        httpd = server.create_server(port=0)
        port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()

        def req(method, path, body=None):
            r = urllib.request.Request(f"http://127.0.0.1:{port}{path}", method=method,
                                       data=json.dumps(body).encode() if body is not None else None,
                                       headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(r, timeout=10) as resp:
                    return resp.status, json.loads(resp.read())
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read())

        try:
            st, d = req("GET", "/api/modos")
            self.assertEqual(st, 200)
            self.assertEqual(len(d["modos"]), 8)
            st, d = req("POST", "/api/modos/critico/referencias", {"titulo": "Pré-morte", "aprovar": True})
            self.assertEqual((st, d["referencia"]["situacao"]), (200, "aprovada"))
            rid = d["referencia"]["id"]
            self.assertEqual(req("POST", "/api/modos/critico/referencias", {"titulo": "Pré-morte"})[0], 409)
            st, d = req("PATCH", f"/api/modos/critico/referencias/{rid}", {"situacao": "recusada"})
            self.assertEqual(d["referencia"]["situacao"], "recusada")
            self.assertEqual(req("POST", "/api/modos/zzz/referencias", {"titulo": "x"})[0], 400)
            self.assertEqual(req("DELETE", f"/api/modos/critico/referencias/{rid}")[0], 200)
            self.assertEqual(req("DELETE", f"/api/modos/critico/referencias/{rid}")[0], 404)
        finally:
            httpd.shutdown()
            httpd.server_close()
