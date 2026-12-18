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
from providers.base import (NIVEIS, NIVEL_FORTE, NIVEL_LOCAL, NIVEL_PERFIL, NIVEL_PUBLICO, ChatResult,
                            ProviderError)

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


def groq_pode_receber_conversa(cfg: dict) -> bool:
    """O Groq só recebe conversa e notas por escolha da pessoa, ou quando não há modelo forte."""
    if cfg.get("chat_provedor") == "groq" or cfg.get("groq_reserva_conversa"):
        return True
    return not any(PROVIDERS[n].is_configured(cfg) for n in STRONG)


def nivel_maximo(cfg: dict, name: str) -> str:
    """Nível mais protegido que o provedor pode receber."""
    if PROVIDERS[name].NIVEL == NIVEL_FORTE:
        return NIVEL_PERFIL
    return NIVEL_FORTE if groq_pode_receber_conversa(cfg) else NIVEL_PUBLICO


def pode_receber(cfg: dict, name: str, nivel: str) -> bool:
    if nivel not in NIVEIS or nivel == NIVEL_LOCAL:
        return False
    return NIVEIS.index(nivel) <= NIVEIS.index(nivel_maximo(cfg, name))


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
         chain: list[str] | None = None, nivel: str = NIVEL_FORTE) -> ChatResult:
    """Chama o primeiro provedor da cadeia; se falhar por motivo passageiro, tenta o próximo.

    `nivel` é o nível de privacidade mais protegido do que vai no pedido (padrão: conversa = forte).

    Não troca de provedor depois que parte da resposta já apareceu na tela (streaming).
    """
    chain = chat_chain(cfg) if chain is None else chain
    if not chain:
        raise no_provider_error()
    # Regra de privacidade aplicada no próprio cliente: provedor que não pode receber o nível do
    # conteúdo sai da cadeia, mesmo que alguém o tenha posto lá.
    allowed = [n for n in chain if pode_receber(cfg, n, nivel)]
    if not allowed:
        log.warning("Privacidade: conteúdo de nível %s recusado para %s.", nivel, ", ".join(chain))
        raise ProviderError("Pela regra de privacidade, este conteúdo não pode ir para o provedor configurado "
                            f"({', '.join(chain)}). Configure o Claude ou o Gemini.", status=400,
                            code="privacidade_recusada", retryable=False)
    chain = allowed
    import custos  # import tardio: custos usa o banco local
    if custos.bloqueia_pagos(cfg):
        free = [n for n in chain if custos.preco(cfg, n, model_for(cfg, n, role) or "") == (0.0, 0.0, 0.0)]
        if not free:
            raise ProviderError(f"Limite mensal de custo com IA (US$ {custos.limite(cfg):g}) atingido. "
                                "Aumente em Configurações ou espere o próximo mês.", status=400,
                                code="limite_mensal", retryable=False)
        chain = free
    import cota  # controle de cota e limite de uso por provedor
    livres, fora = cota.filtrar(cfg, chain)
    if not livres:
        detalhes = "; ".join(f"{n}: {m}" for n, m in fora.items())
        raise ProviderError(f"Cota de uso esgotada em todos os provedores disponíveis ({detalhes}). "
                            "Aguarde ou ajuste os limites em Configurações.", status=429,
                            code="cota_esgotada", retryable=False)
    if fora:
        log.info("Cota: %s fora da cadeia (%s).", ", ".join(fora), "; ".join(fora.values()))
    chain = livres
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
            cota.liberar(name)
            try:
                result.usage["custo_usd"] = custos.registrar(cfg, result.provider, result.model, role, result.usage)
            except Exception as e:  # registrar custo nunca derruba a conversa
                log.warning("Não foi possível registrar o custo: %s", e)
            return result
        except ProviderError as err:
            err.provider = err.provider or name
            last = err
            if err.upstream_status == 429:
                log.warning("Provedor %s avisou limite de uso; fica de fora por %s s.", name, int(cota.pausar(name)))
            if emitted or not err.retryable or i == len(chain) - 1:
                raise
            log.warning("Provedor %s falhou (%s). Tentando %s.", name, err.code, chain[i + 1])
    raise last  # pragma: no cover


def status(cfg: dict) -> dict:
    """Resumo para a tela de Configurações e o /api/health (sem chaves)."""
    chain = chat_chain(cfg)
    try:
        import cota
        sem_cota = cota.filtrar(cfg, chain)[1]
    except Exception:  # status nunca derruba a tela
        sem_cota = {}
    return {
        "configured": configured(cfg),
        "chain": chain,
        "active": chain[0] if chain else None,
        "strong_active": bool(chain) and PROVIDERS[chain[0]].NIVEL == NIVEL_FORTE,
        "sem_cota": sem_cota,
    }
