"""Fase 8: imagem e vídeo, nos dois modos.

- **Pago:** a chave do Gemini (Google). Imagem pelo modelo `MIDIA_MODELO_IMAGEM`; vídeo pelo modelo
  `MIDIA_MODELO_VIDEO`, que fica vazio até a pessoa escolher um que a chave dela libera (o Google troca os
  modelos de vídeo com frequência). Cada pedido pago precisa de `confirmar: true`, porque é cobrado na conta
  do Google, e respeita o limite mensal do Pegasus (`LIMITE_MENSAL_USD`).
- **Local:** um ComfyUI rodando no PC (FLUX ou Stable Diffusion para imagem; Wan ou LTX para vídeo). O
  Pegasus manda um fluxo salvo em "formato API" com `{{PROMPT}}` (e, se quiser, `{{SEED}}`) onde vai o texto.
  O ComfyUI precisa estar em 127.0.0.1: nada sai do PC.
- **Aviso de placa de vídeo:** antes do modo local, `placa()` lê a placa NVIDIA (nvidia-smi) e diz o que dá
  para rodar com a memória dela.

Os arquivos ficam em DATA_DIR/midia/, com um índice em DATA_DIR/midia/indice.json. Cada pedido vira uma
tarefa em segundo plano, porque vídeo leva minutos.
"""
from __future__ import annotations

import json
import logging
import os
import random
import re
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path

import config

log = logging.getLogger("pegasus.midia")

TIPOS = ("imagem", "video")
MODOS = ("pago", "local")
PROPORCOES = ("1:1", "16:9", "9:16", "4:3", "3:4")
PROPORCOES_VIDEO = ("16:9", "9:16")
MAX_PROMPT = 2000
VIDEO_ESPERA_S = 10
VIDEO_LIMITE_S = 15 * 60
COMFY_LIMITE_S = 30 * 60
COMFY_ESPERA_S = 2
EXT = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp", "video/mp4": ".mp4",
       "image/gif": ".gif", "video/webm": ".webm"}
MIME = {v: k for k, v in EXT.items()}
ID_RE = re.compile(r"^[a-f0-9]{12}$")

_lock = threading.RLock()
_tarefas: dict[str, dict] = {}


class MidiaErro(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


# ------------------------------------------------------------------ placa de vídeo

def _nvidia_smi() -> str | None:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    try:
        out = subprocess.run([exe, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=8,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout if out.returncode == 0 else None


def avaliar_placa(saida: str | None) -> dict:
    """Transforma a saída do nvidia-smi no aviso que a tela mostra. Usa a placa com mais memória."""
    placas = []
    for linha in (saida or "").splitlines():
        partes = [p.strip() for p in linha.split(",")]
        if len(partes) >= 2:
            try:
                placas.append((partes[0], int(float(partes[1]))))
            except ValueError:
                continue
    if not placas:
        return {"encontrada": False, "nome": "", "vram_gb": 0, "nivel": "sem_placa",
                "imagem": "Não achei placa NVIDIA. Gerar imagem no PC fica muito lento (pode levar horas na CPU). "
                          "Use o modo pago.",
                "video": "Sem placa NVIDIA, vídeo local não é viável. Use o modo pago."}
    nome, mb = max(placas, key=lambda p: p[1])
    gb = round(mb / 1024, 1)
    if gb < 6:
        nivel, img, vid = ("fraca", "Só modelos pequenos (Stable Diffusion 1.5), devagar.",
                           "Memória pouca para vídeo. Use o modo pago.")
    elif gb < 12:
        nivel, img, vid = ("media", "SDXL roda bem; FLUX só na versão reduzida (schnell em fp8), devagar.",
                           "Só vídeos curtos e em baixa resolução (LTX-Video ou Wan 1.3B), e lentos.")
    elif gb < 24:
        nivel, img, vid = ("boa", "SDXL e FLUX rodam bem.",
                           "LTX-Video e Wan 1.3B rodam; Wan 14B não cabe.")
    else:
        nivel, img, vid = ("forte", "Tudo de imagem roda bem, inclusive FLUX completo.",
                           "Wan 14B e LTX-Video rodam; ainda leva alguns minutos por vídeo.")
    return {"encontrada": True, "nome": nome, "vram_gb": gb, "nivel": nivel, "imagem": img, "video": vid}


def placa() -> dict:
    return avaliar_placa(_nvidia_smi())


# ------------------------------------------------------------------ arquivos e índice

def pasta() -> Path:
    p = Path(config.DATA_DIR) / "midia"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _indice_path() -> Path:
    return pasta() / "indice.json"


def _ler_indice() -> list[dict]:
    try:
        data = json.loads(_indice_path().read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _gravar_indice(itens: list[dict]) -> None:
    tmp = _indice_path().with_suffix(".tmp")
    tmp.write_text(json.dumps(itens, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, _indice_path())


def listar() -> list[dict]:
    with _lock:
        return sorted(_ler_indice(), key=lambda i: i.get("criado_em", ""), reverse=True)


def _guardar(tipo: str, modo: str, prompt: str, modelo: str, dados: bytes, mime: str) -> dict:
    mid = uuid.uuid4().hex[:12]
    ext = EXT.get(mime) or (".mp4" if tipo == "video" else ".png")
    nome = f"{mid}{ext}"
    (pasta() / nome).write_bytes(dados)
    item = {"id": mid, "tipo": tipo, "modo": modo, "prompt": prompt, "modelo": modelo, "arquivo": nome,
            "tamanho": len(dados), "criado_em": datetime.now().isoformat(timespec="seconds")}
    with _lock:
        itens = _ler_indice()
        itens.append(item)
        _gravar_indice(itens)
    return item


def arquivo(mid: str) -> tuple[Path, str]:
    if not ID_RE.match(mid or ""):
        raise MidiaErro("Item inválido.", status=404)
    for item in _ler_indice():
        if item.get("id") == mid:
            p = pasta() / item["arquivo"]
            if p.is_file():
                return p, MIME.get(p.suffix.lower(), "application/octet-stream")
    raise MidiaErro("Arquivo não encontrado.", status=404)


def apagar(mid: str) -> bool:
    if not ID_RE.match(mid or ""):
        raise MidiaErro("Item inválido.", status=404)
    with _lock:
        itens = _ler_indice()
        resto = [i for i in itens if i.get("id") != mid]
        if len(resto) == len(itens):
            raise MidiaErro("Item não encontrado.", status=404)
        for i in itens:
            if i.get("id") == mid:
                (pasta() / i["arquivo"]).unlink(missing_ok=True)
        _gravar_indice(resto)
    return True


# ------------------------------------------------------------------ modo pago (Gemini)

def _gemini_client(cfg: dict, timeout_ms: int = 180_000):
    key = (cfg.get("gemini_api_key") or "").strip()
    if not key:
        raise MidiaErro("O modo pago usa a chave do Gemini. Cole a GEMINI_API_KEY em Configurações.")
    try:
        from google import genai
        from google.genai import types
    except ImportError:
        raise MidiaErro("Biblioteca do Gemini não instalada. Rode `uv sync` na pasta do Pegasus.", status=500)
    return genai.Client(api_key=key, http_options=types.HttpOptions(timeout=timeout_ms)), types


def _erro_google(e: Exception) -> MidiaErro:
    msg = config.redact(getattr(e, "message", "") or str(e))[:300]
    code = int(getattr(e, "code", 0) or 0)
    if code in (401, 403):
        return MidiaErro("A chave do Gemini não tem permissão para esse modelo. Confira o modelo em Configurações.",
                         status=401)
    if code == 404:
        return MidiaErro("O Google não encontrou esse modelo. Ele pode ter sido trocado: confira o nome em "
                         "Configurações.", status=400)
    if code == 429:
        return MidiaErro("Limite de uso do Gemini atingido. Tente de novo mais tarde.", status=502)
    return MidiaErro("Erro do Google: " + msg, status=502)


def imagem_paga(cfg: dict, prompt: str, proporcao: str) -> tuple[bytes, str, str]:
    modelo = (cfg.get("midia_modelo_imagem") or "").strip()
    if not modelo:
        raise MidiaErro("Escolha o modelo de imagem do Gemini em Configurações.")
    client, types = _gemini_client(cfg)
    try:
        resp = client.models.generate_content(
            model=modelo, contents=prompt,
            config=types.GenerateContentConfig(response_modalities=["IMAGE"],
                                               image_config=types.ImageConfig(aspect_ratio=proporcao)))
    except MidiaErro:
        raise
    except Exception as e:
        raise _erro_google(e)
    for cand in getattr(resp, "candidates", None) or []:
        for part in getattr(getattr(cand, "content", None), "parts", None) or []:
            inline = getattr(part, "inline_data", None)
            if inline and getattr(inline, "data", None):
                return bytes(inline.data), (inline.mime_type or "image/png"), modelo
    raise MidiaErro("O Gemini não devolveu imagem (o pedido pode ter sido bloqueado pelo filtro dele).", status=502)


def video_pago(cfg: dict, prompt: str, proporcao: str, dormir=time.sleep) -> tuple[bytes, str, str]:
    modelo = (cfg.get("midia_modelo_video") or "").strip()
    if not modelo:
        raise MidiaErro("Vídeo pago desligado: escolha em Configurações um modelo de vídeo que a sua chave do "
                        "Gemini libera.")
    client, types = _gemini_client(cfg)
    try:
        op = client.models.generate_videos(model=modelo, prompt=prompt,
                                           config=types.GenerateVideosConfig(aspect_ratio=proporcao,
                                                                             number_of_videos=1))
        inicio = time.monotonic()
        while not op.done:
            if time.monotonic() - inicio > VIDEO_LIMITE_S:
                raise MidiaErro("O Google demorou mais de 15 minutos para fazer o vídeo.", status=504)
            dormir(VIDEO_ESPERA_S)
            op = client.operations.get(op)
        if getattr(op, "error", None):
            raise MidiaErro("O Google recusou o vídeo: " + config.redact(str(op.error))[:200], status=502)
        vids = getattr(getattr(op, "response", None), "generated_videos", None) or []
        if not vids:
            raise MidiaErro("O Google não devolveu vídeo (o pedido pode ter sido bloqueado pelo filtro dele).",
                            status=502)
        dados = client.files.download(file=vids[0].video)
    except MidiaErro:
        raise
    except Exception as e:
        raise _erro_google(e)
    return bytes(dados), "video/mp4", modelo


# ------------------------------------------------------------------ modo local (ComfyUI)

def comfy_url(cfg: dict) -> str:
    return (cfg.get("midia_comfy_url") or "http://127.0.0.1:8188").rstrip("/")


def validar_comfy_url(valor: str) -> str:
    v = str(valor or "").strip().rstrip("/")
    if not v:
        return ""
    u = urllib.parse.urlparse(v)
    if u.scheme != "http" or u.hostname not in ("127.0.0.1", "localhost") or u.path not in ("", "/"):
        raise ValueError("O ComfyUI precisa estar neste PC: use http://127.0.0.1:PORTA.")
    return v


def montar_fluxo(texto: str, prompt: str, semente: int) -> dict:
    """Troca {{PROMPT}} e {{SEED}} no fluxo exportado do ComfyUI (formato API)."""
    if "{{PROMPT}}" not in texto:
        raise MidiaErro("O fluxo do ComfyUI precisa ter {{PROMPT}} no lugar do texto.")
    texto = texto.replace("{{PROMPT}}", json.dumps(prompt, ensure_ascii=False)[1:-1])
    texto = texto.replace('"{{SEED}}"', str(semente)).replace("{{SEED}}", str(semente))
    try:
        fluxo = json.loads(texto)
    except ValueError:
        raise MidiaErro("O fluxo do ComfyUI não é um JSON válido. Exporte com \"Save (API Format)\".")
    if not isinstance(fluxo, dict) or not all(isinstance(v, dict) and "class_type" in v for v in fluxo.values()):
        raise MidiaErro("Esse fluxo não está no formato API do ComfyUI. Exporte com \"Save (API Format)\".")
    return fluxo


def _http(url: str, data: bytes | None = None, timeout: int = 30) -> bytes:
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"} if data else {})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (só 127.0.0.1, validado)
        return r.read()


def _saidas(historico: dict) -> list[dict]:
    out = []
    for no in (historico.get("outputs") or {}).values():
        for chave in ("videos", "gifs", "images"):
            for f in no.get(chave) or []:
                if f.get("type", "output") == "output" and f.get("filename"):
                    out.append(f)
    return out


def gerar_local(cfg: dict, tipo: str, prompt: str, http=_http, dormir=time.sleep) -> tuple[bytes, str, str]:
    caminho = (cfg.get("midia_fluxo_imagem" if tipo == "imagem" else "midia_fluxo_video") or "").strip()
    if not caminho:
        raise MidiaErro(f"Escolha em Configurações o fluxo do ComfyUI para {tipo}.")
    p = Path(caminho).expanduser()
    if not p.is_file():
        raise MidiaErro("Não achei o arquivo do fluxo do ComfyUI.", status=404)
    fluxo = montar_fluxo(p.read_text(encoding="utf-8"), prompt, random.randint(1, 2**31 - 1))
    base = validar_comfy_url(comfy_url(cfg))
    try:
        resp = json.loads(http(f"{base}/prompt", json.dumps({"prompt": fluxo, "client_id": "pegasus"}).encode()))
    except (urllib.error.URLError, OSError):
        raise MidiaErro("O ComfyUI não respondeu. Ele está aberto neste PC?", status=502)
    except ValueError:
        raise MidiaErro("Resposta estranha do ComfyUI.", status=502)
    pid = resp.get("prompt_id")
    if not pid:
        raise MidiaErro("O ComfyUI recusou o fluxo: " + str(resp.get("error") or resp)[:200], status=502)
    inicio = time.monotonic()
    while True:
        hist = json.loads(http(f"{base}/history/{urllib.parse.quote(pid)}") or b"{}").get(pid)
        if hist and (hist.get("status") or {}).get("status_str") == "error":
            raise MidiaErro("O ComfyUI deu erro ao gerar. Veja a janela dele.", status=502)
        if hist and _saidas(hist):
            f = _saidas(hist)[0]
            q = urllib.parse.urlencode({"filename": f["filename"], "subfolder": f.get("subfolder", ""),
                                        "type": f.get("type", "output")})
            dados = http(f"{base}/view?{q}", None, 120)
            mime = MIME.get(Path(f["filename"]).suffix.lower(), "video/mp4" if tipo == "video" else "image/png")
            return dados, mime, f"comfyui:{p.name}"
        if time.monotonic() - inicio > COMFY_LIMITE_S:
            raise MidiaErro("O ComfyUI passou de 30 minutos sem terminar.", status=504)
        dormir(COMFY_ESPERA_S)


# ------------------------------------------------------------------ tarefas

def _validar(cfg: dict, tipo: str, modo: str, prompt: str, proporcao: str, confirmar: bool) -> str:
    if tipo not in TIPOS:
        raise MidiaErro("Tipo inválido. Use imagem ou video.")
    if modo not in MODOS:
        raise MidiaErro("Modo inválido. Use pago ou local.")
    prompt = re.sub(r"\s+", " ", str(prompt or "")).strip()
    if not prompt:
        raise MidiaErro("Descreva o que você quer gerar.")
    if len(prompt) > MAX_PROMPT:
        raise MidiaErro("Descrição longa demais (máx. 2000 caracteres).")
    if proporcao not in (PROPORCOES_VIDEO if tipo == "video" else PROPORCOES):
        raise MidiaErro("Proporção inválida para " + tipo + ".")
    if modo == "pago":
        if not confirmar:
            raise MidiaErro("O modo pago é cobrado na sua conta do Google. Confirme para gerar.", status=409)
        import custos
        if custos.bloqueia_pagos(cfg):
            raise MidiaErro("O limite mensal de gastos do Pegasus foi atingido. Use o modo local ou aumente o "
                            "limite em Configurações.", status=402)
    return prompt


def iniciar(cfg: dict, tipo: str, modo: str, prompt: str, proporcao: str = "1:1", confirmar: bool = False,
            em_segundo_plano: bool = True) -> dict:
    prompt = _validar(cfg, tipo, modo, prompt, proporcao, confirmar)
    tid = uuid.uuid4().hex[:12]
    tarefa = {"id": tid, "tipo": tipo, "modo": modo, "estado": "gerando", "erro": "", "item": None,
              "inicio": datetime.now().isoformat(timespec="seconds")}
    with _lock:
        _tarefas[tid] = tarefa

    def rodar():
        try:
            if modo == "pago":
                dados, mime, modelo = (imagem_paga if tipo == "imagem" else video_pago)(cfg, prompt, proporcao)
            else:
                dados, mime, modelo = gerar_local(cfg, tipo, prompt)
            item = _guardar(tipo, modo, prompt, modelo, dados, mime)
            with _lock:
                tarefa.update(estado="pronto", item=item)
        except MidiaErro as e:
            with _lock:
                tarefa.update(estado="erro", erro=e.message)
        except Exception as e:  # nunca deixa a tarefa presa em "gerando"
            log.warning("Mídia: falha inesperada: %s", e)
            with _lock:
                tarefa.update(estado="erro", erro="Falha inesperada ao gerar. Detalhes em pegasus.log.")

    if em_segundo_plano:
        threading.Thread(target=rodar, name=f"pegasus-midia-{tid}", daemon=True).start()
    else:
        rodar()
    return dict(tarefa)


def tarefa(tid: str) -> dict:
    with _lock:
        t = _tarefas.get(tid)
        if not t:
            raise MidiaErro("Tarefa não encontrada.", status=404)
        return dict(t)


def status(cfg: dict) -> dict:
    return {
        "placa": placa(),
        "pago": {"chave": bool((cfg.get("gemini_api_key") or "").strip()),
                 "modelo_imagem": cfg.get("midia_modelo_imagem") or "",
                 "modelo_video": cfg.get("midia_modelo_video") or ""},
        "local": {"comfy_url": comfy_url(cfg), "fluxo_imagem": bool(cfg.get("midia_fluxo_imagem")),
                  "fluxo_video": bool(cfg.get("midia_fluxo_video"))},
        "proporcoes": {"imagem": list(PROPORCOES), "video": list(PROPORCOES_VIDEO)},
        "itens": listar()[:60],
    }
