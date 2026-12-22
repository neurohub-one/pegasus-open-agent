"""NVIDIA com dois modelos na mesma chave (22/12/2026): Nemotron 3.5 Super na frente, Kimi K3.1 Pro de reserva.

Sem rede e sem chave real: a chamada HTTP é trocada por um dublê.
"""
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_nvidia_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import config  # noqa: E402
import providers  # noqa: E402
from providers import compat  # noqa: E402
from providers.base import ProviderError  # noqa: E402
from test_providers import Patch  # noqa: E402

CHAVE = "nvapi-" + "F" * 24
MSGS = [{"role": "user", "content": "oi"}]


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def resposta(texto):
    return Resp(json.dumps({"choices": [{"message": {"content": texto}, "finish_reason": "stop"}],
                            "usage": {"prompt_tokens": 3, "completion_tokens": 2}}).encode())


def cfg(**over):
    c = config.load_config()
    c.update({"nvidia_api_key": CHAVE, "nvidia_modelo": "", "nvidia_modelo_reserva": None})
    c.update(over)
    return c


class TestNvidiaModelos(unittest.TestCase):
    def setUp(self):
        self.nv = providers.PROVIDERS["nvidia"]
        self.pedidos = []
        self.falhas = {}  # modelo -> ProviderError

        def abrir(c, path, body, timeout):
            payload = json.loads(body)
            self.pedidos.append(payload)
            erro = self.falhas.get(payload["model"])
            if erro:
                raise erro
            if payload.get("stream"):
                ev = {"choices": [{"delta": {"content": "1, 2, 3"}, "finish_reason": "stop"}]}
                return Resp(f"data: {json.dumps(ev)}\n\ndata: [DONE]\n".encode())
            if payload.get("tools"):
                return Resp(json.dumps({"choices": [{"message": {"content": "", "tool_calls": [
                    {"id": "c1", "function": {"name": "somar", "arguments": "{\"a\": 2, \"b\": 3}"}}]},
                    "finish_reason": "tool_calls"}]}).encode())
            return resposta(f"resposta do {payload['model']}")
        Patch(self)(self.nv, "_abrir", abrir)

    def test_padroes_sao_os_modelos_novos(self):
        self.assertEqual(config.DEFAULTS["nvidia_modelo"], compat.NVIDIA_MODELO)
        self.assertEqual(self.nv.modelos(cfg()), ["nvidia/nemotron-3.5-super-vl-120b-a12b", "moonshotai/kimi-k3.1-pro"])
        # quem ficou com o padrão antigo no .env passa ao novo
        self.assertEqual(self.nv.modelo(cfg(nvidia_modelo="meta/llama-3.3-70b-instruct")), compat.NVIDIA_MODELO)
        self.assertEqual(self.nv.modelos(cfg(nvidia_modelo_reserva="desligado")), [compat.NVIDIA_MODELO])
        self.assertEqual(self.nv.modelos(cfg(nvidia_modelo="x/y", nvidia_modelo_reserva="x/y")), ["x/y"])

    def test_parametros_de_cada_modelo(self):
        r = self.nv.chat(cfg(), system="s", messages=MSGS, reasoning="longo")
        self.assertEqual(r.model, compat.NVIDIA_MODELO)
        self.assertEqual(self.pedidos[0]["chat_template_kwargs"], {"enable_thinking": True})
        self.assertNotIn("reasoning_effort", self.pedidos[0])
        self.nv.chat(cfg(), system="s", messages=MSGS, model="moonshotai/kimi-k3.1-pro")
        self.assertEqual(self.pedidos[1]["reasoning_effort"], "low")
        self.assertNotIn("chat_template_kwargs", self.pedidos[1])
        self.nv.chat(cfg(), system="s", messages=MSGS)
        self.assertEqual(self.pedidos[2]["chat_template_kwargs"], {"enable_thinking": False})

    def test_reserva_entra_quando_o_primeiro_falha(self):
        self.falhas[compat.NVIDIA_MODELO] = ProviderError("fora", status=400, code="nvidia_http_404")
        r = self.nv.chat(cfg(), system="s", messages=MSGS)
        self.assertEqual((r.model, r.text), ("moonshotai/kimi-k3.1-pro", "resposta do moonshotai/kimi-k3.1-pro"))
        self.assertEqual([p["model"] for p in self.pedidos], [compat.NVIDIA_MODELO, "moonshotai/kimi-k3.1-pro"])

    def test_chave_errada_e_limite_nao_trocam_de_modelo(self):
        for code in ("nvidia_unauthorized", "nvidia_http_429"):
            self.pedidos.clear()
            self.falhas[compat.NVIDIA_MODELO] = ProviderError("x", status=401, code=code)
            with self.assertRaises(ProviderError):
                self.nv.chat(cfg(), system="s", messages=MSGS)
            self.assertEqual(len(self.pedidos), 1)

    def test_script_de_teste_rapido(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
        import testar_nvidia
        linhas = []
        res = testar_nvidia.checar(cfg(), saida=linhas.append)
        self.assertEqual(list(res), [compat.NVIDIA_MODELO, "moonshotai/kimi-k3.1-pro"])
        self.assertTrue(all(ok for itens in res.values() for ok, _ in itens.values()))
        self.assertIn("somar", res[compat.NVIDIA_MODELO]["ferramenta"][1])
        self.assertNotIn(CHAVE, "\n".join(linhas))
        self.falhas["moonshotai/kimi-k3.1-pro"] = ProviderError("Modelo não encontrado", status=400, code="nvidia_http_404")
        res = testar_nvidia.checar(cfg(), ["moonshotai/kimi-k3.1-pro"], saida=linhas.append)
        self.assertFalse(any(ok for ok, _ in res["moonshotai/kimi-k3.1-pro"].values()))
        self.assertEqual(testar_nvidia.checar(cfg(nvidia_api_key=""), saida=linhas.append), {})

    def test_config_aceita_o_modelo_de_reserva(self):
        self.assertIn("nvidia_modelo_reserva", config.DEFAULTS)


if __name__ == "__main__":
    unittest.main()
