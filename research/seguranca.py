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
