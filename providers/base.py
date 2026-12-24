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


# ------------------------------------------------------------------ chamada de ferramenta escrita como texto
#
# Modelos gratuitos (Groq, NVIDIA, modelos locais) às vezes escrevem a chamada de ferramenta no texto em vez de
# mandá-la no campo próprio: "<function=create_note>{...}</function>", "<tool_call>{"name": ...}</tool_call>" ou
# "<function=x><parameter=y>valor</parameter></function>". A Groq ainda recusa o pedido com erro 400
# "tool_use_failed" quando isso acontece. Sem tratar, a pessoa via o erro ou o texto cru e nada era feito.
# Ideia do Open Ultron (_text_tool_calls em ultron_brain.py, Apache 2.0; créditos em THIRD_PARTY_NOTICES.md).
# Só vira chamada o que tem o nome de uma ferramenta oferecida naquela rodada; o resto fica como texto.

import json as _json  # noqa: E402
import re as _re  # noqa: E402

_TOOL_CALL_JSON = _re.compile(r"<tool_call>\s*(\{.*?\})\s*(?:</tool_call>|$)", _re.S)
_FUNCTION = _re.compile(r"<function[=\s]+[\"']?([\w.\-]+)[\"']?\s*>?(.*?)(?:</function>|(?=<function[=\s])|$)", _re.S)
_PARAM = _re.compile(r"<parameter[=\s]+[\"']?([\w.\-]+)[\"']?\s*>(.*?)</parameter>", _re.S)
INICIO_CHAMADA_TEXTO = _re.compile(r"<(?:tool_call|function[=\s])", _re.I)


def _valor(v: str):
    v = v.strip()
    try:
        return _json.loads(v)
    except ValueError:
        return v


def _objeto(texto: str) -> dict | None:
    texto = texto.strip()
    if not texto.startswith("{"):
        return None
    try:
        dado = _json.JSONDecoder().raw_decode(texto)[0]
    except ValueError:
        return None
    return dado if isinstance(dado, dict) else None


def chamadas_em_texto(texto: str, nomes) -> tuple[str, list]:
    """(texto sem as chamadas, [{"id", "name", "input"}]) das chamadas escritas no texto, só de ferramentas em
    `nomes`. Sem chamada válida, devolve o texto como veio e lista vazia."""
    nomes = set(nomes or ())
    if not texto or not nomes or not INICIO_CHAMADA_TEXTO.search(texto):
        return texto, []
    calls, trechos = [], []
    for m in _TOOL_CALL_JSON.finditer(texto):
        dado = _objeto(m.group(1))
        if not dado:
            continue
        nome = str(dado.get("name") or "")
        args = dado.get("arguments", dado.get("parameters", {}))
        if isinstance(args, str):
            args = _objeto(args) or {}
        if nome in nomes and isinstance(args, dict):
            calls.append({"id": f"texto_{len(calls)}", "name": nome, "input": args})
            trechos.append(m.span())
    if not calls:
        for m in _FUNCTION.finditer(texto):
            nome, corpo = m.group(1), m.group(2) or ""
            if nome not in nomes:
                continue
            args = _objeto(corpo)
            if args is None:
                args = {k: _valor(v) for k, v in _PARAM.findall(corpo)}
            calls.append({"id": f"texto_{len(calls)}", "name": nome, "input": args})
            trechos.append(m.span())
    if not calls:
        return texto, []
    limpo, fim = [], 0
    for a, b in trechos:
        limpo.append(texto[fim:a])
        fim = b
    limpo.append(texto[fim:])
    resto = _re.sub(r"</?tool_call>", "", "".join(limpo))
    return resto.strip(), calls
