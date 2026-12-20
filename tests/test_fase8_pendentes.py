"""Fase 8: pasta de pendentes (pendentes.py).

O celular deixa ideias e áudios numa pasta; o Pegasus transforma em notas do 01-Inbox e move o original
para processados/. Nada é apagado; arquivo ainda sincronizando espera; áudio sem chave Groq espera;
arquivo ruim vai para com-erro/ depois de algumas tentativas.
"""
import json
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_pendentes_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402
import groq_client  # noqa: E402
import pendentes  # noqa: E402
import vault  # noqa: E402

AGORA = datetime(2026, 12, 20, 9, 30).timestamp()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="pegasus_pend_"))
        self.vp = str(self.tmp / "Vault")
        vault.ensure_vault(self.vp)
        self.pasta = self.tmp / "OneDrive" / "Pegasus-Pendentes"
        self.pasta.mkdir(parents=True)
        estado = pendentes._estado_path()
        if estado.exists():
            estado.unlink()
        self.addCleanup(lambda: estado.exists() and estado.unlink())

    def cfg(self, **over):
        cfg = config.load_config()
        cfg.update({"obsidian_vault_path": self.vp, "groq_api_key": "", "pendentes_pasta": str(self.pasta)})
        cfg.update(over)
        return cfg

    def arquivo(self, nome, conteudo, idade_s=3600):
        p = self.pasta / nome
        p.write_bytes(conteudo if isinstance(conteudo, bytes) else conteudo.encode("utf-8"))
        t = AGORA - idade_s
        os.utime(p, (t, t))
        return p

    def notas_inbox(self):
        return sorted((Path(self.vp) / "01-Inbox").glob("*.md"))


class TestTexto(Base):
    def test_texto_vira_nota_e_original_vai_para_processados(self):
        self.arquivo("ideia.md", "# App de caronas\n\nIdeia que tive no ônibus.")
        out = pendentes.processar(self.cfg(), agora=AGORA)
        self.assertEqual(len(out["processados"]), 1)
        notas = self.notas_inbox()
        self.assertEqual(len(notas), 1)
        texto = notas[0].read_text(encoding="utf-8")
        self.assertIn("App de caronas", texto)
        self.assertIn("Ideia que tive no ônibus.", texto)
        self.assertIn("origem: celular", texto)
        self.assertIn("arquivo_original: ideia.md", texto)
        self.assertFalse((self.pasta / "ideia.md").exists())
        movidos = list((self.pasta / "processados").rglob("ideia.md"))
        self.assertEqual(len(movidos), 1, "o original é guardado, nunca apagado")

    def test_data_da_nota_e_a_do_celular(self):
        self.arquivo("velha.txt", "Lembrar do orçamento", idade_s=3 * 86400)
        pendentes.processar(self.cfg(), agora=AGORA)
        texto = self.notas_inbox()[0].read_text(encoding="utf-8")
        self.assertIn("criado_em: 2026-12-17", texto)
        self.assertIn('capturado_em: "2026-12-17T09:30"', texto)

    def test_arquivo_recente_espera_o_sincronismo(self):
        self.arquivo("chegando.md", "ainda baixando", idade_s=10)
        out = pendentes.processar(self.cfg(), agora=AGORA)
        self.assertEqual(out["processados"], [])
        self.assertEqual(out["esperando"][0]["arquivo"], "chegando.md")
        self.assertTrue((self.pasta / "chegando.md").exists())
        self.assertEqual(self.notas_inbox(), [])

    def test_ignora_outros_arquivos_e_subpastas(self):
        self.arquivo("foto.jpg", b"\xff\xd8")
        self.arquivo(".oculto.md", "x")
        (self.pasta / "sub").mkdir()
        (self.pasta / "sub" / "dentro.md").write_text("x", encoding="utf-8")
        out = pendentes.processar(self.cfg(), agora=AGORA)
        self.assertEqual(out["processados"], [])
        self.assertTrue((self.pasta / "foto.jpg").exists())

    def test_nomes_repetidos_nao_se_sobrescrevem(self):
        self.arquivo("nota.md", "primeira")
        pendentes.processar(self.cfg(), agora=AGORA)
        self.arquivo("nota.md", "segunda")
        pendentes.processar(self.cfg(), agora=AGORA)
        self.assertEqual(len(list((self.pasta / "processados").rglob("nota*.md"))), 2)
        self.assertEqual(len(self.notas_inbox()), 2)

    def test_arquivo_vazio_vai_para_com_erro_depois_de_tres_tentativas(self):
        self.arquivo("vazio.md", "   ")
        for i in range(pendentes.MAX_FALHAS):
            out = pendentes.processar(self.cfg(), agora=AGORA + i)
            self.assertEqual(out["erros"][0]["tentativas"], i + 1)
        self.assertFalse((self.pasta / "vazio.md").exists())
        self.assertEqual(len(list((self.pasta / "com-erro").rglob("vazio.md"))), 1)
        self.assertEqual(self.notas_inbox(), [])

    def test_estado_guarda_nomes_e_nunca_o_conteudo(self):
        self.arquivo("segredo.md", "conteudo muito pessoal")
        pendentes.processar(self.cfg(), agora=AGORA)
        bruto = pendentes._estado_path().read_text(encoding="utf-8")
        self.assertNotIn("conteudo muito pessoal", bruto)
        st = pendentes.status(self.cfg())
        self.assertEqual(st["recentes"][0]["arquivo"], "segredo.md")
        self.assertTrue(st["recentes"][0]["ok"])
        self.assertEqual(st["na_fila"], 0)


class TestAudio(Base):
    def test_audio_sem_chave_groq_espera(self):
        self.arquivo("gravacao.m4a", b"\0" * 2000)
        out = pendentes.processar(self.cfg(), agora=AGORA)
        self.assertEqual(out["processados"], [])
        self.assertIn("Groq", out["esperando"][0]["motivo"])
        self.assertTrue((self.pasta / "gravacao.m4a").exists())

    def test_audio_transcrito_vira_nota(self):
        self.arquivo("gravacao.m4a", b"\0" * 2000)
        chamadas = []

        def falso(cfg, dados, tipo, nome):
            chamadas.append((tipo, nome, len(dados)))
            return {"text": "Comprar um microfone melhor para o podcast."}

        with mock.patch.object(groq_client, "transcribe_audio", side_effect=falso):
            out = pendentes.processar(self.cfg(groq_api_key="gsk_teste"), agora=AGORA)
        self.assertEqual(chamadas, [("audio/mp4", "gravacao.m4a", 2000)])
        self.assertEqual(out["processados"][0]["tipo"], "audio")
        texto = self.notas_inbox()[0].read_text(encoding="utf-8")
        self.assertIn("Comprar um microfone melhor", texto)
        self.assertIn("formato: audio", texto)
        self.assertEqual(len(list((self.pasta / "processados").rglob("gravacao.m4a"))), 1)

    def test_falha_de_rede_nao_conta_como_erro(self):
        self.arquivo("gravacao.mp3", b"\0" * 2000)
        erro = groq_client.GroqError("Groq fora do ar", status=503)
        with mock.patch.object(groq_client, "transcribe_audio", side_effect=erro):
            for i in range(pendentes.MAX_FALHAS + 1):
                out = pendentes.processar(self.cfg(groq_api_key="gsk_teste"), agora=AGORA + i)
        self.assertEqual(out["erros"], [])
        self.assertTrue((self.pasta / "gravacao.mp3").exists(), "rede caída não manda o áudio para com-erro")


class TestConfig(unittest.TestCase):
    def test_desligado_por_padrao(self):
        self.assertEqual(config.DEFAULTS["pendentes_pasta"], "")
        out = pendentes.processar({**config.load_config(), "pendentes_pasta": ""})
        self.assertFalse(out["ativo"])

    def test_caminho_precisa_ser_completo_e_fora_do_cofre(self):
        with self.assertRaises(ValueError):
            config.save_config({"pendentes_pasta": "Pegasus-Pendentes"})
        cofre = config.load_config()["obsidian_vault_path"]
        with self.assertRaises(ValueError):
            config.save_config({"pendentes_pasta": os.path.join(cofre, "pendentes")})
        tmp = tempfile.mkdtemp(prefix="pegasus_pend_cfg_")
        try:
            cfg = config.save_config({"pendentes_pasta": tmp})
            self.assertEqual(cfg["pendentes_pasta"], tmp)
            self.assertEqual(config.public_config(cfg)["pendentes_pasta"], tmp)
            self.assertEqual(config.save_config({"pendentes_pasta": ""})["pendentes_pasta"], "")
        finally:
            config.save_config({"pendentes_pasta": ""})

    def test_aceita_caminho_do_windows(self):
        try:
            cfg = config.save_config({"pendentes_pasta": r"C:\Users\SEU_USUARIO\OneDrive\Pegasus-Pendentes"})
            self.assertTrue(cfg["pendentes_pasta"].startswith("C:"))
        finally:
            config.save_config({"pendentes_pasta": ""})


if __name__ == "__main__":
    unittest.main()
