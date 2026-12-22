"""Fase 2 (cofre, contratos e higiene dos agentes): CAS no 06-Conhecimento e no Notion, novas tentativas de
escrita no Windows, estado "pausada" do Ler livro, orçamento dos insights, aviso de conflito em nota gerada e as
fichas dos agentes (roteador sem modelo, Vídeo fundido ao Copy). Nada aqui chama a internet."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_fase2_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import agentes  # noqa: E402
import biblioteca  # noqa: E402
import chat_store  # noqa: E402
import config  # noqa: E402
import conhecimento as ac  # noqa: E402
import fluxo  # noqa: E402
import indice  # noqa: E402
import notion_sync as ns  # noqa: E402
import opencode_bridge  # noqa: E402
import vault  # noqa: E402
from test_fase5_conhecimento import livro  # noqa: E402
from test_fase5_notion import Falso  # noqa: E402


# ------------------------------------------------------------------ escrita no Windows

class TestEscritaComNovasTentativas(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="pegasus_f2_io_"))
        self.alvo = self.dir / "nota.md"
        self.esperas = []
        p = mock.patch.object(vault, "_dormir_escrita", self.esperas.append)
        p.start()
        self.addCleanup(p.stop)

    def test_permission_error_passageiro_tenta_de_novo(self):
        original, falhas = os.replace, [2]

        def replace(a, b):
            if falhas[0] > 0:
                falhas[0] -= 1
                raise PermissionError(32, "O arquivo já está sendo usado por outro processo")
            return original(a, b)
        with mock.patch.object(vault.os, "replace", replace):
            vault._atomic_write(self.alvo, "conteúdo\n")
        self.assertEqual(self.alvo.read_text(encoding="utf-8"), "conteúdo\n")
        self.assertEqual(self.esperas, [0.05, 0.1])  # espera curta e crescente
        self.assertEqual(list(self.dir.glob(".*.pegasus.tmp")), [])

    def test_permission_error_que_nao_passa_sobe_e_nao_deixa_temporario(self):
        with mock.patch.object(vault.os, "replace", side_effect=PermissionError(32, "ocupado")):
            with self.assertRaises(PermissionError):
                vault._atomic_write(self.alvo, "x\n")
        self.assertEqual(self.esperas, list(vault.ESPERAS_ESCRITA))
        self.assertFalse(self.alvo.exists())
        self.assertEqual(list(self.dir.glob(".*.pegasus.tmp")), [])

    def test_escrever_atomico_cria_a_pasta(self):
        alvo = self.dir / "a" / "b" / "estado.json"
        vault.escrever_atomico(alvo, "{}\n")
        self.assertEqual(alvo.read_text(encoding="utf-8"), "{}\n")


# ------------------------------------------------------------------ conflito em nota gerada (aviso explícito)

class TestAvisoDeConflito(unittest.TestCase):
    def setUp(self):
        self.vp = tempfile.mkdtemp(prefix="pegasus_f2_conf_")
        vault.ensure_vault(self.vp)
        self.alvo = vault._root(self.vp) / vault.CONVERSAS_FOLDER / "Conversa-x.md"

    def test_copia_leva_aviso_e_conflito_fica_registrado(self):
        vault.gravar_gerada(self.vp, self.alvo, "---\ntipo: conversa\n---\n# Conversa\nversão 1\n")
        self.alvo.write_text(self.alvo.read_text(encoding="utf-8") + "\nMinha anotação.\n", encoding="utf-8")
        onde = vault.gravar_gerada(self.vp, self.alvo, "---\ntipo: conversa\n---\n# Conversa\nversão 2\n")
        self.assertEqual(onde.name, "Conversa-x (versão do Pegasus).md")
        self.assertIn("Minha anotação.", self.alvo.read_text(encoding="utf-8"))  # a edição ficou
        copia = onde.read_text(encoding="utf-8")
        self.assertIn("versão 2", copia)
        fm, _ = vault.split_frontmatter(copia)
        self.assertIn("Conversa-x.md foi editada fora do Pegasus", fm["pegasus_aviso"])
        self.assertFalse(vault.editada_fora(copia))  # a marca cobre o aviso: a cópia continua "do Pegasus"
        conflitos = vault.listar_conflitos(self.vp)
        self.assertEqual(len(conflitos), 1)
        self.assertEqual((conflitos[0]["original"], conflitos[0]["copia"], conflitos[0]["vezes"]),
                         ("07-Conversas/Conversa-x.md", "07-Conversas/Conversa-x (versão do Pegasus).md", 1))
        # Regerar de novo: a cópia é atualizada, o registro conta mais uma vez (sem linha duplicada).
        vault.gravar_gerada(self.vp, self.alvo, "---\ntipo: conversa\n---\n# Conversa\nversão 3\n")
        self.assertEqual([c["vezes"] for c in vault.listar_conflitos(self.vp)], [2])
        # Dispensar tira da lista; as duas notas ficam.
        self.assertTrue(vault.dispensar_conflito(self.vp, "07-Conversas/Conversa-x.md"))
        self.assertFalse(vault.dispensar_conflito(self.vp, "07-Conversas/Conversa-x.md"))
        self.assertEqual(vault.listar_conflitos(self.vp), [])
        self.assertTrue(self.alvo.exists() and onde.exists())

    def test_conflito_some_quando_a_copia_e_apagada(self):
        vault.gravar_gerada(self.vp, self.alvo, "# A\n")
        self.alvo.write_text("# A editada\n", encoding="utf-8")  # sem marca não conta: precisa da marca do Pegasus
        vault.gravar_gerada(self.vp, self.alvo, "# A\n")
        self.alvo.write_text(self.alvo.read_text(encoding="utf-8") + "mexi\n", encoding="utf-8")
        onde = vault.gravar_gerada(self.vp, self.alvo, "# B\n")
        self.assertEqual(len(vault.listar_conflitos(self.vp)), 1)
        onde.unlink()  # a pessoa juntou as duas e apagou a cópia
        self.assertEqual(vault.listar_conflitos(self.vp), [])


# ------------------------------------------------------------------ 06-Conhecimento com CAS

class TestConhecimentoCAS(unittest.TestCase):
    def setUp(self):
        self.vp = str(Path(tempfile.mkdtemp(prefix="pegasus_f2_ac_")) / "Vault")
        vault.ensure_vault(self.vp)
        self.cfg = {"obsidian_vault_path": self.vp}
        chat_store.init()
        for r in ac.listar_rascunhos():
            ac.descartar_rascunho(r["id"])
        r = ac.salvar_rascunho(livro())
        self.slug = ac.aprovar(self.cfg, r["id"])["fonte"]
        self.pasta = Path(self.vp) / ac.PASTA / self.slug

    def test_fichas_geradas_levam_marca(self):
        for nome in ("fonte.md", "cap-01.md", "cap-02.md"):
            self.assertIn("pegasus_hash:", (self.pasta / nome).read_text(encoding="utf-8"))
        self.assertNotIn("pegasus_hash", (self.pasta / "dados.json").read_text(encoding="utf-8"))

    def test_ficha_editada_no_obsidian_nao_e_sobrescrita(self):
        cap = self.pasta / "cap-01.md"
        cap.write_text(cap.read_text(encoding="utf-8") + "\nMinha observação sobre o capítulo.\n", encoding="utf-8")
        ac.mudar_situacao(self.cfg, self.slug, "rebaixada", "base fraca")  # regera fonte.md e as fichas
        self.assertIn("Minha observação sobre o capítulo.", cap.read_text(encoding="utf-8"))
        copia = self.pasta / "cap-01 (versão do Pegasus).md"
        self.assertTrue(copia.is_file())
        self.assertIn("pegasus_aviso", copia.read_text(encoding="utf-8"))
        self.assertEqual([c["original"] for c in vault.listar_conflitos(self.vp)],
                         [f"{ac.PASTA}/{self.slug}/cap-01.md"])
        self.assertIn("rebaixada", (self.pasta / "fonte.md").read_text(encoding="utf-8"))  # não editada: regravada

    def test_revisao_nao_apaga_ficha_editada_nem_a_copia(self):
        cap2 = self.pasta / "cap-02.md"
        cap2.write_text(cap2.read_text(encoding="utf-8") + "\nNota minha.\n", encoding="utf-8")
        r = ac.revisar(self.cfg, self.slug)
        dados = r["fonte"]
        dados["capitulos"] = dados["capitulos"][:1]
        ac.aprovar(self.cfg, ac.salvar_rascunho(dados, r["id"])["id"])
        self.assertTrue(cap2.is_file())  # saiu do mapa, mas foi editada: ficou
        self.assertEqual(len(ac.ler_mapa(self.cfg, self.slug)["capitulos"]), 1)

    def test_definicao_padrao_preserva_o_resto_da_nota_e_refaz_na_corrida(self):
        ac.garantir_conceito(self.cfg, "habito")
        p = ac._conceito_path(self.cfg, "habito")
        p.write_text(p.read_text(encoding="utf-8") + "\nObservação minha no Obsidian.\n", encoding="utf-8")
        original, vez = vault._gravar_se_igual, [0]

        def no_meio(target, texto, esperado):  # o Obsidian salva bem no meio da primeira gravação
            if vez[0] == 0 and Path(target).resolve() == p.resolve():
                vez[0] += 1
                p.write_text(p.read_text(encoding="utf-8") + "Linha salva no meio.\n", encoding="utf-8")
            return original(target, texto, esperado)
        with mock.patch.object(vault, "_gravar_se_igual", no_meio):
            ac.definir_padrao(self.cfg, "habito", "Comportamento repetido até ficar automático.")
        final = p.read_text(encoding="utf-8")
        self.assertIn("Observação minha no Obsidian.", final)
        self.assertIn("Linha salva no meio.", final)
        self.assertEqual(ac.definicao_padrao(self.cfg, "habito"), "Comportamento repetido até ficar automático.")

    def test_garantir_conceito_nao_pisa_em_nota_criada_agora(self):
        p = ac._conceito_path(self.cfg, "novo-conceito")
        original = vault._gravar_se_igual

        def no_meio(target, texto, esperado):  # o Obsidian cria a nota entre o "não existe" e a gravação
            if Path(target).resolve() == p.resolve() and not p.exists():
                p.write_text("# Minha nota\n", encoding="utf-8")
            return original(target, texto, esperado)
        with mock.patch.object(vault, "_gravar_se_igual", no_meio):
            ac.garantir_conceito(self.cfg, "novo-conceito")
        self.assertEqual(p.read_text(encoding="utf-8"), "# Minha nota\n")


# ------------------------------------------------------------------ Notion com CAS

class TestNotionCAS(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cofre = Path(self.tmp.name) / "Notion Central"
        self.cli = Falso()
        self.avisos = []

    def sync(self, **kw):
        return ns.Sincronizador(self.cli, self.cofre, aviso=self.avisos.append, **kw)

    def test_nota_editada_no_obsidian_fica_e_a_do_notion_vai_para_a_copia(self):
        self.sync().rodar()
        estudos = self.cofre / "Estudos.md"
        self.assertIn("pegasus_hash:", estudos.read_text(encoding="utf-8"))
        estudos.write_text(estudos.read_text(encoding="utf-8") + "\nAnotação feita no Obsidian.\n", encoding="utf-8")
        self.cli.blocos[ns_id_a()].append({"id": "b9", "type": "paragraph", "has_children": False,
                                           "paragraph": {"rich_text": [{"type": "text", "plain_text": "novo no Notion",
                                                                        "text": {"content": "novo no Notion"},
                                                                        "annotations": {}, "href": None}]}})
        r = self.sync(tudo=True).rodar()
        self.assertIn("Anotação feita no Obsidian.", estudos.read_text(encoding="utf-8"))
        self.assertNotIn("novo no Notion", estudos.read_text(encoding="utf-8"))
        copia = self.cofre / "Estudos (versão do Pegasus).md"
        self.assertIn("novo no Notion", copia.read_text(encoding="utf-8"))
        self.assertEqual(r["conflitos"], ["Estudos (versão do Pegasus).md"])
        self.assertTrue(any("editada no Obsidian" in a for a in self.avisos))
        self.assertEqual(r["erros"], [])

    def test_sem_edicao_regrava_no_lugar(self):
        self.sync().rodar()
        r = self.sync(tudo=True).rodar()
        self.assertNotIn("conflitos", r)
        self.assertEqual(list(self.cofre.glob("*versão do Pegasus*")), [])


def ns_id_a():
    from test_fase5_notion import ID_A
    return ID_A


# ------------------------------------------------------------------ Ler livro: "pausada"; insights com orçamento

LIVRO = ("# Cuidar do cachorro\n\n" + "O cachorro precisa de vacina cedo. " * 40 + "\n\n"
         "# Dinheiro\n\n" + "Juros compostos pedem paciência. " * 40 + "\n")


class TestPausadaEInsights(unittest.TestCase):
    def setUp(self):
        indice.set_embedder(None)
        for f in biblioteca.listar():
            biblioteca.apagar({}, f["id"])
        self.vp = Path(tempfile.mkdtemp(prefix="pegasus_f2_bib_")) / "Vault"
        self.vp.mkdir()
        self.cfg = {"obsidian_vault_path": str(self.vp), "busca_semantica": False, "biblioteca_vetores": "desligado"}
        self.f = biblioteca.adicionar(self.cfg, "Guia.md", LIVRO.encode("utf-8"), gerar_insights=False)

    def test_cota_do_dia_pausa_em_vez_de_falhar(self):
        class CotaEsgotada(Exception):
            code = "cota_esgotada"

        def chamar(cfg_, sistema, pedido):
            raise CotaEsgotada()
        with mock.patch("cota.espera", return_value=None):
            biblioteca.rodar_leitura(self.cfg, self.f["id"], chamar)
        f = biblioteca.obter(self.f["id"])
        self.assertEqual((f["leitura"], f["leitura_motivo"], f["leitura_erro"]), ("pausada", "cota_dia", ""))
        self.assertIn("continua de onde parou", f["leitura_pausa"])

    def test_sem_modelo_continua_falhou(self):
        class SemChave(Exception):
            code = "ai_key_missing"
            message = "Nenhum modelo de IA configurado."

        def chamar(cfg_, sistema, pedido):
            raise SemChave()
        biblioteca.rodar_leitura(self.cfg, self.f["id"], chamar)
        f = biblioteca.obter(self.f["id"])
        self.assertEqual(f["leitura"], "falhou")
        self.assertIn("Nenhum modelo", f["leitura_erro"])
        self.assertEqual(f.get("leitura_pausa"), "")

    def test_insights_param_no_limite_de_chamadas(self):
        class Passageiro(Exception):
            retryable = True
        pedidos = []

        def chamar(sistema, pedido):
            pedidos.append(sistema)
            raise Passageiro()
        with mock.patch("leitura._dormir"):
            biblioteca._rodar_insights(self.cfg, self.f["id"], chamar, orcamento=fluxo.Orcamento(max_chamadas=2))
        f = biblioteca.obter(self.f["id"])
        self.assertEqual(f["insights"], "falhou")
        self.assertIn("Os insights pararam", f["erro"])
        self.assertIn("limite de 2 chamadas", f["erro"])
        self.assertEqual(len(pedidos), 2)

    def test_insights_dentro_do_orcamento(self):
        def chamar(sistema, pedido):
            return "## Resumo\nUm guia da casa.\n## Insights\n- Vacine cedo."
        biblioteca._rodar_insights(self.cfg, self.f["id"], chamar)
        f = biblioteca.obter(self.f["id"])
        self.assertEqual(f["insights"], "pronto", f.get("erro"))
        self.assertEqual(f["resumo"], "Um guia da casa.")

    def test_orcamento_dos_insights_vem_do_env(self):
        o = biblioteca.orcamento_insights({"insights_max_chamadas": 3, "insights_max_minutos": 5})
        self.assertEqual((o.max_chamadas, o.max_segundos), (3, 300))
        o = biblioteca.orcamento_insights({"insights_max_chamadas": 0, "insights_max_minutos": 0})
        self.assertEqual((o.max_chamadas, o.max_segundos), (None, None))


# ------------------------------------------------------------------ agentes

class TestAgentes(unittest.TestCase):
    def setUp(self):
        chat_store.init()

    def test_roteador_e_regra_sem_modelo(self):
        f = {x["id"]: x for x in agentes.fichas(config.load_config())["pegasus"]}
        r = f["roteador"]
        self.assertEqual((r["papel"], r["modelo"], r["classe_atual"], r["classe_recomendada"]),
                         ("regras", None, "nenhum", "nenhum"))
        self.assertIn("Python", r["descricao"])
        self.assertEqual(f["resumos"]["papel"], "resume")

    def test_video_fundido_ao_copy(self):
        self.assertNotIn("video", opencode_bridge.AGENT_IDS)
        self.assertNotIn("video", agentes.FICHAS_OPENCODE)
        self.assertIn("roteiros", agentes.FICHAS_OPENCODE["copy"]["descricao"])
        self.assertEqual(opencode_bridge.AGENT_ALIASES["video"], "copy")
        with self.assertRaisesRegex(ValueError, "SPEC está vazio"):  # passou da validação do agente
            opencode_bridge.start_run(config.load_config(), {"title": "X", "agent": "video", "spec_markdown": ""})
        with self.assertRaisesRegex(ValueError, "Agente inválido"):
            opencode_bridge.start_run(config.load_config(), {"title": "X", "agent": "inexistente",
                                                             "spec_markdown": "# a"})

    def test_agente_padrao_video_vira_copy(self):
        env = config.ENV_PATH
        antes = env.read_text(encoding="utf-8") if env.exists() else None
        try:
            env.write_text("OPENCODE_DEFAULT_AGENT=video\n", encoding="utf-8")
            self.assertEqual(config.load_config()["opencode_default_agent"], "copy")
        finally:
            if antes is None:
                env.unlink(missing_ok=True)
            else:
                env.write_text(antes, encoding="utf-8")

    def test_pasta_de_modelos_do_opencode(self):
        pasta = RAIZ / "agentes" / "opencode"
        self.assertTrue((pasta / "README.md").is_file())
        arq = agentes.ler_arquivo_agente(str(pasta), "_modelo")
        self.assertTrue(arq["configurado"])
        self.assertTrue(arq["modelo"])
        self.assertEqual(set(arq["ferramentas_arquivo"]), {"write", "edit", "bash"})
        self.assertEqual(arq["permissoes_arquivo"], {"edit": "ask", "bash": "ask"})
        for md in pasta.glob("*.md"):  # nada de caminho do PC nem chave
            texto = md.read_text(encoding="utf-8")
            self.assertNotRegex(texto, r"[A-Za-z]:\\Users\\(?!<)", md.name)
            self.assertNotRegex(texto, r"(gsk_|sk-ant-|nvapi-|ntn_)[A-Za-z0-9]{8,}", md.name)


if __name__ == "__main__":
    unittest.main()
