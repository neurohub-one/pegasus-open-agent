"""Pegasus — provedor Groq (stdlib): Chat Completions com fallback, streaming, ferramentas nativas e Whisper.

Antes da Fase 1 este arquivo era o `groq_client.py`; o nome antigo continua funcionando (veja groq_client.py).
O Groq é nível "público" na regra de privacidade: só recebe a conversa como motor principal quando não há
modelo forte configurado, ou como reserva se `GROQ_RESERVA_CONVERSA=true` (docs/PRIVACIDADE.md).
"""
from __future__ import annotations

import json
import logging
import re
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


def retry_after(e) -> float | None:
    """Segundos que o provedor pediu para esperar (cabeçalho retry-after), se veio."""
    try:
        v = (e.headers or {}).get("retry-after")
        return max(float(v), 0.0) if v not in (None, "") else None
    except (TypeError, ValueError, AttributeError):
        return None


def sem_raciocinio(text: str) -> str:
    """Tira o bloco <think>...</think> que alguns modelos abertos escrevem antes da resposta."""
    return re.sub(r"<think>.*?</think>\s*", "", text or "", flags=re.S).lstrip() if "<think>" in (text or "") else (text or "")


# Limite de tokens por minuto (TPM) do plano grátis da Groq: 8 mil nos modelos de chat (console.groq.com,
# dezembro de 2026). Um pedido sozinho maior que isso é recusado na hora, por isso o Pegasus corta o
# contexto antes de mandar. Ajuste com GROQ_TPM no .env se a sua conta tiver limite maior.
TPM_PADRAO = 8000
CHARS_POR_TOKEN = 3.0  # estimativa conservadora para português com JSON
SAIDA_CURTA = 1536     # reservado para a resposta: entra na conta do limite por minuto
SAIDA_LONGA = 2400


def _estimar(wire: list, tools) -> int:
    n = len(json.dumps(wire, ensure_ascii=False))
    if tools:
        n += len(json.dumps(tools, ensure_ascii=False))
    return int(n / CHARS_POR_TOKEN) + 50


HISTORICO_RECENTE = 4    # mensagens anteriores que o corte tenta preservar (2 trocas)
HISTORICO_CHARS = 700     # tamanho de cada uma quando o pedido aperta
INDICE_CHARS = 1200       # índice do cofre quando o pedido aperta
AVISO_CORTE = "\n[contexto cortado para caber no limite da Groq]"
_FONTE_RE = re.compile(r'\n?<fonte id="(N\d{1,3})"[^>]*>.*?</fonte>\n?', re.S)
_INDICE_RE = re.compile(r"(# Índice do Vault \(todas as notas\)\n)(.*?)(?=\n<fonte |\n</vault>|\Z)", re.S)


def _encurtar_meio(texto: str, limite: int) -> str:
    """Guarda o começo e o fim: o fim é de onde um "continue" precisa partir."""
    if len(texto) <= limite:
        return texto
    return texto[: limite // 2].rstrip() + "\n…\n" + texto[-(limite // 2):].lstrip()


def _cortar_indice(texto: str) -> str:
    """Índice menor: os títulos de pasta ficam, e cada pasta guarda só as primeiras notas (as mais novas)."""
    m = _INDICE_RE.search(texto)
    if not m or len(m.group(2)) <= INDICE_CHARS:
        return texto
    linhas = m.group(2).split("\n")
    por_pasta = max(sum(1 for x in linhas if x.startswith("- ")), 1)
    while True:
        por_pasta //= 2
        saida, n = [], 0
        for linha in linhas:
            if linha.startswith("## "):
                n = 0
            elif linha.startswith("- "):
                n += 1
                if n > por_pasta:
                    continue
            saida.append(linha)
        if len("\n".join(saida)) <= INDICE_CHARS or por_pasta == 0:
            break
    return texto[: m.start(2)] + "\n".join(saida) + AVISO_CORTE + texto[m.end(2):]


def _encurtar_fontes(texto: str, limite: int) -> str:
    def troca(m):
        bloco = m.group(0)
        cabeca = bloco[: bloco.index(">") + 1]
        corpo = bloco[len(cabeca): bloco.rindex("</fonte>")]
        if len(corpo) <= limite:
            return bloco
        return f"{cabeca}{corpo[:limite].rstrip()}\n…(nota truncada)\n</fonte>\n"
    return _FONTE_RE.sub(troca, texto)


def caber(cfg: dict, system: str, messages: list, tools, max_saida: int, fator: float = 1.0):
    """Corta o pedido para caber no limite de tokens por minuto. Devolve (system, messages, max_saida, cortou).

    Ordem: o que vale menos sai primeiro (histórico antigo, índice, notas menos relevantes). A conversa recente
    e as notas mais relevantes ficam até o fim, e as instruções do prompt nunca são cortadas no meio."""
    try:
        tpm = int(cfg.get("groq_tpm") or TPM_PADRAO)
    except (TypeError, ValueError):
        tpm = TPM_PADRAO
    if tpm <= 0:
        return system, messages, max_saida, False
    teto = int(tpm * 0.9 * fator)
    max_saida = max(min(max_saida, teto // 3), 512)
    alvo = teto - max_saida
    msgs = list(messages)

    def cabe() -> bool:
        return _estimar(_to_openai_messages(system, msgs), tools) <= alvo

    if cabe():
        return system, msgs, max_saida, False

    def antigas() -> int:
        """Quantas mensagens existem antes da última pergunta do usuário."""
        return max((i for i, m in enumerate(msgs) if m.get("role") == "user"), default=0)

    def mudar(fn) -> None:
        nonlocal system
        fixo, sep, dinamico = system.partition(base.SYSTEM_SPLIT)
        system = fixo + sep + fn(dinamico) if sep else system

    # 1) histórico além das últimas trocas, depois o tamanho das que ficam
    while antigas() > HISTORICO_RECENTE and not cabe():
        msgs = msgs[1:]
    if not cabe():
        for i in range(antigas()):
            msgs[i] = {**msgs[i], "content": _encurtar_meio(str(msgs[i].get("content") or ""), HISTORICO_CHARS)}
    # 2) índice do cofre
    if not cabe():
        mudar(_cortar_indice)
    # 3) notas: encurta as longas, depois tira as menos relevantes (as últimas), deixando duas
    if not cabe():
        mudar(lambda d: _encurtar_fontes(d, 1200))
    while not cabe():
        fontes = list(_FONTE_RE.finditer(split(system)))
        if len(fontes) <= 2:
            break
        ultima = fontes[-1]
        mudar(lambda d, m=ultima: d[: m.start()] + "\n" + d[m.end():])
    if not cabe():
        mudar(lambda d: _encurtar_fontes(d, 500))
    # 4) resultados de ferramentas longos
    for i, m in enumerate(msgs):
        if cabe():
            break
        if m.get("role") == "tool" and len(str(m.get("content"))) > 1500:
            msgs[i] = {**m, "content": str(m["content"])[:1500] + "\n[cortado]"}
    # 5) só então o resto do histórico
    while antigas() > 0 and not cabe():
        msgs = msgs[1:]
    # 6) último recurso: corta o contexto pela metade
    while not cabe():
        dinamico = split(system)
        if len(dinamico) <= 400:
            break
        mudar(lambda d: d[: len(d) // 2] + AVISO_CORTE)
    return system, msgs, max_saida, True


def split(system: str) -> str:
    """A parte do prompt que muda a cada mensagem (a única que pode ser cortada)."""
    return base.split_system(system)[1]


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
        if e.code == 413 and "audio" in url:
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


def _geracao_falha(raw: bytes) -> str:
    """O texto que o modelo escreveu quando a Groq recusa com "tool_use_failed" (campo failed_generation)."""
    try:
        err = json.loads(raw.decode("utf-8", errors="replace")).get("error") or {}
    except (ValueError, AttributeError):
        return ""
    if isinstance(err, dict) and err.get("code") == "tool_use_failed":
        return str(err.get("failed_generation") or "")[:20000]
    return ""


def _http_error(e: urllib.error.HTTPError) -> GroqError:
    try:
        raw = e.read()
    except Exception:
        raw = b""
    detail = config.redact(_error_detail(raw))
    status = e.code
    if status == 400 and ("tool_use_failed" in raw.decode("utf-8", errors="replace")
                          or "failed to call a function" in detail.lower()):
        # O modelo escreveu a chamada de ferramenta errada. O texto que ele escreveu volta no erro: o chat tenta
        # aproveitar a chamada; se não der, passa para o outro modelo da Groq em vez de mostrar erro.
        err = GroqError("O modelo da Groq errou o formato da chamada de ferramenta.", status=502,
                        code="groq_ferramenta", upstream_status=400)
        err.geracao = _geracao_falha(raw)
        return err
    if status == 401:
        return GroqError("Chave Groq inválida ou expirada. Atualize em Configurações.",
                         status=401, code="groq_unauthorized", upstream_status=401)
    if status == 413 or (status == 400 and "reduce your message size" in detail.lower()):
        err = GroqError("O pedido ficou grande demais para o limite por minuto da Groq.", status=400,
                        code="groq_grande", upstream_status=413)
        return err
    if status == 429:
        msg = "Limite de uso da Groq atingido. Aguarde alguns segundos e tente de novo."
    elif status >= 500:
        msg = "A Groq está instável no momento. Tente novamente em instantes."
    else:
        msg = "Erro da Groq: " + (detail or f"HTTP {status}")
    err = GroqError(msg, status=502 if status >= 500 or status == 429 else 400,
                    code=f"groq_http_{status}", upstream_status=status)
    if status == 429:
        err.retry_after = retry_after(e)
    return err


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
    if err.code == "groq_ferramenta":  # o outro modelo costuma acertar o formato da chamada
        return True
    s = err.upstream_status
    if s in (429, 503, 404, 500, 502, 504):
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


def _chat_payload(model: str, messages: list, temperature: float, tools=None, reasoning: str = "curto",
                  stream: bool = False, max_saida: int | None = None) -> dict:
    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_completion_tokens": max_saida or (4096 if reasoning == "curto" else 8192),
        "stream": stream,
    }
    if stream:
        payload["stream_options"] = {"include_usage": True}
    if tools:
        payload["tools"] = [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                                               "parameters": t["input_schema"]}} for t in tools]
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


def _call_chat(key: str, model: str, messages: list, temperature: float, tools=None, reasoning: str = "curto",
               max_saida: int | None = None):
    body = json.dumps(_chat_payload(model, messages, temperature, tools, reasoning, max_saida=max_saida),
                      ensure_ascii=False).encode("utf-8")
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


def _stream_chat(key: str, model: str, messages: list, temperature: float, tools, reasoning: str, on_text,
                 max_saida: int | None = None):
    body = json.dumps(_chat_payload(model, messages, temperature, tools, reasoning, stream=True, max_saida=max_saida),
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


MODELOS_PADRAO = ("openai/gpt-oss-120b", "qwen/qwen3.8-27b")  # console.groq.com/docs/models, dez/2026
ESPERA_CURTA_S = 8  # 429 com pedido de espera curto: espera e tenta de novo no mesmo modelo


def chat(cfg: dict, *, system: str, messages: list, tools=None, temperature: float = 0.3,
         reasoning: str = "curto", on_text=None, model: str | None = None, dormir=time.sleep) -> ChatResult:
    """Chamada no formato neutro (providers/base.py). Com `on_text`, a resposta chega em pedaços.

    Antes de mandar, corta o contexto para caber no limite de tokens por minuto da conta (`caber`). Se a Groq
    ainda recusar por tamanho, tenta uma vez com metade do espaço. Um 429 com espera curta espera e repete.
    """
    key = _require_key(cfg)
    primary = model or cfg.get("groq_chat_model") or "openai/gpt-oss-120b"
    fallback = cfg.get("groq_fallback_model") or ""
    t0 = time.perf_counter()
    emitted = []
    enviadas: dict = {"fontes": None}

    def tracked(piece):
        emitted.append(piece)
        on_text(piece)

    def run(m, fator=1.0):
        sys_, msgs, max_saida, cortou = caber(cfg, system, messages, tools,
                                              SAIDA_CURTA if reasoning == "curto" else SAIDA_LONGA, fator)
        if cortou:
            log.info("Groq: contexto cortado para caber no limite por minuto (%s).", m)
        # Que notas o modelo de fato recebeu: as citações e o conferente valem só sobre elas.
        enviadas["fontes"] = set(re.findall(r'<fonte id="(N\d{1,3})"', sys_)) if cortou else None
        wire = _to_openai_messages(sys_, msgs)
        for tentativa in range(2):
            try:
                if on_text:
                    return _stream_chat(key, m, wire, temperature, tools, reasoning, tracked, max_saida)
                return _call_chat(key, m, wire, temperature, tools, reasoning, max_saida)
            except GroqError as err:
                if err.code == "groq_ferramenta" and tools and not emitted:
                    _texto, chamadas = base.chamadas_em_texto(getattr(err, "geracao", ""),
                                                              {t["name"] for t in tools})
                    if chamadas:
                        log.info("Groq recusou a chamada de ferramenta de %s; aproveitada do texto.", m)
                        return "", chamadas, {"input_tokens": 0, "output_tokens": 0}, "tool_calls"
                ra = getattr(err, "retry_after", None)
                if (tentativa == 0 and err.upstream_status == 429 and ra is not None and ra <= ESPERA_CURTA_S
                        and not emitted):
                    log.info("Groq pediu %.1f s de espera; tentando de novo.", ra)
                    dormir(ra + 0.5)
                    continue
                raise

    def run_menor(m):
        try:
            return run(m)
        except GroqError as err:
            if err.code != "groq_grande" or emitted:
                raise
            log.warning("Groq recusou o tamanho do pedido; tentando com metade do contexto.")
            return run(m, 0.5)

    # Modelo do .env primeiro, depois a reserva e, por último, os padrões atuais (um .env antigo pode ter
    # um modelo que a Groq aposentou).
    modelos = list(dict.fromkeys(m for m in (primary, fallback, *MODELOS_PADRAO) if m))
    for i, m in enumerate(modelos):
        try:
            content, calls, usage, finish = run_menor(m)
            used = m
            break
        except GroqError as err:
            if i == len(modelos) - 1 or not _should_fallback(err) or emitted:
                raise
            log.warning("Modelo %s falhou (%s). Tentando %s.", m, err.code, modelos[i + 1])
    used_fallback = used != primary
    return ChatResult(text=content, model=used, provider=NAME, tool_calls=calls, usage=usage,
                      latency_ms=int((time.perf_counter() - t0) * 1000), used_fallback=used_fallback,
                      stop_reason=finish, fontes_enviadas=enviadas["fontes"])


def chat_completion(cfg: dict, messages: list, temperature: float = 0.3) -> dict:
    """Interface antiga (mensagens no formato OpenAI, sem ferramentas). Mantida por compatibilidade."""
    import vazamento  # mesma trava do providers.chat: este caminho antigo vai direto para a Groq
    system = "\n\n".join(m["content"] for m in messages if m.get("role") == "system")
    rest = [m for m in messages if m.get("role") != "system"]
    system, rest, _n = vazamento.limpar_pedido(system, rest)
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
