"""Fase 8: a própria voz (voz_propria.py) e o servidor do XTTS (scripts/voz_propria_servidor.py).

Nada aqui baixa o XTTS: o modelo é trocado por um falso. As gravações são sintéticas (um tom com chiado leve).
"""
import importlib.util
import io
import json
import math
import os
import random
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import wave
from pathlib import Path
from unittest import mock

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_vozpropria_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import config  # noqa: E402
import voz  # noqa: E402
import voz_propria  # noqa: E402

_spec = importlib.util.spec_from_file_location("voz_propria_servidor", RAIZ / "scripts" / "voz_propria_servidor.py")
servidor_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(servidor_mod)


def gravacao(segundos=12.0, taxa=16000, amplitude=0.3, ruido=0.002, estouro=False) -> bytes:
    rnd = random.Random(1)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(taxa)
        pcm = bytearray()
        n = int(segundos * taxa)
        for i in range(n):
            fala = amplitude * math.sin(2 * math.pi * 180 * i / taxa) * (1 if (i // (taxa // 2)) % 2 == 0 else 0)
            x = fala + rnd.uniform(-ruido, ruido)
            if estouro:
                x *= 6
            pcm += int(max(-1, min(1, x)) * 32767).to_bytes(2, "little", signed=True)
        w.writeframes(bytes(pcm))
    return buf.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        for p in voz_propria.pasta().iterdir():
            if p.is_file():
                p.unlink()


class TestGravacoes(Base):
    def test_gravacao_boa(self):
        a = voz_propria.guardar("voz-01.wav", gravacao())
        self.assertTrue(a["ok"], a["problemas"])
        self.assertAlmostEqual(a["segundos"], 12.0, places=0)
        self.assertGreater(a["ruido_db"], 15)

    def test_problemas_apontados(self):
        curta = voz_propria.guardar("curta.wav", gravacao(segundos=2))
        self.assertIn("Curta demais", curta["problemas"][0])
        estourada = voz_propria.guardar("alta.wav", gravacao(estouro=True))
        self.assertTrue(any("estourou" in p for p in estourada["problemas"]))
        baixa = voz_propria.guardar("baixa.wav", gravacao(amplitude=0.003, ruido=0.0001))
        self.assertTrue(any("Volume muito baixo" in p for p in baixa["problemas"]))
        chiado = voz_propria.guardar("chiado.wav", gravacao(amplitude=0.05, ruido=0.05))
        self.assertTrue(any("ruído" in p for p in chiado["problemas"]))

    def test_prontidao_cresce_com_as_gravacoes(self):
        self.assertEqual(voz_propria.prontidao()["nivel"], "falta")
        voz_propria.guardar("voz-01.wav", gravacao(segundos=15))
        self.assertEqual(voz_propria.prontidao()["nivel"], "pouco")
        voz_propria.guardar("voz-02.wav", gravacao(segundos=18))
        p = voz_propria.prontidao()
        self.assertEqual((p["nivel"], p["gravacoes_boas"]), ("bom", 2))

    def test_m4a_sem_ffmpeg_pede_ffmpeg(self):
        with mock.patch.object(voz_propria, "_ffmpeg", return_value=None):
            voz_propria.guardar("celular.m4a", b"\0" * 100)
            a = next(x for x in voz_propria.amostras() if x["nome"] == "celular.m4a")
        self.assertFalse(a["ok"])
        self.assertIn("ffmpeg", a["problemas"][0])

    def test_nomes_e_tamanho(self):
        for ruim in ("../fora.wav", "voz.exe", "", "a/b.wav"):
            if ruim in ("../fora.wav", "a/b.wav"):
                # o caminho é cortado para o nome; continua dentro da pasta
                self.assertTrue(voz_propria.guardar(ruim, gravacao(segundos=5))["nome"].endswith(".wav"))
                continue
            with self.assertRaises(voz_propria.VozPropriaErro):
                voz_propria.guardar(ruim, b"x")
        self.assertFalse((voz_propria.pasta().parent / "fora.wav").exists())
        with self.assertRaises(voz_propria.VozPropriaErro):
            voz_propria.apagar("nao-existe.wav")

    def test_repetido_ganha_outro_nome_e_apagar(self):
        voz_propria.guardar("voz.wav", gravacao(segundos=5))
        b = voz_propria.guardar("voz.wav", gravacao(segundos=5))
        self.assertEqual(b["nome"], "voz-2.wav")
        voz_propria.apagar("voz.wav")
        self.assertEqual([a["nome"] for a in voz_propria.amostras()], ["voz-2.wav"])


class FakeTTS:
    class synthesizer:
        output_sample_rate = 24000

    def __init__(self):
        self.pedidos = []

    def tts(self, text, speaker_wav, language):
        self.pedidos.append((text, speaker_wav, language))
        return [0.0, 0.5, -0.5] * 100


class FakeXtts:
    """Imita o modelo XTTS por baixo da API: latentes calculados uma vez e inferência com eles."""
    def __init__(self):
        self.latentes, self.falas = [], []

    def get_conditioning_latents(self, audio_path):
        self.latentes.append(list(audio_path))
        return ("gpt", "falante")

    def inference(self, texto, idioma, gpt, falante, enable_text_splitting=False):
        self.falas.append((texto, idioma, gpt, falante, enable_text_splitting))
        return {"wav": [0.0, 0.25] * 50}


class FakeTTSComModelo:
    def __init__(self):
        self.synthesizer = type("S", (), {"output_sample_rate": 24000, "tts_model": FakeXtts()})()

    def tts(self, **_):  # não deve ser usado quando o modelo expõe os latentes
        raise AssertionError("usou o caminho lento")


class TestServidorDocker(Base):
    def test_nome_relativo_vale_e_sair_da_pasta_nao(self):
        voz_propria.guardar("voz-01.wav", gravacao())
        v = servidor_mod.Voz(voz_propria.pasta(), "cpu", fabrica=FakeTTSComModelo)
        self.assertEqual(len(v.amostras_validas(["voz-01.wav"])), 1)
        self.assertEqual(v.amostras_validas(["../voz-01.wav", "..\\voz-01.wav", "C:\\Users\\SEU_USUARIO\\voz-01.wav"]), [])

    def test_latentes_calculados_uma_vez(self):
        voz_propria.guardar("voz-01.wav", gravacao())
        v = servidor_mod.Voz(voz_propria.pasta(), "cpu", fabrica=FakeTTSComModelo)
        for frase in ("Oi.", "Tudo bem?"):
            with wave.open(io.BytesIO(v.falar(frase, ["voz-01.wav"]))) as w:
                self.assertEqual(w.getnframes(), 100)
        modelo = v._tts.synthesizer.tts_model
        self.assertEqual(len(modelo.latentes), 1)
        self.assertEqual([f[0] for f in modelo.falas], ["Oi.", "Tudo bem?"])
        voz_propria.guardar("voz-02.wav", gravacao())
        v.falar("De novo.", ["voz-01.wav", "voz-02.wav"])
        self.assertEqual(len(modelo.latentes), 2)  # gravações mudaram: recalcula

    def test_pegasus_manda_nome_relativo_e_status_tem_docker(self):
        voz_propria.guardar("voz-01.wav", gravacao())
        pedidos = []

        def http(endereco, dados=None, timeout=3):
            pedidos.append(json.loads(dados))
            return b"RIFF"
        voz_propria.falar({"voz_propria_url": "http://127.0.0.1:8020"}, "Oi", http=http)
        self.assertEqual(pedidos[0]["amostras"], ["voz-01.wav"])
        self.assertIn("docker compose", voz_propria.status({"voz_propria_url": "http://127.0.0.1:1"})["comando_docker"])


class TestServidor(Base):
    def setUp(self):
        super().setUp()
        self.fake = FakeTTS()
        self.voz = servidor_mod.Voz(voz_propria.pasta(), "cpu", fabrica=lambda: self.fake)
        self.srv = servidor_mod.criar_servidor(self.voz, 0)
        self.porta = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.cfg = {**config.load_config(), "voz_propria_url": f"http://127.0.0.1:{self.porta}", "voz_motor": "propria"}

    def test_saude_e_fala_de_ponta_a_ponta(self):
        self.assertEqual(voz_propria.servidor(self.cfg)["rodando"], True)
        voz_propria.guardar("voz-01.wav", gravacao())
        audio = voz_propria.falar(self.cfg, "Olá, Lucas.")
        with wave.open(io.BytesIO(audio)) as w:
            self.assertEqual((w.getframerate(), w.getnframes()), (24000, 300))
        texto, amostras, idioma = self.fake.pedidos[0]
        self.assertEqual((texto, idioma), ("Olá, Lucas.", "pt"))
        self.assertTrue(amostras[0].endswith("voz-01.wav") and Path(amostras[0]).is_absolute())

    def test_motor_propria_no_voz(self):
        self.assertEqual(voz.motor_escolhido(self.cfg), "kokoro" if voz.instalado() and voz.modelo_baixado() else "navegador")
        voz_propria.guardar("voz-01.wav", gravacao())
        self.assertEqual(voz.motor_escolhido(self.cfg), "propria")
        self.assertTrue(voz.falar(self.cfg, "**Oi** [N1]").startswith(b"RIFF"))
        self.assertEqual(self.fake.pedidos[-1][0], "Oi")

    def test_servidor_so_le_gravacoes_da_pasta(self):
        fora = Path(tempfile.mkdtemp()) / "outro.wav"
        fora.write_bytes(gravacao(segundos=5))
        self.assertEqual(self.voz.amostras_validas([str(fora)]), [])
        req = urllib.request.Request(f"http://127.0.0.1:{self.porta}/falar", method="POST",
                                     data=json.dumps({"texto": "x", "amostras": [str(fora)]}).encode(),
                                     headers={"Content-Type": "application/json"})
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(e.exception.code, 400)

    def test_servidor_desligado(self):
        cfg = {**self.cfg, "voz_propria_url": "http://127.0.0.1:1"}
        self.assertFalse(voz_propria.servidor(cfg)["rodando"])
        voz_propria.guardar("voz-01.wav", gravacao())
        with self.assertRaises(voz_propria.VozPropriaErro) as e:
            voz_propria.falar(cfg, "oi")
        self.assertIn("não está rodando", e.exception.message)


class TestConfig(unittest.TestCase):
    def test_url_so_local(self):
        try:
            self.assertEqual(config.save_config({"voz_propria_url": "http://127.0.0.1:8021/"})["voz_propria_url"],
                             "http://127.0.0.1:8021")
            with self.assertRaises(ValueError):
                config.save_config({"voz_propria_url": "http://192.168.0.2:8020"})
            self.assertEqual(config.save_config({"voz_motor": "propria"})["voz_motor"], "propria")
        finally:
            config.save_config({"voz_propria_url": "http://127.0.0.1:8020", "voz_motor": "auto"})


if __name__ == "__main__":
    unittest.main()
