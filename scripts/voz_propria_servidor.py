"""Servidor da própria voz para o Pegasus (XTTS v2), só neste PC.

Roda num ambiente à parte, para as bibliotecas pesadas (torch, ~5 GB com o modelo) não entrarem no Pegasus:

    uv run --with "coqui-tts>=0.24,<1" python scripts/voz_propria_servidor.py --amostras "<pasta das gravações>"

Com placa NVIDIA, para usar a placa (bem mais rápido), troque o torch pelo da NVIDIA (docs/VOZ.md).

Na primeira vez, o modelo XTTS v2 (~1,8 GB) é baixado e a biblioteca pergunta no terminal se você aceita a
licença dele (Coqui Public Model License: só uso não comercial). Quem responde é você.

Rotas (só em 127.0.0.1):
- GET  /saude  -> {"ok": true, "carregado": bool, "dispositivo": "cuda"|"cpu"}
- POST /falar  {"texto", "amostras": [caminhos WAV dentro da pasta], "idioma": "pt"} -> audio/wav
"""
from __future__ import annotations

import argparse
import io
import json
import sys
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

MAX_TEXTO = 4000
MODELO = "tts_models/multilingual/multi-dataset/xtts_v2"


class Voz:
    """Carrega o XTTS uma vez e gera a fala. `fabrica` troca o modelo nos testes."""

    def __init__(self, pasta: Path, dispositivo: str = "auto", fabrica=None):
        self.pasta = pasta.resolve()
        self.dispositivo = dispositivo
        self._fabrica = fabrica
        self._tts = None
        self._lock = threading.Lock()

    def _carregar(self):
        with self._lock:
            if self._tts is None:
                if self._fabrica is not None:
                    self._tts, self.dispositivo = self._fabrica(), self.dispositivo if self.dispositivo != "auto" else "cpu"
                else:
                    import torch
                    from TTS.api import TTS
                    if self.dispositivo == "auto":
                        self.dispositivo = "cuda" if torch.cuda.is_available() else "cpu"
                    self._tts = TTS(MODELO).to(self.dispositivo)
        return self._tts

    def carregado(self) -> bool:
        return self._tts is not None

    def amostras_validas(self, caminhos) -> list[str]:
        out = []
        for c in caminhos or []:
            p = Path(str(c)).resolve()
            if (p == self.pasta or self.pasta in p.parents) and p.suffix.lower() == ".wav" and p.is_file():
                out.append(str(p))
        return out

    def falar(self, texto: str, amostras: list[str], idioma: str = "pt") -> bytes:
        texto = " ".join(str(texto or "").split())[:MAX_TEXTO]
        if not texto:
            raise ValueError("Sem texto.")
        validas = self.amostras_validas(amostras)
        if not validas:
            raise ValueError("Nenhuma gravação válida dentro da pasta das amostras.")
        tts = self._carregar()
        with self._lock:  # uma fala por vez: a placa de vídeo não aguenta duas
            sinal = tts.tts(text=texto, speaker_wav=validas, language=idioma or "pt")
            taxa = int(getattr(getattr(tts, "synthesizer", None), "output_sample_rate", 24000) or 24000)
        return _wav(sinal, taxa)


def _wav(sinal, taxa: int) -> bytes:
    pcm = bytearray()
    for x in sinal:
        v = int(max(-1.0, min(1.0, float(x))) * 32767)
        pcm += v.to_bytes(2, "little", signed=True)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(taxa)
        w.writeframes(bytes(pcm))
    return buf.getvalue()


def criar_servidor(voz: Voz, porta: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):  # silencioso: o texto falado não vai para o terminal
            pass

        def _json(self, status: int, dados: dict):
            corpo = json.dumps(dados, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)

        def _local(self) -> bool:
            host = (self.headers.get("Host") or "").split(":")[0]
            return host in ("127.0.0.1", "localhost") and not self.headers.get("Origin")

        def do_GET(self):
            if self.path != "/saude" or not self._local():
                return self._json(404, {"ok": False})
            self._json(200, {"ok": True, "carregado": voz.carregado(), "dispositivo": voz.dispositivo})

        def do_POST(self):
            if self.path != "/falar" or not self._local():
                return self._json(404, {"ok": False})
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n <= 0 or n > 64 * 1024:
                    return self._json(413, {"ok": False, "erro": "Pedido grande demais."})
                pedido = json.loads(self.rfile.read(n).decode("utf-8"))
                audio = voz.falar(pedido.get("texto", ""), pedido.get("amostras") or [], pedido.get("idioma") or "pt")
            except ValueError as e:
                return self._json(400, {"ok": False, "erro": str(e)})
            except Exception as e:  # noqa: BLE001 — o servidor segue de pé
                return self._json(500, {"ok": False, "erro": type(e).__name__})
            self.send_response(200)
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Content-Length", str(len(audio)))
            self.end_headers()
            self.wfile.write(audio)

    return ThreadingHTTPServer(("127.0.0.1", porta), Handler)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Servidor da própria voz do Pegasus (XTTS v2), só em 127.0.0.1.")
    ap.add_argument("--amostras", required=True, help="Pasta com as gravações (PEGASUS_DATA_DIR/voz/minha).")
    ap.add_argument("--porta", type=int, default=8020)
    ap.add_argument("--dispositivo", choices=("auto", "cuda", "cpu"), default="auto")
    a = ap.parse_args(argv)
    pasta = Path(a.amostras)
    if not pasta.is_dir():
        print(f"Pasta não encontrada: {pasta}", file=sys.stderr)
        return 1
    voz = Voz(pasta, a.dispositivo)
    print("Carregando o XTTS v2 (na primeira vez baixa ~1,8 GB e pergunta sobre a licença)...", flush=True)
    voz._carregar()
    print(f"Pronto em http://127.0.0.1:{a.porta} ({voz.dispositivo}). Deixe esta janela aberta.", flush=True)
    srv = criar_servidor(voz, a.porta)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
