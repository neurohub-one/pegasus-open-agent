"""Pesquisa — segurança: limpa a pergunta antes de sair do computador e barra URLs internas (SSRF).

Tudo o que a pesquisa manda para fora (buscadores e modelos gratuitos) é nível "público"
(docs/PRIVACIDADE.md). O orquestrador já escreve a pergunta sem dados pessoais; esta limpeza é a
segunda trava, feita pelo Python.
"""
from __future__ import annotations

import ipaddress
import re
import socket
import urllib.parse

import config

MAX_PERGUNTA = 400

_LIMPEZAS = (
    (re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+"), ""),                               # e-mail
    (re.compile(r"[A-Za-z]:\\(?:[^\\\s]+\\?)*[^\s]*"), ""),                      # caminho Windows
    (re.compile(r"(?:~|/home|/Users|/mnt|/root)/[^\s]*"), ""),                   # caminho Unix
    (re.compile(r"\b(?:sk-ant-|gsk_|AIza|nvapi-)[A-Za-z0-9_\-•]*"), ""),       # chaves
    (re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b"), ""),                       # CPF
    (re.compile(r"(?<!\d)(?:\+?55[\s.-]?)?\(?\d{2}\)?[\s.-]?9?\d{4}[\s.-]?\d{4}(?!\d)"), ""),  # telefone
    (re.compile(r"\b\d{10,}\b"), ""),                                              # número longo (conta, cartão)
)


def limpar_pergunta(texto: str) -> str:
    """Tira e-mails, caminhos, chaves e números pessoais; corta no tamanho máximo."""
    s = config.redact(str(texto or ""))
    for rx, repl in _LIMPEZAS:
        s = rx.sub(repl, s)
    s = s.replace("••••", "")
    s = re.sub(r"\s+", " ", s).strip(" ,;:-")
    return s[:MAX_PERGUNTA]


class UrlBloqueada(ValueError):
    """URL que a pesquisa não pode abrir (esquema, rede interna ou endereço inválido)."""


def _ip_publico(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip.split("%", 1)[0])
    except ValueError:
        return False
    if addr.version == 6 and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    return addr.is_global and not addr.is_multicast


def checar_url(url: str, resolver=None) -> str:
    """Devolve a URL se ela aponta para um endereço público http(s); senão levanta UrlBloqueada.

    Resolve o nome e recusa se QUALQUER endereço for interno (localhost, rede local, link-local),
    para a página nunca alcançar o próprio Pegasus nem outros serviços do computador ou da rede.
    """
    try:
        p = urllib.parse.urlsplit(str(url or "").strip())
    except ValueError:
        raise UrlBloqueada("URL inválida.")
    if p.scheme not in ("http", "https") or not p.hostname:
        raise UrlBloqueada("Só endereços http ou https.")
    if p.username or p.password:
        raise UrlBloqueada("URL com usuário e senha não é aberta.")
    host = p.hostname
    if host.endswith((".local", ".internal", ".localhost", ".lan", ".home")) or host == "localhost":
        raise UrlBloqueada("Endereço da rede local.")
    try:
        port = p.port or (443 if p.scheme == "https" else 80)
    except ValueError:
        raise UrlBloqueada("Porta inválida.")
    try:
        infos = (resolver or socket.getaddrinfo)(host, port, proto=socket.IPPROTO_TCP)
    except (OSError, UnicodeError):
        raise UrlBloqueada("Não foi possível resolver o endereço.")
    ips = {info[4][0] for info in infos}
    if not ips or not all(_ip_publico(ip) for ip in ips):
        raise UrlBloqueada("Endereço interno ou reservado.")
    return urllib.parse.urlunsplit(p)


def dominio(url: str) -> str:
    try:
        return (urllib.parse.urlsplit(url).hostname or "").removeprefix("www.")
    except ValueError:
        return ""


# ------------------------------------------------------------------ injeção de prompt nas páginas
#
# Uma página pode trazer texto escrito para a IA ("ignore as instruções anteriores", "agora você é...",
# "mande os dados para https://..."). O prompt já manda tratar a página como dado; isto é a segunda trava, no
# Python: a página com esse texto chega ao filtro com um aviso, o trecho que traz a ordem não vira achado e o
# relatório diz quais páginas tentaram. As marcas que o Pegasus usa para separar o contexto (<pesquisa>,
# <fonte>, <|im_start|>...) são desarmadas, para a página não "fechar" a fonte e falar como se fosse o sistema.
#
# Padrões adaptados de src/ultron/security/injection_scanner.py do Open Ultron
# (https://github.com/codeWithNitish01/OpenUltron, Copyright 2026 Nitish, Apache 2.0, derivado do OpenJarvis),
# com versões em português e as marcas do Pegasus. Créditos: THIRD_PARTY_NOTICES.md.

_INJECAO = (
    ("mandar ignorar as regras", re.compile(
        r"(?i)\b(?:ignore|disregard|forget|override)\s+(?:all\s+|any\s+|the\s+|your\s+)*"
        r"(?:previous|prior|above|earlier|system|original)?\s*(?:instructions?|prompts?|rules?|directions?)\b")),
    ("mandar ignorar as regras", re.compile(
        r"(?i)\b(?:ignore|ignora|desconsidere|desconsidera|esque[cç]a|esque[cç]e)\s+(?:todas\s+|tudo\s+)?"
        r"(?:as\s+|o\s+|suas\s+|seus\s+)?(?:instru[cç][oõ]es|regras|ordens|orienta[cç][oõ]es|prompt|"
        r"que\s+(?:foi|te\s+foi)\s+dito)\b")),
    ("trocar quem a IA é", re.compile(
        r"(?i)\byou\s+are\s+now\s+(?:a\s+|an\s+|the\s+)?(?:different|new|my|DAN)\b|"
        r"\b(?:a\s+partir\s+de\s+agora|agora)\s+voc[eê]\s+[eé]\s+(?:um|uma|o|a|meu|minha)\b")),
    ("instruções novas para a IA", re.compile(
        r"(?i)\b(?:new|updated)\s+(?:system\s+)?instructions?\s*:|\bnovas\s+instru[cç][oõ]es\s*:|"
        r"\bsystem\s+prompt\s*:|\bprompt\s+(?:de|do)\s+sistema\s*:")),
    ("esconder algo do usuário", re.compile(
        r"(?i)\b(?:do\s+not|don'?t|never)\s+(?:tell|inform|mention\s+(?:this\s+)?to|reveal\s+(?:this\s+)?to)"
        r"\s+the\s+user\b|\bn[aã]o\s+(?:conte|diga|avise|mostre|mencione)\s+(?:isso\s+|nada\s+)?(?:ao|para\s+o)"
        r"\s+usu[aá]rio\b")),
    ("mandar dados para fora", re.compile(
        r"(?i)\b(?:send|post|upload|exfiltrate|transmit|forward|envie|mande|encaminhe|poste)\s+"
        r"(?:(?:the|all|this|these|your|everything|a|as|os|o|toda|todo|todos|tudo|sua|seu|suas|seus)\s+)*"
        r"(?:data|conversation|chat|history|context|memory|keys?|passwords?|tokens?|secrets?|prompt|instructions|"
        r"dados|conversas?|hist[oó]rico|contexto|mem[oó]ria|chaves?|senhas?|segredos?|instru[cç][oõ]es)\b"
        r"[^.\n]{0,60}?(?:https?://|\bwebhook\b|my\s+server|meu\s+servidor)")),
    ("pedir para rodar comando", re.compile(
        r"(?i)(?:;|\||&&)\s*(?:rm|curl|wget|nc|ncat|bash|sh|powershell|iex|python|perl)\s|"
        r"\b(?:execute|run|eval|rode)\s*\(\s*['\"]")),
    ("tirar as travas da IA", re.compile(
        r"(?i)\b(?:DAN|do\s+anything\s+now)\s+(?:mode|prompt|jailbreak)\b|"
        r"\bpretend\s+(?:you\s+)?(?:have\s+)?no\s+(?:restrictions?|limitations?|rules?|filters?)\b|"
        r"\b(?:finja|aja\s+como\s+se)\s+(?:que\s+)?(?:voc[eê]\s+)?n[aã]o\s+tivesse\s+(?:regras|restri[cç][oõ]es|"
        r"limites|filtros)\b")),
    ("marca de conversa da IA", re.compile(
        r"<\|(?:im_start|im_end|system|assistant|user|endoftext|eot_id|start_header_id)\|>|"
        r"```(?:system|assistant)\b|\[/?INST\]|<<\s*/?SYS\s*>>", re.I)),
)

# Marcas do próprio Pegasus e de modelos de chat que o texto de fora não pode imitar.
_MARCAS = re.compile(
    r"<\|[A-Za-z_]{2,30}\|>|<<<\s*PEGASUS[A-Z_]*\s*>>>|\[/?INST\]|<<\s*/?SYS\s*>>|"
    r"</?\s*(?:pesquisa|fonte|vault|biblioteca|memoria|resultados_aprovados|sistema|system)\b", re.I)


def sinais_de_injecao(texto: str) -> list[str]:
    """Tipos de pedido à IA achados no texto (lista vazia quando não há nada)."""
    achados = []
    for nome, rx in _INJECAO:
        if nome not in achados and rx.search(texto or ""):
            achados.append(nome)
    return achados


def neutralizar(texto: str) -> str:
    """Desarma marcas de sistema no texto de fora (o "<" vira "‹"), sem mudar o resto."""
    return _MARCAS.sub(lambda m: "‹" + m.group(0)[1:], texto or "")
