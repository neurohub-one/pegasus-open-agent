"""Biblioteca: busca pelo sentido (vetores no computador), busca mista, nota mínima e "Ler livro".
Nenhum teste chama a internet nem baixa o modelo: o modelo de embeddings é trocado por um falso."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_bib_sentido_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import biblioteca  # noqa: E402
import indice  # noqa: E402

# Cada "conceito" é uma dimensão; palavras diferentes com o mesmo sentido caem na mesma dimensão.
SENTIDOS = {
    "cachorro": 0, "cachorros": 0, "cão": 0, "cães": 0, "filhote": 0, "canino": 0, "vacina": 0, "ração": 0,
    "juros": 1, "dinheiro": 1, "poupança": 1, "investir": 1, "investimento": 1, "dívida": 1,
    "bolo": 2, "farinha": 2, "forno": 2,
    "hábito": 3, "hábitos": 3, "rotina": 3,
}


class EmbedderFalso:
    name = "falso"

    def _vetor(self, texto):
        v = [0.0] * 5
        for w in texto.lower().replace(".", " ").replace(",", " ").replace("?", " ").split():
            if w in SENTIDOS:
                v[SENTIDOS[w]] += 1.0
        v[4] = 0.05  # um fundo comum, para nenhum vetor ser zero
        return v

    def embed_docs(self, textos):
        return [self._vetor(t) for t in textos]

    def embed_query(self, texto):
        return self._vetor(texto)


LIVRO = """# Cuidar do cachorro

O filhote precisa de vacina nos primeiros meses. A ração deve ser trocada aos poucos, sem pressa.

Passear todos os dias deixa o cachorro calmo e cansado.

# Dinheiro guardado

Juros compostos fazem a poupança crescer devagar. Quem quer investir precisa de paciência e de um plano.

Daniel Kahneman descreve dois sistemas de pensamento, um rápido e outro lento.
"""


def cfg(vp, **over):
    c = {"obsidian_vault_path": str(vp), "busca_semantica": True, "biblioteca_vetores": "local",
         "groq_api_key": "", "gemini_api_key": "", "anthropic_api_key": ""}
    c.update(over)
    return c


class Base(unittest.TestCase):
    def setUp(self):
        indice.set_embedder(EmbedderFalso())
        self.addCleanup(indice.set_embedder, None)
        for f in biblioteca.listar():
            biblioteca.apagar({}, f["id"])
        self.vp = Path(tempfile.mkdtemp()) / "Vault"
        self.vp.mkdir()

    def esperar(self, fid, campo, situacao):
        for _ in range(250):
            if biblioteca.obter(fid).get(campo) == situacao:
                return biblioteca.obter(fid)
            time.sleep(0.02)
        self.fail(f"{campo} ficou em {biblioteca.obter(fid).get(campo)}: {biblioteca.obter(fid)}")


class TestBuscaPeloSentido(Base):
    def test_acha_pelo_sentido_sem_palavra_em_comum(self):
        c = cfg(self.vp)
        f = biblioteca.adicionar(c, "Guia da casa.md", LIVRO.encode("utf-8"), gerar_insights=False)
        self.assertEqual(f["vetores"], "esperando")
        f = self.esperar(f["id"], "vetores", "pronto")
        self.assertTrue((biblioteca._pasta() / f["id"] / "vetores.npy").is_file())
        # "cães" não aparece no livro, mas o sentido é o mesmo de "cachorro".
        achados = biblioteca.buscar("meus cães precisam de quê?", cfg=c)
        self.assertTrue(achados)
        self.assertIn("filhote", achados[0]["trecho"])
        self.assertEqual(achados[0]["fonte"], "Guia da casa")
        self.assertTrue(achados[0]["ref"].startswith("§"))  # sem páginas: o parágrafo
        self.assertGreaterEqual(achados[0]["similaridade"], biblioteca.SIMILARIDADE_MIN)
        bloco = biblioteca.contexto("meus cães precisam de quê?", c)
        self.assertIn('<trecho fonte="Guia da casa" pagina="§', bloco)
        self.assertIn("cite o livro e a página", bloco)

    def test_assunto_sem_relacao_fica_fora_da_conversa(self):
        c = cfg(self.vp)
        f = biblioteca.adicionar(c, "Guia da casa.md", LIVRO.encode("utf-8"), gerar_insights=False)
        self.esperar(f["id"], "vetores", "pronto")
        self.assertEqual(biblioteca.buscar("como fazer um bolo no forno", cfg=c), [])
        self.assertEqual(biblioteca.contexto("como fazer um bolo no forno", c), "")
        # Perguntar da biblioteca mostra só a lista das fontes, sem trechos.
        self.assertIn("Fontes ativas: Guia da casa", biblioteca.contexto("o que tem na minha biblioteca?", c))

    def test_palavra_exata_acha_nome_raro(self):
        c = cfg(self.vp)
        f = biblioteca.adicionar(c, "Guia da casa.md", LIVRO.encode("utf-8"), gerar_insights=False)
        self.esperar(f["id"], "vetores", "pronto")
        achados = biblioteca.buscar("o que o Kahneman fala?", cfg=c)
        self.assertTrue(achados)
        self.assertIn("Kahneman", achados[0]["trecho"])

    def test_desligado_usa_so_palavras(self):
        c = cfg(self.vp, biblioteca_vetores="desligado")
        f = biblioteca.adicionar(c, "Guia da casa.md", LIVRO.encode("utf-8"), gerar_insights=False)
        self.assertEqual(f["vetores"], "desligado")
        self.assertEqual(biblioteca.buscar("meus cães precisam de quê?", cfg=c), [])
        achados = biblioteca.buscar("vacina do filhote", cfg=c)
        self.assertIn("vacina", achados[0]["trecho"])
        self.assertIsNone(achados[0]["similaridade"])
        self.assertFalse((biblioteca._pasta() / f["id"] / "vetores.npy").exists())

    def test_modelo_que_falha_nao_derruba_a_busca(self):
        class Quebrado(EmbedderFalso):
            def embed_docs(self, textos):
                raise RuntimeError("sem internet para baixar o modelo")
        indice.set_embedder(Quebrado())
        c = cfg(self.vp)
        f = biblioteca.adicionar(c, "Guia da casa.md", LIVRO.encode("utf-8"), gerar_insights=False)
        f = self.esperar(f["id"], "vetores", "falhou")
        self.assertIn("sem internet", f["vetores_erro"])
        self.assertTrue(biblioteca.buscar("vacina do filhote", cfg=c))  # a palavra continua valendo

    def test_fonte_antiga_ganha_trechos_e_vetores(self):
        c = cfg(self.vp, biblioteca_vetores="desligado")
        f = biblioteca.adicionar(c, "Guia da casa.md", LIVRO.encode("utf-8"), gerar_insights=False)
        pasta = biblioteca._pasta() / f["id"]
        (pasta / "paginas.json").unlink()
        biblioteca._esquecer(f["id"])
        (pasta / "trechos.json").unlink(missing_ok=True)
        biblioteca._atualizar(f["id"], vetores=None, com_paginas=None)  # como era antes desta versão
        biblioteca.buscar("meus cães", cfg=cfg(self.vp))  # a primeira busca agenda os vetores
        self.esperar(f["id"], "vetores", "pronto")
        self.assertTrue((pasta / "paginas.json").is_file())
        self.assertTrue(biblioteca.buscar("meus cães precisam de quê?", cfg=cfg(self.vp)))

    def test_trechos_guardam_a_pagina_do_pdf(self):
        doc = {"com_paginas": True, "capitulos": [
            {"titulo": "Um", "paginas": [["11", "Texto curto da página onze."], ["12", "x " * 600]]}]}
        partes = biblioteca._cortar(doc)
        self.assertEqual(partes[0]["p"], "11")
        self.assertEqual(partes[-1]["p"], "12")
        self.assertEqual(biblioteca.referencia({"com_paginas": True}, "12"), "p. 12")
        self.assertEqual(biblioteca.referencia({"com_paginas": False}, "s. 3.2"), "s. 3.2")


class TestLerLivro(Base):
    def test_le_por_blocos_confere_citacoes_e_escreve_no_obsidian(self):
        pedidos = []

        def chamar(cfg_, sistema, pedido):
            pedidos.append((sistema, pedido))
            if sistema == biblioteca.RESUMO_SISTEMA:
                return "## Resumo\nUm guia de cães e de dinheiro.\n## Pontos principais\n- Vacina cedo (cap. 1)"
            if "cachorro" in pedido:
                return json.dumps({"ideia_principal": "Cuidar do filhote começa pela vacina.",
                                   "conceitos": ["vacina", "ração"],
                                   "citacoes": ["O filhote precisa de vacina nos primeiros meses.",
                                                "Cachorro feliz é cachorro bem alimentado."]})  # esta é inventada
            return "```json\n" + json.dumps({"ideia_principal": "Juros compostos pedem paciência.",
                                             "conceitos": ["juros compostos"], "citacoes": []}) + "\n```"

        c = cfg(self.vp, biblioteca_vetores="desligado")
        f = biblioteca.adicionar(c, "Guia da casa.md", LIVRO.encode("utf-8"), gerar_insights=False)
        f = biblioteca.ler_livro(c, f["id"], chamar=chamar)
        self.assertEqual(f["leitura"], "lendo")
        f = self.esperar(f["id"], "leitura", "pronta")
        self.assertEqual(f["leitura_feito"], f["leitura_total"])
        self.assertEqual(f["leitura_total"], 2)  # um bloco por capítulo
        self.assertEqual(f["leitura_avisos"], 1)  # a citação inventada saiu
        pasta = self.vp / "09-Biblioteca" / "Guia da casa"
        cap1 = (pasta / "Guia da casa - Cap 01 - Cuidar do cachorro.md").read_text(encoding="utf-8")
        self.assertIn("**Ideia principal:** Cuidar do filhote começa pela vacina.", cap1)
        self.assertIn("“O filhote precisa de vacina nos primeiros meses.” (§1)", cap1)
        self.assertNotIn("bem alimentado", cap1)
        resumo = (pasta / "Guia da casa (resumo).md").read_text(encoding="utf-8")
        self.assertIn("## Pontos principais", resumo)
        self.assertIn("[[Guia da casa - Cap 02 - Dinheiro guardado]]", resumo)
        self.assertIn("1 citação(ões) saíram", resumo)
        self.assertIn("Leitura completa: [[Guia da casa (resumo)]]", (self.vp / f["nota"]).read_text(encoding="utf-8"))
        # O resumo entra na conversa junto dos trechos, só quando o livro toca o assunto.
        bloco = biblioteca.contexto("vacina do filhote", c)
        self.assertIn('<livro titulo="Guia da casa">', bloco)
        self.assertIn("Um guia de cães", bloco)
        self.assertEqual(biblioteca.contexto("receita de bolo", c), "")
        # Apagar a fonte leva junto a pasta do livro no Obsidian.
        biblioteca.apagar(c, f["id"])
        self.assertFalse(pasta.exists())

    def test_sem_modelo_a_leitura_vira_aviso(self):
        class SemChave(Exception):
            code = "ai_key_missing"
            message = "Nenhum modelo de IA configurado."

        def chamar(cfg_, sistema, pedido):
            raise SemChave()
        c = cfg(self.vp, biblioteca_vetores="desligado")
        f = biblioteca.adicionar(c, "Guia da casa.md", LIVRO.encode("utf-8"), gerar_insights=False)
        biblioteca.ler_livro(c, f["id"], chamar=chamar)
        f = self.esperar(f["id"], "leitura", "falhou")
        self.assertIn("Nenhum modelo", f["leitura_erro"])

    def test_leitura_interrompida_aparece_como_parada(self):
        c = cfg(self.vp, biblioteca_vetores="desligado")
        f = biblioteca.adicionar(c, "Guia da casa.md", LIVRO.encode("utf-8"), gerar_insights=False)
        biblioteca._atualizar(f["id"], leitura="lendo")  # o Pegasus fechou no meio
        f = biblioteca.obter(f["id"])
        self.assertEqual(f["leitura"], "pausada")  # Fase 2: continua de onde parou, não é falha
        self.assertEqual(f["leitura_motivo"], "fechou")
        self.assertIn("Ler livro", f["leitura_pausa"])


if __name__ == "__main__":
    unittest.main()
