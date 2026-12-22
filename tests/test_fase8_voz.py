"""Fase 8: voz natural local (Kokoro). Motor de mentira nos testes; o modelo real só com PEGASUS_TESTE_KOKORO."""
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import wave
from pathlib import Path

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_voz_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import config  # noqa: E402
import server  # noqa: E402
import voz  # noqa: E402
from test_providers import Patch  # noqa: E402


class FakeMotor:
    def __init__(self):
        self.pedidos = []

    def create(self, texto, voice, speed, lang):
        self.pedidos.append((texto, voice, speed, lang))
        return [0.0, 0.5, -0.5, 1.5], 24000  # 1.5 passa do limite e é cortado


def cfg(**over):
    c = config.load_config()
    c.update(over)
    return c


class TestTexto(unittest.TestCase):
    def test_tira_o_que_nao_se_le(self):
        t = voz.texto_para_falar("## Título\n\n- **Item** com [link](https://x.com) [N2]\n```py\nx=1\n```\n| a | b |\n| 1 | 2 |")
        self.assertEqual(t, "Título Item com link Trecho de código omitido.")
        self.assertEqual(len(voz.texto_para_falar("a " * 5000)), voz.MAX_CHARS)


class TestFalar(unittest.TestCase):
    def test_wav_com_a_voz_e_velocidade_escolhidas(self):
        m = FakeMotor()
        audio = voz.falar(cfg(voz_kokoro="pm_alex", voz_velocidade=1.2), "Olá, **Lucas**.", motor=m)
        self.assertEqual(m.pedidos, [("Olá, Lucas.", "pm_alex", 1.2, "pt-br")])
        with wave.open(io.BytesIO(audio)) as w:
            self.assertEqual((w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()), (1, 2, 24000, 4))
            frames = w.readframes(4)
        self.assertEqual(int.from_bytes(frames[6:8], "little", signed=True), 32767)  # cortado em 1.0
        self.assertEqual(voz._wav([0.0, 1.0], 24000)[-2:], (32767).to_bytes(2, "little", signed=True))

    def test_sem_modelo_usa_o_navegador(self):
        Patch(self)(voz, "pasta", lambda: Path(tempfile.mkdtemp()))
        self.assertEqual(voz.motor_escolhido(cfg()), "navegador")
        self.assertEqual(voz.status(cfg())["motor"], "navegador")
        with self.assertRaises(voz.VozErro) as e:
            voz.falar(cfg(), "Olá")
        self.assertEqual(e.exception.status, 409)
        with self.assertRaises(voz.VozErro):
            voz.falar(cfg(), "  **  ", motor=FakeMotor())  # nada para ler


class TestDownload(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        p = Patch(self)
        p(voz, "pasta", lambda: self.dir)
        self.conteudo = {"a.onnx": b"modelo" * 10, "b.bin": b"vozes" * 10}
        p(voz, "ARQUIVOS", {n: (f"https://exemplo.invalid/{n}", hashlib.sha256(c).hexdigest(), len(c))
                             for n, c in self.conteudo.items()})
        voz._download.update(rodando=False, baixados=0, erro=None)

    def abrir(self, url, timeout=60):
        return io.BytesIO(self.conteudo[url.rsplit("/", 1)[1]])

    def test_baixa_e_confere(self):
        estado = voz.baixar_modelo(abrir=self.abrir, em_segundo_plano=False)
        self.assertIsNone(estado["erro"])
        self.assertFalse(estado["rodando"])
        self.assertEqual(estado["baixados"], sum(len(c) for c in self.conteudo.values()))
        self.assertTrue(voz.modelo_baixado())
        self.assertEqual((self.dir / "a.onnx").read_bytes(), self.conteudo["a.onnx"])

    def test_arquivo_adulterado_e_descartado(self):
        abrir = lambda url, timeout=60: io.BytesIO(b"outra coisa" if url.endswith("b.bin") else self.conteudo["a.onnx"])  # noqa: E731
        voz.baixar_modelo(abrir=abrir, em_segundo_plano=False)
        self.assertIn("diferente do esperado", voz._download["erro"])
        self.assertFalse((self.dir / "b.bin").exists())
        self.assertFalse((self.dir / "b.bin.parcial").exists())
        self.assertFalse(voz.modelo_baixado())


class TestConfigEApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        config.ensure_env()
        cls.httpd = server.create_server(port=0)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def req(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, method=method,
                                   headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=10) as resp:
                return resp.status, resp.read(), resp.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers

    def test_configuracao_validada(self):
        self.addCleanup(config.save_config, {"voz_motor": "auto", "voz_kokoro": "pf_dora", "voz_velocidade": "1"})
        st, _, _ = self.req("POST", "/api/config", {"voz_kokoro": "pm_santa", "voz_velocidade": "1,3"})
        self.assertEqual(st, 200)
        c = config.load_config()
        self.assertEqual((c["voz_kokoro"], c["voz_velocidade"]), ("pm_santa", 1.3))
        self.assertEqual(self.req("POST", "/api/config", {"voz_kokoro": "en_bob"})[0], 400)
        self.assertEqual(self.req("POST", "/api/config", {"voz_velocidade": "9"})[0], 400)

    def test_status_e_falar(self):
        st, corpo, _ = self.req("GET", "/api/voz")
        d = json.loads(corpo)
        self.assertEqual(st, 200)
        self.assertEqual([v["id"] for v in d["vozes"]], ["pf_dora", "pm_alex", "pm_santa"])
        if d["motor"] == "navegador":
            self.assertEqual(self.req("POST", "/api/voz/falar", {"texto": "Olá"})[0], 409)
        m = FakeMotor()
        Patch(self)(voz, "_carregar", lambda: m)
        Patch(self)(voz, "motor_escolhido", lambda c: "kokoro")
        st, corpo, h = self.req("POST", "/api/voz/falar", {"texto": "Olá"})
        self.assertEqual((st, h["Content-Type"]), (200, "audio/wav"))
        self.assertTrue(corpo.startswith(b"RIFF"))


@unittest.skipUnless(os.environ.get("PEGASUS_TESTE_KOKORO"), "modelo do Kokoro não disponível neste computador")
class TestKokoroDeVerdade(unittest.TestCase):
    def test_fala_portugues(self):
        d = Path(tempfile.mkdtemp())
        for n in voz.ARQUIVOS:
            shutil.copy(Path(os.environ["PEGASUS_TESTE_KOKORO"]) / n, d / n)
        Patch(self)(voz, "pasta", lambda: d)
        Patch(self)(voz, "_motor", None)
        self.assertEqual(voz.motor_escolhido(cfg()), "kokoro")
        audio = voz.falar(cfg(), "Olá, esta é a voz do Pegasus.")
        with wave.open(io.BytesIO(audio)) as w:
            self.assertGreater(w.getnframes() / w.getframerate(), 1.0)


if __name__ == "__main__":
    unittest.main()
