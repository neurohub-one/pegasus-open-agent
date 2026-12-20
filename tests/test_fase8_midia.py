"""Fase 8: imagem e vídeo nos dois modos (midia.py), com aviso de placa de vídeo.

Nada aqui chama o Google nem um ComfyUI de verdade: os dois são trocados por falsos.
"""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_midia_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402
import custos  # noqa: E402
import midia  # noqa: E402
import server  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 64
FLUXO = json.dumps({"3": {"class_type": "KSampler", "inputs": {"seed": "{{SEED}}"}},
                    "6": {"class_type": "CLIPTextEncode", "inputs": {"text": "{{PROMPT}}"}}})


def _limpar():
    for p in midia.pasta().iterdir():
        p.unlink()


class TestPlaca(unittest.TestCase):
    def test_sem_placa(self):
        a = midia.avaliar_placa(None)
        self.assertFalse(a["encontrada"])
        self.assertIn("modo pago", a["video"])

    def test_faixas_de_memoria(self):
        self.assertEqual(midia.avaliar_placa("GeForce GTX 1650, 4096")["nivel"], "fraca")
        media = midia.avaliar_placa("GeForce RTX 3060 Laptop GPU, 6144")
        self.assertEqual(media["nivel"], "media")
        self.assertIn("LTX", media["video"])
        self.assertEqual(midia.avaliar_placa("GeForce RTX 4070, 12282")["nivel"], "boa")
        forte = midia.avaliar_placa("Intel(R) UHD, 1024\nGeForce RTX 4090, 24564")
        self.assertEqual((forte["nivel"], forte["nome"], forte["vram_gb"]), ("forte", "GeForce RTX 4090", 24.0))

    def test_linha_estranha_nao_quebra(self):
        self.assertFalse(midia.avaliar_placa("[N/A], [N/A]\n")["encontrada"])


class TestValidar(unittest.TestCase):
    def setUp(self):
        self.cfg = {**config.load_config(), "gemini_api_key": "chave-teste", "limite_mensal_usd": 0}

    def test_pago_precisa_confirmar(self):
        with self.assertRaises(midia.MidiaErro) as c:
            midia.iniciar(self.cfg, "imagem", "pago", "um gato", "1:1", confirmar=False)
        self.assertEqual(c.exception.status, 409)

    def test_limite_mensal_bloqueia_o_pago(self):
        with mock.patch.object(custos, "bloqueia_pagos", return_value=True):
            with self.assertRaises(midia.MidiaErro) as c:
                midia.iniciar(self.cfg, "imagem", "pago", "um gato", "1:1", confirmar=True)
        self.assertEqual(c.exception.status, 402)

    def test_entradas_ruins(self):
        for args in (("audio", "pago", "x", "1:1"), ("imagem", "nuvem", "x", "1:1"), ("imagem", "local", " ", "1:1"),
                     ("video", "local", "x", "1:1"), ("imagem", "local", "x" * 2001, "1:1")):
            with self.assertRaises(midia.MidiaErro):
                midia.iniciar(self.cfg, *args, confirmar=True)

    def test_comfy_so_neste_pc(self):
        self.assertEqual(midia.validar_comfy_url("http://127.0.0.1:8188/"), "http://127.0.0.1:8188")
        for ruim in ("http://192.168.0.10:8188", "https://127.0.0.1:8188", "http://exemplo.com", "http://127.0.0.1:8188/x"):
            with self.assertRaises(ValueError):
                midia.validar_comfy_url(ruim)


class FakeModels:
    def __init__(self, ops=1):
        self.pedidos = []
        self.ops = ops

    def generate_content(self, model, contents, config):
        self.pedidos.append((model, contents, config.image_config.aspect_ratio, config.response_modalities))
        part = SimpleNamespace(inline_data=SimpleNamespace(data=PNG, mime_type="image/png"))
        return SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part]))])

    def generate_videos(self, model, prompt, config):
        self.pedidos.append((model, prompt, config.aspect_ratio))
        return SimpleNamespace(done=False, n=0)


class FakeClient:
    def __init__(self):
        self.models = FakeModels()
        video = SimpleNamespace(video="arquivo-remoto")
        self.operations = SimpleNamespace(
            get=lambda op: SimpleNamespace(done=True, error=None,
                                           response=SimpleNamespace(generated_videos=[video])))
        self.files = SimpleNamespace(download=lambda file: b"MP4DATA" if file == "arquivo-remoto" else b"")


class TestPago(unittest.TestCase):
    def setUp(self):
        _limpar()
        self.cfg = {**config.load_config(), "gemini_api_key": "chave-teste", "limite_mensal_usd": 0,
                    "midia_modelo_imagem": "gemini-2.5-flash-image", "midia_modelo_video": "modelo-de-video"}
        self.fake = FakeClient()
        from google.genai import types
        p = mock.patch.object(midia, "_gemini_client", return_value=(self.fake, types))
        p.start()
        self.addCleanup(p.stop)

    def test_imagem_paga_vira_arquivo(self):
        t = midia.iniciar(self.cfg, "imagem", "pago", "um  cavalo   alado", "16:9", confirmar=True,
                          em_segundo_plano=False)
        t = midia.tarefa(t["id"])
        self.assertEqual(t["estado"], "pronto", t["erro"])
        self.assertEqual(self.fake.models.pedidos[0], ("gemini-2.5-flash-image", "um cavalo alado", "16:9", ["IMAGE"]))
        caminho, mime = midia.arquivo(t["item"]["id"])
        self.assertEqual((caminho.read_bytes(), mime), (PNG, "image/png"))
        self.assertEqual(midia.listar()[0]["modo"], "pago")

    def test_video_pago_espera_e_baixa(self):
        esperas = []
        dados, mime, modelo = midia.video_pago(self.cfg, "praia ao pôr do sol", "9:16", dormir=esperas.append)
        self.assertEqual((dados, mime, modelo), (b"MP4DATA", "video/mp4", "modelo-de-video"))
        self.assertEqual(esperas, [midia.VIDEO_ESPERA_S])

    def test_video_pago_sem_modelo_fica_desligado(self):
        t = midia.iniciar({**self.cfg, "midia_modelo_video": ""}, "video", "pago", "x", "16:9", confirmar=True,
                          em_segundo_plano=False)
        self.assertEqual(midia.tarefa(t["id"])["estado"], "erro")
        self.assertIn("Vídeo pago desligado", midia.tarefa(t["id"])["erro"])

    def test_apagar(self):
        t = midia.iniciar(self.cfg, "imagem", "pago", "x", "1:1", confirmar=True, em_segundo_plano=False)
        mid = midia.tarefa(t["id"])["item"]["id"]
        midia.apagar(mid)
        self.assertEqual(midia.listar(), [])
        with self.assertRaises(midia.MidiaErro):
            midia.arquivo(mid)
        with self.assertRaises(midia.MidiaErro):
            midia.arquivo("../indice")


class TestLocal(unittest.TestCase):
    def setUp(self):
        _limpar()
        self.tmp = Path(tempfile.mkdtemp(prefix="pegasus_fluxo_"))
        self.fluxo = self.tmp / "flux.json"
        self.fluxo.write_text(FLUXO, encoding="utf-8")
        self.cfg = {**config.load_config(), "midia_fluxo_imagem": str(self.fluxo),
                    "midia_comfy_url": "http://127.0.0.1:8188"}

    def test_montar_fluxo(self):
        f = midia.montar_fluxo(FLUXO, 'gato "laranja"', 42)
        self.assertEqual(f["6"]["inputs"]["text"], 'gato "laranja"')
        self.assertEqual(f["3"]["inputs"]["seed"], 42)
        with self.assertRaises(midia.MidiaErro):
            midia.montar_fluxo('{"1": {"inputs": {}}}', "x", 1)
        with self.assertRaises(midia.MidiaErro):
            midia.montar_fluxo('{"1": {"inputs": {"text": "{{PROMPT}}"}}}', "x", 1)

    def test_conversa_com_o_comfyui(self):
        chamadas = []
        respostas = iter([
            json.dumps({"prompt_id": "abc"}).encode(),
            b"{}",
            json.dumps({"abc": {"status": {"status_str": "success"},
                                "outputs": {"9": {"images": [{"filename": "p_0001.png", "subfolder": "",
                                                              "type": "output"}]}}}}).encode(),
            PNG,
        ])

        def http(url, data=None, timeout=30):
            chamadas.append((url, json.loads(data) if data else None))
            return next(respostas)

        dados, mime, modelo = midia.gerar_local(self.cfg, "imagem", "um gato", http=http, dormir=lambda s: None)
        self.assertEqual((dados, mime, modelo), (PNG, "image/png", "comfyui:flux.json"))
        self.assertEqual(chamadas[0][0], "http://127.0.0.1:8188/prompt")
        self.assertEqual(chamadas[0][1]["prompt"]["6"]["inputs"]["text"], "um gato")
        self.assertIn("/view?filename=p_0001.png", chamadas[-1][0])

    def test_comfyui_fechado(self):
        def http(url, data=None, timeout=30):
            raise urllib.error.URLError("recusado")
        with self.assertRaises(midia.MidiaErro) as c:
            midia.gerar_local(self.cfg, "imagem", "x", http=http)
        self.assertIn("ComfyUI não respondeu", c.exception.message)

    def test_sem_fluxo_de_video(self):
        with self.assertRaises(midia.MidiaErro):
            midia.gerar_local({**self.cfg, "midia_fluxo_video": ""}, "video", "x")

    def test_config(self):
        try:
            cfg = config.save_config({"midia_fluxo_video": str(self.fluxo), "midia_modelo_video": "veo-x.1"})
            self.assertEqual((cfg["midia_fluxo_video"], cfg["midia_modelo_video"]), (str(self.fluxo), "veo-x.1"))
            with self.assertRaises(ValueError):
                config.save_config({"midia_comfy_url": "http://10.0.0.5:8188"})
            with self.assertRaises(ValueError):
                config.save_config({"midia_modelo_imagem": "../../x"})
            with self.assertRaises(ValueError):
                config.save_config({"midia_fluxo_imagem": "relativo.json"})
        finally:
            config.save_config({"midia_fluxo_video": "", "midia_modelo_video": ""})


class TestRotas(unittest.TestCase):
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
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", method=method,
                                   data=json.dumps(body).encode() if body is not None else None,
                                   headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=10) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_status_e_pedido_sem_confirmar(self):
        with mock.patch.object(midia, "_nvidia_smi", return_value="GeForce RTX 4070, 12282"):
            s, body = self.req("GET", "/api/midia")
        self.assertEqual(s, 200)
        d = json.loads(body)
        self.assertEqual(d["placa"]["nivel"], "boa")
        self.assertIn("16:9", d["proporcoes"]["video"])
        s, body = self.req("POST", "/api/midia/gerar", {"tipo": "imagem", "modo": "pago", "prompt": "x"})
        self.assertEqual(s, 409)
        self.assertEqual(self.req("GET", "/api/midia/tarefas/naoexiste")[0], 404)
        self.assertEqual(self.req("GET", "/api/midia/zzz/arquivo")[0], 404)


if __name__ == "__main__":
    unittest.main()
