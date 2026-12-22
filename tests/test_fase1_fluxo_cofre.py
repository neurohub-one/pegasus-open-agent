"""Fase 1 (estabilidade de fluxo e cofre): compare-and-swap por hash nas escritas do cofre, orçamento e checkpoint
do "Ler livro" (com fila) e o contrato mínimo de entrada/saída entre módulos (fluxo.py).

As "corridas" com o Obsidian são simuladas: no instante entre a leitura e a gravação do Pegasus, outro programa
grava a nota. Nada aqui chama a internet."""
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_fase1_fluxo_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import biblioteca  # noqa: E402
import brain  # noqa: E402
import conhecimento  # noqa: E402
import fluxo  # noqa: E402
import indice  # noqa: E402
import vault  # noqa: E402


def corrida(alvo: Path, texto_de_fora: str, vezes: int = 1):
    """Faz o "Obsidian" gravar `texto_de_fora` em `alvo` logo antes das próximas `vezes` gravações do Pegasus.
    `texto_de_fora` pode ser uma função do número da vez (para a nota mudar a cada vez)."""
    original = vault._gravar_se_igual
    restam = [vezes]

    def no_meio(target, texto, esperado):
        # resolve(): no Windows o caminho do teste pode vir curto (RUNNER~1) e o do Pegasus, resolvido.
        if restam[0] > 0 and Path(target).resolve() == alvo.resolve():
            restam[0] -= 1
            fora = texto_de_fora(restam[0]) if callable(texto_de_fora) else texto_de_fora
            alvo.write_text(fora, encoding="utf-8")
        return original(target, texto, esperado)
    return mock.patch.object(vault, "_gravar_se_igual", no_meio)


class Cofre(unittest.TestCase):
    def setUp(self):
        self.vp = tempfile.mkdtemp(prefix="pegasus_cofre_fase1_")
        vault.ensure_vault(self.vp)
        self.rel = vault.create_note(self.vp, "01-Inbox", "Clube do café", "Assinatura mensal de café.")
        self.alvo = Path(self.vp) / self.rel


class TestCompareAndSwap(Cofre):
    def test_hash_ignora_so_o_que_o_windows_muda(self):
        self.assertEqual(vault.hash_texto("a\nb\n"), vault.hash_texto("\ufeffa\r\nb\r\n\r\n"))
        self.assertNotEqual(vault.hash_texto("a\nb\n"), vault.hash_texto("a\nb c\n"))
        self.assertEqual(vault.read_note(self.vp, self.rel)["hash"], vault.hash_texto(self.alvo.read_text("utf-8")))

    def test_modificar_refaz_sobre_a_edicao_do_obsidian(self):
        editado = self.alvo.read_text(encoding="utf-8") + "\nLinha que a pessoa escreveu no Obsidian.\n"
        with corrida(self.alvo, editado):
            vault.modificar_nota(self.vp, self.rel, lambda t: t.rstrip() + "\n\nAcréscimo do Pegasus.\n")
        final = self.alvo.read_text(encoding="utf-8")
        self.assertIn("Linha que a pessoa escreveu no Obsidian.", final)  # nada apagado em silêncio
        self.assertIn("Acréscimo do Pegasus.", final)

    def test_modificar_desiste_sem_gravar_se_a_nota_nao_para_de_mudar(self):
        with corrida(self.alvo, lambda i: f"# Mexendo sem parar {i}\n", vezes=99):
            with self.assertRaises(vault.NotaMudou):
                vault.modificar_nota(self.vp, self.rel, lambda t: t + "\nnovo\n")
        self.assertNotIn("novo", self.alvo.read_text(encoding="utf-8"))
        self.assertTrue(self.alvo.read_text(encoding="utf-8").startswith("# Mexendo sem parar"))

    def test_update_note_com_hash_recusa_se_mudou(self):
        lido = vault.read_note(self.vp, self.rel)
        self.alvo.write_text(lido["content"] + "\nMudou no Obsidian.\n", encoding="utf-8")
        with self.assertRaises(vault.NotaMudou):
            vault.update_note(self.vp, self.rel, "# Nova\n", base_hash=lido["hash"])
        self.assertIn("Mudou no Obsidian.", self.alvo.read_text(encoding="utf-8"))
        atual = vault.read_note(self.vp, self.rel)
        vault.update_note(self.vp, self.rel, "# Nova\n", base_hash=atual["hash"])
        self.assertEqual(self.alvo.read_text(encoding="utf-8"), "# Nova\n")

    def test_update_note_com_base_fecha_a_janela_entre_conferir_e_gravar(self):
        base = self.alvo.read_text(encoding="utf-8")
        with corrida(self.alvo, base + "\nEditado no meio.\n"):
            with self.assertRaises(vault.NotaMudou):
                vault.update_note(self.vp, self.rel, "# Nova\n", base=base)
        self.assertIn("Editado no meio.", self.alvo.read_text(encoding="utf-8"))

    def test_status_tags_append_e_placar_do_modelo_nao_apagam_a_edicao(self):
        editado = self.alvo.read_text(encoding="utf-8") + "\nNota escrita à mão.\n"
        acao = {"type": "update_note", "path": self.rel, "status": "avaliada", "tags": ["cafe"],
                "append": "Ponto novo do Pegasus.",
                "scores": {"retorno": 8, "velocidade": 7, "esforco": 4, "recomendacao": "Seguir"}}
        with corrida(self.alvo, editado):
            r = brain.execute_actions(self.vp, [acao])
        self.assertEqual(r[0]["type"], "update_note", r)
        final = self.alvo.read_text(encoding="utf-8")
        for trecho in ("Nota escrita à mão.", "Ponto novo do Pegasus.", "status: avaliada", "cafe"):
            self.assertIn(trecho, final)

    def test_append_na_memoria_entra_por_cima_da_edicao(self):
        alvo = vault.memory_path(self.vp)
        vault.read_memory(self.vp)  # cria o padrão
        editado = alvo.read_text(encoding="utf-8") + "- Escrito à mão na memória\n"
        with corrida(alvo, editado):
            vault.update_memory(self.vp, append="Prefere café sem açúcar")
        final = alvo.read_text(encoding="utf-8")
        self.assertIn("Escrito à mão na memória", final)
        self.assertIn("Prefere café sem açúcar", final)

    def test_aplicar_biblioteca_numa_ideia_nao_apaga_a_edicao(self):
        cfg = {"obsidian_vault_path": self.vp}
        editado = self.alvo.read_text(encoding="utf-8") + "\nEdição feita enquanto o modelo pensava.\n"
        with corrida(self.alvo, editado):
            conhecimento.salvar_aplicacao(cfg, self.rel, "Análise pela ótica do livro.", [])
        final = self.alvo.read_text(encoding="utf-8")
        self.assertIn("Edição feita enquanto o modelo pensava.", final)
        self.assertIn("Análise pela ótica do livro.", final)

    def test_rota_put_devolve_409_quando_o_hash_nao_bate(self):
        from fastapi.testclient import TestClient
        import config
        import server
        cfg = {**config.load_config(), "obsidian_vault_path": self.vp}
        lido = vault.read_note(self.vp, self.rel)
        self.alvo.write_text(lido["content"] + "\nOutra coisa.\n", encoding="utf-8")
        with mock.patch.object(config, "load_config", return_value=cfg):
            c = TestClient(server.create_app(), base_url="http://127.0.0.1:4790", client=("127.0.0.1", 50000))
            r = c.put("/api/vault/note", json={"path": self.rel, "content": "# x\n", "base_hash": lido["hash"]})
            self.assertEqual(r.status_code, 409, r.text)
            self.assertEqual(r.json()["code"], "nota_mudou")
            r = c.get("/api/vault/note", params={"path": self.rel})
            self.assertEqual(r.json()["hash"], vault.hash_texto(self.alvo.read_text(encoding="utf-8")))


class TestNotasGeradas(Cofre):
    def setUp(self):
        super().setUp()
        self.gerada = Path(self.vp) / vault.CONVERSAS_FOLDER / "Conversa-abc123.md"

    def test_marca_o_hash_e_regrava_quando_ninguem_mexeu(self):
        vault.gravar_gerada(self.vp, self.gerada, "---\ntipo: conversa\n---\n# Um\n")
        primeira = self.gerada.read_text(encoding="utf-8")
        self.assertIn("pegasus_hash: ", primeira)
        self.assertFalse(vault.editada_fora(primeira))
        self.assertEqual(vault.gravar_gerada(self.vp, self.gerada, "---\ntipo: conversa\n---\n# Dois\n"), self.gerada)
        self.assertIn("# Dois", self.gerada.read_text(encoding="utf-8"))

    def test_nota_editada_no_obsidian_fica_e_a_nova_vai_para_a_copia(self):
        vault.gravar_gerada(self.vp, self.gerada, "---\ntipo: conversa\n---\n# Um\n")
        editada = self.gerada.read_text(encoding="utf-8") + "\nMeu comentário.\n"
        self.gerada.write_text(editada, encoding="utf-8")
        onde = vault.gravar_gerada(self.vp, self.gerada, "---\ntipo: conversa\n---\n# Dois\n")
        self.assertEqual(self.gerada.read_text(encoding="utf-8"), editada)
        self.assertEqual(onde.name, "Conversa-abc123 (versão do Pegasus).md")
        self.assertIn("# Dois", onde.read_text(encoding="utf-8"))
        # A cópia é do Pegasus: a próxima gravação vai para ela de novo, sem criar outra.
        self.assertEqual(vault.gravar_gerada(self.vp, self.gerada, "---\ntipo: conversa\n---\n# Três\n"), onde)

    def test_nota_antiga_sem_marca_continua_sendo_regravada(self):
        self.gerada.parent.mkdir(parents=True, exist_ok=True)
        self.gerada.write_text("---\ntipo: conversa\n---\n# Antiga\n", encoding="utf-8")
        self.assertEqual(vault.gravar_gerada(self.vp, self.gerada, "# Sem frontmatter\n"), self.gerada)
        texto = self.gerada.read_text(encoding="utf-8")
        self.assertTrue(texto.startswith("---\npegasus_hash: "))
        self.assertIn("# Sem frontmatter", texto)

    def test_corrida_na_nota_gerada_nao_sobrescreve(self):
        vault.gravar_gerada(self.vp, self.gerada, "---\ntipo: conversa\n---\n# Um\n")
        de_fora = "# Escrita pela pessoa no meio da gravação\n"
        with corrida(self.gerada, de_fora):
            onde = vault.gravar_gerada(self.vp, self.gerada, "---\ntipo: conversa\n---\n# Dois\n")
        self.assertEqual(self.gerada.read_text(encoding="utf-8"), de_fora)  # sem marca: mas ninguém apagou
        self.assertIn("# Dois", onde.read_text(encoding="utf-8"))


class TestContrato(unittest.TestCase):
    def test_orcamento_conta_chamadas_e_tempo(self):
        agora = [0.0]
        o = fluxo.Orcamento(max_chamadas=2, max_segundos=60, relogio=lambda: agora[0])
        o.gastar()
        o.gastar()
        with self.assertRaises(fluxo.OrcamentoEsgotado):
            o.gastar()
        o = fluxo.Orcamento(max_chamadas=0, max_segundos=60, relogio=lambda: agora[0])
        self.assertTrue(o.cabe_espera(30))
        agora[0] = 45
        self.assertFalse(o.cabe_espera(30))
        agora[0] = 61
        with self.assertRaises(fluxo.OrcamentoEsgotado) as e:
            o.gastar()
        self.assertIn("min", e.exception.motivo)

    def test_executar_sempre_devolve_saida(self):
        def boa(e):
            return fluxo.Saida(e.etapa, dados={"x": e.dados["x"] + 1})

        def quebra(e):
            raise RuntimeError("deu ruim")

        class SemChave(Exception):
            code = "ai_key_missing"

        def sem_chave(e):
            raise SemChave("sem modelo")
        self.assertEqual(fluxo.executar(boa, fluxo.Entrada("a", {"x": 1})).dados, {"x": 2})
        s = fluxo.executar(quebra, fluxo.Entrada("a", {}))
        self.assertEqual((s.ok, s.erro, s.codigo), (False, "deu ruim", "RuntimeError"))
        self.assertEqual(fluxo.executar(sem_chave, fluxo.Entrada("a", {})).codigo, "ai_key_missing")
        self.assertEqual(fluxo.executar(lambda e: {"solto": True}, fluxo.Entrada("a", {})).codigo, "contrato")
        self.assertEqual(fluxo.executar(boa, "não é Entrada").codigo, "contrato")
        o = fluxo.Orcamento(max_chamadas=1)
        o.gastar()
        s = fluxo.executar(lambda e: e.orcamento.gastar(), fluxo.Entrada("a", {}, orcamento=o))
        self.assertEqual(s.codigo, "orcamento")
        self.assertEqual(json.loads(json.dumps(s.para_dict()))["versao"], fluxo.VERSAO_CONTRATO)

    def test_encadear_leitura_avaliacao_registro(self):
        def leitura(e):
            return fluxo.Saida(e.etapa, dados={"texto": e.dados["arquivo"].upper()})

        def avaliacao(e):
            return fluxo.Saida(e.etapa, dados={**e.dados, "nota": len(e.dados["texto"])}, avisos=["ok"])

        def registro(e):
            return fluxo.Saida(e.etapa, dados=e.dados, gravados=["01-Inbox/x.md"])
        s = fluxo.encadear(fluxo.Entrada("ideia", {"arquivo": "abc"}),
                           [("leitura", leitura), ("avaliacao", avaliacao), ("registro", registro)])
        self.assertTrue(s.ok)
        self.assertEqual(s.dados, {"texto": "ABC", "nota": 3})
        self.assertEqual((s.gravados, s.avisos, s.etapa), (["01-Inbox/x.md"], ["ok"], "registro"))
        chamou = []
        s = fluxo.encadear(fluxo.Entrada("ideia", {"arquivo": "abc"}),
                           [("leitura", leitura), ("avaliacao", lambda e: fluxo.falha(e.etapa, "sem nota")),
                            ("registro", lambda e: chamou.append(1))])
        self.assertEqual((s.ok, s.etapa, s.erro, chamou), (False, "avaliacao", "sem nota", []))

    def test_etapa_registrar_separa_gravado_pendente_e_recusado(self):
        vp = tempfile.mkdtemp(prefix="pegasus_cofre_registro_")
        vault.ensure_vault(vp)
        rel = vault.create_note(vp, "01-Inbox", "Ideia", "Texto.")
        s = fluxo.executar(brain.etapa_registrar, fluxo.Entrada("registro", {
            "vault_path": vp, "memoria_livre": False, "acoes": [
                {"type": "create_note", "folder": "01-Inbox", "title": "Nova", "body": "Corpo."},
                {"type": "update_note", "path": rel, "body": "Reescrita total."},
                {"type": "update_memory", "append": "Gosta de café"},
                {"type": "apagar_tudo"}]}))
        self.assertTrue(s.ok)
        self.assertEqual(len(s.gravados), 1)
        self.assertTrue(s.gravados[0].startswith("01-Inbox/"))
        self.assertEqual([p["type"] for p in s.pendentes], ["pending_update", "pending_update"])
        self.assertEqual(len(s.avisos), 1)
        self.assertEqual(len(s.dados["resultados"]), 4)
        self.assertEqual(fluxo.executar(brain.etapa_registrar, fluxo.Entrada("registro", {})).codigo, "contrato")


LIVRO = """# Cuidar do cachorro

O filhote precisa de vacina nos primeiros meses.

# Dinheiro guardado

Juros compostos fazem a poupança crescer devagar.
"""


def ficha(pedido):
    if "cachorro" in pedido:
        return json.dumps({"ideia_principal": "Vacina cedo.", "conceitos": ["vacina"], "citacoes": []})
    return json.dumps({"ideia_principal": "Paciência com juros.", "conceitos": ["juros"], "citacoes": []})


class TestLerLivroRetoma(unittest.TestCase):
    def setUp(self):
        indice.set_embedder(None)
        for f in biblioteca.listar():
            biblioteca.apagar({}, f["id"])
        self.vp = Path(tempfile.mkdtemp()) / "Vault"
        self.vp.mkdir()
        self.cfg = {"obsidian_vault_path": str(self.vp), "busca_semantica": False, "biblioteca_vetores": "desligado"}
        self.f = biblioteca.adicionar(self.cfg, "Guia.md", LIVRO.encode("utf-8"), gerar_insights=False)
        self.pedidos = []

    def chamar(self, cfg_, sistema, pedido):
        self.pedidos.append(sistema)
        if sistema == biblioteca.RESUMO_SISTEMA:
            return "## Resumo\nUm guia.\n## Pontos principais\n- Vacina (cap. 1)"
        return ficha(pedido)

    def test_limite_de_chamadas_pausa_e_ler_de_novo_continua(self):
        fid = self.f["id"]
        biblioteca.rodar_leitura(self.cfg, fid, self.chamar, orcamento=fluxo.Orcamento(max_chamadas=1))
        f = biblioteca.obter(fid)
        self.assertEqual(f["leitura"], "pausada")  # Fase 2: estado explícito (antes "falhou")
        self.assertEqual(f["leitura_motivo"], "orcamento")
        self.assertEqual(f["leitura_erro"], "")
        self.assertIn("limite de 1 chamadas", f["leitura_pausa"])
        self.assertIn("continuar de onde parou", f["leitura_pausa"])
        self.assertTrue(biblioteca._arquivo_checkpoint(fid).is_file())
        self.assertEqual(self.pedidos, [biblioteca.LER_SISTEMA])
        # Segunda rodada: o capítulo 1 vem do checkpoint; só o capítulo 2 e o resumo chamam o modelo.
        self.pedidos.clear()
        biblioteca.rodar_leitura(self.cfg, fid, self.chamar)
        f = biblioteca.obter(fid)
        self.assertEqual(f["leitura"], "pronta", f.get("leitura_erro"))
        self.assertEqual(self.pedidos, [biblioteca.LER_SISTEMA, biblioteca.RESUMO_SISTEMA])
        cap1 = (self.vp / "09-Biblioteca" / "Guia" / "Guia - Cap 01 - Cuidar do cachorro.md").read_text("utf-8")
        self.assertIn("Vacina cedo.", cap1)
        self.assertFalse(biblioteca._arquivo_checkpoint(fid).exists())  # tudo lido: "Ler de novo" recomeça

    def test_limite_antes_do_resumo_guarda_os_blocos(self):
        fid = self.f["id"]
        biblioteca.rodar_leitura(self.cfg, fid, self.chamar, orcamento=fluxo.Orcamento(max_chamadas=2))
        f = biblioteca.obter(fid)
        self.assertEqual(f["leitura"], "pausada")
        self.assertIn("resumo", f["leitura_pausa"])
        self.pedidos.clear()
        biblioteca.rodar_leitura(self.cfg, fid, self.chamar)
        self.assertEqual(self.pedidos, [biblioteca.RESUMO_SISTEMA])
        self.assertEqual(biblioteca.obter(fid)["leitura"], "pronta")

    def test_bloco_que_falhou_e_tentado_de_novo(self):
        fid = self.f["id"]
        falhar = [True]

        def chamar(cfg_, sistema, pedido):
            if sistema == biblioteca.LER_SISTEMA and "Dinheiro" in pedido and falhar[0]:
                return "isto não é json"
            return self.chamar(cfg_, sistema, pedido)
        biblioteca.rodar_leitura(self.cfg, fid, chamar)
        f = biblioteca.obter(fid)
        self.assertEqual((f["leitura"], f["leitura_falhas"]), ("pronta", 1))
        self.assertTrue(biblioteca._arquivo_checkpoint(fid).is_file())
        falhar[0] = False
        self.pedidos.clear()
        biblioteca.rodar_leitura(self.cfg, fid, chamar)
        self.assertEqual(self.pedidos, [biblioteca.LER_SISTEMA, biblioteca.RESUMO_SISTEMA])
        self.assertEqual(biblioteca.obter(fid)["leitura_falhas"], 0)

    def test_livro_mudou_o_checkpoint_nao_vale(self):
        fid = self.f["id"]
        biblioteca.rodar_leitura(self.cfg, fid, self.chamar, orcamento=fluxo.Orcamento(max_chamadas=1))
        dados = json.loads(biblioteca._arquivo_checkpoint(fid).read_text(encoding="utf-8"))
        self.assertEqual(biblioteca._ler_checkpoint(fid, "outra-assinatura"), {})
        self.assertEqual(len(biblioteca._ler_checkpoint(fid, dados["assinatura"])), 1)

    def test_fila_le_um_livro_por_vez(self):
        outro = biblioteca.adicionar(self.cfg, "Outro.md", LIVRO.encode("utf-8"), gerar_insights=False)
        liberar = threading.Event()
        dentro = []

        def lento(cfg_, sistema, pedido):
            dentro.append(1)
            liberar.wait(5)
            return self.chamar(cfg_, sistema, pedido)
        with mock.patch.object(biblioteca, "_fila_leitura", threading.Semaphore(1)):
            biblioteca.ler_livro(self.cfg, self.f["id"], chamar=lento)
            for _ in range(200):
                if dentro:
                    break
                threading.Event().wait(0.01)
            biblioteca.ler_livro(self.cfg, outro["id"], chamar=lento)
            for _ in range(200):
                if "esperando" in (biblioteca.obter(outro["id"]).get("leitura_texto") or ""):
                    break
                threading.Event().wait(0.01)
            self.assertIn("esperando outro livro", biblioteca.obter(outro["id"])["leitura_texto"])
            self.assertEqual(biblioteca.obter(outro["id"])["leitura"], "lendo")  # na fila não é "parou"
            liberar.set()
            for fid in (self.f["id"], outro["id"]):
                for _ in range(300):
                    if biblioteca.obter(fid)["leitura"] == "pronta":
                        break
                    threading.Event().wait(0.02)
                self.assertEqual(biblioteca.obter(fid)["leitura"], "pronta")


if __name__ == "__main__":
    unittest.main()
