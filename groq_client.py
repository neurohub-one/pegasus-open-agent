"""Pegasus — cliente Groq 100% stdlib: Chat Completions (com fallback) e Whisper (multipart manual)."""
from __future__ import annotations

import json
import logging
import socket
import time
import urllib.error
import urllib.request
import uuid

import config

log = logging.getLogger("pegasus.groq")

API_BASE = "https://api.groq.com/openai/v1"
USER_AGENT = "Pegasus/1.0"
CHAT_TIMEOUT = 35
WHISPER_TIMEOUT = 60
MIN_AUDIO_BYTES = 500
MAX_AUDIO_BYTES = 20 * 1024 * 1024
AUDIO_TYPES = {
    "audio/webm": "webm",
    "audio/ogg": "ogg",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/wave": "wav",
    "audio/mp4": "m4a",
    "audio/m4a": "m4a",
    "audio/x-m4a": "m4a",
    "audio/mpeg": "mp3",
    "audio/mp3": "mp3",
}


class GroqError(Exception):
    def __init__(self, message: str, status: int = 502, code: str = "groq_error", upstream_status=None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code
        self.upstream_status = upstream_status


def _require_key(cfg_or_key) -> str:
    key = cfg_or_key.get("groq_api_key", "") if isinstance(cfg_or_key, dict) else str(cfg_or_key or "")
    key = key.strip()
    if not key:
        raise GroqError("Chave Groq não configurada. Abra Configurações e cole sua GROQ_API_KEY.",
                        status=400, code="groq_key_missing")
    return key


def _headers(key: str, content_type=None) -> dict:
    h = {"Authorization": f"Bearer {key}", "User-Agent": USER_AGENT, "Accept": "application/json"}
    if content_type:
        h["Content-Type"] = content_type
    return h


def _error_detail(raw: bytes) -> str:
    try:
        data = json.loads(raw.decode("utf-8", errors="replace"))
        err = data.get("error") if isinstance(data, dict) else None
        if isinstance(err, dict):
            return str(err.get("message") or err.get("code") or "")
        if isinstance(err, str):
            return err
    except (ValueError, AttributeError):
        pass
    return raw.decode("utf-8", errors="replace")[:300]


def _request(url: str, key: str, data=None, content_type=None, timeout: int = CHAT_TIMEOUT, method=None):
    """Executa a requisição. Retorna (status, json_dict). Levanta GroqError em erro de rede/HTTP."""
    req = urllib.request.Request(url, data=data, headers=_headers(key, content_type), method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            try:
                return resp.status, json.loads(raw.decode("utf-8"))
            except ValueError:
                raise GroqError("Resposta inválida da Groq.", status=502)
    except urllib.error.HTTPError as e:
        try:
            raw = e.read()
        except Exception:
            raw = b""
        detail = config.redact(_error_detail(raw))
        status = e.code
        if status == 401:
            raise GroqError("Chave Groq inválida ou expirada. Atualize em Configurações.",
                            status=401, code="groq_unauthorized", upstream_status=401)
        if status == 429:
            msg = "Limite de uso da Groq atingido. Aguarde alguns segundos e tente de novo."
        elif status == 413:
            msg = "Arquivo grande demais para a Groq."
        elif status >= 500:
            msg = "A Groq está instável no momento. Tente novamente em instantes."
        else:
            msg = "Erro da Groq: " + (detail or f"HTTP {status}")
        raise GroqError(msg, status=502 if status >= 500 or status == 429 else 400,
                        code=f"groq_http_{status}", upstream_status=status) from None
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError) as e:
        reason = getattr(e, "reason", e)
        if isinstance(reason, (socket.timeout, TimeoutError)) or "timed out" in str(reason).lower():
            raise GroqError("A Groq demorou demais para responder (timeout).", status=504,
                            code="groq_timeout") from None
        raise GroqError("Sem conexão com a Groq. Verifique sua internet.", status=502,
                        code="groq_network") from None


def _should_fallback(err: GroqError) -> bool:
    s = err.upstream_status
    if s in (429, 503, 404, 500, 502, 504):
        return True
    if s == 400:
        m = err.message.lower()
        return "model" in m and any(w in m for w in ("not found", "does not exist", "decommissioned",
                                                       "not supported", "unavailable", "access"))
    return err.code == "groq_timeout"


def _chat_payload(model: str, messages: list, temperature: float) -> dict:
    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_completion_tokens": 4096,
        "stream": False,
    }
    if model.startswith("openai/gpt-oss"):
        payload["reasoning_effort"] = "low"
    return payload


def _call_chat(key: str, model: str, messages: list, temperature: float) -> str:
    body = json.dumps(_chat_payload(model, messages, temperature), ensure_ascii=False).encode("utf-8")
    _, data = _request(f"{API_BASE}/chat/completions", key, data=body,
                       content_type="application/json", timeout=CHAT_TIMEOUT)
    try:
        content = data["choices"][0]["message"].get("content") or ""
    except (KeyError, IndexError, TypeError, AttributeError):
        raise GroqError("Resposta inesperada da Groq.", status=502)
    if not content.strip():
        raise GroqError("A Groq retornou uma resposta vazia.", status=502, code="groq_empty", upstream_status=503)
    return content


def chat_completion(cfg: dict, messages: list, temperature: float = 0.3) -> dict:
    key = _require_key(cfg)
    primary = cfg.get("groq_chat_model") or "openai/gpt-oss-120b"
    fallback = cfg.get("groq_fallback_model") or ""
    t0 = time.perf_counter()
    try:
        text = _call_chat(key, primary, messages, temperature)
        model = primary
        used_fallback = False
    except GroqError as err:
        if not fallback or fallback == primary or not _should_fallback(err):
            raise
        log.warning("Modelo primário %s falhou (%s). Usando fallback %s.", primary, err.code, fallback)
        text = _call_chat(key, fallback, messages, temperature)
        model = fallback
        used_fallback = True
    return {
        "text": text,
        "model": model,
        "latency_ms": int((time.perf_counter() - t0) * 1000),
        "used_fallback": used_fallback,
    }


def _multipart(fields: dict, file_field: str, filename: str, file_type: str, file_bytes: bytes):
    boundary = "----PegasusBoundary" + uuid.uuid4().hex
    crlf = b"\r\n"
    parts = []
    for name, value in fields.items():
        parts.append(b"--" + boundary.encode() + crlf)
        parts.append(f'Content-Disposition: form-data; name="{name}"'.encode() + crlf + crlf)
        parts.append(str(value).encode("utf-8") + crlf)
    safe_name = "".join(ch for ch in filename if ch.isalnum() or ch in "._-") or "gravacao.webm"
    parts.append(b"--" + boundary.encode() + crlf)
    parts.append(f'Content-Disposition: form-data; name="{file_field}"; filename="{safe_name}"'.encode() + crlf)
    parts.append(f"Content-Type: {file_type}".encode() + crlf + crlf)
    parts.append(file_bytes + crlf)
    parts.append(b"--" + boundary.encode() + b"--" + crlf)
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def transcribe_audio(cfg: dict, audio_bytes: bytes, content_type: str, filename: str = "gravacao.webm") -> dict:
    key = _require_key(cfg)
    size = len(audio_bytes or b"")
    if size < MIN_AUDIO_BYTES:
        raise GroqError("Gravação vazia ou muito curta. Fale por pelo menos 1 segundo e tente de novo.",
                        status=400, code="audio_too_short")
    if size > MAX_AUDIO_BYTES:
        raise GroqError("Áudio grande demais (máx. 20 MB). Grave trechos menores.", status=413,
                        code="audio_too_large")
    base_type = (content_type or "").split(";")[0].strip().lower()
    if base_type not in AUDIO_TYPES:
        raise GroqError("Formato de áudio não suportado. Use webm, ogg, wav ou mp4.", status=415,
                        code="audio_type")
    ext = AUDIO_TYPES[base_type]
    filename = filename or f"gravacao.{ext}"
    if "." not in filename:
        filename = f"{filename}.{ext}"
    model = cfg.get("groq_whisper_model") or "whisper-large-v3-turbo"
    body, ctype = _multipart(
        {"model": model, "language": "pt", "response_format": "json", "temperature": "0"},
        "file", filename, base_type, audio_bytes,
    )
    t0 = time.perf_counter()
    _, data = _request(f"{API_BASE}/audio/transcriptions", key, data=body, content_type=ctype,
                       timeout=WHISPER_TIMEOUT)
    text = (data.get("text") if isinstance(data, dict) else "") or ""
    return {"text": text.strip(), "model": model, "latency_ms": int((time.perf_counter() - t0) * 1000)}


def test_connection(api_key: str) -> dict:
    try:
        key = _require_key(api_key)
        _, data = _request(f"{API_BASE}/models", key, timeout=15, method="GET")
        count = len(data.get("data", [])) if isinstance(data, dict) else 0
        return {"ok": True, "message": "Conexão com a Groq validada com sucesso.", "models_available": count}
    except GroqError as err:
        return {"ok": False, "error": err.message, "status": err.status}
