"""Pesquisa — regra de quem decide e quem auxilia (PEGASUS-REFINAMENTO.md, "Regra: quem decide e quem auxilia").

Regra simples: se a resposta já está escrita em algum lugar, o modelo menor acha e organiza. Se precisa de
julgamento, o modelo forte entra.

- Auxiliares (Groq; NVIDIA quando entrar no Python): plano de buscas, filtro de páginas, resumo com fonte,
  lista de contradições e lacunas. Nunca recomendam nem decidem.
- Decisores (Claude, Gemini): pesam fontes que se contradizem, recomendam, concluem e respondem.

O executor da pesquisa vira "forte" (o modelo forte faz todas as etapas) quando o usuário pede, quando o
assunto é sério (dinheiro, saúde, contratos) ou quando o orquestrador pede. Essa checagem é do Python, sobre
textos que não saem do computador.
"""
from __future__ import annotations

import re

import providers
import vault

AUXILIAR = "auxiliar"
FORTE = "forte"
EXECUTORES = (AUXILIAR, FORTE)

# Provedores que podem ser auxiliares, na ordem de preferência (gratuitos primeiro).
AUXILIARES = ("groq",)

PEDIDO_FORTE = re.compile(
    r"\b(pesquis\w*|procur\w*|busc\w*)\s+(voce|vc|tu)\s+mesm[oa]\b|\b(voce|vc)\s+mesm[oa]\s+(pesquis|procur|busc)\w*"
    r"|\bsem\s+(modelo|ia)s?\s+(gratuit|menor)\w*")

# Radicais de assunto sério (comparados sem acento e em minúsculas).
SERIO = ("dinheiro", "invest", "financ", "emprestim", "divida", "juros", "imposto", "tribut", "aposentad",
         "previdenc", "salario", "saude", "medic", "remedio", "doenc", "sintoma", "tratamento", "diagnost",
         "dosagem", "gravidez", "contrat", "juridic", "processo judicial", "advogad", "lei ", "clausula",
         "acao judicial")


def assunto_serio(texto: str) -> str | None:
    t = vault.normalize_text(texto) + " "
    return next((k.strip() for k in SERIO if k in t), None)


def decidir_executor(mensagem_usuario: str, pergunta: str, pedido: str | None = None) -> tuple[str, str]:
    """(executor, motivo). `pedido` é o que o orquestrador pediu na ferramenta."""
    if PEDIDO_FORTE.search(vault.normalize_text(mensagem_usuario or "")):
        return FORTE, "você pediu que o modelo forte pesquisasse"
    serio = assunto_serio(pergunta) or assunto_serio(mensagem_usuario or "")
    if serio:
        return FORTE, f"assunto sério ({serio})"
    if pedido == FORTE:
        return FORTE, "o orquestrador pediu (raciocínio pesado)"
    return AUXILIAR, "busca de fatos: modelos gratuitos buscam e resumem"


def cadeia(cfg: dict, executor: str, provider_forte: str) -> tuple[list[str], str, str]:
    """(cadeia de provedores, papel, observação) para as etapas da pesquisa.

    Auxiliar: Groq primeiro; se ele falhar ou não existir, o modelo forte no papel "rápido" (Claude Haiku
    ou o Gemini). Forte: o provedor da conversa no papel "especialista" (Claude Sonnet ou o Gemini).
    """
    forte_ok = provider_forte in providers.PROVIDERS and providers.PROVIDERS[provider_forte].is_configured(cfg)
    if executor == FORTE:
        if not forte_ok:
            return [], "especialista", "nenhum modelo configurado"
        obs = "" if provider_forte in providers.STRONG else "sem modelo forte configurado: quem pesquisa é o Groq"
        return [provider_forte], "especialista", obs
    aux = [n for n in AUXILIARES if providers.PROVIDERS[n].is_configured(cfg)]
    chain = aux + ([provider_forte] if forte_ok and provider_forte not in aux else [])
    obs = "" if aux else "sem modelo gratuito configurado: o modelo forte fez as etapas no papel rápido"
    return chain, "rapido", obs
