"""Fase 8: a própria voz (XTTS v2), o último item do plano.

Duas partes:

1. **Gravações** (aqui, só biblioteca padrão): as amostras da voz da pessoa ficam em
   `PEGASUS_DATA_DIR/voz/minha/`. Cada uma é conferida: duração, volume, estouro (clipping) e chiado de fundo.
   O resumo diz se já dá para usar e como melhorar. WAV é lido direto; m4a, mp3, ogg e flac são convertidos com
   o ffmpeg quando ele está instalado.
2. **Servidor da voz** (`scripts/voz_propria_servidor.py`): roda o XTTS v2 num ambiente à parte (`uv run --with
   coqui-tts`), sem pesar no Pegasus, só em 127.0.0.1. O Pegasus manda o texto e recebe o WAV. Nada sai do PC.

O modelo XTTS v2 tem licença só para uso não comercial (Coqui Public Model License). Quem aceita a licença é a
pessoa, no terminal, na primeira vez que o servidor baixa o modelo.
"""
from __future__ import annotations

import array
import json
import logging
import math
import re
import shutil
import subprocess
import urllib.error
import urllib.parse
import urllib.request
import wave
from pathlib import Path

import config

log = logging.getLogger("pegasus.voz_propria")

EXTENSOES = (".wav", ".m4a", ".mp3", ".ogg", ".flac", ".webm")
MAX_ARQUIVO = 30 * 1024 * 1024
MIN_S, MAX_S = 4.0, 40.0          # por gravação
BOM_TOTAL_S, OTIMO_TOTAL_S, MINIMO_TOTAL_S = 30.0, 120.0, 6.0
ESTOURO = 32000                    # amostra 16 bits perto do máximo
NOME_RE = re.compile(r"^[\w\- .()]{1,80}$")
TIMEOUT_FALAR = 180


class VozPropriaErro(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message, self.status = message, status


def pasta() -> Path:
    p = Path(config.DATA_DIR) / "voz" / "minha"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _convertidas() -> Path:
    p = pasta() / ".convertidas"
    p.mkdir(exist_ok=True)
    return p


# ------------------------------------------------------------------ conferir uma gravação

def analisar_wav(caminho: Path) -> dict:
    """Duração, volume médio (dBFS), pico, estouro e relação sinal/ruído aproximada, de um WAV 16 bits."""
    try:
        with wave.open(str(caminho), "rb") as w:
            canais, largura, taxa, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
            bruto = w.readframes(n)
    except (wave.Error, EOFError, OSError):
        return {"segundos": 0.0, "problemas": ["Não consegui ler este WAV. Exporte de novo como WAV 16 bits."]}
    if largura != 2:
        return {"segundos": round(n / taxa, 1) if taxa else 0.0,
                "problemas": ["WAV com outra profundidade; exporte como PCM 16 bits."]}
    amostras = array.array("h")
    amostras.frombytes(bruto[: len(bruto) - len(bruto) % 2])
    if canais > 1:
        amostras = amostras[::canais]  # um canal basta para conferir
    segundos = len(amostras) / taxa if taxa else 0.0
    problemas = []
    if not amostras:
        return {"segundos": 0.0, "problemas": ["Gravação vazia."]}
    janela = max(1, int(taxa * 0.05))
    rms_janelas = []
    for i in range(0, len(amostras) - janela + 1, janela):
        bloco = amostras[i:i + janela]
        rms_janelas.append(math.sqrt(sum(x * x for x in bloco) / len(bloco)) or 1.0)
    rms_janelas.sort()
    total_rms = math.sqrt(sum(x * x for x in amostras) / len(amostras)) or 1.0
    db = 20 * math.log10(total_rms / 32768)
    ruido = rms_janelas[max(0, len(rms_janelas) // 10)] if rms_janelas else 1.0
    fala = rms_janelas[min(len(rms_janelas) - 1, len(rms_janelas) * 9 // 10)] if rms_janelas else 1.0
    snr = 20 * math.log10(fala / ruido) if ruido else 99.0
    estouros = sum(1 for x in amostras if x >= ESTOURO or x <= -ESTOURO)
    if segundos < MIN_S:
        problemas.append(f"Curta demais ({segundos:.1f} s). Grave de 10 a 20 segundos.")
    elif segundos > MAX_S:
        problemas.append(f"Longa demais ({segundos:.0f} s). Corte em trechos de 10 a 20 segundos.")
    if estouros > len(amostras) * 0.001:
        problemas.append("O som estourou (ficou rachado). Fale um pouco mais longe ou mais baixo.")
    if db < -40:
        problemas.append("Volume muito baixo. Chegue mais perto do microfone.")
    if snr < 15:
        problemas.append("Muito ruído de fundo. Grave num lugar mais quieto.")
    if taxa < 16000:
        problemas.append(f"Qualidade baixa ({taxa} Hz). Use 44.100 ou 48.000 Hz.")
    return {"segundos": round(segundos, 1), "volume_db": round(db, 1), "ruido_db": round(snr, 1),
            "taxa": taxa, "canais": canais, "problemas": problemas}


def _ffmpeg() -> str | None:
    return shutil.which("ffmpeg")


def _wav_de(arquivo: Path) -> Path | None:
    """WAV para conferir e para o servidor: o próprio arquivo, ou a conversão pelo ffmpeg (guardada em cache)."""
    if arquivo.suffix.lower() == ".wav":
        return arquivo
    destino = _convertidas() / (arquivo.stem + ".wav")
    if destino.is_file() and destino.stat().st_mtime >= arquivo.stat().st_mtime:
        return destino
    exe = _ffmpeg()
    if not exe:
        return None
    try:
        subprocess.run([exe, "-y", "-loglevel", "error", "-i", str(arquivo), "-ac", "1", "-ar", "24000",
                        "-sample_fmt", "s16", str(destino)], check=True, timeout=60, capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return None
    return destino if destino.is_file() else None


def amostras() -> list[dict]:
    out = []
    for arq in sorted(pasta().iterdir()):
        if not arq.is_file() or arq.suffix.lower() not in EXTENSOES or arq.name.startswith("."):
            continue
        wav = _wav_de(arq)
        if wav is None:
            out.append({"nome": arq.name, "segundos": 0.0, "ok": False, "wav": None,
                        "problemas": ["Para usar m4a, mp3 ou ogg, instale o ffmpeg; ou grave direto em WAV."]})
            continue
        info = analisar_wav(wav)
        out.append({"nome": arq.name, "ok": not info["problemas"], "wav": str(wav), **info})
    return out


def prontidao(lista: list[dict] | None = None) -> dict:
    lista = amostras() if lista is None else lista
    boas = [a for a in lista if a["ok"]]
    total = round(sum(a["segundos"] for a in boas), 1)
    if total >= OTIMO_TOTAL_S:
        nivel, texto = "otimo", "Ótimo: já dá para a voz ficar bem parecida com a sua."
    elif total >= BOM_TOTAL_S:
        nivel, texto = "bom", "Bom: já funciona. Com mais gravações (2 minutos no total) fica mais parecido."
    elif total >= MINIMO_TOTAL_S:
        nivel, texto = "pouco", "Funciona, mas pouco parecido. Grave mais trechos (2 minutos no total é o ideal)."
    else:
        nivel, texto = "falta", "Ainda falta gravação boa. Grave de 8 a 12 trechos de 10 a 20 segundos."
    return {"nivel": nivel, "texto": texto, "segundos_bons": total, "gravacoes_boas": len(boas),
            "gravacoes": len(lista)}


# ------------------------------------------------------------------ enviar e apagar

def guardar(nome: str, dados: bytes) -> dict:
    nome = Path(str(nome or "")).name
    if not NOME_RE.match(nome) or Path(nome).suffix.lower() not in EXTENSOES:
        raise VozPropriaErro("Envie um arquivo .wav, .m4a, .mp3, .ogg ou .flac com nome simples.")
    if not dados:
        raise VozPropriaErro("Arquivo vazio.")
    if len(dados) > MAX_ARQUIVO:
        raise VozPropriaErro("Arquivo grande demais (máx. 30 MB). Corte em trechos menores.", status=413)
    destino = pasta() / nome
    n = 2
    while destino.exists():
        destino = pasta() / f"{Path(nome).stem}-{n}{Path(nome).suffix}"
        n += 1
    destino.write_bytes(dados)
    return next((a for a in amostras() if a["nome"] == destino.name), {"nome": destino.name})


def apagar(nome: str) -> bool:
    nome = Path(str(nome or "")).name
    alvo = pasta() / nome
    if not NOME_RE.match(nome) or not alvo.is_file():
        raise VozPropriaErro("Gravação não encontrada.", status=404)
    alvo.unlink()
    (_convertidas() / (alvo.stem + ".wav")).unlink(missing_ok=True)
    return True


# ------------------------------------------------------------------ servidor da voz

def url(cfg: dict) -> str:
    return (str(cfg.get("voz_propria_url") or "") or "http://127.0.0.1:8020").rstrip("/")


def validar_url(valor: str) -> str:
    v = str(valor or "").strip().rstrip("/")
    if not v:
        return ""
    u = urllib.parse.urlparse(v)
    if u.scheme != "http" or u.hostname not in ("127.0.0.1", "localhost") or u.path not in ("", "/"):
        raise ValueError("O servidor da voz precisa estar neste PC: use http://127.0.0.1:PORTA.")
    return v


def _http(endereco: str, dados: bytes | None = None, timeout: float = 3):
    req = urllib.request.Request(endereco, data=dados,
                                 headers={"Content-Type": "application/json"} if dados is not None else {})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # local: sem proxy
    with opener.open(req, timeout=timeout) as r:
        return r.read()


def servidor(cfg: dict, http=_http) -> dict:
    try:
        dados = json.loads(http(url(cfg) + "/saude") or b"{}")
        return {"rodando": True, "dispositivo": dados.get("dispositivo", ""), "carregado": bool(dados.get("carregado"))}
    except (urllib.error.URLError, OSError, ValueError):
        return {"rodando": False, "dispositivo": "", "carregado": False}


def comando() -> str:
    return ("uv run --with \"coqui-tts[cpu]>=0.24,<1\" python scripts/voz_propria_servidor.py --amostras "
            f"\"{pasta()}\"")


def comando_docker() -> str:
    """Alternativa quando o Windows bloqueia o torch (Controle Inteligente de Aplicativos): o servidor no Docker."""
    return "docker compose -f docker/voz/compose.yml up -d voz"


def status(cfg: dict, http=_http) -> dict:
    lista = amostras()
    return {"amostras": [{k: v for k, v in a.items() if k != "wav"} for a in lista], "prontidao": prontidao(lista),
            "servidor": servidor(cfg, http), "comando": comando(), "comando_docker": comando_docker(), "ffmpeg": bool(_ffmpeg()),
            "pasta": str(pasta())}


def falar(cfg: dict, texto: str, http=_http) -> bytes:
    """Manda o texto ao servidor da voz e devolve o WAV."""
    base = pasta()
    # Nome relativo à pasta das gravações: vale para o servidor no PC e no Docker (onde a pasta tem outro caminho).
    boas = [Path(a["wav"]).relative_to(base).as_posix() for a in amostras() if a["ok"]]
    if not boas:
        raise VozPropriaErro("Ainda não há gravação boa da sua voz. Veja Configurações › Voz › Minha voz.", status=409)
    corpo = json.dumps({"texto": texto, "amostras": boas, "idioma": "pt"}).encode("utf-8")
    try:
        return http(url(cfg) + "/falar", corpo, TIMEOUT_FALAR)
    except urllib.error.HTTPError as e:
        raise VozPropriaErro(f"O servidor da voz recusou ({e.code}).", status=502)
    except (urllib.error.URLError, OSError):
        raise VozPropriaErro("O servidor da sua voz não está rodando. Veja Configurações › Voz › Minha voz.",
                             status=409)
