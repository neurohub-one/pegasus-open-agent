"""Protocolo do OpenCode Navegador (Fase 3, só contrato: nada aqui abre navegador). Detalhes e motivos em
docs/INTENCAO_E_NAVEGADOR.md.

O navegador é um executor como os outros: o Python decide, o modelo só propõe o próximo passo. Cada passo é uma
ação com pré-condição verificada no DOM antes de agir, pós-condição conferida depois, um registro estruturado
(JSON por linha) e um ritmo fixo entre ações. Quando o site barra automação (CAPTCHA, "verifique que você é
humano", 403/429, muro de login), o protocolo PARA e devolve para a pessoa, ou usa a API oficial do site.

O que este protocolo não faz, de propósito: não disfarça o navegador (nada de impressão digital falsa ou modo
"stealth"), não imita comportamento humano para passar por bloqueio (nada de movimento de mouse aleatório ou
espera aleatória para enganar detector), não resolve nem contorna CAPTCHA e não troca de IP ou proxy para fugir
de limite. Bloqueio é resposta do site: respeitar é parte do contrato.
"""
from __future__ import annotations

import json
import re
import time
from urllib.parse import urlparse

VERSAO = 1
ACOES = ("abrir", "ler", "clicar", "digitar", "rolar", "esperar", "extrair")
# Ações que mudam algo fora do computador ou entram numa conta: só com o "sim" da pessoa, a cada vez.
SENSIVEIS = ("enviar_formulario", "login", "comprar", "publicar", "aceitar_termos", "baixar_arquivo", "apagar")
INTERVALO_MIN_S = 2.0        # ritmo fixo entre ações (configurável para MAIS, nunca para menos)
MAX_PAGINAS_POR_MINUTO = 10  # por domínio
MAX_PASSOS_POR_TAREFA = 60   # orçamento: chegou no limite, para e devolve o que já leu

# Sinais de que o site barrou automação. Achou um: para e devolve para a pessoa.
_SINAIS_BLOQUEIO = (
    ("captcha", re.compile(r"captcha|recaptcha|hcaptcha|turnstile", re.I)),
    ("verificacao_humana", re.compile(r"(verifique|confirme|prove)\s+que\s+(você|voce)\s+(é|e)\s+humano|"
                                      r"are you (a )?human|verify you are human|unusual traffic|tráfego incomum", re.I)),
    ("muro_de_login", re.compile(r"faça login para continuar|entre para continuar|sign in to continue|log in to continue",
                                 re.I)),
)


class AcaoInvalida(ValueError):
    pass


def validar_acao(acao: dict, dominios_permitidos: list[str] | tuple[str, ...] = ()) -> dict:
    """Confere o formato de uma ação proposta antes de executar. Devolve a ação normalizada ou levanta AcaoInvalida.

    {"acao": "clicar", "alvo": {"seletor": "...", "texto_esperado": "..."}, "url": "...", "motivo": "..."}
    - "abrir" exige url http(s) num domínio permitido (quando a lista existe);
    - "clicar" e "digitar" exigem alvo com seletor; "digitar" exige texto;
    - ação sensível nunca passa por aqui: vira pedido de confirmação (precisa_confirmacao)."""
    if not isinstance(acao, dict):
        raise AcaoInvalida("A ação precisa ser um objeto.")
    tipo = str(acao.get("acao") or "")
    if tipo in SENSIVEIS:
        raise AcaoInvalida(f"'{tipo}' é sensível: peça o 'sim' da pessoa antes (precisa_confirmacao).")
    if tipo not in ACOES:
        raise AcaoInvalida(f"Ação desconhecida: {tipo or '(vazia)'}.")
    if tipo == "abrir":
        url = str(acao.get("url") or "")
        partes = urlparse(url)
        if partes.scheme not in ("http", "https") or not partes.hostname:
            raise AcaoInvalida("URL inválida (só http ou https).")
        host = partes.hostname.lower()
        if dominios_permitidos and not any(host == d or host.endswith("." + d) for d in dominios_permitidos):
            raise AcaoInvalida(f"Domínio fora da lista permitida: {host}.")
    if tipo in ("clicar", "digitar", "extrair"):
        alvo = acao.get("alvo")
        if not isinstance(alvo, dict) or not str(alvo.get("seletor") or "").strip():
            raise AcaoInvalida("A ação precisa de alvo com seletor.")
    if tipo == "digitar" and not isinstance(acao.get("texto"), str):
        raise AcaoInvalida("'digitar' precisa de texto.")
    return {**acao, "acao": tipo}


def precisa_confirmacao(acao: dict) -> bool:
    return str((acao or {}).get("acao") or "") in SENSIVEIS


def sinal_de_bloqueio(status: int | None, titulo: str = "", texto: str = "") -> str:
    """Motivo para parar e devolver para a pessoa ("" quando a página está normal)."""
    if status in (401, 403):
        return "acesso_negado"
    if status == 429:
        return "limite_do_site"
    amostra = f"{titulo}\n{texto[:5000]}"
    for nome, rx in _SINAIS_BLOQUEIO:
        if rx.search(amostra):
            return nome
    return ""


def registro(sessao: str, passo: int, acao: dict, resultado: str, *, duracao_ms: int = 0, erro: str = "",
             estado: dict | None = None, relogio=time.time) -> str:
    """Uma linha JSON do log estruturado de um passo (sem texto digitado: só o tamanho)."""
    a = dict(acao or {})
    if "texto" in a:
        a["texto"] = f"<{len(str(a['texto']))} caracteres>"
    return json.dumps({"v": VERSAO, "ts": round(relogio(), 3), "sessao": sessao, "passo": passo, "acao": a,
                       "resultado": resultado, "duracao_ms": int(duracao_ms), "erro": erro[:300],
                       "estado": estado or {}}, ensure_ascii=False)
