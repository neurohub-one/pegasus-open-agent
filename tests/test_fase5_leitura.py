"""Fase 5: tratamento de leitura (PDF, ePub, texto e link) → rascunho conferido. Sem chamadas de IA."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_f5l_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import chat_store  # noqa: E402
import conhecimento as ac  # noqa: E402
import leitura  # noqa: E402
import vault  # noqa: E402

FRASE = "Pequenos hábitos repetidos todo dia mudam quem você é ao longo dos anos."
ENCHIMENTO = ("Este parágrafo explica com calma como a rotina se forma e por que o ambiente pesa mais do que a "
              "força de vontade na hora de manter um comportamento. ") * 6


def criar_pdf(path: Path):
    import pymupdf
    doc = pymupdf.open()
    textos = ["Folha de rosto", f"Capítulo 1. {ENCHIMENTO}", f"{FRASE} {ENCHIMENTO}",
              f"Capítulo 2. Identidade. {ENCHIMENTO}", f"Mais sobre identidade. {ENCHIMENTO}"]
    for t in textos:
        page = doc.new_page()
        page.insert_textbox(pymupdf.Rect(40, 40, 560, 800), t, fontsize=10)
    doc.set_toc([[1, "Capítulo 1: Pequenos ganhos", 2], [1, "Capítulo 2: Identidade", 4]])
    doc.set_metadata({"title": "Livro de Teste", "author": "Autora Exemplo", "creationDate": "D:20180101"})
    doc.save(str(path))
    doc.close()


def criar_epub(path: Path):
    from ebooklib import epub
    livro = epub.EpubBook()
    livro.set_identifier("teste")
    livro.set_title("ePub de Teste")
    livro.add_author("Autor ePub")
    caps = []
    for i, corpo in enumerate([f"<p>{FRASE}</p><p>{ENCHIMENTO}</p>", f"<p>{ENCHIMENTO}</p><p>Fim.</p>"], 1):
        c = epub.EpubHtml(title=f"Cap {i}", file_name=f"c{i}.xhtml", lang="pt")
        c.content = f"<html><body><h1>Capítulo {i}</h1>{corpo}</body></html>"
        livro.add_item(c)
        caps.append(c)
    livro.toc = caps
    livro.spine = caps
    livro.add_item(epub.EpubNcx())
    livro.add_item(epub.EpubNav())
    epub.write_epub(str(path), livro)


def resposta_modelo(citacao=FRASE):
    def chamar(cfg, sistema, pedido):
        assert "[[pág" in pedido
        return json.dumps({"descricao": "Como hábitos pequenos se acumulam.", "conceitos": ["habito"],
                           "palavras_chave": ["rotina"], "ideias": ["Ambiente pesa mais que vontade."],
                           "sinais": ["Desiste cedo."], "perguntas": ["O que você repete sem pensar?"],
                           "limites": ["Não cobre vícios químicos."],
                           "definicoes": [
                               {"conceito": "habito", "definicao": "Repetição que molda a identidade.",
                                "citacao": citacao, "posicao": "amplia", "afastamento": ""},
                               {"conceito": "identidade", "definicao": "Quem você acredita ser.",
                                "citacao": "Frase que o autor nunca escreveu neste livro inventada.",
                                "posicao": "diverge", "afastamento": "Muda pela ação, não pela crença."}]})
    return chamar


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="pegasus_f5l_v_"))
        self.vp = str(self.tmp / "Vault")
        vault.ensure_vault(self.vp)
        self.cfg = {"obsidian_vault_path": self.vp}
        chat_store.init()


class TestLer(Base):
    def test_pdf_capitulos_pelo_sumario_e_paginas(self):
        p = self.tmp / "livro.pdf"
        criar_pdf(p)
        oid = leitura.guardar_original("Meu Livro.pdf", p.read_bytes())
        self.assertTrue(leitura.caminho_original(oid).is_file())
        self.assertNotIn(str(self.vp), str(leitura.caminho_original(oid)))  # original fora do Vault
        doc = leitura.ler_original(oid)
        self.assertEqual((doc.titulo, doc.autor, doc.ano), ("Livro de Teste", "Autora Exemplo", "2018"))
        # Folha de rosto (curta) é juntada ao capítulo 1.
        self.assertEqual([c.titulo for c in doc.capitulos], ["Capítulo 1: Pequenos ganhos", "Capítulo 2: Identidade"])
        self.assertEqual(doc.capitulos[0].intervalo, "1-3")
        self.assertEqual(leitura.achar_pagina(FRASE.upper(), doc.capitulos[0].paginas), "3")
        self.assertEqual(leitura.previa(doc)["capitulos"][1]["paginas"], "4-5")

    def test_epub_e_texto(self):
        p = self.tmp / "livro.epub"
        criar_epub(p)
        doc = leitura.ler_original(leitura.guardar_original("x.epub", p.read_bytes()))
        self.assertFalse(doc.com_paginas)
        self.assertEqual(doc.titulo, "ePub de Teste")
        self.assertTrue(leitura.achar_pagina(FRASE, doc.capitulos[0].paginas).startswith("s. 1."))
        doc = leitura.ler_texto(f"# Parte A\n\n{ENCHIMENTO}\n\n# Parte B\n\n{FRASE} {ENCHIMENTO}", "Notas")
        self.assertEqual([c.titulo for c in doc.capitulos], ["Parte A", "Parte B"])

    def test_formatos_recusados(self):
        with self.assertRaises(leitura.LeituraErro):
            leitura.guardar_original("virus.exe", b"x")
        with self.assertRaises(leitura.LeituraErro):
            leitura.guardar_original("a.pdf", b"")
        with self.assertRaises(leitura.LeituraErro):
            leitura.caminho_original("../../etc/passwd")
        with self.assertRaises(leitura.LeituraErro):
            leitura.ler_original(leitura.guardar_original("quebrado.pdf", b"%PDF-nada"))


class TestTratar(Base):
    def test_citacao_conferida_pelo_python(self):
        p = self.tmp / "livro.pdf"
        criar_pdf(p)
        doc = leitura.ler_original(leitura.guardar_original("l.pdf", p.read_bytes()))
        r = leitura.tratar(self.cfg, doc, {"tipo": "livro", "base": "mista"}, chamar=resposta_modelo())
        self.assertEqual(r["erros"], [])
        cap1 = r["fonte"]["capitulos"][0]
        defs = {d["conceito"]: d for d in cap1["definicoes"]}
        self.assertEqual(defs["habito"]["pagina"], "3")  # a página veio do Python
        self.assertEqual(defs["identidade"]["citacao"], "")  # inventada: removida
        self.assertTrue(any("citação removida" in a for a in r["avisos"]))
        self.assertEqual(cap1["paginas"], "1-3")
        self.assertEqual(r["fonte"]["titulo"], "Livro de Teste")
        # O rascunho passa pelas regras e pode ser aprovado.
        fonte = ac.aprovar(self.cfg, r["id"])["fonte"]
        self.assertEqual(ac.buscar(self.cfg, "rotina e hábito")[0]["fonte"], fonte)

    def test_modelo_falha_num_capitulo(self):
        doc = leitura.ler_texto(f"# A\n\n{ENCHIMENTO}\n\n# B\n\n{ENCHIMENTO}", "Notas")
        chamadas = []

        def chamar(cfg, s, pedido):
            chamadas.append(1)
            if len(chamadas) == 1:
                return "isso não é json"
            return resposta_modelo("")(cfg, s, pedido)
        r = leitura.tratar(self.cfg, doc, {"tipo": "anotacoes", "base": "opiniao", "autor": "Eu"}, chamar=chamar)
        self.assertTrue(any("Revise à mão" in a for a in r["avisos"]))
        self.assertTrue(r["fonte"]["capitulos"][0]["descricao"].startswith("(revise)"))
        self.assertEqual(len(r["fonte"]["capitulos"]), 2)

    def test_origem_obrigatoria_e_tarefa(self):
        doc = leitura.ler_texto(ENCHIMENTO, "Notas")
        with self.assertRaises(leitura.LeituraErro):
            leitura.iniciar(self.cfg, doc, {"tipo": "livro"})  # sem base
        tid = leitura.iniciar(self.cfg, doc, {"tipo": "anotacoes", "base": "opiniao", "autor": "Eu"},
                              chamar=resposta_modelo(""))
        for _ in range(100):
            t = leitura.tarefa(tid)
            if t["situacao"] != "rodando":
                break
            time.sleep(0.05)
        self.assertEqual(t["situacao"], "pronto")
        self.assertTrue(ac.ler_rascunho(t["rascunho"]))
        with self.assertRaises(FileNotFoundError):
            leitura.tarefa("nao-existe")

    def test_sem_modelo_forte(self):
        doc = leitura.ler_texto(ENCHIMENTO, "Notas")
        cfg = {**self.cfg, "anthropic_api_key": "", "gemini_api_key": "", "groq_api_key": "", "chat_provedor": "auto"}
        r = leitura.tratar(cfg, doc, {"tipo": "anotacoes", "base": "opiniao", "autor": "Eu"})
        self.assertTrue(any("modelo forte" in a for a in r["avisos"]))


class ErroProvedor(Exception):
    def __init__(self, code, retryable):
        super().__init__(code)
        self.code, self.retryable, self.message = code, retryable, code


class TestPaciencia(Base):
    """Cota e falhas passageiras: o tratamento espera e tenta de novo, em vez de pular o trecho."""

    def setUp(self):
        super().setUp()
        self.esperas = []
        self._dormir, self._espera = leitura._dormir, leitura._espera_cota
        leitura._dormir = self.esperas.append
        self.cota = 60.0
        leitura._espera_cota = lambda cfg: self.cota

    def tearDown(self):
        leitura._dormir, leitura._espera_cota = self._dormir, self._espera

    def doc(self):
        return leitura.ler_texto(f"# A\n\n{FRASE} {ENCHIMENTO}", "Notas")

    def falha_antes(self, erros):
        def chamar(cfg, s, pedido):
            if erros:
                raise erros.pop(0)
            return resposta_modelo("")(cfg, s, pedido)
        return chamar

    def test_instavel_e_cota_por_minuto_esperam(self):
        erros = [ErroProvedor("gemini_http_504", True), ErroProvedor("cota_esgotada", False)]
        r = leitura.tratar(self.cfg, self.doc(), {"tipo": "anotacoes", "base": "opiniao", "autor": "Eu"},
                           chamar=self.falha_antes(erros))
        self.assertEqual(self.esperas, [leitura.ESPERAS_INSTAVEL[0], 60.0])
        self.assertFalse(any("Revise à mão" in a for a in r["avisos"]))
        self.assertEqual(r["fonte"]["capitulos"][0]["descricao"], "Como hábitos pequenos se acumulam.")

    def test_pausa_longa_respeita_o_teto(self):
        self.cota = 3600.0
        erros = [ErroProvedor("cota_esgotada", False) for _ in range(5)]
        r = leitura.tratar(self.cfg, self.doc(), {"tipo": "anotacoes", "base": "opiniao", "autor": "Eu"},
                           chamar=self.falha_antes(erros))
        self.assertEqual(self.esperas, [leitura.ESPERA_COTA_MAX])
        self.assertTrue(any("Revise à mão" in a for a in r["avisos"]))

    def test_instavel_demais_vira_aviso(self):
        erros = [ErroProvedor("gemini_http_504", True) for _ in range(len(leitura.ESPERAS_INSTAVEL) + 1)]
        r = leitura.tratar(self.cfg, self.doc(), {"tipo": "anotacoes", "base": "opiniao", "autor": "Eu"},
                           chamar=self.falha_antes(erros))
        self.assertEqual(self.esperas, list(leitura.ESPERAS_INSTAVEL))
        self.assertTrue(any("Revise à mão" in a for a in r["avisos"]))

    def test_cota_do_dia_para_sem_rascunho(self):
        self.cota = None
        antes = len(ac.listar_rascunhos())
        with self.assertRaises(leitura.CotaDoDia):
            leitura.tratar(self.cfg, self.doc(), {"tipo": "anotacoes", "base": "opiniao", "autor": "Eu"},
                           chamar=self.falha_antes([ErroProvedor("cota_esgotada", False)]))
        self.assertEqual(self.esperas, [])
        self.assertEqual(len(ac.listar_rascunhos()), antes)

    def test_capitulo_enorme_dividido(self):
        import pymupdf
        p = self.tmp / "diario.pdf"
        doc = pymupdf.open()
        for _ in range(3 + 2 * leitura.PAGINAS_POR_BLOCO + 5):
            doc.new_page().insert_textbox(pymupdf.Rect(40, 40, 560, 800), ENCHIMENTO, fontsize=10)
        doc.set_toc([[1, "Apresentação", 1], [1, "O Diário", 4]])
        doc.save(str(p))
        doc.close()
        lido = leitura.ler_original(leitura.guardar_original("d.pdf", p.read_bytes()))
        titulos = [c.titulo for c in lido.capitulos]
        self.assertEqual(titulos[0], "Apresentação")
        self.assertEqual(len(titulos), 4)
        self.assertTrue(titulos[1].startswith("O Diário (parte 1, p. 4 a 23)"))
        self.assertEqual(sum(len(c.paginas) for c in lido.capitulos), 48)


class TestCotaEspera(unittest.TestCase):
    def test_espera(self):
        import cota
        cota.limpar_pausas()
        cfg = {"cota_gemini_por_minuto": "0", "cota_gemini_por_dia": "0"}
        self.assertEqual(cota.espera(cfg, ["gemini"]), 0.0)
        agora = time.time()
        cota.pausar("gemini", agora)
        self.assertEqual(cota.espera(cfg, ["gemini"], agora), cota.PAUSA_INICIAL)
        cota.limpar_pausas()


if __name__ == "__main__":
    unittest.main()
