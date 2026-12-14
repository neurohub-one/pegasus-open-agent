"""Tipos comuns aos provedores de IA do Pegasus (Claude, Gemini, Groq).

Formato neutro de mensagens (o que o `brain` monta e cada provedor converte para o seu formato):

- ``{"role": "user", "content": "texto"}``
- ``{"role": "assistant", "content": "texto", "tool_calls": [{"id", "name", "input"}], "raw": ..., "raw_provider": ...}``
  (``raw`` guarda o conteúdo original do provedor, que o Claude e o Gemini exigem de volta numa rodada
  de ferramentas: blocos de raciocínio e assinaturas. Só é usado pelo mesmo provedor que o gerou.)
- ``{"role": "tool", "tool_call_id": "...", "name": "...", "content": "resultado em texto"}``

Ferramentas neutras: ``{"name", "description", "input_schema"}`` (JSON Schema).
"""
from __future__ import annotations

from dataclasses import dataclass, field

# Níveis de privacidade (docs/PRIVACIDADE.md): até onde um provedor pode receber dados.
NIVEL_FORTE = "forte"      # Claude e Gemini: podem receber conversa, notas e memória
NIVEL_PUBLICO = "publico"  # Groq e NVIDIA: só conteúdo público, salvo decisão explícita do usuário

REASONING = ("curto", "longo")


class ProviderError(Exception):
    """Erro de um provedor de IA, já com mensagem amigável em português e sem segredos."""

    def __init__(self, message: str, status: int = 502, code: str = "ai_error", upstream_status=None,
                 provider: str = "", retryable: bool | None = None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code
        self.upstream_status = upstream_status
        self.provider = provider
        if retryable is None:
            retryable = upstream_status in (408, 429, 500, 502, 503, 504, 529) or code.endswith(
                ("_timeout", "_network", "_empty"))
        self.retryable = retryable


@dataclass
class ChatResult:
    text: str
    model: str
    provider: str
    tool_calls: list = field(default_factory=list)  # [{"id", "name", "input"}]
    usage: dict = field(default_factory=lambda: {"input_tokens": 0, "output_tokens": 0})
    latency_ms: int = 0
    used_fallback: bool = False
    stop_reason: str = ""
    raw: object = None  # conteúdo original do assistente (para rodadas de ferramentas no mesmo provedor)

    def assistant_message(self) -> dict:
        msg = {"role": "assistant", "content": self.text, "tool_calls": list(self.tool_calls),
               "raw": self.raw, "raw_provider": self.provider}
        return msg


def friendly_status(upstream: int) -> int:
    """Status HTTP que o Pegasus devolve ao navegador para um erro do provedor."""
    if upstream == 401:
        return 401
    if upstream >= 500 or upstream in (408, 429, 529):
        return 502
    return 400
