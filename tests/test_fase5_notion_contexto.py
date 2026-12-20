"""Fase 5: o Pegasus lê o cofre do Notion (NOTION_VAULT_PATH) nas respostas, só leitura.

As páginas entram numa camada própria (<notion>), como fontes citáveis com caminho `notion:...`, e o cofre
do Notion nunca é alterado: nem pastas criadas, nem notas gravadas. Embeddings de mentira (sem baixar modelo).
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_notion_ctx_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import config  # noqa: E402
import contexto  # noqa: E402
import indice  # noqa: E402
import vault  # noqa: E402
from test_indice import FakeEmbedder, write  # noqa: E402


def pagina(np, rel, titulo, corpo):
    """Nota como o importador grava: frontmatter do Notion e corpo em Markdown."""
    p = Path(np) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(f"---\nnotion_id: \"abc\"\ntitulo: \"{titulo}\"\n---\n# {titulo}\n\n{corpo}\n", encoding="utf-8")
    return rel


def retrato(pasta):
    """Tudo que existe no cofre (pastas e arquivos com conteúdo), para provar que nada mudou."""
    raiz = Path(pasta)
    return sorted((str(p.relative_to(raiz)), p.read_bytes() if p.is_file() else b"") for p in raiz.rglob("*"))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="pegasus_notion_"))
        self.vp = str(self.tmp / "Vault")
        self.np = str(self.tmp / "Notion Central")
        vault.ensure_vault(self.vp)
        Path(self.np).mkdir()
        self.emb = FakeEmbedder()
        indice.set_embedder(self.emb)
        self.addCleanup(indice.set_embedder, None)

    def cfg(self, **over):
        cfg = config.load_config()
        cfg.update({"obsidian_vault_path": self.vp, "notion_vault_path": self.np, "busca_semantica": True})
        cfg.update(over)
        return cfg


class TestNotionNoContexto(Base):
    def test_pagina_do_notion_entra_e_e_citada(self):
        write(self.vp, "01-Inbox/cafe.md", "Clube do café", "Assinatura mensal de grãos.")
        pagina(self.np, "Projetos/Roteiro do curso.md", "Roteiro do curso", "Aula 1: corte de cabelo e barba.")
        ctx = contexto.montar(self.cfg(), "o que eu tenho sobre cortar cabelo?", "rapido")
        self.assertIn("<notion>", ctx.texto)
        self.assertLess(ctx.texto.index("</vault>"), ctx.texto.index("<notion>"))  # camada própria
        fonte = next(p for p in ctx.pecas if p.tipo == "notion")
        self.assertEqual(fonte.origem, "notion:Projetos/Roteiro do curso.md")
        self.assertIn(f'<fonte id="{fonte.id}" tipo="notion" caminho="notion:Projetos/Roteiro do curso.md">', ctx.texto)
        self.assertEqual(fonte.nivel, "forte")  # mesmo nível das notas: só modelos fortes
        citadas = ctx.citadas(f"Seu roteiro começa pelo corte [{fonte.id}].")
        self.assertEqual(citadas, [{"id": fonte.id, "path": "notion:Projetos/Roteiro do curso.md",
                                    "title": "Roteiro do curso", "tipo": "notion"}])
        self.assertTrue(Path(config.DATA_DIR / "indice-notion").is_dir())  # índice separado do Vault

    def test_cofre_do_notion_nao_e_alterado(self):
        pagina(self.np, "Projetos/Roteiro do curso.md", "Roteiro do curso", "Aula 1: corte de cabelo e barba.")
        pagina(self.np, "Casa/_banco.md", "Tarefas da casa", "Plantas da horta e jardim.")
        antes = retrato(self.np)
        contexto.montar(self.cfg(), "cortar cabelo", "rapido")
        indice.get_notion_index(self.cfg()).sync(force=True)
        contexto.montar(self.cfg(), "verduras do jardim", "avaliar")
        self.assertEqual(retrato(self.np), antes)
        self.assertFalse((Path(self.np) / "01-Inbox").exists())

    def test_pastas_ocultas_ficam_de_fora(self):
        pagina(self.np, ".notion/comentarios/cabelo.md", "Comentário", "corte de cabelo")
        pagina(self.np, "Projetos/Roteiro.md", "Roteiro", "corte de cabelo")
        ctx = contexto.montar(self.cfg(), "corte de cabelo", "rapido")
        origens = [p.origem for p in ctx.pecas if p.tipo == "notion"]
        self.assertEqual(origens, ["notion:Projetos/Roteiro.md"])

    def test_sem_cofre_ou_mesmo_cofre_nao_entra(self):
        pagina(self.np, "Projetos/Roteiro.md", "Roteiro", "corte de cabelo")
        for over in ({"notion_vault_path": ""}, {"notion_vault_path": self.vp},
                     {"notion_vault_path": str(self.tmp / "nao-existe")}):
            ctx = contexto.montar(self.cfg(**over), "corte de cabelo", "rapido")
            self.assertNotIn("<notion>", ctx.texto, over)
            self.assertIsNone(indice.get_notion_index(self.cfg(**over)), over)

    def test_palavra_chave_sem_busca_por_significado(self):
        pagina(self.np, "Projetos/Roteiro.md", "Roteiro da barbearia", "Aula sobre barbearia.")
        cfg = self.cfg(busca_semantica=False)
        self.assertIsNone(indice.get_notion_index(cfg))
        ctx = contexto.montar(cfg, "barbearia", "rapido")
        self.assertIn("notion:Projetos/Roteiro.md", [p.origem for p in ctx.pecas])

    def test_falha_do_modelo_nao_derruba(self):
        pagina(self.np, "Projetos/Roteiro.md", "Roteiro da barbearia", "Aula sobre barbearia.")
        self.emb.fail = True
        ctx = contexto.montar(self.cfg(), "barbearia", "rapido")
        self.assertIn("notion:Projetos/Roteiro.md", [p.origem for p in ctx.pecas])  # palavra-chave assume
        self.assertIn("indisponível", indice.status(self.cfg())["notion"]["erro"])


if __name__ == "__main__":
    unittest.main()
