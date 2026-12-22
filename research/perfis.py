"""Pesquisa — busca de uma pessoa ou empresa pelo nome: perfis públicos (LinkedIn, Instagram, X, GitHub...).

Por que existe: no PC do Lucas (22/12/2026), pesquisar o nome de alguém não trazia rede social nenhuma, nem o
LinkedIn. O plano da Hyper Research faz consultas genéricas e o leitor não abre páginas de rede social (pedem
login). Aqui o Python faz consultas fixas no buscador ("Nome" linkedin, "Nome" instagram...) e lista os
perfis que o próprio buscador devolveu, com o título e o trecho que ele mostra.

Regras (docs/PRIVACIDADE.md, "Pesquisa de pessoas"):
- Só o que o buscador mostra em público. Nada de login em rede social, nada de contornar bloqueio anti-robô:
  a página da rede social nem é aberta, vale o título e o trecho do buscador.
- O nome pesquisado é o assunto que a pessoa pediu; ele sai para o buscador como qualquer pergunta de pesquisa.
- Contato pessoal (e-mail, telefone, CPF, números longos) é tirado dos trechos antes de chegar ao modelo.
- Homônimos existem: o relatório avisa que os perfis precisam ser conferidos.
"""
from __future__ import annotations

import re
import unicodedata

from research.seguranca import dominio

# Rede social ou página de perfil público -> nome mostrado. A ordem é a do relatório.
REDES = (
    ("linkedin.com", "LinkedIn"),
    ("instagram.com", "Instagram"),
    ("x.com", "X (Twitter)"),
    ("twitter.com", "X (Twitter)"),
    ("facebook.com", "Facebook"),
    ("github.com", "GitHub"),
    ("youtube.com", "YouTube"),
    ("tiktok.com", "TikTok"),
    ("threads.net", "Threads"),
    ("threads.com", "Threads"),
    ("medium.com", "Medium"),
    ("lattes.cnpq.br", "Currículo Lattes"),
    ("about.me", "about.me"),
    ("linktr.ee", "Linktree"),
)
# Consultas feitas para uma pessoa (o nome vai entre aspas para o buscador achar o nome inteiro).
CONSULTAS = ('"{n}"', '"{n}" linkedin', '"{n}" instagram', '"{n}" twitter OR x.com', '"{n}" github',
             '"{n}" facebook')
MAX_POR_REDE = 3
MAX_PERFIS = 12
MAX_OUTROS = 8

_CONTATO = (
    re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+"),                                          # e-mail
    re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b"),                                    # CPF
    re.compile(r"(?<!\d)(?:\+?\d{1,3}[\s.-]?)?\(?\d{2}\)?[\s.-]?9?\d{4}[\s.-]?\d{4}(?!\d)"),  # telefone
    re.compile(r"\b\d{10,}\b"),                                                         # número longo
)
_MINUSCULAS = {"da", "de", "do", "das", "dos", "e", "di", "van", "von", "del", "la", "le", "du", "y"}
_NAO_NOME = re.compile(r"[?!:;/\\@#$%&*=+<>{}\[\]|\d]")


def _sem_acento(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in t if not unicodedata.combining(c)).casefold()


def limpar_contato(texto: str) -> str:
    """Tira e-mail, telefone, CPF e números longos de um trecho (contato pessoal não vai para o modelo)."""
    s = str(texto or "")
    for rx in _CONTATO:
        s = rx.sub("", s)
    return re.sub(r"\s{2,}", " ", s).strip()


def parece_nome(texto: str) -> bool:
    """A pergunta é só um nome próprio? ("Maria Silva", "João da Costa Neto"). Pergunta com verbo, número ou
    pontuação de frase não conta: aí o plano normal da pesquisa decide."""
    t = " ".join(str(texto or "").split()).strip(" .\"'")
    if not t or _NAO_NOME.search(t):
        return False
    palavras = t.split(" ")
    if not 2 <= len(palavras) <= 6:
        return False
    fortes = [p for p in palavras if p.casefold() not in _MINUSCULAS]
    return len(fortes) >= 2 and all(p[:1].isupper() for p in fortes)


def nome_da_pergunta(pergunta: str) -> str:
    """O nome a pesquisar: tira "quem é", "pesquise", "perfil de"... do começo da pergunta."""
    t = " ".join(str(pergunta or "").split()).strip(" ?.!\"'")
    t = re.sub(r"^(?:(?:pesquis\w*|busc\w*|procur\w*|encontr\w*|ach\w*)\s+(?:sobre\s+|por\s+)?)?"
               r"(?:(?:o|a)\s+)?(?:quem\s+(?:é|e|foi)\s+|perfil\s+(?:público\s+)?d[eoa]s?\s+|"
               r"redes?\s+socia(?:l|is)\s+d[eoa]s?\s+|linkedin\s+d[eoa]s?\s+|informa\w*\s+sobre\s+)?",
               "", t, flags=re.I)
    return t.strip(" ?.!\"'")[:120]


def consultas(nome: str) -> list[str]:
    nome = nome.replace('"', "").strip()
    return [c.format(n=nome) for c in CONSULTAS] if nome else []


def rede(url: str) -> str | None:
    d = dominio(url)
    for base, rotulo in REDES:
        if d == base or d.endswith("." + base):
            return rotulo
    return None


def _bate_nome(nome: str, resultado: dict) -> bool:
    """O resultado fala desse nome? Precisa ter o primeiro e o último nome (no título, no trecho ou no endereço)."""
    partes = [p for p in _sem_acento(nome).split() if p not in _MINUSCULAS and len(p) > 1]
    if not partes:
        return False
    alvo = _sem_acento(" ".join([resultado.get("titulo") or "", resultado.get("trecho") or "",
                                 re.sub(r"[-_./]", " ", resultado.get("url") or "")]))
    chaves = {partes[0], partes[-1]}
    return all(re.search(rf"\b{re.escape(c)}\b", alvo) for c in chaves)


def perfis(nome: str, resultados: list[dict]) -> list[dict]:
    """Perfis públicos achados pelo buscador: [{rede, url, titulo, trecho}], sem repetidos, até 3 por rede."""
    out, vistos, por_rede = [], set(), {}
    for r in resultados:
        url = str(r.get("url") or "")
        rotulo = rede(url)
        if not rotulo or not _bate_nome(nome, r):
            continue
        chave = url.split("?", 1)[0].split("#", 1)[0].rstrip("/").casefold()
        if chave in vistos or por_rede.get(rotulo, 0) >= MAX_POR_REDE:
            continue
        vistos.add(chave)
        por_rede[rotulo] = por_rede.get(rotulo, 0) + 1
        out.append({"rede": rotulo, "url": url, "titulo": limpar_contato(r.get("titulo") or "")[:160],
                    "trecho": limpar_contato(r.get("trecho") or "")[:300]})
    ordem = {rotulo: i for i, (_, rotulo) in enumerate(REDES)}
    out.sort(key=lambda p: ordem.get(p["rede"], 99))
    return out[:MAX_PERFIS]
