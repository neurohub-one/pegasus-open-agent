"""Pegasus — roteador (Fase 1): decide, antes de chamar o modelo, se a pergunta pede raciocínio curto
ou longo. Regras simples e explicáveis, feitas pelo Python (sem custo de chamada extra).

O botão "Pensar mais" da tela força o longo. O modelo usado é sempre o orquestrador (modelo forte);
o raciocínio muda o esforço (Claude), o nível de pensamento (Gemini) ou o reasoning_effort (Groq).
"""
from __future__ import annotations

import re

import vault

# Radicais que indicam decisão, comparação, estratégia ou assunto sério (dinheiro, saúde, contrato).
LONGO = ("decid", "decis", "compar", "estrateg", "planej", "plano", "analis", "prioriz", "risco",
         "invest", "dinheiro", "financ", "contrat", "saude", "juridic", "vale a pena",
         "pros e contras", "melhor opcao", "qual escolher", "devo ")
LONG_MESSAGE = 600


def decidir(message: str, mode: str = "rapido", forcar: str | None = None) -> dict:
    if forcar in ("curto", "longo"):
        return {"raciocinio": forcar, "motivo": "escolhido na tela"}
    if mode == "avaliar":
        return {"raciocinio": "longo", "motivo": "modo Avaliar & Decidir"}
    text = vault.normalize_text(message)
    hit = next((k for k in LONGO if k in text), None)
    if hit:
        return {"raciocinio": "longo", "motivo": f"pergunta de julgamento ({hit.strip()})"}
    if len(message) > LONG_MESSAGE or len(re.findall(r"\?", message)) >= 3:
        return {"raciocinio": "longo", "motivo": "pergunta longa"}
    return {"raciocinio": "curto", "motivo": "conversa rápida"}


# Fase 2: sinais de que a mensagem pede informação da web. Vira só uma DICA no prompt; quem decide chamar
# a ferramenta pesquisar_web continua sendo o orquestrador.
PESQUISA = ("pesquis", "procura na internet", "busca na internet", "na internet", "na web", "google",
            "noticia", "preco atual", "precos atuais", "cotacao", "versao mais recente", "ultima versao",
            "lancamento", "hoje em dia", "atualmente", "fontes", "referencias", "estado da arte")
PROFUNDO = ("a fundo", "profund", "detalhad", "completa", "hyper research", "relatorio")


def pesquisa(message: str) -> str | None:
    """None, "rapido" ou "profundo"."""
    text = vault.normalize_text(message)
    if not any(k in text for k in PESQUISA):
        return None
    return "profundo" if any(k in text for k in PROFUNDO) else "rapido"
