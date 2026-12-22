"""Fase 3 (Obsidian como única fonte, chat como fluxo de etapas e os riscos do --auto e da reserva pública).
Nada aqui chama a internet: o Groq é um dublê (test_providers.FakeGroq)."""
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_fase3_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
RAIZ = Path(__file__).resolve().parent.parent
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import brain  # noqa: E402
import chat_store  # noqa: E402
import config  # noqa: E402
import contexto  # noqa: E402
import diagnostico  # noqa: E402
import fluxo  # noqa: E402
import opencode_bridge  # noqa: E402
import vault  # noqa: E402
from test_providers import CLAUDE_KEY, GROQ_KEY, VAULT, FakeGroq, cfg_with  # noqa: E402


# ------------------------------------------------------------------ 1. Notion fora

class TestSemNotion(unittest.TestCase):
    def test_modulo_e_script_do_notion_nao_existem(self):
        self.assertIsNone(importlib.util.find_spec("notion_sync"))
        self.assertFalse((RAIZ / "scripts" / "notion_para_obsidian.py").exists())
        self.assertFalse((RAIZ / "docs" / "NOTION.md").exists())

    def test_config_sem_chaves_do_notion(self):
        self.assertFalse([k for k in config.DEFAULTS if "notion" in k])
        self.assertNotIn("notion_api_token", config.SECRET_KEYS)
        self.assertNotIn("NOTION_", (RAIZ / ".env.example").read_text(encoding="utf-8").replace(
            "# NOTION_API_TOKEN, NOTION_WORKSPACE_ID e NOTION_VAULT_PATH não são mais lidos", ""))

    def test_env_antigo_com_notion_e_ignorado(self):
        cfg = config.load_config()
        self.assertFalse([k for k in cfg if "notion" in k])
        with mock.patch.object(config, "_read_env", return_value={"notion_api_token": "ntn_" + "x" * 30,
                                                                   "notion_vault_path": "C:/Notion"}):
            self.assertFalse([k for k in config.load_config() if "notion" in k])

    def test_contexto_e_status_sem_notion(self):
        vault.ensure_vault(str(VAULT))
        ctx = contexto.montar(cfg_with(busca_semantica=False), "roteiro do curso", "rapido", [])
        self.assertNotIn("<notion>", ctx.texto)
        self.assertNotIn("Notion", brain.SYSTEM_PROMPT)
        ids = [i["id"] for i in diagnostico.geral(cfg_with(busca_semantica=False))["itens"]]
        self.assertNotIn("notion", ids)


# ------------------------------------------------------------------ 2. chat como fluxo; avaliação como etapa

class TestChatEmEtapas(unittest.TestCase):
    def setUp(self):
        vault.ensure_vault(str(VAULT))
        chat_store.init()

    def test_ordem_das_etapas(self):
        self.assertEqual([n for n, _ in brain.ETAPAS_CHAT], ["preparar", "conversar", "revisar", "entregar"])
        self.assertEqual([n for n, _ in brain.ETAPAS_GRAVACAO], ["avaliacao", "registro"])

    def test_chat_passa_pelas_quatro_etapas(self):
        FakeGroq(self, [{"content": "Oi! Tudo certo."}])
        vistas = []
        original = fluxo.executar

        def espiao(fn, entrada):
            vistas.append(entrada.etapa)
            return original(fn, entrada)
        with mock.patch.object(fluxo, "executar", espiao):
            out = brain.handle_chat(cfg_with(groq_api_key=GROQ_KEY, pesquisa="desligado"), {"message": "oi"})
        self.assertEqual(vistas, ["preparar", "conversar", "revisar", "entregar"])
        self.assertTrue(out["ok"])
        self.assertEqual(out["assistant_message"]["content"], "Oi! Tudo certo.")

    def test_erros_voltam_com_o_tipo_de_antes(self):
        cfg = cfg_with(groq_api_key=GROQ_KEY, pesquisa="desligado")
        with self.assertRaises(ValueError):
            brain.handle_chat(cfg, {"message": "   "})
        with self.assertRaises(LookupError):
            brain.handle_chat(cfg, {"message": "oi", "chat_id": "chat_que_nao_existe"})

    def test_placar_proposto_passa_pela_avaliacao_antes_de_gravar(self):
        FakeGroq(self, [{"content": "Avaliei.", "tool_calls": [("create_note", {
            "folder": "02-Ideias-Avaliadas", "title": "Clube do pão", "body": "## Resumo da Oportunidade\nPão.",
            "scores": {"retorno": 8, "velocidade": 7, "esforco": 3}})]}, {"content": "Avaliei."}])
        vistas = []
        original = fluxo.executar

        def espiao(fn, entrada):
            vistas.append(entrada.etapa)
            return original(fn, entrada)
        with mock.patch.object(fluxo, "executar", espiao):
            out = brain.handle_chat(cfg_with(groq_api_key=GROQ_KEY, pesquisa="desligado"),
                                    {"message": "avalia o clube do pão", "mode": "avaliar"})
        self.assertLess(vistas.index("avaliacao"), vistas.index("registro"))
        nota = [a for a in out["assistant_message"]["actions"] if a.get("type") == "create_note"][0]
        texto = (VAULT / nota["path"]).read_text(encoding="utf-8")
        self.assertIn("retorno: 8", texto)
        self.assertEqual(nota["score"], brain.compute_score(8, 7, 3)["score"])


class TestEtapaAvaliar(unittest.TestCase):
    def entrada(self, acoes):
        return fluxo.Entrada("avaliacao", {"vault_path": str(VAULT), "acoes": acoes, "fixadas": [],
                                           "memoria_livre": True})

    def test_normaliza_o_placar_e_calcula_o_score(self):
        s = fluxo.executar(brain.etapa_avaliar, self.entrada([
            {"type": "create_note", "folder": "02-Ideias-Avaliadas", "title": "A",
             "scores": {"retorno": 9.6, "velocidade": 0, "esforco": "4"}}]))
        self.assertTrue(s.ok)
        self.assertEqual(s.dados["acoes"][0]["scores"], {"retorno": 10, "velocidade": 1, "esforco": 4})
        self.assertEqual(s.dados["avaliacoes"][0]["score"], brain.compute_score(10, 1, 4)["score"])
        self.assertEqual(s.dados["vault_path"], str(VAULT))  # o resto passa para o registro

    def test_placar_invalido_sai_com_aviso(self):
        s = fluxo.executar(brain.etapa_avaliar, self.entrada([
            {"type": "create_note", "folder": "02-Ideias-Avaliadas", "title": "B", "scores": {"retorno": "muito"}}]))
        self.assertNotIn("scores", s.dados["acoes"][0])
        self.assertEqual(len(s.avisos), 1)
        self.assertEqual(s.dados["avaliacoes"], [])

    def test_matriz_ordenada_e_ideia_sem_nota_fica_de_fora(self):
        s = fluxo.executar(brain.etapa_avaliar, self.entrada([
            {"type": "create_note", "folder": "03-Decisoes", "title": "Escolha", "matriz": [
                {"ideia": "Lenta", "retorno": 4, "velocidade": 3, "esforco": 8},
                {"ideia": "Boa", "retorno": 9, "velocidade": 8, "esforco": 3},
                {"ideia": "Sem nota"}]}]))
        acao = s.dados["acoes"][0]
        self.assertEqual([r["ideia"] for r in acao["matrix"]], ["Boa", "Lenta"])
        self.assertNotIn("matriz", acao)
        self.assertEqual(len(s.avisos), 1)

    def test_entrada_fora_do_contrato(self):
        self.assertEqual(fluxo.executar(brain.etapa_avaliar, fluxo.Entrada("avaliacao", {})).codigo, "contrato")


class TestExcecaoNoEnvelope(unittest.TestCase):
    def test_excecao_fica_na_saida_mas_nao_no_dict(self):
        def quebra(_):
            raise LookupError("sumiu")
        s = fluxo.executar(quebra, fluxo.Entrada("x"))
        self.assertIsInstance(s.excecao, LookupError)
        self.assertNotIn("excecao", s.para_dict())
        e = fluxo.encadear(fluxo.Entrada("x"), [("a", lambda en: fluxo.Saida("a", dados={"v": 1})), ("b", quebra)])
        self.assertEqual((e.ok, e.etapa), (False, "b"))
        self.assertIsInstance(e.excecao, LookupError)


# ------------------------------------------------------------------ 3. riscos do --auto e da reserva pública

class TestReservaPublica(unittest.TestCase):
    def test_aviso_so_quando_um_gratuito_substituiu_o_principal(self):
        com_claude = cfg_with(groq_api_key=GROQ_KEY, anthropic_api_key=CLAUDE_KEY, modelos_reserva="todos")
        self.assertIn("Groq", brain.aviso_reserva_publica(com_claude, "groq"))
        self.assertEqual(brain.aviso_reserva_publica(com_claude, "claude"), "")
        self.assertEqual(brain.aviso_reserva_publica({**com_claude, "modelos_reserva": "privados"}, "groq"), "")
        self.assertEqual(brain.aviso_reserva_publica({**com_claude, "chat_provedor": "groq"}, "groq"), "")
        so_groq = cfg_with(groq_api_key=GROQ_KEY, modelos_reserva="todos")
        self.assertEqual(brain.aviso_reserva_publica(so_groq, "groq"), "")  # único modelo: não é reserva

    def test_aviso_vai_na_resposta_e_na_mensagem(self):
        vault.ensure_vault(str(VAULT))
        chat_store.init()
        FakeGroq(self, [{"content": "Oi."}])
        with mock.patch.object(brain, "aviso_reserva_publica", return_value="Resposta do Groq, como reserva."):
            out = brain.handle_chat(cfg_with(groq_api_key=GROQ_KEY, pesquisa="desligado"), {"message": "oi"})
        self.assertEqual(out["reserva_publica"], "Resposta do Groq, como reserva.")
        self.assertEqual(out["assistant_message"]["meta"]["reserva_publica"], "Resposta do Groq, como reserva.")


class TestOpencodeAuto(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="pegasus_f3_auto_"))
        self.work = self.tmp / "trabalho"
        self.liberada = self.tmp / "projetos"
        self.cofre = self.tmp / "Vault"
        for p in (self.work, self.liberada / "app", self.cofre, self.tmp / "solta"):
            p.mkdir(parents=True)
        self.cfg = {"opencode_workdir": str(self.work), "maos": "auto", "maos_pastas": str(self.liberada),
                    "obsidian_vault_path": str(self.cofre), "opencode_auto": "pasta"}

    def test_padrao_pasta(self):
        self.assertEqual(config.DEFAULTS["opencode_auto"], "pasta")
        ok = opencode_bridge.auto_permitido
        self.assertTrue(ok(self.cfg, self.work)[0])
        self.assertTrue(ok(self.cfg, self.liberada / "app")[0])
        self.assertFalse(ok(self.cfg, self.tmp / "solta")[0])
        self.assertFalse(ok(self.cfg, self.cofre)[0])
        self.assertFalse(ok(self.cfg, self.tmp)[0])  # contém o Vault

    def test_sempre_e_nunca(self):
        self.assertTrue(opencode_bridge.auto_permitido({**self.cfg, "opencode_auto": "sempre"}, self.cofre)[0])
        self.assertFalse(opencode_bridge.auto_permitido({**self.cfg, "opencode_auto": "nunca"}, self.work)[0])
        self.assertEqual(opencode_bridge._flag_auto({**self.cfg, "opencode_auto": "nunca"}, self.work), [])
        self.assertEqual(opencode_bridge._flag_auto(self.cfg, self.work), ["--auto"])

    def test_config_valida_o_modo(self):
        with mock.patch.object(config, "_read_env", return_value={"opencode_auto": "talvez"}):
            self.assertEqual(config.load_config()["opencode_auto"], "pasta")
        with self.assertRaises(ValueError):
            config.save_config({"opencode_auto": "talvez"})


# ------------------------------------------------------------------ 4. agentes do OpenCode para o repositório

class TestTrazerAgentes(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(RAIZ / "scripts"))
        import trazer_agentes_opencode as ta
        self.ta = ta
        self.tmp = Path(tempfile.mkdtemp(prefix="pegasus_f3_agentes_"))
        self.origem, self.destino = self.tmp / "agents", self.tmp / "repo"
        self.origem.mkdir()
        chave = "gsk_" + "A1b2" * 6
        casa = "C:" + "\\Users\\" + "fulano" + "\\projetos"
        for a in config.AGENT_IDS:
            (self.origem / f"{a}.md").write_text(f"---\nmodel: x/y\n---\nAgente {a}. Pasta {casa}. Chave {chave}.\n",
                                                 encoding="utf-8")
        (self.origem / "video.md").write_text("---\nmodel: x/z\n---\nRoteiro: gancho em 3 s, CTA no fim.\n",
                                              encoding="utf-8")

    def test_simula_por_padrao_e_nao_mexe_no_opencode(self):
        antes = sorted((p.name, p.read_bytes()) for p in self.origem.iterdir())
        self.assertEqual(self.ta.main(["--origem", str(self.origem), "--destino", str(self.destino)]), 0)
        self.assertFalse(self.destino.exists())
        self.assertEqual(sorted((p.name, p.read_bytes()) for p in self.origem.iterdir()), antes)

    def test_grava_limpo_e_funde_o_video_uma_vez(self):
        args = ["--origem", str(self.origem), "--destino", str(self.destino), "--fundir-video", "--gravar"]
        self.assertEqual(self.ta.main(args), 0)
        self.assertEqual(sorted(p.name for p in self.destino.iterdir()), sorted(f"{a}.md" for a in config.AGENT_IDS))
        copy_md = (self.destino / "copy.md").read_text(encoding="utf-8")
        self.assertIn("gancho em 3 s", copy_md)
        self.assertIn("<PASTA_DO_USUARIO>", copy_md)
        self.assertIn("<CHAVE_REMOVIDA>", copy_md)
        self.assertNotIn("fulano", copy_md)
        self.assertEqual(copy_md.count(self.ta.MARCA_VIDEO), 1)
        self.assertEqual(self.ta.fundir_video(copy_md, "Roteiro"), copy_md)  # não funde duas vezes
        self.assertFalse((self.destino / "video.md").exists())


# ------------------------------------------------------------------ 5. intenção e protocolo do navegador

class TestIntencao(unittest.TestCase):
    def test_propoe_um_agente_e_nunca_aciona(self):
        import roteador
        p = roteador.intencao("Pesquisa a fundo o mercado de café especial")
        self.assertEqual((p["alvo"], p["requer_confirmacao"]), ("pesquisador", True))
        self.assertEqual(p["pergunta"], "Deseja acionar o agente Pesquisador?")
        self.assertEqual(roteador.intencao("roda o comando de teste no terminal")["alvo"], "pastas")
        nav = roteador.intencao("entra no site da prefeitura e preenche o formulário")
        self.assertEqual((nav["alvo"], nav["disponivel"]), ("navegador", False))
        self.assertIsNone(roteador.intencao("oi, tudo bem?"))

    def test_proposta_vai_na_resposta_do_chat(self):
        vault.ensure_vault(str(VAULT))
        chat_store.init()
        FakeGroq(self, [{"content": "Posso ajudar."}])
        out = brain.handle_chat(cfg_with(groq_api_key=GROQ_KEY, pesquisa="desligado"),
                                {"message": "entra no site do banco e clica no extrato"})
        self.assertEqual(out["proposta_agente"]["alvo"], "navegador")
        self.assertEqual(out["assistant_message"]["meta"]["proposta_agente"]["alvo"], "navegador")
        FakeGroq(self, [{"content": "Ok."}])
        out = brain.handle_chat(cfg_with(groq_api_key=GROQ_KEY, pesquisa="desligado"),
                                {"message": "pesquisa a fundo isso"})  # pesquisa desligada: sem proposta
        self.assertNotIn("proposta_agente", out)


class TestProtocoloNavegador(unittest.TestCase):
    def setUp(self):
        import navegador_protocolo as nav
        self.nav = nav

    def test_valida_acoes(self):
        v = self.nav.validar_acao
        self.assertEqual(v({"acao": "abrir", "url": "https://www.gov.br/x"}, ["gov.br"])["acao"], "abrir")
        for ruim in ({"acao": "abrir", "url": "file:///etc/passwd"}, {"acao": "clicar", "alvo": {}},
                     {"acao": "digitar", "alvo": {"seletor": "#q"}}, {"acao": "voar"}, "x"):
            with self.assertRaises(self.nav.AcaoInvalida):
                v(ruim)
        with self.assertRaises(self.nav.AcaoInvalida):
            v({"acao": "abrir", "url": "https://outro.com"}, ["gov.br"])
        with self.assertRaises(self.nav.AcaoInvalida):  # sensível nunca roda sem o "sim"
            v({"acao": "enviar_formulario"})
        self.assertTrue(self.nav.precisa_confirmacao({"acao": "login"}))

    def test_bloqueio_para_e_devolve(self):
        s = self.nav.sinal_de_bloqueio
        self.assertEqual(s(429), "limite_do_site")
        self.assertEqual(s(403), "acesso_negado")
        self.assertEqual(s(200, "Just a moment", "Verify you are human"), "verificacao_humana")
        self.assertEqual(s(200, "", "<div class='g-recaptcha'>"), "captcha")
        self.assertEqual(s(200, "Notícias", "texto normal"), "")

    def test_registro_sem_o_texto_digitado(self):
        linha = self.nav.registro("s1", 3, {"acao": "digitar", "alvo": {"seletor": "#q"}, "texto": "segredo"},
                                  "ok", duracao_ms=120, relogio=lambda: 1.0)
        self.assertNotIn("segredo", linha)
        self.assertIn('"passo": 3', linha)


if __name__ == "__main__":
    unittest.main()
