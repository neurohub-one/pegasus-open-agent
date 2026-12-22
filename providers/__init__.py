"""Pegasus — o "cérebro" que escolhe o modelo: Claude, Gemini, Groq, NVIDIA, modelo local e OpenCode.

A conversa vai para o primeiro modelo da cadeia que responder. Se um falhar por qualquer motivo (chave
errada, limite, fora do ar, modelo aposentado, pedido grande demais), o Pegasus passa para o próximo,
sem a pessoa precisar mexer em nada. Só não troca depois que parte da resposta já apareceu na tela.

Ordem (`CHAT_PROVEDOR=auto`): Claude, Gemini, Groq, NVIDIA, modelo local, OpenCode. Escolher um provedor
em Configurações só o põe na frente; os outros continuam como reserva.

Privacidade: os modelos gratuitos de fora (Groq, NVIDIA, OpenCode) recebem a conversa como reserva por
padrão (`MODELOS_RESERVA=todos`, pedido do Lucas em 20/12/2026: "tem que funcionar com qualquer
modelo"). Com `MODELOS_RESERVA=privados`, conversa e notas só vão para Claude, Gemini ou o modelo local
(a opção antiga `GROQ_RESERVA_CONVERSA=true` continua liberando). O modelo local nunca sai do computador.
"""
from __future__ import annotations

import logging

from providers import base, claude, gemini, groq
from providers import opencode as opencode_cli
from providers.compat import local, nvidia
from providers.base import (NIVEIS, NIVEL_FORTE, NIVEL_LOCAL, NIVEL_PERFIL, NIVEL_PUBLICO, ChatResult,
                            ProviderError)

log = logging.getLogger("pegasus.ai")

PROVIDERS = {"claude": claude, "gemini": gemini, "groq": groq, "nvidia": nvidia, "local": local,
             "opencode": opencode_cli}
STRONG = ("claude", "gemini")
LOCAIS = ("local",)  # rodam no próprio computador: nada sai do PC
PUBLICOS = ("groq", "nvidia", "opencode")  # gratuitos de fora: reserva da conversa só com a opção ligada
ORDEM = ("claude", "gemini", "groq", "nvidia", "local", "opencode")
CHOICES = ("auto",) + ORDEM
NOMES = {"claude": "Claude", "gemini": "Gemini", "groq": "Groq", "nvidia": "NVIDIA", "local": "Modelo local",
         "opencode": "OpenCode"}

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
    ok = [n for n in ORDEM if PROVIDERS[n].is_configured(cfg)]
    publicos_ok = groq_pode_receber_conversa(cfg)
    chain = [n for n in ok if n not in PUBLICOS or publicos_ok or n == pref]
    if pref in chain:
        chain.remove(pref)
        chain.insert(0, pref)
    return chain


def groq_pode_receber_conversa(cfg: dict) -> bool:
    """Os gratuitos de fora recebem conversa e notas por escolha da pessoa, ou quando não há modelo forte
    nem modelo local."""
    if cfg.get("chat_provedor") in PUBLICOS or cfg.get("groq_reserva_conversa") or cfg.get("modelos_reserva") == "todos":
        return True
    return not any(PROVIDERS[n].is_configured(cfg) for n in STRONG + ("local",))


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
    return ProviderError("Nenhum modelo de IA configurado. Abra Configurações e cole uma chave (Groq, Gemini, "
                         "NVIDIA ou Claude), ou ligue um modelo local (Ollama ou LM Studio).", status=400,
                         code="ai_key_missing", retryable=False)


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
        espera = cota.espera(cfg, chain)
        if espera is not None and espera <= ESPERA_COTA_S:  # limite por minuto: vale esperar um pouco
            log.info("Cota: todos parados por %.0f s; esperando.", espera)
            _dormir(espera + 0.5)
            livres, fora = cota.filtrar(cfg, chain)
    if not livres:
        detalhes = "; ".join(f"{NOMES.get(n, n)}: {m}" for n, m in fora.items())
        raise ProviderError(f"Todos os modelos estão no limite de uso agora ({detalhes}). "
                            "Espere um pouco ou ligue outro modelo em Configurações.", status=429,
                            code="cota_esgotada", retryable=False)
    if fora:
        log.info("Cota: %s fora da cadeia (%s).", ", ".join(fora), "; ".join(fora.values()))
    chain = livres
    emitted = []

    def tracked(piece):
        emitted.append(piece)
        on_text(piece)

    # Trava de vazamento: chave, senha, código de verificação e cartão não saem do computador. O modelo
    # local recebe o pedido como está; os de fora, a cópia limpa (vazamento.py).
    limpo = None
    falhas = []
    for i, name in enumerate(chain):
        provider = PROVIDERS[name]
        sys_envio, msgs_envio = system, messages
        if name not in LOCAIS:
            if limpo is None:
                import vazamento
                limpo = vazamento.limpar_pedido(system, messages)
                if limpo[2]:
                    log.warning("Trava de vazamento: %d texto(s) com segredo ocultado(s) antes de ir para %s.",
                                limpo[2], NOMES.get(name, name))
            sys_envio, msgs_envio = limpo[0], limpo[1]
        try:
            result = provider.chat(cfg, system=sys_envio, messages=msgs_envio, tools=tools, temperature=temperature,
                                   reasoning=reasoning, on_text=tracked if on_text else None,
                                   model=model_for(cfg, name, role))
            if tools and not result.tool_calls and result.text:
                # Modelo gratuito que escreveu a chamada de ferramenta no texto: vira chamada de verdade (as mesmas
                # validações e aprovações do brain valem) e some do texto.
                texto, chamadas = base.chamadas_em_texto(result.text, {t["name"] for t in tools})
                if chamadas:
                    log.info("%s escreveu %d chamada(s) de ferramenta no texto; aproveitadas.", NOMES.get(name, name),
                             len(chamadas))
                    result.text, result.tool_calls = texto, chamadas
            if i > 0:
                result.used_fallback = True
                result.falhas = falhas
            cota.liberar(name)
            try:
                result.usage["custo_usd"] = custos.registrar(cfg, result.provider, result.model, role, result.usage)
            except Exception as e:  # registrar custo nunca derruba a conversa
                log.warning("Não foi possível registrar o custo: %s", e)
            return result
        except ProviderError as err:
            err.provider = err.provider or name
            falhas.append((name, err))
            if err.upstream_status == 429:
                pausa = cota.pausar(name, segundos=getattr(err, "retry_after", None))
                log.warning("Provedor %s avisou limite de uso; fica de fora por %s s.", name, int(pausa))
            if emitted or i == len(chain) - 1:
                break
            log.warning("Provedor %s falhou (%s). Tentando %s.", name, err.code, chain[i + 1])
    raise _juntar(falhas)


ESPERA_COTA_S = 20


def _dormir(seg: float) -> None:
    import time
    time.sleep(seg)


def _juntar(falhas: list) -> ProviderError:
    """Um erro só, que diz o que aconteceu com cada modelo tentado."""
    if len(falhas) == 1:
        return falhas[0][1]
    ultimo = falhas[-1][1]
    partes = "; ".join(f"{NOMES.get(n, n)}: {e.message.rstrip('.')}" for n, e in falhas)
    err = ProviderError(f"Nenhum modelo respondeu. {partes}.", status=ultimo.status, code=ultimo.code,
                        upstream_status=ultimo.upstream_status, provider=ultimo.provider, retryable=False)
    err.falhas = [{"provider": n, "code": e.code, "message": e.message} for n, e in falhas]
    return err


CAMPO_CHAVE = {"claude": "anthropic_api_key", "gemini": "gemini_api_key", "groq": "groq_api_key",
               "nvidia": "nvidia_api_key"}


def testar(cfg: dict, name: str, key: str | None = None) -> dict:
    """Teste de verdade: manda "responda só ok" ao modelo e diz se ele respondeu (e qual modelo)."""
    if key and name in CAMPO_CHAVE:
        cfg = {**cfg, CAMPO_CHAVE[name]: key}
    prov = PROVIDERS[name]
    if not prov.is_configured(cfg):
        return {"ok": False, "status": 400, "error": f"{NOMES[name]} não está ligado (falta chave ou o programa)."}
    try:
        r = prov.chat(cfg, system="Responda só com a palavra ok.", messages=[{"role": "user", "content": "ok?"}],
                      temperature=0, reasoning="curto")
    except ProviderError as e:
        return {"ok": False, "status": e.status if e.status in (400, 401) else 502, "error": e.message}
    return {"ok": True, "message": f"{NOMES[name]} respondeu ({r.model}, {r.latency_ms / 1000:.1f} s)."}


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
        "nomes": {n: NOMES[n] for n in ORDEM},
        "chain": chain,
        "active": chain[0] if chain else None,
        "strong_active": bool(chain) and PROVIDERS[chain[0]].NIVEL == NIVEL_FORTE,
        "sem_cota": sem_cota,
    }
