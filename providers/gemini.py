"""Pegasus — provedor Gemini (SDK oficial `google-genai`).

Modelo forte na regra de privacidade, ao lado do Claude. Enquanto o Claude não tiver chave com crédito,
é o Gemini que conversa com o Vault (se `GEMINI_API_KEY` estiver no .env).
"""
from __future__ import annotations

import logging
import time
import uuid

import config
from providers import base
from providers.base import NIVEL_FORTE, ChatResult, ProviderError, friendly_status

log = logging.getLogger("pegasus.gemini")

NAME = "gemini"
NIVEL = NIVEL_FORTE
TIMEOUT_MS = 120_000
# Conversa normal: se o Gemini não manda nada em 30 s (fila, limite de uso), desiste e deixa a cadeia de
# provedores tentar o próximo, em vez de deixar a pessoa olhando "Pensando…" por 2 minutos.
# O raciocínio longo pode ficar calado mais tempo antes do primeiro trecho.
TIMEOUT_CURTO_MS = 30_000


def is_configured(cfg: dict) -> bool:
    return bool((cfg.get("gemini_api_key") or "").strip())


def _require_key(cfg: dict) -> str:
    key = (cfg.get("gemini_api_key") or "").strip()
    if not key:
        raise ProviderError("Chave do Gemini não configurada. Abra Configurações e cole sua GEMINI_API_KEY.",
                            status=400, code="gemini_key_missing", provider=NAME, retryable=True)
    return key


def _sdk():
    try:
        from google import genai
        from google.genai import errors, types
    except ImportError:
        raise ProviderError("Biblioteca do Gemini não instalada. Rode `uv sync` na pasta do Pegasus.",
                            status=500, code="gemini_sdk_missing", provider=NAME, retryable=True)
    return genai, types, errors


def _client(key: str, timeout_ms: int = TIMEOUT_MS):
    genai, types, _ = _sdk()
    return genai.Client(api_key=key, http_options=types.HttpOptions(timeout=timeout_ms))


def _to_contents(messages: list, types) -> list:
    out = []
    for m in messages:
        role = m.get("role")
        if role == "tool":
            part = types.Part(function_response=types.FunctionResponse(
                id=m.get("tool_call_id") or None, name=m.get("name") or "",
                response={"error" if m.get("is_error") else "result": str(m.get("content", ""))}))
            if out and out[-1].role == "user" and out[-1].parts and out[-1].parts[0].function_response:
                out[-1].parts.append(part)
            else:
                out.append(types.Content(role="user", parts=[part]))
        elif role == "assistant":
            if m.get("raw_provider") == NAME and m.get("raw"):
                # Conteúdo original (com assinaturas de raciocínio, exigidas nas rodadas de ferramentas).
                out.append(types.Content.model_validate(m["raw"]))
                continue
            parts = [types.Part(text=m["content"])] if m.get("content") else []
            for c in m.get("tool_calls") or []:
                parts.append(types.Part(function_call=types.FunctionCall(id=c["id"], name=c["name"],
                                                                          args=c.get("input") or {})))
            if parts:
                out.append(types.Content(role="model", parts=parts))
        elif role == "user":
            out.append(types.Content(role="user", parts=[types.Part(text=m.get("content") or "")]))
    return out


def _config(system: str, tools, temperature: float, reasoning: str, types):
    kwargs = {
        "system_instruction": base.plain_system(system),
        "temperature": temperature,
        "max_output_tokens": 8192 if reasoning == "curto" else 32768,
        "thinking_config": types.ThinkingConfig(thinking_level="HIGH" if reasoning == "longo" else "LOW"),
    }
    if tools:
        kwargs["tools"] = [types.Tool(function_declarations=[
            types.FunctionDeclaration(name=t["name"], description=t["description"],
                                      parameters_json_schema=t["input_schema"]) for t in tools])]
        # O Pegasus executa as ferramentas ele mesmo (com as regras do Vault): nada automático no SDK.
        kwargs["automatic_function_calling"] = types.AutomaticFunctionCallingConfig(disable=True)
    return types.GenerateContentConfig(**kwargs)


def _map_error(e) -> ProviderError:
    _, _, errors = _sdk()
    if isinstance(e, errors.APIError):
        status = int(getattr(e, "code", 0) or 0)
        if status in (401, 403) or "api key" in str(e).lower():
            return ProviderError("Chave do Gemini inválida ou sem permissão. Atualize em Configurações.",
                                 status=401, code="gemini_unauthorized", upstream_status=status or 401,
                                 provider=NAME, retryable=True)
        if status == 429:
            return ProviderError("Limite de uso do Gemini atingido. Aguarde e tente de novo.", status=502,
                                 code="gemini_http_429", upstream_status=429, provider=NAME)
        if status >= 500:
            return ProviderError("O Gemini está instável no momento.", status=502, code=f"gemini_http_{status}",
                                 upstream_status=status, provider=NAME)
        msg = config.redact(getattr(e, "message", "") or str(e))[:300]
        return ProviderError("Erro do Gemini: " + msg, status=friendly_status(status or 400),
                             code=f"gemini_http_{status}", upstream_status=status, provider=NAME)
    text = str(e).lower()
    if "timed out" in text or "timeout" in text:
        return ProviderError("O Gemini demorou demais para responder (timeout).", status=504,
                             code="gemini_timeout", provider=NAME)
    return ProviderError("Sem conexão com o Gemini. Verifique sua internet.", status=502,
                         code="gemini_network", provider=NAME)


def _read_parts(parts, text: list, calls: list, kept: list, on_text=None):
    for part in parts or []:
        kept.append(part)
        if getattr(part, "thought", False):
            continue  # resumo do raciocínio: não vai para a resposta
        if part.text:
            text.append(part.text)
            if on_text:
                on_text(part.text)
        fc = part.function_call
        if fc and fc.name:
            calls.append({"id": fc.id or f"call_{uuid.uuid4().hex[:10]}", "name": fc.name,
                          "input": dict(fc.args or {})})


def _usage(meta) -> dict:
    if not meta:
        return {"input_tokens": 0, "output_tokens": 0}
    return {"input_tokens": int(meta.prompt_token_count or 0),
            "output_tokens": int(meta.candidates_token_count or 0) + int(meta.thoughts_token_count or 0)}


# Se o modelo escolhido não existe mais para a chave (404) ou bateu o limite do dia (429), tenta estes, que
# têm cota separada no plano grátis. Lista oficial: ai.google.dev/gemini-api/docs/models (dez/2026).
MODELOS_RESERVA = ("gemini-3.8-flash", "gemini-3.5-flash-lite")


def chat(cfg: dict, *, system: str, messages: list, tools=None, temperature: float = 0.3,
         reasoning: str = "curto", on_text=None, model: str | None = None) -> ChatResult:
    principal = model or cfg.get("gemini_modelo") or MODELOS_RESERVA[0]
    modelos = list(dict.fromkeys([principal, *MODELOS_RESERVA]))
    emitido = []

    def marca(piece):
        emitido.append(piece)
        on_text(piece)

    for i, m in enumerate(modelos):
        try:
            r = _chat_modelo(cfg, system=system, messages=messages, tools=tools, temperature=temperature,
                             reasoning=reasoning, on_text=marca if on_text else None, model=m)
            r.used_fallback = i > 0
            return r
        except ProviderError as err:
            troca = err.upstream_status in (404, 429) or "not found" in err.message.lower()
            if emitido or not troca or i == len(modelos) - 1 or err.code == "gemini_key_missing":
                raise
            log.warning("Gemini %s falhou (%s); tentando %s.", m, err.code, modelos[i + 1])
    raise ProviderError("O Gemini não respondeu.", provider=NAME)  # pragma: no cover


def _chat_modelo(cfg: dict, *, system: str, messages: list, tools=None, temperature: float = 0.3,
                 reasoning: str = "curto", on_text=None, model: str | None = None) -> ChatResult:
    key = _require_key(cfg)
    model = model or cfg.get("gemini_modelo") or "gemini-3.8-flash"
    _, types, _ = _sdk()
    client = _client(key, TIMEOUT_MS if reasoning == "longo" else TIMEOUT_CURTO_MS)
    contents = _to_contents(messages, types)
    conf = _config(system, tools, temperature, reasoning, types)
    t0 = time.perf_counter()
    text, calls, kept, usage, finish = [], [], [], {"input_tokens": 0, "output_tokens": 0}, ""
    try:
        if on_text:
            for chunk in client.models.generate_content_stream(model=model, contents=contents, config=conf):
                if chunk.usage_metadata:
                    usage = _usage(chunk.usage_metadata)
                for cand in chunk.candidates or []:
                    if cand.content:
                        _read_parts(cand.content.parts, text, calls, kept, on_text)
                    if cand.finish_reason:
                        finish = str(cand.finish_reason)
        else:
            resp = client.models.generate_content(model=model, contents=contents, config=conf)
            usage = _usage(resp.usage_metadata)
            cand = (resp.candidates or [None])[0]
            if cand is not None:
                if cand.content:
                    _read_parts(cand.content.parts, text, calls, kept)
                finish = str(cand.finish_reason or "")
    except ProviderError:
        raise
    except Exception as e:  # erros da API e de rede do SDK
        raise _map_error(e) from None
    content = "".join(text)
    if not content.strip() and not calls:
        raise ProviderError("O Gemini retornou uma resposta vazia.", status=502, code="gemini_empty",
                            upstream_status=503, provider=NAME)
    raw = types.Content(role="model", parts=kept).model_dump(mode="json", exclude_none=True)
    return ChatResult(text=content, model=model, provider=NAME, tool_calls=calls, usage=usage,
                      latency_ms=int((time.perf_counter() - t0) * 1000), stop_reason=finish, raw=raw)


def test_key(cfg: dict, key: str | None = None) -> dict:
    key = (key if key is not None else cfg.get("gemini_api_key") or "").strip()
    if not key:
        return {"ok": False, "error": "Chave do Gemini não configurada.", "status": 400}
    try:
        next(iter(_client(key).models.list(config={"page_size": 1})), None)
        return {"ok": True, "message": "Conexão com o Gemini validada com sucesso."}
    except Exception as e:
        err = _map_error(e)
        return {"ok": False, "error": err.message, "status": err.status}
