"""Protocolo do OpenCode Navegador (Fases 3 e 4, só contrato: nada aqui abre navegador; quem abre é
navegador_executor.py, Fase 5, só leitura). Detalhes e motivos em
docs/INTENCAO_E_NAVEGADOR.md.

Fase 4: política de permissões em 3 níveis (`avaliar`, `confirmar`), igual para qualquer site ou conta:
1 = leitura pública; 2 = leitura numa sessão que a pessoa já abriu no navegador dela (só em sites que ela liberou);
3 = qualquer ação que muda algo (enviar, publicar, comentar, curtir, configurar, comprar, excluir): sempre para e
pede o "sim" da pessoa antes do passo final. O agente nunca entra em conta, nunca guarda senha, cookie ou token.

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

import hashlib
import json
import os
import re
import time
from dataclasses import dataclass
from urllib.parse import urlparse

VERSAO = 1
ACOES = ("abrir", "ler", "clicar", "digitar", "rolar", "esperar", "extrair")
# Ações que mudam algo fora do computador ou entram numa conta: só com o "sim" da pessoa, a cada vez.
SENSIVEIS = ("enviar_formulario", "login", "comprar", "publicar", "aceitar_termos", "baixar_arquivo", "apagar",
             # Fase 4: as ações de conta com efeito colateral, com nome próprio
             "enviar_mensagem", "comentar", "curtir", "seguir", "compartilhar", "alterar_configuracao", "excluir")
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


VERSAO_REGISTRO = 2  # Fase 4: a linha do log passou a ter "nivel" e "desfecho"


def _sem_segredos(d: dict) -> dict:
    """Cópia da ação para o log: texto digitado vira só o tamanho; campo com cara de segredo vira "<oculto>"."""
    a = {}
    for k, v in dict(d or {}).items():
        if _CAMPO_SECRETO.search(str(k)):
            a[k] = "<oculto>"
        elif k == "texto":
            a[k] = f"<{len(str(v))} caracteres>"
        elif isinstance(v, dict):
            a[k] = _sem_segredos(v)
        else:
            a[k] = v
    return a


def registro(sessao: str, passo: int, acao: dict, resultado: str, *, duracao_ms: int = 0, erro: str = "",
             estado: dict | None = None, nivel: int | None = None, desfecho: str = "", relogio=time.time) -> str:
    """Uma linha JSON do log estruturado de um passo (sem texto digitado: só o tamanho; sem senha, cookie ou token).

    Fase 4: `nivel` (1, 2 ou 3, de `avaliar`) e `desfecho` (`aprovado`, `negado`, `bloqueado_anti_bot` ou
    `aguardando_confirmacao`) entram em toda linha; ficam `null`/"" só em passo que não passou pela política."""
    if desfecho and desfecho not in DESFECHOS:
        raise ValueError(f"Desfecho desconhecido: {desfecho}.")
    return json.dumps({"v": VERSAO_REGISTRO, "ts": round(relogio(), 3), "sessao": sessao, "passo": passo,
                       "acao": _sem_segredos(acao or {}), "nivel": nivel, "desfecho": desfecho,
                       "resultado": resultado, "duracao_ms": int(duracao_ms), "erro": erro[:300],
                       "estado": estado or {}}, ensure_ascii=False)


def registro_da_decisao(sessao: str, passo: int, acao: dict, decisao: dict, *, relogio=time.time) -> str:
    """A linha do log de uma decisão da política (antes de agir), com o nível avaliado e o desfecho."""
    return registro(sessao, passo, acao, decisao["proximo"], erro=decisao["motivo"] if decisao["desfecho"] != "aprovado"
                    else "", nivel=decisao["nivel"], desfecho=decisao["desfecho"], relogio=relogio)


# ---------------------------------------------------------------------------------------------------------------
# Fase 4: política de permissões em 3 níveis (agnóstica a plataforma; vale para qualquer site ou conta)
# ---------------------------------------------------------------------------------------------------------------

NIVEL_LEITURA_PUBLICA = 1      # busca aberta e coleta de dados (Google, Hyper Research)
NIVEL_LEITURA_AUTENTICADA = 2  # sessão que a pessoa já abriu no navegador dela, só para ver/ler
NIVEL_EFEITO_COLATERAL = 3     # qualquer coisa que muda estado: sempre pausa e pede o "sim" da pessoa
NOMES_NIVEL = {1: "leitura_publica", 2: "leitura_autenticada", 3: "efeito_colateral"}
DESFECHOS = ("aprovado", "negado", "bloqueado_anti_bot", "aguardando_confirmacao")
LEITURA = ("abrir", "ler", "rolar", "esperar", "extrair")
# O agente nunca faz, nem com "sim": entrar em conta é da pessoa, no navegador dela.
PROIBIDAS = ("login",)
MODOS_NIVEL1 = ("direto", "confirmar")

# Palavras de botão/campo que indicam efeito colateral num clique ou digitação (pt e en).
_EFEITO = re.compile(
    r"\b(enviar|envie|send|submit|publicar|publique|publish|postar|post|tweet|retweet|repost|comentar|comente|comment|"
    r"curtir|curta|like|reagir|react|seguir|siga|follow|compartilhar|share|comprar|compre|buy|pagar|pague|pay|"
    r"checkout|finalizar|confirmar|confirme|confirm|excluir|exclua|apagar|apague|delete|remover|remove|salvar|"
    r"save|alterar|editar|edit|atualizar|update|assinar|subscribe|aceitar|accept|responder|reply|inscrever|"
    r"cadastrar|reservar|agendar|transferir|transfer|desativar|ativar|bloquear|block)\b", re.I)
# Nome de campo ou seletor com cara de segredo: nunca é digitado, nunca é guardado.
_CAMPO_SECRETO = re.compile(r"senha|password|passwd|passcode|token|cookie|sess(ao|ão|ion)|cvv|cvc|cart(ao|ão)|"
                            r"card.?number|otp|one-time-code|codigo.?(de.?)?verifica|2fa|mfa|api.?key", re.I)


@dataclass(frozen=True)
class Politica:
    """O que a pessoa liberou. `sites_autenticados`: domínios em que o agente pode LER numa sessão já aberta
    (opt-in por site; vazio = nenhum). `nivel1`: "direto" (padrão) ou "confirmar" (pede o "sim" até para ler)."""
    sites_autenticados: tuple[str, ...] = ()
    nivel1: str = "direto"


def politica_do_ambiente(env=None) -> Politica:
    """Lê NAVEGADOR_SITES_AUTENTICADOS (domínios separados por vírgula) e NAVEGADOR_NIVEL1 (direto|confirmar)."""
    env = os.environ if env is None else env
    sites = tuple(sorted({d.strip().lower().lstrip(".") for d in str(env.get("NAVEGADOR_SITES_AUTENTICADOS") or "")
                          .split(",") if d.strip()}))
    n1 = str(env.get("NAVEGADOR_NIVEL1") or "direto").strip().lower()
    return Politica(sites_autenticados=sites, nivel1=n1 if n1 in MODOS_NIVEL1 else "confirmar")


def _host(url: str) -> str:
    try:
        return (urlparse(str(url or "")).hostname or "").lower()
    except ValueError:
        return ""


def _liberado(host: str, sites: tuple[str, ...]) -> bool:
    return bool(host) and any(host == d or host.endswith("." + d) for d in sites)


def _tem_segredo(acao: dict) -> bool:
    """A ação mexe com senha, cookie, token, cartão ou código de verificação (no nome de um campo ou no seletor)."""
    alvo = acao.get("alvo") if isinstance(acao.get("alvo"), dict) else {}
    chaves = [str(k) for k in acao] + [str(k) for k in alvo]
    seletor = str(alvo.get("seletor") or "")
    return any(_CAMPO_SECRETO.search(k) for k in chaves if k not in ("texto",)) or bool(
        re.search(r"type\s*=\s*['\"]?password|autocomplete\s*=\s*['\"]?(current-password|new-password|one-time-code"
                  r"|cc-number|cc-csc)", seletor, re.I) or _CAMPO_SECRETO.search(seletor))


def _texto_do_alvo(acao: dict) -> str:
    alvo = acao.get("alvo") if isinstance(acao.get("alvo"), dict) else {}
    return " ".join(str(x or "") for x in (alvo.get("texto_esperado"), alvo.get("seletor"), alvo.get("rotulo")))


def avaliar_nivel(acao: dict, autenticada: bool = False) -> int:
    """O nível da ação (1, 2 ou 3). Na dúvida, o nível mais alto:
    - ação sensível (SENSIVEIS) é 3;
    - clicar ou digitar num botão/campo com cara de efeito (enviar, publicar, curtir, comprar, excluir...) é 3;
    - numa sessão autenticada, digitar é sempre 3, e clicar é 3 a menos que a ação diga `somente_leitura: true`
      e o alvo não tenha cara de efeito (uma aba, um filtro, "carregar mais");
    - o resto é leitura: 2 na sessão autenticada, 1 fora dela."""
    tipo = str((acao or {}).get("acao") or "")
    if tipo in SENSIVEIS:
        return NIVEL_EFEITO_COLATERAL
    if tipo in ("clicar", "digitar"):
        if _EFEITO.search(_texto_do_alvo(acao)):
            return NIVEL_EFEITO_COLATERAL
        if autenticada and (tipo == "digitar" or acao.get("somente_leitura") is not True):
            return NIVEL_EFEITO_COLATERAL
    return NIVEL_LEITURA_AUTENTICADA if autenticada else NIVEL_LEITURA_PUBLICA


def assinatura(acao: dict) -> str:
    """Impressão da ação exata que a pessoa vai aprovar: mudou um campo, o "sim" não vale mais."""
    return hashlib.sha256(json.dumps(acao or {}, sort_keys=True, ensure_ascii=False, default=str)
                          .encode("utf-8")).hexdigest()


def _decisao(nivel: int, desfecho: str, motivo: str, acao: dict) -> dict:
    proximo = {"aprovado": "executar", "aguardando_confirmacao": "perguntar_a_pessoa", "negado": "parar",
               "bloqueado_anti_bot": "devolver_para_pessoa"}[desfecho]
    return {"v": VERSAO_REGISTRO, "nivel": nivel, "nome_nivel": NOMES_NIVEL[nivel], "desfecho": desfecho,
            "motivo": motivo, "requer_confirmacao": desfecho == "aguardando_confirmacao", "proximo": proximo,
            "assinatura": assinatura(acao)}


def avaliar(acao: dict, *, autenticada: bool = False, url_atual: str = "", politica: Politica | None = None,
            dominios_permitidos: list[str] | tuple[str, ...] = (), bloqueio: str = "") -> dict:
    """Decide o que fazer com UMA ação antes de executar. Nunca executa nada.

    `autenticada`: a página está numa sessão que a pessoa abriu (o executor sabe; na dúvida, passe True).
    `bloqueio`: o resultado de `sinal_de_bloqueio` na página atual (CAPTCHA, 401/403, 429, verificação humana,
    muro de login): para tudo e devolve para a pessoa, sem tentar de novo e sem contornar.

    Devolve {"v", "nivel", "nome_nivel", "desfecho", "motivo", "requer_confirmacao", "proximo", "assinatura"}:
    - nível 1: `aprovado` (ou `aguardando_confirmacao` com NAVEGADOR_NIVEL1=confirmar);
    - nível 2: `aprovado` só em site liberado pela pessoa; fora da lista, `negado`;
    - nível 3: sempre `aguardando_confirmacao` (o "sim" vem por `confirmar`), e em sessão autenticada só em site
      liberado; nunca `aprovado` direto, em nenhuma configuração."""
    acao = acao if isinstance(acao, dict) else {}
    politica = politica or Politica()
    tipo = str(acao.get("acao") or "")
    nivel = avaliar_nivel(acao, autenticada)
    if bloqueio:
        return _decisao(nivel, "bloqueado_anti_bot", f"o site barrou a automação ({bloqueio}): devolva a página para "
                        "a pessoa; não tente de novo nem contorne", acao)
    if tipo in PROIBIDAS:
        return _decisao(NIVEL_EFEITO_COLATERAL, "negado", "o agente nunca entra em conta: a pessoa entra no navegador "
                        "dela, e o agente só lê a sessão que ela abriu", acao)
    if _tem_segredo(acao):
        return _decisao(NIVEL_EFEITO_COLATERAL, "negado", "senha, cookie, token, cartão ou código de verificação: "
                        "o agente nunca digita nem guarda", acao)
    if tipo not in SENSIVEIS:
        try:
            validar_acao(acao, dominios_permitidos)
        except AcaoInvalida as e:
            return _decisao(nivel, "negado", str(e), acao)
    host = _host(acao.get("url") if tipo == "abrir" else "") or _host(url_atual)
    if autenticada and not _liberado(host, politica.sites_autenticados):
        return _decisao(nivel, "negado", f"o site {host or '(sem endereço)'} não foi liberado para uso com a sessão "
                        "da pessoa (NAVEGADOR_SITES_AUTENTICADOS)", acao)
    if nivel == NIVEL_EFEITO_COLATERAL:
        return _decisao(nivel, "aguardando_confirmacao", "a ação muda algo: só com o \"sim\" da pessoa", acao)
    if nivel == NIVEL_LEITURA_PUBLICA and politica.nivel1 != "direto":
        return _decisao(nivel, "aguardando_confirmacao", "NAVEGADOR_NIVEL1=confirmar", acao)
    return _decisao(nivel, "aprovado", "leitura", acao)


def confirmar(decisao: dict, acao: dict, resposta: bool) -> dict:
    """Aplica a resposta da PESSOA (vinda da tela, nunca do modelo) a uma decisão `aguardando_confirmacao`.

    Só `resposta is True` aprova. Se a ação mudou depois da pergunta (assinatura diferente), vira `negado`.
    Decisão em outro estado (negado, bloqueado, já aprovado) não muda."""
    if (decisao or {}).get("desfecho") != "aguardando_confirmacao":
        return dict(decisao or {})
    if assinatura(acao) != decisao.get("assinatura"):
        return {**decisao, "desfecho": "negado", "requer_confirmacao": False, "proximo": "parar",
                "motivo": "a ação mudou depois da pergunta: pergunte de novo"}
    ok = resposta is True
    return {**decisao, "desfecho": "aprovado" if ok else "negado", "requer_confirmacao": False,
            "proximo": "executar" if ok else "parar", "motivo": "a pessoa disse sim" if ok else "a pessoa disse não",
            "confirmado_por": "pessoa"}
