"""Curadoria da resposta: checagens do Python depois que o modelo escreve, pensadas para os modelos fracos.

Modelo pequeno costuma inventar três coisas que o Python consegue pegar sem gastar nada:

1. **Citação sem fonte**: [N9] ou [S4] que não existem nesta mensagem. A etiqueta sai do texto, para a
   pessoa não confiar numa fonte que não existe.
2. **Ação que não aconteceu**: "anotei na sua Inbox" sem nenhuma nota gravada. Vira um aviso no fim.
3. **Pesquisa que não aconteceu**: "pesquisei na web" sem nenhuma pesquisa feita. Vira um aviso no fim.

Tudo é regra fixa e explicável; nada aqui chama modelo.
"""
from __future__ import annotations

import re

_N_RE = re.compile(r"\s?\[(N\d{1,3})\]")
_S_RE = re.compile(r"\s?\[(S\d{1,3})\]")

# Primeira pessoa no passado: o modelo dizendo que JÁ gravou. "Posso anotar?" e "você pode salvar" não contam.
_DISSE_QUE_GRAVOU = re.compile(
    r"\b(salvei|registrei|anotei|gravei|arquivei|criei (?:a|uma|sua|essa|esta) nota|"
    r"atualizei (?:a|sua|essa|esta) (?:nota|mem[oó]ria)|adicionei (?:ao|à|a|no|na) (?:vault|inbox|mem[oó]ria|nota)|"
    r"(?:j[aá] )?(?:est[aá]|ficou) (?:salv[oa]|registrad[oa]|anotad[oa]|gravad[oa]) (?:no|na) (?:vault|inbox|nota|mem[oó]ria)|"
    r"(?:salv[oa]|registrad[oa]|anotad[oa]|gravad[oa]|guardad[oa]) (?:com sucesso|no vault|na inbox|no inbox|na sua inbox|no seu vault|no obsidian)|"
    r"nota criada|criei a nota)\b",
    re.I)
_DISSE_QUE_PESQUISOU = re.compile(
    r"\b(pesquisei|busquei|procurei|consultei|encontrei)\b[^.\n]{0,40}\b(web|internet|google|on-?line|sites?|fontes)\b"
    r"|\bsegundo (?:a|minha) pesquisa\b|\bde acordo com (?:a|minha) pesquisa\b",
    re.I)

AVISO_ACAO = ("\n\n> **Aviso do Pegasus:** a resposta diz que gravou algo, mas nada foi salvo no Vault nesta "
              "mensagem. Se quiser guardar, peça de novo (por exemplo: \"anota: ...\").")
AVISO_PESQUISA = ("\n\n> **Aviso do Pegasus:** a resposta fala de pesquisa na web, mas nenhuma pesquisa foi feita "
                  "nesta mensagem. Trate o que veio acima como memória do modelo, que pode estar desatualizada.")


def limpar_citacoes(texto: str, validas_n: set[str], validas_s: set[str]) -> tuple[str, int]:
    """Tira as etiquetas [N#] e [S#] que não correspondem a nenhuma fonte desta mensagem."""
    removidas = 0

    def troca(validas):
        def _f(m):
            nonlocal removidas
            if m.group(1) in validas:
                return m.group(0)
            removidas += 1
            return ""
        return _f

    texto = _N_RE.sub(troca(validas_n), texto or "")
    texto = _S_RE.sub(troca(validas_s), texto)
    return texto, removidas


def disse_que_gravou(texto: str) -> bool:
    return bool(_DISSE_QUE_GRAVOU.search(texto or ""))


def disse_que_pesquisou(texto: str) -> bool:
    return bool(_DISSE_QUE_PESQUISOU.search(texto or ""))


def revisar(texto: str, *, validas_n: set[str], validas_s: set[str], gravou: bool, pesquisou: bool) -> tuple[str, dict]:
    """Aplica as três checagens. Devolve o texto revisado e o que foi corrigido (vai para o meta da resposta)."""
    texto, removidas = limpar_citacoes(texto, validas_n, validas_s)
    avisos = []
    if not gravou and disse_que_gravou(texto):
        texto += AVISO_ACAO
        avisos.append("acao_sem_gravacao")
    if not pesquisou and disse_que_pesquisou(texto):
        texto += AVISO_PESQUISA
        avisos.append("pesquisa_sem_busca")
    return texto, {"citacoes_removidas": removidas, "avisos": avisos}
