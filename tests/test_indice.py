"""Fase 1, PR 3: índice das notas, busca por significado, montador de contexto, fontes citadas e a
regra de privacidade aplicada no cliente de IA. Embeddings de mentira (sem baixar modelo)."""
import json
import math
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_idx_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import brain  # noqa: E402
import chat_store  # noqa: E402
import config  # noqa: E402
import contexto  # noqa: E402
import indice  # noqa: E402
import providers  # noqa: E402
import vault  # noqa: E402
from providers.base import ProviderError  # noqa: E402
from test_providers import GEMINI_KEY, GROQ_KEY, FakeGroq, Patch  # noqa: E402

# Cada "conceito" é uma dimensão: palavras diferentes do mesmo conceito ficam próximas, como num
# modelo de verdade. Assim dá para testar achar uma nota sem nenhuma palavra em comum com a pergunta.
CONCEITOS = [
    {"cafe", "cafeteria", "graos", "espresso", "torra"},
    {"barbearia", "cabelo", "barba", "corte", "cortar"},
    {"assinatura", "mensal", "recorrencia", "clube"},
    {"horta", "plantas", "jardim", "verduras"},
]


class FakeEmbedder:
    name = "fake-conceitos"

    def __init__(self):
        self.docs = 0
        self.fail = False

    def _vec(self, text):
        words = set(re.findall(r"[a-z]+", vault.normalize_text(text)))
        v = [float(len(words & c)) for c in CONCEITOS] + [0.05]
        n = math.sqrt(sum(x * x for x in v))
        return [x / n for x in v]

    def embed_docs(self, texts):
        if self.fail:
            raise RuntimeError("modelo indisponível")
        self.docs += len(texts)
        return [self._vec(t) for t in texts]

    def embed_query(self, text):
        if self.fail:
            raise RuntimeError("modelo indisponível")
        return self._vec(text)


def write(vp, rel, title, body):
    p = Path(vp) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(f"---\ntipo: inbox\ntitulo: \"{title}\"\n---\n# {title}\n\n{body}\n", encoding="utf-8")
    return rel


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="pegasus_idx_vault_"))
        self.vp = str(self.tmp / "Vault")
        vault.ensure_vault(self.vp)
        self.emb = FakeEmbedder()
        self.index = indice.NoteIndex(self.vp, self.tmp / "indice", self.emb)

    def cfg(self, **over):
        cfg = config.load_config()
        cfg.update({"obsidian_vault_path": self.vp, "busca_semantica": True, "groq_api_key": "",
                    "anthropic_api_key": "", "gemini_api_key": "", "chat_provedor": "auto",
                    "groq_reserva_conversa": False})
        cfg.update(over)
        return cfg


class TestIndice(Base):
    def test_trechos_por_secao(self):
        meta = {"path": "01-Inbox/a.md", "title": "Café", "body": "# Café\n\nintro\n\n## Resumo\nr1\n\n## Riscos\nr2"}
        chunks = indice.chunk_note(meta)
        self.assertEqual([c["heading"] for c in chunks], ["Café", "Resumo", "Riscos"][-len(chunks):])
        self.assertTrue(all(c["id"].startswith("01-Inbox/a.md#") for c in chunks))
        self.assertIn("Café — Resumo", chunks[-2]["embed_text"])

    def test_sincronizacao_incremental(self):
        write(self.vp, "01-Inbox/cafe.md", "Clube do café", "Grãos especiais com torra fresca.")
        write(self.vp, "01-Inbox/barba.md", "Barbearia", "Agenda de corte de cabelo.")
        self.assertEqual(self.index.sync(), {"changed": 2, "removed": 0})
        self.assertEqual(self.index.sync(force=True), {"changed": 0, "removed": 0})  # nada mudou
        before = self.emb.docs
        write(self.vp, "01-Inbox/cafe.md", "Clube do café", "Agora com espresso.")
        self.assertEqual(self.index.sync()["changed"], 1)
        self.assertGreater(self.emb.docs, before)
        (Path(self.vp) / "01-Inbox/barba.md").unlink()
        self.assertEqual(self.index.sync()["removed"], 1)
        stats = self.index.stats()
        self.assertEqual((stats["notas"], stats["modelo"]), (1, "fake-conceitos"))
        # Índice reaberto do disco (novo processo) não reprocessa o que já estava lá.
        again = indice.NoteIndex(self.vp, self.tmp / "indice", self.emb)
        self.assertEqual(again.sync(), {"changed": 0, "removed": 0})
        self.assertEqual(again.search("torra")[0]["path"], "01-Inbox/cafe.md")

    def test_busca_por_significado(self):
        write(self.vp, "01-Inbox/barba.md", "Agenda online", "Sistema para barbearia marcar horários.")
        write(self.vp, "02-Ideias-Avaliadas/horta.md", "Horta", "Verduras plantadas no jardim.")
        hits = self.index.search("onde cortar o cabelo")
        self.assertEqual(hits[0]["path"], "01-Inbox/barba.md")
        self.assertTrue(all(h["path"] != "02-Ideias-Avaliadas/horta.md" for h in hits))  # abaixo do mínimo
        # A busca por palavra-chave antiga não acharia: nenhuma palavra em comum.
        self.assertEqual(vault.relevant_notes(self.vp, "onde cortar o cabelo"), [])

    def test_troca_de_modelo_reconstroi(self):
        write(self.vp, "01-Inbox/cafe.md", "Café", "Grãos.")
        self.index.sync()
        other = FakeEmbedder()
        other.name = "outro-modelo"
        idx = indice.NoteIndex(self.vp, self.tmp / "indice", other)
        self.assertEqual(idx.sync()["changed"], 1)

    def test_falha_do_modelo_cai_na_palavra_chave(self):
        write(self.vp, "01-Inbox/cafe.md", "Clube do café", "Grãos especiais.")
        indice.set_embedder(self.emb)
        self.addCleanup(indice.set_embedder, None)
        self.emb.fail = True
        cfg = self.cfg()
        self.assertEqual(indice.search(cfg, "café"), [])
        self.assertIn("indisponível", indice.status(cfg)["erro"])
        ctx = contexto.montar(cfg, "me fala do clube do café", "rapido")
        self.assertIn("01-Inbox/cafe.md", ctx.included)  # palavra-chave assumiu
        self.assertFalse(ctx.semantica)


class TestIndiceOcupado(Base):
    def test_busca_nao_espera_o_indice_ocupado(self):
        import threading, time
        pronto, soltar = threading.Event(), threading.Event()

        def segura():
            with self.index._lock:
                pronto.set()
                soltar.wait(5)

        t = threading.Thread(target=segura)
        t.start()
        pronto.wait(2)
        antes = time.monotonic()
        try:
            self.assertEqual(self.index.search("qualquer coisa"), [])
            self.assertTrue(self.index.stats().get("ocupado"))
        finally:
            soltar.set()
            t.join()
        self.assertLess(time.monotonic() - antes, 3)


class TestContextoEFontes(Base):
    def setUp(self):
        super().setUp()
        indice.set_embedder(self.emb)
        self.addCleanup(indice.set_embedder, None)
        chat_store.init()

    def test_etiquetas_e_citacoes(self):
        write(self.vp, "01-Inbox/barba.md", "Agenda online", "Sistema para barbearia marcar horários.")
        write(self.vp, "01-Inbox/cafe.md", "Clube do café", "Assinatura mensal de grãos.")
        ctx = contexto.montar(self.cfg(), "ideia de corte de cabelo", "rapido", ["01-Inbox/cafe.md"])
        self.assertTrue(ctx.semantica)
        self.assertEqual(ctx.included[:2], ["01-Inbox/cafe.md", "01-Inbox/barba.md"])
        self.assertIn('<fonte id="N1" tipo="nota" caminho="01-Inbox/cafe.md">', ctx.texto)
        self.assertIn('<fonte id="N2" tipo="nota" caminho="01-Inbox/barba.md">', ctx.texto)
        self.assertLess(ctx.texto.index("<memoria>"), ctx.texto.index("<vault>"))  # camadas separadas
        self.assertEqual(ctx.nivel, "forte")
        cited = ctx.citadas("A agenda [N2] combina com o clube [N1] e de novo [N2]; [N9] não existe.")
        self.assertEqual([c["path"] for c in cited], ["01-Inbox/barba.md", "01-Inbox/cafe.md"])

    def test_resposta_guarda_fontes_citadas(self):
        write(self.vp, "01-Inbox/barba.md", "Agenda online", "Sistema para barbearia marcar horários.")
        fake = FakeGroq(self, [{"content": "Você anotou uma agenda para barbearia [N1]. Minha leitura: vale testar."}])
        out = brain.handle_chat(self.cfg(groq_api_key=GROQ_KEY), {"message": "o que eu tenho sobre cortar cabelo?"})
        self.assertEqual([s["path"] for s in out["sources"]], ["01-Inbox/barba.md"])
        saved = chat_store.get_messages(out["chat_id"])[-1]
        self.assertEqual(saved["meta"]["sources"][0]["id"], "N1")
        self.assertTrue(saved["meta"]["semantica"])
        system = fake.sent[0]["messages"][0]["content"]
        self.assertIn("cite a etiqueta entre colchetes", system)
        self.assertIn('caminho="01-Inbox/barba.md"', system)


class TestPrivacidade(unittest.TestCase):
    def cfg(self, **over):
        cfg = config.load_config()
        cfg.update({"groq_api_key": GROQ_KEY, "anthropic_api_key": "", "gemini_api_key": "",
                    "chat_provedor": "auto", "groq_reserva_conversa": False,
                    "modelos_reserva": "privados", "opencode_cli_path": "", "local_ia_url": "desligado", "nvidia_api_key": ""})
        cfg.update(over)
        return cfg

    def test_niveis_por_provedor(self):
        p = providers.pode_receber
        so_groq = self.cfg()
        self.assertTrue(p(so_groq, "groq", "forte"))        # sem modelo forte, o Groq é o motor (como antes)
        self.assertFalse(p(so_groq, "groq", "perfil"))      # perfil nunca vai para modelo gratuito
        com_gemini = self.cfg(gemini_api_key=GEMINI_KEY)
        self.assertFalse(p(com_gemini, "groq", "forte"))    # com modelo forte, notas não vão ao Groq
        self.assertTrue(p(com_gemini, "groq", "publico"))
        self.assertTrue(p(com_gemini, "gemini", "perfil"))
        self.assertTrue(p(self.cfg(gemini_api_key=GEMINI_KEY, groq_reserva_conversa=True), "groq", "forte"))
        for name in ("claude", "gemini", "groq"):
            self.assertFalse(p(com_gemini, name, "local"))  # nunca sai do computador
            self.assertFalse(p(com_gemini, name, "qualquer-coisa"))  # nível desconhecido sobe para local

    def test_cliente_recusa(self):
        p = Patch(self)
        from providers import groq
        p(groq, "chat", lambda cfg, **kw: self.fail("não podia chamar o Groq"))
        msgs = [{"role": "user", "content": "x"}]
        with self.assertRaises(ProviderError) as cm:
            providers.chat(self.cfg(), system="s", messages=msgs, nivel="perfil")
        self.assertEqual(cm.exception.code, "privacidade_recusada")
        # Mesmo forçando a cadeia, notas (nível forte) não vão ao Groq quando há modelo forte.
        with self.assertRaises(ProviderError):
            providers.chat(self.cfg(gemini_api_key=GEMINI_KEY), system="s", messages=msgs, chain=["groq"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
