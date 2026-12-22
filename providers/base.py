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

# Níveis de privacidade (docs/PRIVACIDADE.md), do mais aberto ao mais protegido.
NIVEL_PUBLICO = "publico"  # pode ir para modelos gratuitos (Groq, NVIDIA) e buscadores
NIVEL_FORTE = "forte"      # conversa, notas e memória: só modelos fortes (Claude, Gemini)
NIVEL_PERFIL = "perfil"    # perfil/termômetro (Fase 7): só modelos fortes, nunca gratuitos
NIVEL_LOCAL = "local"      # chaves, .env, banco inteiro: nunca sai do computador
NIVEIS = (NIVEL_PUBLICO, NIVEL_FORTE, NIVEL_PERFIL, NIVEL_LOCAL)


def max_nivel(niveis) -> str:
    """Nível mais protegido de uma lista (regra de ouro: na dúvida, o dado sobe de nível)."""
    best = NIVEL_PUBLICO
    for n in niveis:
        n = n if n in NIVEIS else NIVEL_LOCAL
        if NIVEIS.index(n) > NIVEIS.index(best):
            best = n
    return best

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
    fontes_enviadas: set | None = None  # ids [N#] que foram de fato no pedido, quando o contexto foi cortado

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


# Separa a parte fixa do prompt de sistema (cacheável) da parte que muda a cada mensagem.
SYSTEM_SPLIT = "\n<<<PEGASUS_DINAMICO>>>\n"


def split_system(system: str) -> tuple[str, str]:
    fixo, sep, dinamico = (system or "").partition(SYSTEM_SPLIT)
    return fixo, dinamico if sep else ""


def plain_system(system: str) -> str:
    return (system or "").replace(SYSTEM_SPLIT, "\n")
