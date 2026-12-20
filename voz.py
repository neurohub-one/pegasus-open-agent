"""Pegasus — Fase 8: voz natural local com o Kokoro (docs/VOZ.md).

O Kokoro (82M, em ONNX) roda em CPU e fala português do Brasil (vozes pf_dora, pm_alex e pm_santa). Nada sai do
computador: o texto vira áudio aqui mesmo. O pacote `kokoro-onnx` vem com o `uv sync`; o modelo (~340 MB) só é
baixado quando a pessoa pede (Configurações > Voz), para `PEGASUS_DATA_DIR/modelos/kokoro`, e cada arquivo é
conferido pelo SHA-256 antes de ser usado. Sem o modelo, a tela usa a voz do navegador, como antes.
"""
from __future__ import annotations

import hashlib
import io
import logging
import re
import threading
import urllib.request
import wave
from pathlib import Path

import config

log = logging.getLogger("pegasus.voz")

VOZES = {"pf_dora": "Dora (feminina)", "pm_alex": "Alex (masculina)", "pm_santa": "Santa (masculina)"}
IDIOMA = "pt-br"
MAX_CHARS = 4000
_BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/"
ARQUIVOS = {  # nome: (endereço oficial, SHA-256, tamanho em bytes)
    "kokoro-v1.0.onnx": (_BASE + "kokoro-v1.0.onnx",
                         "beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a", 325505369),
    "voices-v1.0.bin": (_BASE + "voices-v1.0.bin",
                        "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d", 28214398),
}

_lock = threading.Lock()
_motor = None            # instância do Kokoro, carregada uma vez
_download = {"rodando": False, "baixados": 0, "total": sum(t for _, _, t in ARQUIVOS.values()), "erro": None}


class VozErro(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message, self.status = message, status


def pasta() -> Path:
    return config.DATA_DIR / "modelos" / "kokoro"


def instalado() -> bool:
    try:
        import kokoro_onnx  # noqa: F401
        return True
    except Exception:
        return False


def modelo_baixado() -> bool:
    return all((pasta() / n).is_file() and (pasta() / n).stat().st_size == t for n, (_, _, t) in ARQUIVOS.items())


def motor_escolhido(cfg: dict) -> str:
    """"propria" quando escolhida e pronta (servidor rodando e gravação boa); "kokoro" quando dá para usar
    (configuração auto ou kokoro, pacote e modelo presentes); senão "navegador"."""
    pedido = (cfg or {}).get("voz_motor") or "auto"
    if pedido == "navegador":
        return "navegador"
    if pedido == "propria" and propria_pronta(cfg):
        return "propria"
    return "kokoro" if instalado() and modelo_baixado() else "navegador"


def propria_pronta(cfg: dict) -> bool:
    import voz_propria
    try:
        return voz_propria.prontidao()["gravacoes_boas"] > 0 and voz_propria.servidor(cfg)["rodando"]
    except Exception:  # a voz própria nunca derruba a voz normal
        return False


def status(cfg: dict) -> dict:
    return {"motor": motor_escolhido(cfg), "configurado": (cfg or {}).get("voz_motor") or "auto",
            "instalado": instalado(), "modelo_baixado": modelo_baixado(),
            "voz": _voz(cfg), "vozes": [{"id": k, "nome": v} for k, v in VOZES.items()],
            "velocidade": _velocidade(cfg), "download": dict(_download),
            "tamanho_mb": round(_download["total"] / 1_000_000)}


def _voz(cfg: dict) -> str:
    v = (cfg or {}).get("voz_kokoro") or "pf_dora"
    return v if v in VOZES else "pf_dora"


def _velocidade(cfg: dict) -> float:
    try:
        return min(max(float((cfg or {}).get("voz_velocidade") or 1.0), 0.5), 2.0)
    except (TypeError, ValueError):
        return 1.0


# ------------------------------------------------------------------ download do modelo (só quando pedido)

def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def _baixar(abrir=urllib.request.urlopen) -> None:
    destino = pasta()
    destino.mkdir(parents=True, exist_ok=True)
    try:
        for nome, (url, sha, tamanho) in ARQUIVOS.items():
            alvo = destino / nome
            if alvo.is_file() and alvo.stat().st_size == tamanho and _sha256(alvo) == sha:
                _download["baixados"] += tamanho
                continue
            tmp = alvo.with_suffix(alvo.suffix + ".parcial")
            with abrir(url, timeout=60) as r, open(tmp, "wb") as f:
                for bloco in iter(lambda: r.read(1 << 20), b""):
                    f.write(bloco)
                    _download["baixados"] += len(bloco)
            if _sha256(tmp) != sha:
                tmp.unlink(missing_ok=True)
                raise VozErro(f"O arquivo {nome} veio diferente do esperado e foi descartado. Tente de novo.")
            tmp.replace(alvo)
        log.info("Modelo do Kokoro baixado em %s", destino)
    except VozErro as e:
        _download["erro"] = e.message
    except Exception as e:
        _download["erro"] = f"Não foi possível baixar o modelo de voz ({type(e).__name__}). Confira a internet e tente de novo."
        log.warning("Download do Kokoro falhou: %s", e)
    finally:
        _download["rodando"] = False


def baixar_modelo(abrir=urllib.request.urlopen, em_segundo_plano: bool = True) -> dict:
    """Começa o download do modelo (endereços e SHA-256 fixos no código). Devolve o estado do download."""
    with _lock:
        if _download["rodando"]:
            return dict(_download)
        if not instalado():
            raise VozErro("O pacote da voz não está instalado. Rode `uv sync` na pasta do Pegasus e reinicie.")
        _download.update(rodando=True, baixados=0, erro=None)
    total = sum(t for _, _, t in ARQUIVOS.values())
    _download["total"] = total
    if em_segundo_plano:
        threading.Thread(target=_baixar, args=(abrir,), name="pegasus-voz-download", daemon=True).start()
    else:
        _baixar(abrir)
    return dict(_download)


# ------------------------------------------------------------------ falar

def texto_para_falar(texto: str) -> str:
    """Tira o que não se lê em voz alta (código, tabelas, links, marcação) e limita o tamanho."""
    t = str(texto or "").replace("\r\n", "\n")
    t = re.sub(r"^---\n.*?\n---\n?", "", t, flags=re.S)
    t = re.sub(r"```.*?```", " Trecho de código omitido. ", t, flags=re.S)
    t = re.sub(r"(?m)^\s*\|.*\|\s*$", " ", t)
    t = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"\[\[(?:[^\]|]+\|)?([^\]]+)\]\]", lambda m: m.group(1).split("/")[-1], t)
    t = re.sub(r"\[(?:N|S)\d{1,3}\]", "", t)
    t = re.sub(r"https?://\S+", "link", t)
    t = re.sub(r"(?m)^\s{0,3}#{1,6}\s*|^\s*>\s?|^\s*[-*+]\s+|^\s*\d+[.)]\s+", "", t)
    t = re.sub(r"[`*_~]", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t[:MAX_CHARS]


def _carregar():
    global _motor
    with _lock:
        if _motor is None:
            from kokoro_onnx import Kokoro
            _motor = Kokoro(str(pasta() / "kokoro-v1.0.onnx"), str(pasta() / "voices-v1.0.bin"))
    return _motor


def _wav(amostras, taxa: int) -> bytes:
    """Áudio float (-1 a 1) para WAV 16 bits mono, só com a biblioteca padrão."""
    pcm = bytearray()
    for x in amostras:
        v = int(max(-1.0, min(1.0, float(x))) * 32767)
        pcm += v.to_bytes(2, "little", signed=True)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(taxa))
        w.writeframes(bytes(pcm))
    return buf.getvalue()


def falar(cfg: dict, texto: str, motor=None) -> bytes:
    """Texto em WAV com o Kokoro, no computador. `motor` é para testes."""
    limpo = texto_para_falar(texto)
    if not limpo:
        raise VozErro("Não há texto para ler.")
    if motor is None and motor_escolhido(cfg) == "propria":
        import voz_propria
        try:
            return voz_propria.falar(cfg, limpo)
        except voz_propria.VozPropriaErro as e:
            raise VozErro(e.message + " A tela usa outra voz.", status=e.status)
    if motor is None:
        if motor_escolhido(cfg) != "kokoro":
            raise VozErro("A voz do Kokoro não está pronta; a tela usa a voz do navegador.", status=409)
        motor = _carregar()
    try:
        amostras, taxa = motor.create(limpo, voice=_voz(cfg), speed=_velocidade(cfg), lang=IDIOMA)
    except Exception as e:
        log.warning("Kokoro falhou: %s", e)
        raise VozErro("Não foi possível gerar a voz agora; a tela usa a voz do navegador.", status=500)
    try:
        import numpy as np
        pcm = (np.clip(np.asarray(amostras, dtype=np.float32), -1.0, 1.0) * 32767).astype("<i2").tobytes()
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(int(taxa))
            w.writeframes(pcm)
        return buf.getvalue()
    except ImportError:
        return _wav(amostras, taxa)
