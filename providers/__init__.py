"""Pegasus — cliente de IA com vários provedores (Fase 1): Claude, Gemini e Groq.

Quem conversa com o Vault é sempre um modelo forte quando houver um configurado:

1. `CHAT_PROVEDOR=auto` (padrão): Claude se tiver chave, senão Gemini.
2. Se o modelo forte falhar (fora do ar, limite, sem crédito), tenta o outro modelo forte.
3. O Groq só recebe a conversa:
   - quando nenhum modelo forte está configurado (situação de antes da Fase 1), ou
   - quando o usuário escolhe `CHAT_PROVEDOR=groq`, ou
   - como reserva do modelo forte, SÓ se `GROQ_RESERVA_CONVERSA=true` (decisão em aberto em
     docs/PRIVACIDADE.md; padrão desligado).
"""
from __future__ import annotations

import logging

from providers import claude, gemini, groq
from providers.base import NIVEL_FORTE, ChatResult, ProviderError

log = logging.getLogger("pegasus.ai")

PROVIDERS = {"claude": claude, "gemini": gemini, "groq": groq}
STRONG = ("claude", "gemini")
CHOICES = ("auto", "claude", "gemini", "groq")

# Divisão de modelos do Claude por papel (proposta do PR da Fase 0).
ROLE_KEYS = {
    "orquestrador": "claude_modelo_orquestrador",  # conversa, decisões e notas da matriz
    "especialista": "claude_modelo_especialista",  # especialistas e conferente
    "rapido": "claude_modelo_rapido",              # roteador e resumos
}


def get(name: str):
    return PROVIDERS[name]


def configured(cfg: dict) -> list[str]:
    return [n for n, p in PROVIDERS.items() if p.is_configured(cfg)]


def chat_chain(cfg: dict) -> list[str]:
    """Ordem de provedores para a conversa, já aplicando a regra de privacidade."""
    pref = cfg.get("chat_provedor") or "auto"
    strong = [n for n in STRONG if PROVIDERS[n].is_configured(cfg)]
    if pref in strong:
        strong.remove(pref)
        strong.insert(0, pref)
    groq_ok = groq.is_configured(cfg)
    if pref == "groq" and groq_ok:
        return ["groq"] + strong
    if not strong:
        return ["groq"] if groq_ok else []
    if groq_ok and cfg.get("groq_reserva_conversa"):
        return strong + ["groq"]
    return strong


def model_for(cfg: dict, provider: str, role: str = "orquestrador") -> str | None:
    if provider == "claude":
        return cfg.get(ROLE_KEYS.get(role, "claude_modelo_orquestrador")) or None
    if provider == "gemini":
        return cfg.get("gemini_modelo") or None
    return None  # Groq: modelo principal + fallback configurados no próprio provedor


def no_provider_error() -> ProviderError:
    return ProviderError("Nenhuma chave de IA configurada. Abra Configurações e cole a chave do Claude, "
                         "do Gemini ou da Groq.", status=400, code="ai_key_missing", retryable=False)


def chat(cfg: dict, *, system: str, messages: list, tools=None, temperature: float = 0.3,
         reasoning: str = "curto", on_text=None, role: str = "orquestrador",
         chain: list[str] | None = None) -> ChatResult:
    """Chama o primeiro provedor da cadeia; se falhar por motivo passageiro, tenta o próximo.

    Não troca de provedor depois que parte da resposta já apareceu na tela (streaming).
    """
    chain = chat_chain(cfg) if chain is None else chain
    if not chain:
        raise no_provider_error()
    emitted = []

    def tracked(piece):
        emitted.append(piece)
        on_text(piece)

    last = None
    for i, name in enumerate(chain):
        provider = PROVIDERS[name]
        try:
            result = provider.chat(cfg, system=system, messages=messages, tools=tools, temperature=temperature,
                                   reasoning=reasoning, on_text=tracked if on_text else None,
                                   model=model_for(cfg, name, role))
            if i > 0:
                result.used_fallback = True
            return result
        except ProviderError as err:
            err.provider = err.provider or name
            last = err
            if emitted or not err.retryable or i == len(chain) - 1:
                raise
            log.warning("Provedor %s falhou (%s). Tentando %s.", name, err.code, chain[i + 1])
    raise last  # pragma: no cover


def status(cfg: dict) -> dict:
    """Resumo para a tela de Configurações e o /api/health (sem chaves)."""
    chain = chat_chain(cfg)
    return {
        "configured": configured(cfg),
        "chain": chain,
        "active": chain[0] if chain else None,
        "strong_active": bool(chain) and PROVIDERS[chain[0]].NIVEL == NIVEL_FORTE,
    }
