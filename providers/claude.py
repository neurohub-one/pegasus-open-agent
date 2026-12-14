"""Pegasus — provedor Claude (API da Anthropic, SDK oficial `anthropic`).

Opcional: sem `ANTHROPIC_API_KEY` no .env ele fica desligado e o Pegasus usa o Gemini ou o Groq.
Divisão de modelos (proposta da Fase 0): Opus 5.5 orquestra e decide, Sonnet 5.5 para especialistas e
conferente, Haiku 5.5 para roteador e resumos. Os nomes ficam no .env (CLAUDE_MODELO_*).
"""
from __future__ import annotations

import logging
import time

import config
from providers import base
from providers.base import NIVEL_FORTE, ChatResult, ProviderError, friendly_status

log = logging.getLogger("pegasus.claude")

NAME = "claude"
NIVEL = NIVEL_FORTE
TIMEOUT = 120
# Recusa por segurança: o próprio servidor da Anthropic tenta de novo num modelo de reserva.
FALLBACK_BETA = "server-side-fallback-2026-07-01"
FALLBACK_MODELS = ("claude-opus-5-5", "claude-sonnet-5-5")


def is_configured(cfg: dict) -> bool:
    return bool((cfg.get("anthropic_api_key") or "").strip())


def _client(key: str):
    try:
        import anthropic
    except ImportError:  # dependência não instalada (rode `uv sync`)
        raise ProviderError("Biblioteca do Claude não instalada. Rode `uv sync` na pasta do Pegasus.",
                            status=500, code="claude_sdk_missing", provider=NAME, retryable=True)
    return anthropic.Anthropic(api_key=key, timeout=TIMEOUT, max_retries=1)


def _require_key(cfg: dict) -> str:
    key = (cfg.get("anthropic_api_key") or "").strip()
    if not key:
        raise ProviderError("Chave do Claude não configurada. Abra Configurações e cole sua ANTHROPIC_API_KEY.",
                            status=400, code="claude_key_missing", provider=NAME, retryable=True)
    return key


def _to_claude_messages(messages: list) -> list:
    out = []
    for m in messages:
        role = m.get("role")
        if role == "tool":
            block = {"type": "tool_result", "tool_use_id": m.get("tool_call_id", ""),
                     "content": str(m.get("content", ""))}
            if m.get("is_error"):
                block["is_error"] = True
            # Todos os resultados de uma rodada vão numa única mensagem do usuário.
            if out and out[-1]["role"] == "user" and isinstance(out[-1]["content"], list) \
                    and out[-1]["content"] and out[-1]["content"][0].get("type") == "tool_result":
                out[-1]["content"].append(block)
            else:
                out.append({"role": "user", "content": [block]})
        elif role == "assistant":
            if m.get("raw_provider") == NAME and m.get("raw"):
                out.append({"role": "assistant", "content": m["raw"]})  # inclui blocos de raciocínio
                continue
            blocks = [{"type": "text", "text": m["content"]}] if m.get("content") else []
            for c in m.get("tool_calls") or []:
                blocks.append({"type": "tool_use", "id": c["id"], "name": c["name"], "input": c.get("input") or {}})
            if blocks:
                out.append({"role": "assistant", "content": blocks})
        elif role == "user":
            out.append({"role": "user", "content": m.get("content") or ""})
    return out


def _system_blocks(system: str) -> list:
    fixo, dinamico = base.split_system(system)
    blocks = [{"type": "text", "text": fixo, "cache_control": {"type": "ephemeral"}}]
    if dinamico.strip():
        blocks.append({"type": "text", "text": dinamico})
    return blocks


def _params(model: str, system: str, messages: list, tools, reasoning: str, stream: bool) -> dict:
    params = {
        "model": model,
        "max_tokens": 64000 if stream else 16000,
        # Cache do prompt: só a parte fixa leva cache_control; data e contexto do Vault vêm depois.
        "system": _system_blocks(system),
        "messages": _to_claude_messages(messages),
        # Raciocínio adaptativo sempre ligado nesses modelos; o esforço controla curto/longo.
        "output_config": {"effort": "high" if reasoning == "longo" else "low"},
    }
    if tools:
        params["tools"] = [{"name": t["name"], "description": t["description"], "input_schema": t["input_schema"],
                            **({"eager_input_streaming": True} if stream else {})} for t in tools]
    if model in FALLBACK_MODELS:
        params["betas"] = [FALLBACK_BETA]
        params["fallbacks"] = "default"
    return params


def _map_error(e) -> ProviderError:
    import anthropic
    if isinstance(e, anthropic.AuthenticationError):
        return ProviderError("Chave do Claude inválida ou expirada. Atualize em Configurações.", status=401,
                             code="claude_unauthorized", upstream_status=401, provider=NAME, retryable=True)
    if isinstance(e, anthropic.RateLimitError):
        return ProviderError("Limite de uso do Claude atingido. Aguarde e tente de novo.", status=502,
                             code="claude_http_429", upstream_status=429, provider=NAME)
    if isinstance(e, anthropic.APITimeoutError):
        return ProviderError("O Claude demorou demais para responder (timeout).", status=504,
                             code="claude_timeout", provider=NAME)
    if isinstance(e, anthropic.APIConnectionError):
        return ProviderError("Sem conexão com o Claude. Verifique sua internet.", status=502,
                             code="claude_network", provider=NAME)
    if isinstance(e, anthropic.APIStatusError):
        status = int(getattr(e, "status_code", 500) or 500)
        if status == 402 or "credit" in str(getattr(e, "message", "")).lower():
            return ProviderError("Sem crédito na conta do Claude. Adicione crédito no console da Anthropic.",
                                 status=400, code="claude_sem_credito", upstream_status=status, provider=NAME,
                                 retryable=True)
        msg = ("O Claude está instável no momento." if status >= 500
               else "Erro do Claude: " + config.redact(getattr(e, "message", "") or f"HTTP {status}")[:300])
        return ProviderError(msg, status=friendly_status(status), code=f"claude_http_{status}",
                             upstream_status=status, provider=NAME)
    return ProviderError("Falha inesperada ao chamar o Claude.", status=502, code="claude_error", provider=NAME)


def _result(message, t0: float) -> ChatResult:
    text, calls = [], []
    for block in message.content:
        if block.type == "text":
            text.append(block.text)
        elif block.type == "tool_use":
            calls.append({"id": block.id, "name": block.name,
                          "input": block.input if isinstance(block.input, dict) else {}})
    stop = message.stop_reason or ""
    if stop == "max_tokens" and calls:
        calls = []  # entrada da ferramenta pode ter vindo cortada: não executa
    if stop == "refusal":
        text = ["O Claude recusou este pedido por segurança. Reformule ou tente outro modelo."]
        calls = []
    u = message.usage
    usage = {"input_tokens": int(getattr(u, "input_tokens", 0) or 0)
             + int(getattr(u, "cache_read_input_tokens", 0) or 0)
             + int(getattr(u, "cache_creation_input_tokens", 0) or 0),
             "output_tokens": int(getattr(u, "output_tokens", 0) or 0),
             "cache_read_input_tokens": int(getattr(u, "cache_read_input_tokens", 0) or 0),
             "cache_creation_input_tokens": int(getattr(u, "cache_creation_input_tokens", 0) or 0)}
    raw = [b.model_dump(exclude_none=True) for b in message.content]
    return ChatResult(text="".join(text), model=message.model, provider=NAME, tool_calls=calls, usage=usage,
                      latency_ms=int((time.perf_counter() - t0) * 1000), stop_reason=stop, raw=raw)


def chat(cfg: dict, *, system: str, messages: list, tools=None, temperature: float = 0.3,
         reasoning: str = "curto", on_text=None, model: str | None = None) -> ChatResult:
    """`temperature` é ignorada: os modelos Claude atuais não aceitam esse parâmetro."""
    key = _require_key(cfg)
    model = model or cfg.get("claude_modelo_orquestrador") or "claude-opus-5-5"
    client = _client(key)
    params = _params(model, system, messages, tools, reasoning, stream=bool(on_text))
    api = client.beta.messages if "betas" in params else client.messages
    t0 = time.perf_counter()
    import anthropic
    try:
        if on_text:
            with api.stream(**params) as stream:
                for piece in stream.text_stream:
                    on_text(piece)
                message = stream.get_final_message()
        else:
            message = api.create(**params)
    except anthropic.APIError as e:
        raise _map_error(e) from None
    except ValueError as e:  # JSON de ferramenta impossível de ler no streaming
        raise ProviderError(f"Resposta do Claude com ferramenta malformada: {e}", status=502,
                            code="claude_tool_json", provider=NAME) from None
    return _result(message, t0)


def test_key(cfg: dict, key: str | None = None) -> dict:
    key = (key if key is not None else cfg.get("anthropic_api_key") or "").strip()
    if not key:
        return {"ok": False, "error": "Chave do Claude não configurada.", "status": 400}
    import anthropic
    try:
        _client(key).models.list(limit=1)
        return {"ok": True, "message": "Conexão com o Claude validada com sucesso."}
    except anthropic.APIError as e:
        err = _map_error(e)
        return {"ok": False, "error": err.message, "status": err.status}

