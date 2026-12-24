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
         "invest", "financ", "contrat", "saude", "juridic", "vale a pena",
         "pros e contras", "melhor opcao", "qual escolher")
# Palavras comuns demais sozinhas: só pedem raciocínio longo dentro de uma pergunta.
LONGO_PERGUNTA = ("dinheiro", "devo ")
LONG_MESSAGE = 600


def decidir(message: str, mode: str = "rapido", forcar: str | None = None) -> dict:
    if forcar in ("curto", "longo"):
        return {"raciocinio": forcar, "motivo": "escolhido na tela"}
    if mode == "avaliar":
        return {"raciocinio": "longo", "motivo": "modo Avaliar & Decidir"}
    text = vault.normalize_text(message)
    hit = next((k for k in LONGO if k in text), None)
    if hit is None and "?" in message:
        hit = next((k for k in LONGO_PERGUNTA if k in text), None)
    if hit:
        return {"raciocinio": "longo", "motivo": f"pergunta de julgamento ({hit.strip()})"}
    if len(message) > LONG_MESSAGE or len(re.findall(r"\?", message)) >= 3:
        return {"raciocinio": "longo", "motivo": "pergunta longa"}
    return {"raciocinio": "curto", "motivo": "conversa rápida"}


# Fase 2: sinais de que a mensagem pede informação da web. Vira só uma DICA no prompt; quem decide chamar
# a ferramenta pesquisar_web continua sendo o orquestrador.
PESQUISA = ("pesquis", "procura na internet", "busca na internet", "na internet", "na web", "google",
            "noticia", "preco atual", "precos atuais", "cotacao", "versao mais recente", "ultima versao",
            "lancamento", "hoje em dia", "atualmente", "fontes", "referencias", "estado da arte",
            # 22/12/2026: pessoa pelo nome ("quem é Fulano", "o LinkedIn de Fulano")
            "linkedin", "instagram", "rede social", "redes sociais", "perfil publico", "perfis publicos")
# "quem é Fulano" / "quem foi Fulana": nome com letra maiúscula logo depois (olhado na mensagem original).
QUEM_E = re.compile(r"\b(?i:quem\s+(?:é|e|foi|era)\s+(?:o\s+|a\s+)?)[A-ZÁÉÍÓÚÂÊÔÃÕÇ][\w'-]+")
PROFUNDO = ("a fundo", "profund", "detalhad", "completa", "hyper research", "relatorio")


# 22/12/2026, ideia do Open Ultron (_prefetch): pergunta sobre algo que muda (hoje, preço, placar, notícia) tem
# a pesquisa leve feita ANTES do modelo, porque modelo fraco responde de memória em vez de chamar a ferramenta.
ATUAL = ("hoje", "agora", "nesta semana", "essa semana", "este mes", "esse ano", "este ano", "ontem", "amanha",
         "quanto custa", "quanto ta", "quanto esta", "preco d", "valor d", "cotacao", "dolar", "euro", "bitcoin",
         "quem ganhou", "placar", "resultado d", "previsao do tempo", "clima em", "tempo em", "temperatura em",
         "ultimas noticias", "noticias", "aconteceu", "lancou", "lancamento", "ultima versao", "versao mais recente",
         "latest", "current price", "news", "who won", "weather")
# Pergunta sobre a própria pessoa, as notas ou o Pegasus não é pergunta da web.
PESSOAL = re.compile(r"\b(?:eu|me|meu|minha|meus|minhas|comigo|nota|notas|vault|cofre|memoria|lembr\w*|anota\w*|"
                     r"projeto|tarefa|agenda|pegasus|voce|vc)\b")


def pesquisa_antecipada(message: str) -> bool:
    """A mensagem pede um fato atual da web que vale buscar antes do modelo (pesquisa leve)?"""
    text = vault.normalize_text(message or "")
    if len(text.split()) < 2:
        return False
    dica = pesquisa(message)
    if dica == "profundo":
        return False  # pesquisa a fundo: o modelo chama o modo profundo
    if dica:  # pediu web com todas as letras ("pesquisa", "na internet", "quem é Fulano")
        return True
    return any(k in text for k in ATUAL) and not PESSOAL.search(text)


def pesquisa(message: str) -> str | None:
    """None, "rapido" ou "profundo"."""
    text = vault.normalize_text(message)
    if not any(k in text for k in PESQUISA) and not QUEM_E.search(message or ""):
        return None
    return "profundo" if any(k in text for k in PROFUNDO) else "rapido"


# Fase 3: ativação por intenção (docs/INTENCAO_E_NAVEGADOR.md). O roteador só PROPÕE: a tela mostra um card
# "Deseja acionar o agente X?" e nada roda sem o "sim" da pessoa. Regras em Python, sem chamar modelo.
VERSAO_INTENCAO = 1
INTENCOES = (
    # (alvo, rótulo para a pessoa, radicais já normalizados, disponível hoje?)
    ("navegador", "OpenCode Navegador",
     ("abre o site", "abra o site", "entra no site", "entre no site", "navega", "navegue", "preenche o formulario",
      "preencha o formulario", "clica no", "clique no", "faz login no site", "no navegador"), False),
    ("pastas", "Pastas e Terminal",
     ("na pasta", "nessa pasta", "no arquivo", "nesse arquivo", "no repositorio", "no codigo", "roda o comando",
      "rode o comando", "no terminal", "executa o script", "execute o script", "meus arquivos"), True),
    ("pesquisador", "Pesquisador",
     ("pesquisa a fundo", "pesquise a fundo", "levanta dados", "levante dados", "compara fontes", "compare fontes",
      "pesquisa completa", "relatorio de pesquisa", "hyper research", "estado da arte"), True),
)


def intencao(message: str) -> dict | None:
    """Propõe UM agente ou ferramenta para a mensagem, ou None. Nunca aciona nada: é só a proposta do card.

    Formato (contrato v1): {"versao", "alvo", "rotulo", "pergunta", "motivo", "disponivel", "requer_confirmacao"}.
    A ordem de INTENCOES é a prioridade (navegador > pastas > pesquisador)."""
    text = vault.normalize_text(message or "")
    if not text.strip():
        return None
    for alvo, rotulo, gatilhos, disponivel in INTENCOES:
        hit = next((g for g in gatilhos if g in text), None)
        if hit:
            return {"versao": VERSAO_INTENCAO, "alvo": alvo, "rotulo": rotulo,
                    "pergunta": f"Deseja acionar o agente {rotulo}?", "motivo": f"a mensagem fala em \"{hit}\"",
                    "disponivel": disponivel, "requer_confirmacao": True}
    return None
