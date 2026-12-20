"""Fase 5: importador do Notion para o Obsidian. Sem rede: cliente falso."""
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_ntn_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import notion_sync as ns  # noqa: E402

TOKEN = "ntn_ABCDEFGH12345678SECRET"
ID_A = "aaaaaaaa-0000-0000-0000-000000000001"
ID_B = "bbbbbbbb-0000-0000-0000-000000000002"
ID_DB = "dddddddd-0000-0000-0000-000000000003"
ID_ROW = "cccccccc-0000-0000-0000-000000000004"


def rt(txt, **an):
    return {"type": "text", "plain_text": txt, "text": {"content": txt}, "annotations": an, "href": None}


def pagina(pid, titulo, pai, editado="2026-12-01T00:00:00.000Z", props=None):
    p = {"title": {"type": "title", "title": [rt(titulo)]}}
    p.update(props or {})
    return {"object": "page", "id": pid, "url": f"https://notion.so/{pid}", "parent": pai, "properties": p,
            "created_time": "2026-01-01T00:00:00.000Z", "last_edited_time": editado}


class Falso:
    def __init__(self):
        self.objetos = [
            pagina(ID_A, "Estudos", {"type": "workspace", "workspace": True}),
            pagina(ID_B, "Direito/Constitucional: *teste*", {"type": "page_id", "page_id": ID_A}),
            {"object": "database", "id": ID_DB, "title": [rt("Tarefas")], "url": "u",
             "parent": {"type": "workspace", "workspace": True}, "properties": {"Status": {"type": "select"}},
             "created_time": "", "last_edited_time": ""},
            pagina(ID_ROW, "Ler capítulo 1", {"type": "database_id", "database_id": ID_DB}, props={
                "Status": {"type": "select", "select": {"name": "Fazendo"}},
                "Tags": {"type": "multi_select", "multi_select": [{"name": "a"}, {"name": "b"}]},
                "Feito": {"type": "checkbox", "checkbox": False}}),
        ]
        self.blocos = {
            ID_A: [
                {"id": "b1", "type": "heading_1", "heading_1": {"rich_text": [rt("Plano")]}, "has_children": False},
                {"id": "b2", "type": "paragraph", "has_children": False,
                 "paragraph": {"rich_text": [rt("Veja "), {"type": "mention", "plain_text": "x",
                               "mention": {"type": "page", "page": {"id": ID_B}}, "annotations": {}}]}},
                {"id": "b3", "type": "image", "has_children": False,
                 "image": {"type": "file", "file": {"url": "https://s3/img.png?sig=1"}, "caption": []}},
                {"id": "b4", "type": "numbered_list_item", "has_children": True,
                 "numbered_list_item": {"rich_text": [rt("um", bold=True)]}},
                {"id": "b5", "type": "numbered_list_item", "has_children": False,
                 "numbered_list_item": {"rich_text": [rt("dois")]}},
                {"id": "b6", "type": "table", "has_children": True,
                 "table": {"has_column_header": True, "table_width": 2}},
            ],
            "b4": [{"id": "b4a", "type": "bulleted_list_item", "has_children": False,
                    "bulleted_list_item": {"rich_text": [rt("filho")]}}],
            "b6": [{"id": "r1", "type": "table_row", "table_row": {"cells": [[rt("A")], [rt("B")]]}},
                   {"id": "r2", "type": "table_row", "table_row": {"cells": [[rt("1")], [rt("2")]]}}],
            ID_B: [{"id": "c1", "type": "paragraph", "has_children": False,
                    "paragraph": {"rich_text": [rt("conteúdo B")]}}],
            ID_ROW: [],
        }
        self.coment = {ID_A: [{"id": "k1", "discussion_id": "d1", "created_time": "2026-02-02T00:00:00Z",
                               "created_by": {"id": "u1"}, "rich_text": [rt("revisar isto")]}],
                       "b2": [{"id": "k2", "discussion_id": "d2", "created_time": "2026-02-03T00:00:00Z",
                               "created_by": {"id": "u1"}, "rich_text": [rt("link bom")]}]}
        self.falhas_download = 0
        self.baixados = []

    def buscar(self):
        return iter(self.objetos)

    def filhos(self, i):
        return iter(self.blocos.get(i, []))

    def bloco(self, i):
        return {"id": i, "type": "image", "image": {"type": "file", "file": {"url": "https://s3/img.png?sig=2"}}}

    def comentarios(self, i):
        return iter(self.coment.get(i, []))

    def usuario(self, i):
        return {"name": "Lucas"}

    def baixar(self, url):
        self.baixados.append(url)
        if self.falhas_download > 0:
            self.falhas_download -= 1
            raise ns.NotionErro("403 link vencido")
        return b"PNG"


class TextoRico(unittest.TestCase):
    def test_estilos_e_link(self):
        t = ns.rich_text_md([rt("oi ", bold=True), rt("mundo", italic=True, code=True)])
        self.assertEqual(t, "**oi** *`mundo`*")

    def test_nome_seguro(self):
        self.assertNotIn("/", ns.nome_seguro("a/b:c*d"))
        self.assertEqual(ns.nome_seguro("   "), "Sem título")

    def test_propriedades(self):
        self.assertEqual(ns.propriedade_valor({"type": "select", "select": {"name": "X"}}), "X")
        self.assertEqual(ns.propriedade_valor({"type": "date", "date": {"start": "2026-01-01", "end": None}}),
                         "2026-01-01")
        self.assertEqual(ns.propriedade_valor({"type": "formula", "formula": {"type": "number", "number": 3}}), 3)


class Sincronizacao(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cofre = Path(self.tmp.name) / "Notion Central"
        self.cli = Falso()

    def tearDown(self):
        self.tmp.cleanup()

    def sync(self, **kw):
        return ns.Sincronizador(self.cli, self.cofre, aviso=lambda *a: None, **kw)

    def test_estrutura_e_conteudo(self):
        r = self.sync().rodar()
        self.assertEqual(r["paginas"], 3)
        a = (self.cofre / "Estudos.md").read_text(encoding="utf-8")
        self.assertIn('notion_id: "%s"' % ID_A, a)
        self.assertIn("# Plano", a)
        self.assertIn("**um**", a)
        self.assertIn("    - filho", a)
        self.assertIn("2. dois", a)
        self.assertIn("| A | B |", a)
        self.assertIn("[[Estudos/Direito Constitucional teste|Direito/Constitucional: *teste*]]".replace(
            "Direito Constitucional teste", ns.nome_seguro("Direito/Constitucional: *teste*")), a)
        self.assertTrue((self.cofre / "Estudos" / (ns.nome_seguro("Direito/Constitucional: *teste*") + ".md")).exists())
        linha = (self.cofre / "Tarefas" / "Ler capítulo 1.md").read_text(encoding="utf-8")
        self.assertIn('p_Status: "Fazendo"', linha)
        self.assertIn('p_Tags: ["a", "b"]', linha)
        self.assertTrue((self.cofre / "Tarefas" / "_banco.md").exists())
        self.assertIn("[[Tarefas/Ler capítulo 1|", (self.cofre / "Tarefas" / "_banco.md").read_text(encoding="utf-8"))

    def test_imagem_baixada(self):
        self.sync().rodar()
        a = (self.cofre / "Estudos.md").read_text(encoding="utf-8")
        self.assertIn("![[Anexos/aaaaaaaa/", a)
        arqs = list((self.cofre / "Anexos" / "aaaaaaaa").iterdir())
        self.assertEqual(arqs[0].read_bytes(), b"PNG")

    def test_link_vencido_pega_novo(self):
        self.cli.falhas_download = 1
        r = self.sync().rodar()
        self.assertEqual(r["anexos_pendentes"], 0)
        self.assertEqual(self.cli.baixados[-1], "https://s3/img.png?sig=2")

    def test_falha_vira_pendencia(self):
        self.cli.falhas_download = 99
        r = self.sync().rodar()
        self.assertEqual(r["anexos_pendentes"], 1)
        self.assertIn("Anexo pendente", (self.cofre / "Estudos.md").read_text(encoding="utf-8"))
        pend = json.loads((self.cofre / ".notion" / "pendencias.json").read_text(encoding="utf-8"))
        self.assertEqual(len(pend), 1)

    def test_comentarios_resolvidos_ficam(self):
        self.sync().rodar()
        a = (self.cofre / "Estudos.md").read_text(encoding="utf-8")
        self.assertIn("revisar isto", a)
        self.assertIn("link bom", a)
        self.cli.coment = {}  # no Notion foram resolvidos: a API não devolve mais
        self.sync(tudo=True).rodar()
        a = (self.cofre / "Estudos.md").read_text(encoding="utf-8")
        self.assertIn("revisar isto", a)
        self.assertIn("resolvido ou removido", a)

    def test_atualizacao_so_do_que_mudou(self):
        self.sync().rodar()
        r = self.sync().rodar()
        self.assertEqual((r["paginas"], r["puladas"]), (0, 3))
        self.cli.objetos[1]["last_edited_time"] = "2026-12-10T00:00:00.000Z"
        r = self.sync().rodar()
        self.assertEqual(r["paginas"], 1)

    def test_simular_nao_grava(self):
        r = self.sync(simular=True).rodar()
        self.assertEqual(r["paginas"], 3)
        self.assertFalse(self.cofre.exists())

    def test_recusa_cofre_das_ideias(self):
        with self.assertRaises(ns.NotionErro):
            ns.Sincronizador(self.cli, self.cofre, str(self.cofre))

    def test_nada_visivel_avisa(self):
        self.cli.objetos = []
        avisos = []
        ns.Sincronizador(self.cli, self.cofre, aviso=avisos.append).rodar()
        self.assertTrue(any("Acesso" in a for a in avisos))


ID_C = "eeeeeeee-0000-0000-0000-000000000005"
ID_DB2 = "ffffffff-0000-0000-0000-000000000006"
ID_ROW2 = "99999999-0000-0000-0000-000000000007"


class FiltroEProgresso(unittest.TestCase):
    """--so, --pular, --contar e o progresso também no --simular."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cofre = Path(self.tmp.name) / "Notion Central"
        self.cli = Falso()
        # Uma segunda área no topo, com um banco dentro de uma coluna (pai = bloco) e uma linha nele.
        self.cli.objetos += [
            pagina(ID_C, "Arquivo Antigo", {"type": "workspace", "workspace": True}),
            {"object": "database", "id": ID_DB2, "title": [rt("Livros")], "url": "u",
             "parent": {"type": "block_id", "block_id": "col1"}, "properties": {}, "created_time": "",
             "last_edited_time": ""},
            pagina(ID_ROW2, "Um livro", {"type": "database_id", "database_id": ID_DB2}),
        ]
        self.pais_bloco = {"col1": {"type": "block_id", "block_id": "lista1"},
                           "lista1": {"type": "page_id", "page_id": ID_C}}
        self.cli.bloco = lambda i: {"id": i, "type": "column", "parent": self.pais_bloco.get(i, {})}
        self.avisos = []

    def tearDown(self):
        self.tmp.cleanup()

    def sync(self, **kw):
        return ns.Sincronizador(self.cli, self.cofre, aviso=self.avisos.append, **kw)

    def titulos_gravados(self):
        return sorted(p.stem for p in self.cofre.rglob("*.md") if p.stem != "_banco")

    def test_so_traz_so_a_area_e_tudo_dentro_dela(self):
        r = self.sync(so=["estudos"]).rodar()
        self.assertEqual(r["paginas"], 2)
        self.assertEqual(self.titulos_gravados(), sorted([ns.nome_seguro("Direito/Constitucional: *teste*"),
                                                          "Estudos"]))

    def test_so_pelo_link_e_banco_dentro_de_coluna(self):
        link = "https://www.notion.so/Arquivo-Antigo-" + ID_C.replace("-", "") + "?pvs=4"
        r = self.sync(so=[link]).rodar()
        self.assertEqual((r["paginas"], r["bancos"]), (2, 1))
        self.assertIn("Um livro", self.titulos_gravados())
        # o banco dentro da coluna fica na pasta da página, não em Soltas
        self.assertTrue((self.cofre / "Arquivo Antigo" / "Livros" / "Um livro.md").exists())

    def test_pular_deixa_a_area_de_fora(self):
        r = self.sync(pular=["Arquivo Antigo"]).rodar()
        self.assertEqual(r["paginas"], 3)
        self.assertNotIn("Um livro", self.titulos_gravados())

    def test_termo_sem_resultado_avisa(self):
        r = self.sync(so=["Não existe"]).rodar()
        self.assertEqual(r["paginas"], 0)
        self.assertTrue(any("Não existe" in a for a in self.avisos))

    def test_contar_nao_le_paginas_nem_grava(self):
        lidas = []
        filhos = self.cli.filhos
        self.cli.filhos = lambda i: (lidas.append(i), filhos(i))[1]
        r = self.sync(contar=True).rodar()
        self.assertEqual(lidas, [])
        self.assertFalse(self.cofre.exists())
        self.assertEqual(r["itens"], 7)
        self.assertEqual(r["areas"]["Arquivo Antigo"], {"paginas": 2, "bancos": 1})
        self.assertEqual(r["areas"]["Estudos"], {"paginas": 2, "bancos": 0})

    def test_simular_mostra_progresso(self):
        for n in range(12):
            pid = f"12345678-0000-0000-0000-{n:012d}"
            self.cli.objetos.append(pagina(pid, f"Nota {n}", {"type": "page_id", "page_id": ID_A}))
        self.cli.pedidos = 0
        self.sync(simular=True).rodar()
        prog = [a for a in self.avisos if "páginas lidas (simulação)" in a]
        self.assertTrue(prog, self.avisos)
        self.assertIn("pedidos", prog[0])
        self.assertFalse(self.cofre.exists())

    def test_bloco_pai_consultado_uma_vez(self):
        chamados = []
        orig = self.cli.bloco
        self.cli.bloco = lambda i: (chamados.append(i), orig(i))[1]
        self.sync(simular=True, comentarios_blocos=False, so=["Arquivo Antigo"]).rodar()
        self.assertEqual(sorted(chamados), ["col1", "lista1"])


class ClienteHttp(unittest.TestCase):
    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def test_espera_no_429_e_continua(self):
        chamadas, dormiu = [], []

        def abrir(req, timeout=0):
            chamadas.append(req.full_url)
            if len(chamadas) == 1:
                raise urllib.error.HTTPError(req.full_url, 429, "x", {"Retry-After": "3"}, None)
            return self.Resp(b'{"results": [{"id": "1"}], "has_more": false}')

        c = ns.Cliente(TOKEN, pausa=0, dormir=dormiu.append, abrir=abrir)
        self.assertEqual(list(c.filhos("x")), [{"id": "1"}])
        self.assertIn(3.0, dormiu)

    def test_erro_nao_vaza_chave(self):
        def abrir(req, timeout=0):
            raise urllib.error.URLError("falha com " + TOKEN)

        c = ns.Cliente(TOKEN, pausa=0, dormir=lambda s: None, abrir=abrir)
        with self.assertRaises(ns.NotionErro) as e:
            c.bloco("x")
        self.assertNotIn(TOKEN, str(e.exception))

    def test_paginacao(self):
        paginas = [b'{"results":[{"id":"1"}],"has_more":true,"next_cursor":"c2"}',
                   b'{"results":[{"id":"2"}],"has_more":false}']
        urls = []

        def abrir(req, timeout=0):
            urls.append(req.full_url)
            return self.Resp(paginas[len(urls) - 1])

        c = ns.Cliente(TOKEN, pausa=0, dormir=lambda s: None, abrir=abrir)
        self.assertEqual([x["id"] for x in c.filhos("x")], ["1", "2"])
        self.assertIn("start_cursor=c2", urls[1])


if __name__ == "__main__":
    unittest.main()
