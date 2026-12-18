"""Pegasus — provedor Groq (stdlib): Chat Completions com fallback, streaming, ferramentas nativas e Whisper.

Antes da Fase 1 este arquivo era o `groq_client.py`; o nome antigo continua funcionando (veja groq_client.py).
O Groq é nível "público" na regra de privacidade: só recebe a conversa como motor principal quando não há
modelo forte configurado, ou como reserva se `GROQ_RESERVA_CONVERSA=true` (docs/PRIVACIDADE.md).
"""
from __future__ import annotations

import json
import logging
import socket
import time
import urllib.error
import urllib.request
import uuid

import config
from providers import base
from providers.base import NIVEL_PUBLICO, ChatResult, ProviderError

log = logging.getLogger("pegasus.groq")

NAME = "groq"
NIVEL = NIVEL_PUBLICO

API_BASE = "https://api.groq.com/openai/v1"
USER_AGENT = "Pegasus/1.0"
CHAT_TIMEOUT = 35
# Plano gratuito: 8.000 tokens por minuto (TPM), e a Groq conta a entrada + o máximo de saída pedido.
# O pedido inteiro mira ficar abaixo de ~6.500 tokens; a saída mínima garante uma resposta útil.
TPM_ALVO = 6500
SAIDA_MINIMA = 1024
CHARS_POR_TOKEN = 3.2  # estimativa conservadora (português + JSON das ferramentas)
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


class GroqError(ProviderError):
    def __init__(self, message: str, status: int = 502, code: str = "groq_error", upstream_status=None):
        super().__init__(message, status=status, code=code, upstream_status=upstream_status, provider=NAME)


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
        if e.code == 413 and "/audio/" in url:
            raise GroqError("Arquivo grande demais para a Groq.", status=400, code="groq_http_413",
                            upstream_status=413) from None
        raise _http_error(e) from None
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError) as e:
        reason = getattr(e, "reason", e)
        if isinstance(reason, (socket.timeout, TimeoutError)) or "timed out" in str(reason).lower():
            raise GroqError("A Groq demorou demais para responder (timeout).", status=504,
                            code="groq_timeout") from None
        raise GroqError("Sem conexão com a Groq. Verifique sua internet.", status=502,
                        code="groq_network") from None


def _http_error(e: urllib.error.HTTPError) -> GroqError:
    try:
        raw = e.read()
    except Exception:
        raw = b""
    detail = config.redact(_error_detail(raw))
    status = e.code
    if status == 401:
        return GroqError("Chave Groq inválida ou expirada. Atualize em Configurações.",
                         status=401, code="groq_unauthorized", upstream_status=401)
    if status == 429:
        msg = "Limite de uso da Groq atingido. Aguarde alguns segundos e tente de novo."
    elif status == 413:
        msg = ("Pedido grande demais para o limite gratuito da Groq (tokens por minuto). "
               "Tente uma pergunta mais curta ou fixe menos notas.")
    elif status >= 500:
        msg = "A Groq está instável no momento. Tente novamente em instantes."
    else:
        msg = "Erro da Groq: " + (detail or f"HTTP {status}")
    return GroqError(msg, status=502 if status >= 500 or status == 429 else 400,
                     code=f"groq_http_{status}", upstream_status=status)


def _stream_request(url: str, key: str, data: bytes, timeout: int = CHAT_TIMEOUT):
    """Requisição com `stream: true`: gera cada evento SSE (`data: {...}`) já como dict."""
    req = urllib.request.Request(url, data=data, headers=_headers(key, "application/json"), method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            for raw_line in resp:
                line = raw_line.decode("utf-8", errors="replace").strip()
                if not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if payload == "[DONE]":
                    return
                try:
                    yield json.loads(payload)
                except ValueError:
                    continue
    except urllib.error.HTTPError as e:
        raise _http_error(e) from None
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError) as e:
        reason = getattr(e, "reason", e)
        if isinstance(reason, (socket.timeout, TimeoutError)) or "timed out" in str(reason).lower():
            raise GroqError("A Groq demorou demais para responder (timeout).", status=504,
                            code="groq_timeout") from None
        raise GroqError("Sem conexão com a Groq. Verifique sua internet.", status=502,
                        code="groq_network") from None


def _should_fallback(err: GroqError) -> bool:
    s = err.upstream_status
    if s in (413, 429, 503, 404, 500, 502, 504):
        return True
    if s == 400:
        m = err.message.lower()
        return "model" in m and any(w in m for w in ("not found", "does not exist", "decommissioned",
                                                       "not supported", "unavailable", "access"))
    return err.code == "groq_timeout"


def _to_openai_messages(system: str, messages: list) -> list:
    out = [{"role": "system", "content": base.plain_system(system)}] if system else []
    for m in messages:
        role = m.get("role")
        if role == "tool":
            out.append({"role": "tool", "tool_call_id": m.get("tool_call_id", ""), "content": str(m.get("content", ""))})
        elif role == "assistant" and m.get("tool_calls"):
            out.append({"role": "assistant", "content": m.get("content") or "",
                        "tool_calls": [{"id": c["id"], "type": "function",
                                        "function": {"name": c["name"],
                                                     "arguments": json.dumps(c.get("input") or {}, ensure_ascii=False)}}
                                       for c in m["tool_calls"]]})
        elif role in ("system", "user", "assistant"):
            out.append({"role": role, "content": m.get("content") or ""})
    return out


def estimar_tokens(messages: list, tools=None) -> int:
    chars = sum(len(str(m.get("content") or "")) + 16 for m in messages)
    chars += sum(len(json.dumps(m.get("tool_calls"), ensure_ascii=False)) for m in messages if m.get("tool_calls"))
    if tools:
        chars += len(json.dumps(tools, ensure_ascii=False))
    return int(chars / CHARS_POR_TOKEN) + 1


def max_saida(messages: list, tools=None, reasoning: str = "curto") -> int:
    """Teto de saída que mantém entrada + saída abaixo do TPM_ALVO (a Groq recusa com 413 acima do TPM)."""
    padrao = 4096 if reasoning == "curto" else 8192
    return max(SAIDA_MINIMA, min(padrao, TPM_ALVO - estimar_tokens(messages, tools)))


def _chat_payload(model: str, messages: list, temperature: float, tools=None, reasoning: str = "curto",
                  stream: bool = False) -> dict:
    wire_tools = [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                                    "parameters": t["input_schema"]}} for t in tools or []]
    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_completion_tokens": max_saida(messages, wire_tools, reasoning),
        "stream": stream,
    }
    if stream:
        payload["stream_options"] = {"include_usage": True}
    if wire_tools:
        payload["tools"] = wire_tools
        payload["tool_choice"] = "auto"
    if model.startswith("openai/gpt-oss"):
        payload["reasoning_effort"] = "high" if reasoning == "longo" else "low"
    return payload


def _parse_tool_calls(raw_calls) -> list:
    calls = []
    for i, c in enumerate(raw_calls or []):
        fn = (c or {}).get("function") or {}
        name = str(fn.get("name") or "").strip()
        if not name:
            continue
        args = fn.get("arguments") or "{}"
        try:
            data = json.loads(args) if isinstance(args, str) else dict(args)
        except (ValueError, TypeError):
            data = {"_invalid_json": str(args)[:500]}
        calls.append({"id": c.get("id") or f"call_{i}", "name": name, "input": data if isinstance(data, dict) else {}})
    return calls


def _usage(data) -> dict:
    u = (data or {}).get("usage") or ((data or {}).get("x_groq") or {}).get("usage") or {}
    return {"input_tokens": int(u.get("prompt_tokens") or 0), "output_tokens": int(u.get("completion_tokens") or 0)}


def _call_chat(key: str, model: str, messages: list, temperature: float, tools=None, reasoning: str = "curto"):
    body = json.dumps(_chat_payload(model, messages, temperature, tools, reasoning), ensure_ascii=False).encode("utf-8")
    _, data = _request(f"{API_BASE}/chat/completions", key, data=body,
                       content_type="application/json", timeout=CHAT_TIMEOUT)
    try:
        choice = data["choices"][0]
        message = choice["message"]
        content = message.get("content") or ""
    except (KeyError, IndexError, TypeError, AttributeError):
        raise GroqError("Resposta inesperada da Groq.", status=502)
    calls = _parse_tool_calls(message.get("tool_calls"))
    if not content.strip() and not calls:
        raise GroqError("A Groq retornou uma resposta vazia.", status=502, code="groq_empty", upstream_status=503)
    return content, calls, _usage(data), choice.get("finish_reason") or ""


def _stream_chat(key: str, model: str, messages: list, temperature: float, tools, reasoning: str, on_text):
    body = json.dumps(_chat_payload(model, messages, temperature, tools, reasoning, stream=True),
                      ensure_ascii=False).encode("utf-8")
    text, pending, usage, finish = [], {}, {"input_tokens": 0, "output_tokens": 0}, ""
    for event in _stream_request(f"{API_BASE}/chat/completions", key, body):
        u = _usage(event)
        if u["input_tokens"] or u["output_tokens"]:
            usage = u
        for choice in event.get("choices") or []:
            delta = choice.get("delta") or {}
            piece = delta.get("content")
            if piece:
                text.append(piece)
                on_text(piece)
            for tc in delta.get("tool_calls") or []:
                slot = pending.setdefault(tc.get("index", 0), {"id": "", "function": {"name": "", "arguments": ""}})
                slot["id"] = tc.get("id") or slot["id"]
                fn = tc.get("function") or {}
                slot["function"]["name"] += fn.get("name") or ""
                slot["function"]["arguments"] += fn.get("arguments") or ""
            finish = choice.get("finish_reason") or finish
    content = "".join(text)
    calls = _parse_tool_calls([pending[i] for i in sorted(pending)])
    if not content.strip() and not calls:
        raise GroqError("A Groq retornou uma resposta vazia.", status=502, code="groq_empty", upstream_status=503)
    return content, calls, usage, finish


def is_configured(cfg: dict) -> bool:
    return bool((cfg.get("groq_api_key") or "").strip())


def chat(cfg: dict, *, system: str, messages: list, tools=None, temperature: float = 0.3,
         reasoning: str = "curto", on_text=None, model: str | None = None) -> ChatResult:
    """Chamada no formato neutro (providers/base.py). Com `on_text`, a resposta chega em pedaços."""
    key = _require_key(cfg)
    primary = model or cfg.get("groq_chat_model") or "openai/gpt-oss-120b"
    fallback = cfg.get("groq_fallback_model") or ""
    wire = _to_openai_messages(system, messages)
    t0 = time.perf_counter()
    emitted = []

    def tracked(piece):
        emitted.append(piece)
        on_text(piece)

    def run(m):
        if on_text:
            return _stream_chat(key, m, wire, temperature, tools, reasoning, tracked)
        return _call_chat(key, m, wire, temperature, tools, reasoning)

    used_fallback = False
    try:
        content, calls, usage, finish = run(primary)
        used = primary
    except GroqError as err:
        if not fallback or fallback == primary or not _should_fallback(err) or emitted:
            raise
        log.warning("Modelo primário %s falhou (%s). Usando fallback %s.", primary, err.code, fallback)
        content, calls, usage, finish = run(fallback)
        used = fallback
        used_fallback = True
    return ChatResult(text=content, model=used, provider=NAME, tool_calls=calls, usage=usage,
                      latency_ms=int((time.perf_counter() - t0) * 1000), used_fallback=used_fallback,
                      stop_reason=finish)


def chat_completion(cfg: dict, messages: list, temperature: float = 0.3) -> dict:
    """Interface antiga (mensagens no formato OpenAI, sem ferramentas). Mantida por compatibilidade."""
    system = "\n\n".join(m["content"] for m in messages if m.get("role") == "system")
    rest = [m for m in messages if m.get("role") != "system"]
    r = chat(cfg, system=system, messages=rest, temperature=temperature)
    return {"text": r.text, "model": r.model, "latency_ms": r.latency_ms, "used_fallback": r.used_fallback}


def test_key(cfg: dict, key: str | None = None) -> dict:
    return test_connection(key if key is not None else cfg.get("groq_api_key", ""))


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
