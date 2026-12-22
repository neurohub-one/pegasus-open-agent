"""Biblioteca simples, chat geral, notas das conversas no Obsidian, modos com modelo e ferramentas, pasta da conversa
e terminal em PowerShell ou Git Bash. Nenhum teste chama a internet."""
import io
import os
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_memoria_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import biblioteca  # noqa: E402
import brain  # noqa: E402
import chat_store  # noqa: E402
import config  # noqa: E402
import conversas  # noqa: E402
import modos  # noqa: E402
import providers  # noqa: E402
import vault  # noqa: E402
from providers.base import ChatResult  # noqa: E402

GROQ_KEY = "gsk_FAKEKEYMEMORIA1234567890"


class Patch:
    def __init__(self, test):
        self.saved = []
        test.addCleanup(self.undo)

    def __call__(self, obj, name, value):
        self.saved.append((obj, name, getattr(obj, name)))
        setattr(obj, name, value)

    def undo(self):
        for obj, name, value in reversed(self.saved):
            setattr(obj, name, value)


def novo_cfg(**over):
    vp = Path(tempfile.mkdtemp()) / "Vault"
    vp.mkdir()
    cfg = config.load_config()
    cfg.update({"obsidian_vault_path": str(vp), "groq_api_key": GROQ_KEY, "anthropic_api_key": "",
                "gemini_api_key": "", "nvidia_api_key": "", "chat_provedor": "auto", "conferente": "desligado",
                "pesquisa": "desligado", "busca_semantica": False, "opencode_cli_path": "",
                "local_ia_url": "desligado", "maos_pastas": "", "perfil_ativo": "false"})
    cfg.update(over)
    return cfg


class Base(unittest.TestCase):
    def setUp(self):
        chat_store.init()
        for f in biblioteca.listar():
            biblioteca.apagar({}, f["id"])
        self.p = Patch(self)
        self.enviados = []

        def chat(cfg, **kw):
            self.enviados.append(kw)
            return ChatResult(text="Certo.", model="m", provider="groq", tool_calls=[],
                              usage={"input_tokens": 1, "output_tokens": 1})
        self.p(providers, "chat", chat)


class TestNotaDaConversa(Base):
    def test_cada_conversa_deixa_uma_nota_no_cofre(self):
        cfg = novo_cfg()
        out = brain.handle_chat(cfg, {"message": "Quero abrir uma padaria artesanal no bairro"})
        chat = chat_store.get_chat(out["chat_id"])
        nota = conversas.caminho_nota(cfg["obsidian_vault_path"], chat)
        self.assertTrue(nota.is_file())
        texto = nota.read_text(encoding="utf-8")
        self.assertIn("tipo: conversa", texto)
        self.assertIn("padaria artesanal", texto)
        self.assertIn("## Última resposta", texto)
        self.assertEqual(nota.parent.name, vault.CONVERSAS_FOLDER)
        # renomear a conversa leva a nota junto (não duplica)
        chat_store.rename_chat(chat["id"], "Padaria")
        brain.handle_chat(cfg, {"message": "e o preço do pão?", "chat_id": chat["id"]})
        notas = list((Path(cfg["obsidian_vault_path"]) / vault.CONVERSAS_FOLDER).glob("*.md"))
        self.assertEqual([n.name for n in notas], [f"Padaria-{conversas._sufixo(chat['id'])}.md"])

    def test_aparece_na_lista_de_notas(self):
        cfg = novo_cfg()
        brain.handle_chat(cfg, {"message": "ideia de app de receitas"})
        arvore = vault.get_tree(cfg["obsidian_vault_path"])
        nomes = [f["label"] for f in arvore["folders"]]
        self.assertIn("Conversas", nomes)
        self.assertNotIn("Biblioteca", nomes)  # pasta vazia não aparece


class TestChatGeral(Base):
    def test_geral_e_um_so_e_le_as_outras_conversas(self):
        cfg = novo_cfg()
        brain.handle_chat(cfg, {"message": "Plano de marketing para a padaria artesanal"})
        geral = chat_store.chat_geral()
        self.assertEqual(geral["kind"], "geral")
        self.assertTrue(geral["pinned"])
        self.assertEqual(chat_store.chat_geral()["id"], geral["id"])
        brain.handle_chat(cfg, {"message": "tive uma ideia solta", "chat_id": geral["id"]})
        self.assertIn("Outras conversas recentes", self.enviados[-1]["system"])
        self.assertIn("marketing para a padaria", self.enviados[-1]["system"])
        self.assertTrue((Path(cfg["obsidian_vault_path"]) / vault.CONVERSAS_FOLDER / "Chat geral.md").is_file())

    def test_ideia_vira_conversa_com_as_notas_ligadas(self):
        cfg = novo_cfg()
        geral = chat_store.chat_geral()
        nova = conversas.virar_conversa(cfg, geral["id"], "Curso online de fermentação natural")
        self.assertEqual(nova["origem"], geral["id"])
        pasta = Path(cfg["obsidian_vault_path"]) / vault.CONVERSAS_FOLDER
        nota_nova = conversas.caminho_nota(cfg["obsidian_vault_path"], nova).read_text(encoding="utf-8")
        self.assertIn("Nasceu de: [[Chat geral]]", nota_nova)
        nota_geral = (pasta / "Chat geral.md").read_text(encoding="utf-8")
        self.assertIn(f"Virou a conversa: [[{conversas.caminho_nota(cfg['obsidian_vault_path'], nova).stem}]]",
                      nota_geral)
        self.assertEqual(len(chat_store.get_messages(nova["id"])), 2)
        with self.assertRaises(ValueError):
            conversas.virar_conversa(cfg, geral["id"], "  ")


def _docx(texto: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml",
                   '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
                   f'<w:p><w:r><w:t>{texto}</w:t></w:r></w:p></w:body></w:document>')
    return buf.getvalue()


class TestBiblioteca(Base):
    def esperar(self, fid, situacao="pronto"):
        for _ in range(100):
            if biblioteca.obter(fid)["insights"] == situacao:
                return
            time.sleep(0.02)
        self.fail(f"insights ficaram em {biblioteca.obter(fid)['insights']}")

    def test_enviar_ler_insights_e_usar_na_conversa(self):
        self.p(providers, "chat", lambda cfg, **kw: (self.enviados.append(kw), ChatResult(
            text="## Resumo\nO texto fala de fermentação.\n## Insights\n- Levain precisa de tempo.",
            model="m", provider="groq", tool_calls=[], usage={}))[1])
        cfg = novo_cfg()
        texto = ("Fermentação natural.\n\nO levain é uma cultura de leveduras selvagens e bactérias láticas. "
                 "A temperatura da massa muda o tempo de fermentação.\n\nOutro assunto: contabilidade da padaria.")
        f = biblioteca.adicionar(cfg, "Pão de fermentação.txt", texto.encode("utf-8"))
        self.assertTrue(f["ativa"])
        self.esperar(f["id"])
        f = biblioteca.obter(f["id"])
        vp = Path(cfg["obsidian_vault_path"])
        self.assertIn("Levain precisa de tempo", (vp / f["nota_insights"]).read_text(encoding="utf-8"))
        self.assertIn("## Resumo", (vp / f["nota"]).read_text(encoding="utf-8"))
        trechos = biblioteca.buscar("qual temperatura para o levain fermentar?")
        self.assertEqual(trechos[0]["fonte"], "Pão de fermentação")
        self.assertIn("levain", trechos[0]["trecho"])
        brain.handle_chat(cfg, {"message": "qual temperatura para o levain fermentar?"})
        self.assertIn('<trecho fonte="Pão de fermentação" pagina="§', self.enviados[-1]["system"])
        # desligada, a fonte sai da conversa
        biblioteca.ativar(f["id"], False)
        brain.handle_chat(cfg, {"message": "qual temperatura para o levain fermentar?"})
        self.assertNotIn("Biblioteca da pessoa", self.enviados[-1]["system"])
        biblioteca.apagar(cfg, f["id"])
        self.assertFalse((vp / f["nota"]).exists())
        self.assertEqual(biblioteca.listar(), [])

    def test_docx_e_erros(self):
        cfg = novo_cfg()
        f = biblioteca.adicionar(cfg, "notas.docx", _docx("Reunião sobre o lançamento do produto novo"),
                                 gerar_insights=False)
        self.assertIn("lançamento", biblioteca.texto(f["id"]))
        with self.assertRaises(biblioteca.BibliotecaErro):
            biblioteca.adicionar(cfg, "virus.exe", b"MZ")
        with self.assertRaises(biblioteca.BibliotecaErro):
            biblioteca.adicionar(cfg, "vazio.txt", b"   ")
        g = biblioteca.adicionar(cfg, "notas.docx", _docx("Outra reunião, outro assunto importante"),
                                 gerar_insights=False)
        self.assertEqual(g["titulo"], "notas (2)")

    def test_insights_que_falham_viram_aviso(self):
        def falha(cfg, **kw):
            raise RuntimeError("cota acabou")
        self.p(providers, "chat", falha)
        f = biblioteca.adicionar(novo_cfg(), "texto.md", "# Título\n\nUm texto qualquer com conteúdo.".encode())
        self.esperar(f["id"], "falhou")
        self.assertIn("cota acabou", biblioteca.obter(f["id"])["erro"])


class TestModos(unittest.TestCase):
    def test_modos_tem_ferramentas_e_modelo(self):
        m = modos.obter("socratico")
        self.assertEqual(m.ferramentas, ("notas",))
        self.assertEqual(m.publico()["ferramentas"], ["notas"])
        self.assertEqual(modos.obter("livre").ferramentas, modos.FERRAMENTAS)

    def test_modo_sem_pesquisa_nao_oferece_a_ferramenta(self):
        chat_store.init()
        p = Patch(self)
        enviados = []
        p(providers, "chat", lambda cfg, **kw: (enviados.append(kw), ChatResult(
            text="Pergunta de volta?", model="m", provider="groq", tool_calls=[], usage={}))[1])
        p(brain, "pesquisa_ativa_para", lambda cfg: True)
        brain.handle_chat(novo_cfg(), {"message": "me ajuda a pensar", "modo_conversa": "socratico"})
        nomes = {t["name"] for t in enviados[-1]["tools"]}
        self.assertNotIn("pesquisar_web", nomes)
        brain.handle_chat(novo_cfg(), {"message": "me ajuda a pensar", "modo_conversa": "estudo"})
        self.assertIn("pesquisar_web", {t["name"] for t in enviados[-1]["tools"]})

    def test_modelo_do_modo_so_vale_se_estiver_ligado(self):
        m = modos.obter("critico")
        m2 = modos.Modo(**{**m.__dict__, "modelo": "gemini"})
        self.assertIsNone(brain._modelo_do_modo(novo_cfg(), m2))  # Gemini sem chave: segue a cadeia normal
        self.assertEqual(brain._modelo_do_modo(novo_cfg(gemini_api_key="AIzaFAKE1234567890abcdefghijk"), m2), "gemini")


class TestPastaETerminal(unittest.TestCase):
    def test_registro_dentro_da_pasta_vinculada(self):
        from maos import vinculo
        chat_store.init()
        pasta = Path(tempfile.mkdtemp()) / "meu-projeto"
        pasta.mkdir()
        cfg = novo_cfg(maos_pastas=str(pasta))
        chat = chat_store.create_chat("Site novo")
        chat_store.update_chat(chat["id"], pasta=vinculo.validar(cfg, "meu-projeto"))
        vinculo.anotar_na_pasta(cfg, chat["id"], "Editou index.html")
        reg = (pasta / vinculo.REGISTRO_PASTA).read_text(encoding="utf-8")
        self.assertIn("Site novo: Editou index.html", reg)
        from maos import ferramentas
        self.assertEqual(ferramentas._pasta_da_conversa(cfg, chat["id"]), "meu-projeto")

    def test_terminal_shell_na_config(self):
        cfg = config.load_config()
        self.assertIn(cfg["terminal_shell"], config.TERMINAL_SHELLS)
        with self.assertRaises(ValueError):
            config.save_config({"terminal_shell": "cmd"})
        self.assertIn("terminal_shell", config.public_config(cfg))


class TestRotasNovas(unittest.TestCase):
    def test_config_salva_as_chaves_novas(self):
        from fastapi.testclient import TestClient
        import server
        c = TestClient(server.create_app(), base_url="http://127.0.0.1:4790", client=("127.0.0.1", 50000))
        r = c.post("/api/config", json={"modelos_reserva": "privados", "terminal_shell": "gitbash"})
        self.assertEqual(r.status_code, 200, r.text)
        cfg = config.load_config()
        self.assertEqual(cfg["modelos_reserva"], "privados")
        self.assertEqual(cfg["terminal_shell"], "gitbash")
        c.post("/api/config", json={"modelos_reserva": "todos", "terminal_shell": "powershell"})

    def test_biblioteca_e_chat_geral_pela_api(self):
        from fastapi.testclient import TestClient
        import indice
        import server

        class Falso:  # a busca pelo sentido fica ligada na config padrão: nada de baixar o modelo no teste
            name = "falso"

            def embed_docs(self, textos):
                return [[1.0, 0.0] for _ in textos]

            def embed_query(self, texto):
                return [1.0, 0.0]
        indice.set_embedder(Falso())
        self.addCleanup(indice.set_embedder, None)
        chat_store.init()
        c = TestClient(server.create_app(), base_url="http://127.0.0.1:4790", client=("127.0.0.1", 50000))
        r = c.post("/api/biblioteca", content="Um texto sobre cerveja artesanal e lúpulo.".encode(),
                   headers={"X-Filename": "cerveja.txt", "Content-Type": "application/octet-stream"})
        self.assertEqual(r.status_code, 201, r.text)
        fid = r.json()["fonte"]["id"]
        self.assertEqual(c.patch(f"/api/biblioteca/{fid}", json={"ativa": False}).json()["fonte"]["ativa"], False)
        self.assertEqual(c.post("/api/biblioteca/naoexiste/ler").status_code, 404)
        self.assertEqual(c.delete(f"/api/biblioteca/{fid}").status_code, 200)
        self.assertEqual(c.delete("/api/biblioteca/naoexiste").status_code, 404)
        g = c.get("/api/chats/geral").json()["chat"]
        self.assertEqual(g["kind"], "geral")
        r = c.post(f"/api/chats/{g['id']}/virar-conversa", json={"texto": "Ideia de cerveja com café"})
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.json()["chat"]["origem"], g["id"])


if __name__ == "__main__":
    unittest.main()
