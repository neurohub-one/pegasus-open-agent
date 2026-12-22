"""Pegasus — biblioteca de conhecimento (Fase 5): fontes curadas, conceitos em duas camadas e regras do acervo.

Onde mora cada coisa (pasta `06-Conhecimento` do Vault; a `05` já é dos assets):

    06-Conhecimento/
      _conceitos/<conceito>.md        camada 1: conceito padrão (definição do dia a dia, a âncora)
      <fonte>/fonte.md                ficha de origem: autor, ano, tipo, base, situação
      <fonte>/mapa.json               mapa de navegação (capítulos, conceitos, palavras-chave, definições)
      <fonte>/cap-01.md ...           fichas de capítulo (conceitos, sinais, perguntas, limites, definições)
      <fonte>/dados.json              a fonte inteira, estruturada (de onde mapa e fichas são gerados)

As fichas são geradas a partir de `dados.json`: para mudar uma fonte, use "revisar" (abre um rascunho) e
aprove de novo. Edição feita direto na ficha pelo Obsidian é sobrescrita na próxima revisão.

Rascunhos (o que o tratamento de leitura gerou e ainda não foi aprovado) ficam fora do Vault, em
`PEGASUS_DATA_DIR/conhecimento/rascunhos`. Só uma fonte APROVADA entra nas respostas.

**Conceitos em duas camadas.**

1. *Conceito padrão* (`_conceitos/<slug>.md`, seção "Definição padrão"): a definição geral. Entra sempre,
   por padrão; é a âncora para não relativizar tudo. Quem escreve é o usuário (ou aprova a sugestão).
2. *Definição por autor* (no `mapa.json`, capítulo → `definicoes`): o que cada fonte diz daquele conceito,
   com citação curta, página e a posição em relação ao padrão (`alinhada`, `amplia` ou `diverge`).

A lente escolhe o que aparece: `padrao`, `fonte:<slug>` (a visão de uma fonte só) ou `comparar`.

**Regras do acervo** (todas aplicadas pelo Python, não pela IA):

- Direitos autorais: só fichas, mapa e citações curtas (até `CITACAO_MAX` caracteres, sempre com página);
  nunca o texto completo. O arquivo original do livro fica só no computador, fora do Vault.
- Peso da fonte: base científica 3, mista 2, opinião 1. Fonte rebaixada vale metade; retirada e rascunho
  valem 0 (saem das respostas). Reflexões próprias têm peso 1 e aparecem SEMPRE separadas dos autores.
- Atualizar e tirar fontes: rebaixar ou retirar mostra antes as fichas, os conceitos e as notas que
  dependiam da fonte, e quais conceitos ficariam sem nenhuma fonte.
- Concordâncias e conflitos: um conceito em que um autor diverge do padrão e outro não fica marcado como
  conflito, com os dois lados.
- Lacunas: conceitos sem definição padrão, sem fonte aprovada ou só com fontes de opinião.
- Medir o uso: cada ficha citada numa resposta é registrada; dá para ver o que nunca é usado.
"""
from __future__ import annotations

import datetime as _dt
import json
import logging
import re
import secrets
import threading
from pathlib import Path

import config
import vault

log = logging.getLogger("pegasus.conhecimento")

PASTA = vault.CONHECIMENTO_FOLDER  # "06-Conhecimento"
PASTA_CONCEITOS = "_conceitos"
TIPOS_FONTE = ("livro", "artigo", "link", "anotacoes", "reflexao-propria")
BASES = ("cientifica", "mista", "opiniao", "propria")
SITUACOES = ("aprovada", "rebaixada", "retirada")
POSICOES = ("alinhada", "amplia", "diverge")
LENTES = ("padrao", "comparar")  # mais "fonte:<slug>"

PESO_BASE = {"cientifica": 3.0, "mista": 2.0, "opiniao": 1.0, "propria": 1.0}
FATOR_SITUACAO = {"aprovada": 1.0, "rebaixada": 0.5, "retirada": 0.0}

CITACAO_MAX = 300           # caracteres por citação
CITACOES_FICHA_MAX = 1500   # soma das citações de um capítulo
TEXTO_CAMPO_MAX = 2000      # qualquer campo de texto livre de uma ficha
ITENS_MAX = 20              # itens por lista (conceitos, sinais, perguntas...)
CAPITULOS_MAX = 200

_lock = threading.RLock()


class AcervoErro(ValueError):
    """Erro de regra do acervo, com mensagem em português para a tela."""


# ------------------------------------------------------------------ caminhos

def _raiz(cfg: dict) -> Path:
    return Path(cfg["obsidian_vault_path"]).expanduser() / PASTA


def _rascunhos_dir() -> Path:
    return Path(config.DATA_DIR) / "conhecimento" / "rascunhos"


def originais_dir() -> Path:
    """Arquivos completos (PDF, ePub) ficam só aqui, no computador, nunca no Vault."""
    return Path(config.DATA_DIR) / "conhecimento" / "originais"


def slug(texto: str, max_len: int = 60) -> str:
    s = vault.slugify(texto or "", max_len)
    if not s or s.startswith(("_", ".")):
        raise AcervoErro("Nome inválido.")
    return s


def _fonte_dir(cfg: dict, fonte: str) -> Path:
    s = slug(fonte)
    if s != fonte:
        raise AcervoErro("Fonte inválida.")
    return _raiz(cfg) / s


def _agora() -> str:
    return _dt.datetime.now().strftime("%Y-%m-%d")


# ------------------------------------------------------------------ peso da fonte

def peso(fonte: dict) -> float:
    """Peso calculado pelo Python: base x situação."""
    return PESO_BASE.get(fonte.get("base"), 1.0) * FATOR_SITUACAO.get(fonte.get("situacao"), 0.0)


def propria(fonte: dict) -> bool:
    return fonte.get("tipo") == "reflexao-propria" or fonte.get("base") == "propria"


# ------------------------------------------------------------------ validação (direitos autorais e formato)

def _texto(v, campo: str, erros: list, obrigatorio: bool = False, maximo: int = TEXTO_CAMPO_MAX) -> str:
    v = "" if v is None else v
    if not isinstance(v, (str, int, float)):
        erros.append(f"{campo}: precisa ser texto.")
        return ""
    v = str(v).strip()
    if obrigatorio and not v:
        erros.append(f"{campo}: obrigatório.")
    if len(v) > maximo:
        erros.append(f"{campo}: longo demais ({len(v)} caracteres; máximo {maximo}).")
    return v


def _lista(v, campo: str, erros: list, maximo_item: int = 400) -> list[str]:
    if v in (None, ""):
        return []
    if not isinstance(v, list):
        erros.append(f"{campo}: precisa ser uma lista.")
        return []
    if len(v) > ITENS_MAX:
        erros.append(f"{campo}: itens demais ({len(v)}; máximo {ITENS_MAX}).")
    return [t for t in (_texto(x, campo, erros, maximo=maximo_item) for x in v[:ITENS_MAX]) if t]


def _conceitos(v, campo: str, erros: list) -> list[str]:
    out = []
    for c in _lista(v, campo, erros, 80):
        try:
            s = slug(c, 60)
        except AcervoErro:
            erros.append(f"{campo}: conceito inválido ({c!r}).")
            continue
        if s not in out:
            out.append(s)
    return out


def normalizar(dados: dict) -> tuple[dict, list[str]]:
    """Confere e limpa uma fonte (rascunho ou edição). Devolve (fonte, erros). Sem erros = pode aprovar."""
    erros: list[str] = []
    if not isinstance(dados, dict):
        return {}, ["Fonte inválida."]
    titulo = _texto(dados.get("titulo") or dados.get("livro"), "título", erros, True, 200)
    tipo = str(dados.get("tipo") or "livro").strip()
    if tipo not in TIPOS_FONTE:
        erros.append(f"tipo: use {', '.join(TIPOS_FONTE)}.")
    base = str(dados.get("base") or ("propria" if tipo == "reflexao-propria" else "")).strip()
    if base not in BASES:
        erros.append(f"base: use {', '.join(BASES)} (nível de base científica da fonte).")
    if tipo == "reflexao-propria" and base != "propria":
        erros.append("base: reflexão própria tem base 'propria'.")
    if base == "propria" and tipo != "reflexao-propria":
        erros.append("base 'propria' é só para reflexão própria.")
    autor = _texto(dados.get("autor"), "autor", erros, tipo != "reflexao-propria", 200)
    ano = _texto(dados.get("ano"), "ano", erros, False, 10)
    if ano and not re.fullmatch(r"-?\d{1,4}", ano):
        erros.append("ano: use só o número do ano.")
    url = _texto(dados.get("url"), "url", erros, False, 500)
    if url and not re.fullmatch(r"https?://\S+", url):
        erros.append("url: endereço inválido.")
    fonte = {"titulo": titulo, "autor": autor, "ano": ano, "tipo": tipo, "base": base, "url": url,
             "resumo": _texto(dados.get("resumo"), "resumo", erros, False, 1200), "capitulos": []}

    caps = dados.get("capitulos") or []
    if not isinstance(caps, list) or not caps:
        erros.append("capítulos: a fonte precisa de pelo menos um capítulo (ou trecho).")
        caps = []
    if len(caps) > CAPITULOS_MAX:
        erros.append(f"capítulos: no máximo {CAPITULOS_MAX}.")
    numeros = set()
    for i, c in enumerate(caps[:CAPITULOS_MAX], 1):
        onde = f"capítulo {i}"
        if not isinstance(c, dict):
            erros.append(f"{onde}: formato inválido.")
            continue
        try:
            numero = int(c.get("numero") or i)
        except (TypeError, ValueError):
            numero = i
            erros.append(f"{onde}: número inválido.")
        if numero in numeros:
            erros.append(f"{onde}: número {numero} repetido.")
        numeros.add(numero)
        cap = {
            "numero": numero,
            "titulo": _texto(c.get("titulo"), f"{onde}, título", erros, True, 200),
            "descricao": _texto(c.get("descricao"), f"{onde}, descrição", erros, True, 400),
            "paginas": _texto(c.get("paginas"), f"{onde}, páginas", erros, False, 20),
            "conceitos": _conceitos(c.get("conceitos"), f"{onde}, conceitos", erros),
            "palavras_chave": [vault.normalize_text(p) for p in _lista(c.get("palavras_chave"),
                                                                        f"{onde}, palavras-chave", erros, 60)],
            "frentes": _conceitos(c.get("frentes"), f"{onde}, frentes", erros),
            "ideias": _lista(c.get("ideias"), f"{onde}, conceitos principais", erros),
            "sinais": _lista(c.get("sinais"), f"{onde}, sinais observáveis", erros),
            "perguntas": _lista(c.get("perguntas"), f"{onde}, perguntas de autoavaliação", erros),
            "limites": _lista(c.get("limites"), f"{onde}, limites", erros),
            "definicoes": [],
        }
        total_citado = 0
        for j, d in enumerate(c.get("definicoes") or [], 1):
            ond = f"{onde}, definição {j}"
            if not isinstance(d, dict):
                erros.append(f"{ond}: formato inválido.")
                continue
            conceito = (_conceitos([d.get("conceito")], f"{ond}, conceito", erros) or [""])[0]
            citacao = _texto(d.get("citacao"), f"{ond}, citação", erros, False, CITACAO_MAX)
            pagina = _texto(d.get("pagina"), f"{ond}, página", erros, False, 20)
            if citacao and not pagina and tipo in ("livro", "artigo"):
                erros.append(f"{ond}: citação sem página. Toda citação de livro ou artigo leva a página.")
            total_citado += len(citacao)
            posicao = str(d.get("posicao") or "alinhada").strip()
            if posicao not in POSICOES:
                erros.append(f"{ond}: posição deve ser {', '.join(POSICOES)}.")
            definicao = _texto(d.get("definicao"), f"{ond}, definição", erros, True, 600)
            if conceito and conceito not in cap["conceitos"]:
                cap["conceitos"].append(conceito)
            cap["definicoes"].append({"conceito": conceito, "definicao": definicao, "citacao": citacao,
                                      "pagina": pagina, "posicao": posicao,
                                      "afastamento": _texto(d.get("afastamento"), f"{ond}, afastamento", erros,
                                                            posicao == "diverge", 400)})
        if total_citado > CITACOES_FICHA_MAX:
            erros.append(f"{onde}: citações somam {total_citado} caracteres (máximo {CITACOES_FICHA_MAX} por "
                         "capítulo). A biblioteca guarda fichas e citações curtas, não o texto do livro.")
        fonte["capitulos"].append(cap)
    fonte["capitulos"].sort(key=lambda c: c["numero"])
    return fonte, erros


# ------------------------------------------------------------------ rascunhos (antes da aprovação)

def _rascunho_path(rid: str) -> Path:
    if not re.fullmatch(r"[a-z0-9]{12}", rid or ""):
        raise AcervoErro("Rascunho inválido.")
    return _rascunhos_dir() / f"{rid}.json"


def salvar_rascunho(dados: dict, rid: str | None = None, revisa: str | None = None) -> dict:
    """Guarda (ou atualiza) um rascunho fora do Vault. Aceita rascunho com erros; só a aprovação exige 0 erros.
    `revisa`: nome da fonte aprovada que este rascunho vai substituir ao ser aprovado."""
    fonte, erros = normalizar(dados)
    if rid:
        try:
            revisa = revisa or ler_rascunho(rid).get("revisa")
        except FileNotFoundError:
            pass
    rid = rid or secrets.token_hex(6)
    path = _rascunho_path(rid)
    path.parent.mkdir(parents=True, exist_ok=True)
    registro = {"id": rid, "atualizado_em": _agora(), "fonte": fonte, "erros": erros, "revisa": revisa or "",
                "origem": str((dados or {}).get("origem") or "")[:300]}
    with _lock:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(registro, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)
    return registro


def ler_rascunho(rid: str) -> dict:
    path = _rascunho_path(rid)
    if not path.is_file():
        raise FileNotFoundError("Rascunho não encontrado.")
    return json.loads(path.read_text(encoding="utf-8"))


def listar_rascunhos() -> list[dict]:
    d = _rascunhos_dir()
    out = []
    for p in sorted(d.glob("*.json")) if d.is_dir() else []:
        try:
            r = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        f = r.get("fonte") or {}
        out.append({"id": r.get("id"), "titulo": f.get("titulo"), "autor": f.get("autor"), "tipo": f.get("tipo"),
                    "capitulos": len(f.get("capitulos") or []), "erros": len(r.get("erros") or []),
                    "atualizado_em": r.get("atualizado_em")})
    return out


def descartar_rascunho(rid: str) -> bool:
    path = _rascunho_path(rid)
    if path.is_file():
        path.unlink()
        return True
    return False


# ------------------------------------------------------------------ aprovação: rascunho → Vault

def _ficha_md(fonte: dict, cap: dict, fslug: str) -> str:
    fm = {"tipo": "ficha", "fonte": fslug, "titulo": f"{fonte['titulo']} — {cap['titulo']}",
          "capitulo": cap["numero"], "conceitos": cap["conceitos"] or [], "base": fonte["base"]}
    if cap.get("paginas"):
        fm["paginas"] = cap["paginas"]
    partes = [f"# {cap['titulo']}", "", cap["descricao"], "",
              f"Fonte: [[{PASTA}/{fslug}/fonte|{fonte['titulo']}]]"
              + (f", {fonte['autor']}" if fonte.get("autor") else "") + (f" ({fonte['ano']})" if fonte.get("ano") else "")]
    for titulo, chave in (("Conceitos principais", "ideias"), ("Sinais observáveis no comportamento", "sinais"),
                          ("Perguntas de autoavaliação", "perguntas"), ("Limites (quando a ideia não vale)", "limites")):
        if cap.get(chave):
            partes += ["", f"## {titulo}", ""] + [f"- {x}" for x in cap[chave]]
    if cap["definicoes"]:
        partes += ["", "## Definições do autor", ""]
        for d in cap["definicoes"]:
            linha = f"- **[[{PASTA}/{PASTA_CONCEITOS}/{d['conceito']}|{d['conceito']}]]** ({d['posicao']}): {d['definicao']}"
            if d.get("citacao"):
                linha += f" — “{d['citacao']}”" + (f" (p. {d['pagina']})" if d.get("pagina") else "")
            if d.get("afastamento"):
                linha += f" Afasta-se do padrão: {d['afastamento']}"
            partes.append(linha)
    return vault.compose_note(fm, "\n".join(partes) + "\n")


def _fonte_md(fonte: dict, fslug: str) -> str:
    fm = {"tipo": "fonte", "titulo": fonte["titulo"], "autor": fonte.get("autor") or "", "ano": fonte.get("ano") or "",
          "tipo_fonte": fonte["tipo"], "base": fonte["base"], "situacao": fonte["situacao"],
          "aprovada_em": fonte.get("aprovada_em") or _agora()}
    if fonte.get("motivo_situacao"):
        fm["motivo_situacao"] = fonte["motivo_situacao"]
    linhas = [f"# {fonte['titulo']}", ""]
    if propria(fonte):
        linhas += ["> Reflexão própria: conclusões do usuário, separadas das fontes de autores.", ""]
    if fonte.get("resumo"):
        linhas += [fonte["resumo"], ""]
    if fonte.get("url"):
        linhas += [f"Endereço: {fonte['url']}", ""]
    linhas += ["## Capítulos", ""]
    linhas += [f"- [[{PASTA}/{fslug}/cap-{c['numero']:02d}|{c['numero']}. {c['titulo']}]]: {c['descricao']}"
               for c in fonte["capitulos"]]
    return vault.compose_note(fm, "\n".join(linhas) + "\n")


def _mapa(fonte: dict, fslug: str) -> dict:
    """O mapa de navegação, no formato do plano (mais situação, peso e definições curtas)."""
    return {
        "livro": fonte["titulo"], "autor": fonte.get("autor") or "", "ano": fonte.get("ano") or "",
        "tipo": fonte["tipo"], "base": fonte["base"], "situacao": fonte["situacao"],
        "motivo_situacao": fonte.get("motivo_situacao") or "", "url": fonte.get("url") or "",
        "resumo": fonte.get("resumo") or "", "aprovada_em": fonte.get("aprovada_em") or _agora(),
        "capitulos": [{**{k: c[k] for k in ("numero", "titulo", "descricao", "paginas", "conceitos",
                                             "palavras_chave", "frentes", "definicoes")},
                       "ficha": f"{PASTA}/{fslug}/cap-{c['numero']:02d}.md"} for c in fonte["capitulos"]],
    }


# Fase 2: nada aqui sobrescreve em silêncio o que a pessoa mexeu no Obsidian.
# - Estado (dados.json, mapa.json): só o Pegasus escreve; gravação atômica com novas tentativas no Windows.
# - Fichas geradas (fonte.md, cap-NN.md): vault.gravar_gerada (hash no frontmatter; editada fora, a versão nova
#   vai para "<nome> (versão do Pegasus).md" com aviso e registro em .pegasus/conflitos.json).
# - Conceitos (Conceitos/<x>.md): a pessoa escreve a definição. Criar só se não existe e mudar só a seção da
#   definição padrão, com compare-and-swap por hash (vault.modificar_nota).

def _escrever(path: Path, texto: str) -> None:
    """Arquivo de estado (JSON) que só o Pegasus escreve."""
    vault.escrever_atomico(path, texto)


def _escrever_gerada(cfg: dict, path: Path, texto: str) -> Path:
    """Ficha que o Pegasus gera e regera (fonte.md, cap-NN.md): CAS por hash, sem apagar edição manual."""
    return vault.gravar_gerada(cfg["obsidian_vault_path"], path, texto)


def _copia_do_pegasus(p: Path) -> bool:
    return vault.SUFIXO_COPIA.strip(" ") in p.stem


def _gravar_fonte(cfg: dict, fonte: dict, fslug: str) -> None:
    d = _raiz(cfg) / fslug
    with _lock:
        d.mkdir(parents=True, exist_ok=True)
        # Capítulo que saiu numa revisão: a ficha antiga sai também (o mapa é a lista oficial).
        validos = {f"cap-{c['numero']:02d}.md" for c in fonte["capitulos"]}
        for velho in d.glob("cap-*.md"):
            if velho.name in validos or _copia_do_pegasus(velho):
                continue  # cópia "(versão do Pegasus)" é de um conflito aberto: fica até a pessoa resolver
            try:
                editada = vault.editada_fora(velho.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                editada = True
            if editada:
                log.warning("Ficha %s saiu do mapa, mas foi editada no Obsidian: ficou no lugar.", velho.name)
                continue
            velho.unlink()
        for c in fonte["capitulos"]:
            _escrever_gerada(cfg, d / f"cap-{c['numero']:02d}.md", _ficha_md(fonte, c, fslug))
        _escrever_gerada(cfg, d / "fonte.md", _fonte_md(fonte, fslug))
        _escrever(d / "dados.json", json.dumps(fonte, ensure_ascii=False, indent=2) + "\n")
        _escrever(d / "mapa.json", json.dumps(_mapa(fonte, fslug), ensure_ascii=False, indent=2) + "\n")
        for c in fonte["capitulos"]:
            for conceito in c["conceitos"]:
                garantir_conceito(cfg, conceito)


def aprovar(cfg: dict, rid: str) -> dict:
    """O usuário revisou o rascunho: ele vira fonte aprovada no Vault. Recusa se houver erro de regra.
    Rascunho de revisão substitui a fonte original e mantém a situação dela (rebaixada continua rebaixada)."""
    r = ler_rascunho(rid)
    fonte, erros = normalizar(r.get("fonte") or {})
    if erros:
        raise AcervoErro("O rascunho ainda tem problemas: " + " ".join(erros[:5]))
    revisa = r.get("revisa") or ""
    if revisa:
        fslug = slug(revisa)
        antes = ler_dados(cfg, fslug)
        fonte.update({k: antes.get(k) for k in ("situacao", "motivo_situacao", "aprovada_em")})
    else:
        fslug = slug(f"{fonte['titulo']}-{fonte['autor']}" if fonte.get("autor") else fonte["titulo"])
        if (_raiz(cfg) / fslug / "dados.json").exists():
            raise AcervoErro("Já existe uma fonte com esse nome. Para mudar, use Revisar na fonte existente.")
        fonte.update({"situacao": "aprovada", "aprovada_em": _agora()})
    _gravar_fonte(cfg, fonte, fslug)
    descartar_rascunho(rid)
    return {"fonte": fslug, "fichas": len(fonte["capitulos"])}


# ------------------------------------------------------------------ leitura do acervo

def ler_dados(cfg: dict, fonte: str) -> dict:
    p = _fonte_dir(cfg, fonte) / "dados.json"
    if not p.is_file():
        raise FileNotFoundError("Fonte não encontrada.")
    return json.loads(p.read_text(encoding="utf-8"))


def ler_mapa(cfg: dict, fonte: str) -> dict:
    p = _fonte_dir(cfg, fonte) / "mapa.json"
    if not p.is_file():
        raise FileNotFoundError("Fonte não encontrada.")
    m = json.loads(p.read_text(encoding="utf-8"))
    m["slug"] = fonte
    m["peso"] = peso({"base": m.get("base"), "situacao": m.get("situacao")})
    return m


def fontes(cfg: dict, incluir_retiradas: bool = True) -> list[dict]:
    raiz = _raiz(cfg)
    out = []
    if not raiz.is_dir():
        return out
    for d in sorted(raiz.iterdir()):
        if not d.is_dir() or d.name.startswith(("_", ".")) or not (d / "mapa.json").is_file():
            continue
        try:
            m = ler_mapa(cfg, d.name)
        except (OSError, ValueError, AcervoErro):
            continue
        if not incluir_retiradas and m.get("situacao") == "retirada":
            continue
        out.append(m)
    return out


def _conceito_path(cfg: dict, conceito: str) -> Path:
    s = slug(conceito)
    return _raiz(cfg) / PASTA_CONCEITOS / f"{s}.md"


def garantir_conceito(cfg: dict, conceito: str) -> None:
    """Cria a nota do conceito padrão, vazia, se ainda não existe (vira lacuna até alguém definir)."""
    p = _conceito_path(cfg, conceito)
    if p.exists():
        return
    fm = {"tipo": "conceito", "titulo": conceito.replace("-", " ")}
    corpo = (f"# {fm['titulo'].capitalize()}\n\n## Definição padrão\n\n\n"
             "## Observações\n\nAs visões de cada autor ficam nas fichas das fontes.\n")
    p.parent.mkdir(parents=True, exist_ok=True)
    try:  # CAS "não pode existir": se o Obsidian criou a nota agora, a dela vale
        vault._gravar_se_igual(p, vault.compose_note(fm, corpo), None)
    except vault.NotaMudou:
        pass


_SECAO_PADRAO = re.compile(r"^##\s+Defini[cç][aã]o padr[aã]o\s*$(.*?)(?=^##\s|\Z)", re.M | re.S | re.I)


def definicao_padrao(cfg: dict, conceito: str) -> str:
    p = _conceito_path(cfg, conceito)
    if not p.is_file():
        return ""
    _, corpo = vault.split_frontmatter(p.read_text(encoding="utf-8", errors="replace"))
    m = _SECAO_PADRAO.search(corpo)
    return (m.group(1) if m else "").strip()


def definir_padrao(cfg: dict, conceito: str, definicao: str) -> None:
    definicao = (definicao or "").strip()
    if not definicao or len(definicao) > TEXTO_CAMPO_MAX:
        raise AcervoErro("Definição padrão vazia ou longa demais.")
    garantir_conceito(cfg, conceito)
    p = _conceito_path(cfg, conceito)
    novo = f"## Definição padrão\n\n{definicao}\n\n"

    def trocar(atual: str) -> str:
        fm, corpo = vault.split_frontmatter(atual)
        corpo = _SECAO_PADRAO.sub(lambda _m: novo, corpo, count=1) if _SECAO_PADRAO.search(corpo) else \
            corpo.rstrip() + "\n\n" + novo
        return vault.compose_note(fm, corpo)
    vp = cfg["obsidian_vault_path"]
    with _lock:  # CAS: se o Obsidian salvou no meio, a troca é refeita sobre o texto novo (só a seção muda)
        vault.modificar_nota(vp, vault.rel_of(vp, p), trocar)


def conceito(cfg: dict, nome: str, lente: str = "padrao") -> dict:
    """Um conceito pela lente escolhida: só o padrão, a visão de uma fonte ou a comparação entre autores.
    Definições de fontes retiradas ou em rascunho nunca aparecem."""
    s = slug(nome)
    if lente not in LENTES and not lente.startswith("fonte:"):
        raise AcervoErro("Lente inválida: use padrao, comparar ou fonte:<nome>.")
    autores, proprias = [], []
    for m in fontes(cfg, incluir_retiradas=False):
        if lente.startswith("fonte:") and m["slug"] != lente[6:]:
            continue
        for c in m.get("capitulos") or []:
            for d in c.get("definicoes") or []:
                if d.get("conceito") != s:
                    continue
                item = {**d, "fonte": m["slug"], "livro": m.get("livro"), "autor": m.get("autor"),
                        "base": m.get("base"), "situacao": m.get("situacao"), "peso": m["peso"],
                        "capitulo": c.get("numero"), "ficha": c.get("ficha")}
                (proprias if propria(m) else autores).append(item)
    autores.sort(key=lambda d: (-d["peso"], d["livro"] or ""))
    divergem = [d for d in autores if d["posicao"] == "diverge"]
    alinham = [d for d in autores if d["posicao"] != "diverge"]
    out = {"conceito": s, "lente": lente, "padrao": definicao_padrao(cfg, s),
           "conflito": bool(divergem and alinham),
           "lados": {"diverge": [d["fonte"] for d in divergem], "alinha": [d["fonte"] for d in alinham]}
           if divergem and alinham else None}
    if lente == "padrao":
        out["autores"], out["proprias"] = [], []
        out["outros_angulos"] = len(autores)  # a tela pode sugerir "ver pela visão dos livros"
    else:
        out["autores"], out["proprias"] = autores, proprias
    return out


def conceitos(cfg: dict) -> list[dict]:
    """Todos os conceitos conhecidos (com nota padrão ou citados por alguma fonte ativa)."""
    nomes = set()
    pasta = _raiz(cfg) / PASTA_CONCEITOS
    if pasta.is_dir():
        nomes |= {p.stem for p in pasta.glob("*.md")}
    uso: dict[str, dict] = {}
    for m in fontes(cfg, incluir_retiradas=False):
        for c in m.get("capitulos") or []:
            for nome in c.get("conceitos") or []:
                nomes.add(nome)
                u = uso.setdefault(nome, {"fontes": set(), "peso": 0.0, "cientifica": False})
                if m["slug"] not in u["fontes"] and m["peso"] > 0 and not propria(m):
                    u["fontes"].add(m["slug"])
                    u["peso"] += m["peso"]
                    u["cientifica"] = u["cientifica"] or m.get("base") in ("cientifica", "mista")
    out = []
    for nome in sorted(nomes):
        u = uso.get(nome) or {"fontes": set(), "peso": 0.0, "cientifica": False}
        out.append({"conceito": nome, "tem_padrao": bool(definicao_padrao(cfg, nome)),
                    "fontes": sorted(u["fontes"]), "peso_total": u["peso"], "base_cientifica": u["cientifica"]})
    return out


def lacunas(cfg: dict) -> dict:
    cs = conceitos(cfg)
    return {
        "sem_padrao": [c["conceito"] for c in cs if not c["tem_padrao"]],
        "sem_fonte": [c["conceito"] for c in cs if not c["fontes"]],
        "so_opiniao": [c["conceito"] for c in cs if c["fontes"] and not c["base_cientifica"]],
    }


SUGESTOES_MAX = 8


def sugestoes_de_busca(cfg: dict) -> list[dict]:
    """O que buscar para tapar as lacunas, do tema que você mais cita no Vault para o menos citado.

    Calculado pelo Python, sem IA: conceitos sem fonte de autor pedem um livro ou estudo; conceitos só com
    opinião pedem pesquisa científica. O texto em `pesquisa` vai para o chat, onde a Hyper Research busca
    candidatos com fonte e você escolhe o que adicionar à Biblioteca.
    """
    lac = lacunas(cfg)
    alvos = [(c, "sem_fonte") for c in lac["sem_fonte"]] + [(c, "so_opiniao") for c in lac["so_opiniao"]]
    if not alvos:
        return []
    textos = _textos_do_vault(cfg)
    out = []
    for conceito_, motivo in alvos:
        termo = _termo_busca(_rotulo(conceito_))
        mencoes = sum(1 for _, t in textos if termo and termo in t)
        rot = _rotulo(conceito_)
        if motivo == "sem_fonte":
            o_que = f"Um livro ou estudo de referência sobre {rot}"
            pesquisa = (f"Pesquise livros e estudos bem avaliados sobre {rot}. Quero até 3 candidatos para a minha "
                        f"Biblioteca, cada um com autor, ano, tipo (livro, artigo, estudo) e se a base é pesquisa "
                        f"científica ou opinião do autor, com a fonte de onde tirou isso.")
        else:
            o_que = f"Pesquisa científica (estudo revisado ou meta-análise) sobre {rot}"
            pesquisa = (f"Minha Biblioteca só tem fontes de opinião sobre {rot}. Pesquise estudos revisados, "
                        f"revisões sistemáticas ou meta-análises sobre isso. Quero até 3 candidatos com autor, ano, "
                        f"onde foi publicado e o que concluiu, com a fonte.")
        out.append({"conceito": conceito_, "motivo": motivo, "o_que_buscar": o_que, "mencoes": mencoes,
                    "pesquisa": pesquisa})
    out.sort(key=lambda x: (-x["mencoes"], x["motivo"] != "sem_fonte", x["conceito"]))
    return out[:SUGESTOES_MAX]


def conflitos(cfg: dict) -> list[dict]:
    out = []
    for c in conceitos(cfg):
        v = conceito(cfg, c["conceito"], "comparar")
        if v["conflito"]:
            out.append({"conceito": c["conceito"], **v["lados"]})
    return out


# ------------------------------------------------------------------ atualizar e tirar fontes

def impacto(cfg: dict, fonte: str) -> dict:
    """O que depende da fonte: fichas, conceitos, notas do Vault que a citam e conceitos que ficariam sem fonte."""
    m = ler_mapa(cfg, fonte)
    fichas = [c["ficha"] for c in m.get("capitulos") or []]
    cs = sorted({n for c in m.get("capitulos") or [] for n in c.get("conceitos") or []})
    restantes = {c["conceito"]: [f for f in c["fontes"] if f != fonte] for c in conceitos(cfg) if c["conceito"] in cs}
    alvo = f"{PASTA}/{fonte}/"
    notas = [n["path"] for n in vault.list_notes(cfg["obsidian_vault_path"]) if alvo in n.get("content", "")]
    return {"fonte": fonte, "fichas": fichas, "conceitos": cs, "notas": notas,
            "conceitos_sem_fonte": sorted(c for c, rest in restantes.items() if not rest)}


def mudar_situacao(cfg: dict, fonte: str, situacao: str, motivo: str = "") -> dict:
    """Rebaixar, retirar ou reativar uma fonte. Devolve o impacto (o que dependia dela)."""
    if situacao not in SITUACOES:
        raise AcervoErro(f"Situação inválida: use {', '.join(SITUACOES)}.")
    motivo = (motivo or "").strip()
    if situacao != "aprovada" and not motivo:
        raise AcervoErro("Diga o motivo (por exemplo: superado por um estudo novo).")
    fonte_dados = ler_dados(cfg, fonte)
    info = impacto(cfg, fonte)
    fonte_dados.update({"situacao": situacao, "motivo_situacao": motivo[:300] if situacao != "aprovada" else ""})
    _gravar_fonte(cfg, fonte_dados, fonte)
    return {**info, "situacao": situacao, "peso": peso(fonte_dados)}


def revisar(cfg: dict, fonte: str) -> dict:
    """Abre uma fonte aprovada como rascunho para edição; aprovar de novo (com o mesmo nome) substitui."""
    r = salvar_rascunho({**ler_dados(cfg, fonte), "origem": f"revisão de {fonte}"}, revisa=fonte)
    return r


# ------------------------------------------------------------------ navegação pelo mapa

def _termos(texto: str) -> set[str]:
    return set(vault.keywords(texto))


def buscar(cfg: dict, pergunta: str, limite: int = 4, fonte: str | None = None) -> list[dict]:
    """Consulta só os mapas (leves) e devolve os capítulos mais prováveis, ordenados por relevância x peso.

    Pontos: conceito citado na pergunta 3, palavra-chave 2, palavra do título/descrição 1. O peso da fonte
    desempata e multiplica (um estudo revisado pesa mais que um livro de opinião). Fonte retirada não entra.
    """
    termos = _termos(pergunta)
    texto = vault.normalize_text(pergunta)
    if not termos:
        return []
    achados = []
    for m in fontes(cfg, incluir_retiradas=False):
        if fonte and m["slug"] != fonte:
            continue
        if m["peso"] <= 0:
            continue
        for c in m.get("capitulos") or []:
            pontos = 0.0
            for nome in c.get("conceitos") or []:
                if nome.replace("-", " ") in texto or nome in termos:
                    pontos += 3
            pontos += 2 * len(termos & {p for k in c.get("palavras_chave") or [] for p in _termos(k)})
            pontos += len(termos & _termos(f"{c.get('titulo', '')} {c.get('descricao', '')}"))
            if pontos <= 0:
                continue
            achados.append({"fonte": m["slug"], "livro": m.get("livro"), "autor": m.get("autor"),
                            "ano": m.get("ano"), "base": m.get("base"), "situacao": m.get("situacao"),
                            "propria": propria(m), "capitulo": c.get("numero"), "titulo": c.get("titulo"),
                            "paginas": c.get("paginas") or "", "ficha": c.get("ficha"),
                            "pontos": pontos, "relevancia": round(pontos * (1 + m["peso"] / 3), 3)})
    achados.sort(key=lambda a: (-a["relevancia"], a["livro"] or "", a["capitulo"] or 0))
    return achados[:limite]


def ler_ficha(cfg: dict, ficha: str) -> str:
    """Texto da ficha (só fichas de dentro do acervo)."""
    rel = (ficha or "").replace("\\", "/")
    if not rel.startswith(PASTA + "/"):
        raise AcervoErro("Ficha inválida.")
    raiz = _raiz(cfg).resolve()
    alvo = (Path(cfg["obsidian_vault_path"]).expanduser() / rel).resolve()
    if not alvo.is_relative_to(raiz) or alvo.suffix != ".md" or not alvo.is_file():
        raise FileNotFoundError("Ficha não encontrada.")
    return alvo.read_text(encoding="utf-8", errors="replace")


# ------------------------------------------------------------------ medir o uso

SCHEMA_USO = """
CREATE TABLE IF NOT EXISTS uso_acervo (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER, ficha TEXT, fonte TEXT
);
CREATE INDEX IF NOT EXISTS idx_uso_acervo_ficha ON uso_acervo(ficha);
"""


def _db():
    import chat_store
    conn = chat_store._connect()
    conn.executescript(SCHEMA_USO)
    return conn


def registrar_uso(fichas: list[str]) -> None:
    if not fichas:
        return
    ts = int(_dt.datetime.now().timestamp() * 1000)
    with _lock:
        conn = _db()
        try:
            conn.executemany("INSERT INTO uso_acervo (ts, ficha, fonte) VALUES (?, ?, ?)",
                             [(ts, f, (f.split("/") + ["", ""])[1]) for f in fichas])
            conn.commit()
        finally:
            conn.close()


def uso(cfg: dict) -> dict:
    """Quantas vezes cada ficha apareceu numa resposta, e quais nunca foram usadas."""
    with _lock:
        conn = _db()
        try:
            rows = conn.execute("SELECT ficha, COUNT(*) AS n, MAX(ts) AS ultimo FROM uso_acervo GROUP BY ficha").fetchall()
        finally:
            conn.close()
    contagem = {r["ficha"]: {"vezes": r["n"], "ultimo": r["ultimo"]} for r in rows}
    todas = [c["ficha"] for m in fontes(cfg, incluir_retiradas=False) for c in m.get("capitulos") or []]
    usadas = sorted(({"ficha": f, **contagem[f]} for f in todas if f in contagem), key=lambda x: -x["vezes"])
    return {"usadas": usadas, "nunca_usadas": [f for f in todas if f not in contagem]}


def resumo(cfg: dict) -> dict:
    fs = fontes(cfg)
    return {
        "fontes": [{k: m.get(k) for k in ("slug", "livro", "autor", "ano", "tipo", "base", "situacao",
                                          "motivo_situacao", "peso")} | {"capitulos": len(m.get("capitulos") or [])}
                   for m in fs],
        "rascunhos": listar_rascunhos(),
        "conceitos": conceitos(cfg),
        "lacunas": lacunas(cfg),
        "conflitos": conflitos(cfg),
    }


# ------------------------------------------------------------------ ver o mapa (gráfico de conexões)

GRAFO_NOTAS_POR_CONCEITO = 5


def _rotulo(conceito: str) -> str:
    return conceito.replace("-", " ")


def _textos_do_vault(cfg: dict) -> list[tuple[dict, str]]:
    """Notas e conversas do Vault com o texto normalizado (sem acento, só letras e números)."""
    try:
        notas = vault.list_notes(cfg["obsidian_vault_path"], [*vault.FOLDERS, vault.CONVERSAS_FOLDER])
    except OSError:
        return []
    return [(n, " " + re.sub(r"[^a-z0-9]+", " ", vault.normalize_text(n["title"] + " " + n["body"])) + " ")
            for n in notas]


def _termo_busca(rotulo: str) -> str:
    termo = re.sub(r"[^a-z0-9]+", " ", vault.normalize_text(rotulo)).strip()
    return f" {termo} " if len(termo) >= 3 else ""


def grafo(cfg: dict) -> dict:
    """Como os conceitos se ligam entre fontes, notas e conversas. Tudo calculado pelo Python.

    Nós: conceitos, fontes (ativas) e notas do Vault que falam do conceito. Ligações:
    - `define`: fonte → conceito (com a posição do autor: alinhada, amplia, diverge);
    - `junto`: conceito ↔ conceito que aparecem no mesmo capítulo (peso = quantas vezes);
    - `cita`: nota → conceito (a nota menciona o conceito pelo nome).
    """
    nos, ligacoes = {}, []
    juntos: dict[tuple, int] = {}
    for m in fontes(cfg, incluir_retiradas=False):
        fid = f"fonte:{m['slug']}"
        nos[fid] = {"id": fid, "tipo": "reflexao" if propria(m) else "fonte", "rotulo": m.get("livro") or m["slug"],
                    "peso": m["peso"], "situacao": m.get("situacao")}
        posicoes: dict[str, str] = {}
        for c in m.get("capitulos") or []:
            cs = sorted(set(c.get("conceitos") or []))
            for nome in cs:
                posicoes.setdefault(nome, "")
            for d in c.get("definicoes") or []:
                if d.get("conceito") and (d.get("posicao") == "diverge" or not posicoes.get(d["conceito"])):
                    posicoes[d["conceito"]] = d.get("posicao") or ""
            for i, a in enumerate(cs):
                for b in cs[i + 1:]:
                    juntos[(a, b)] = juntos.get((a, b), 0) + 1
        for nome, pos in posicoes.items():
            ligacoes.append({"de": fid, "para": f"conceito:{nome}", "tipo": "define", "posicao": pos or "alinhada"})
    conflitantes = {c["conceito"] for c in conflitos(cfg)}
    for c in conceitos(cfg):
        cid = f"conceito:{c['conceito']}"
        nos[cid] = {"id": cid, "tipo": "conceito", "rotulo": _rotulo(c["conceito"]), "peso": c["peso_total"],
                    "tem_padrao": c["tem_padrao"], "conflito": c["conceito"] in conflitantes}
    for (a, b), n in juntos.items():
        ligacoes.append({"de": f"conceito:{a}", "para": f"conceito:{b}", "tipo": "junto", "peso": n})
    # Notas e conversas que mencionam o conceito pelo nome (palavra inteira, sem acento).
    textos = _textos_do_vault(cfg)
    for c in [n for n in nos.values() if n["tipo"] == "conceito"]:
        termo = _termo_busca(c["rotulo"])
        if not termo:
            continue
        achadas = [n for n, t in textos if termo in t][:GRAFO_NOTAS_POR_CONCEITO]
        for n in achadas:
            nid = f"nota:{n['path']}"
            nos.setdefault(nid, {"id": nid, "tipo": "nota", "rotulo": n["title"], "path": n["path"]})
            ligacoes.append({"de": nid, "para": c["id"], "tipo": "cita"})
    return {"nos": list(nos.values()), "ligacoes": ligacoes}


# ------------------------------------------------------------------ revisar o que leu (repetição espaçada)

SCHEMA_REVISAO = """
CREATE TABLE IF NOT EXISTS revisao_acervo (
    ficha TEXT PRIMARY KEY, proxima TEXT, intervalo INTEGER, acertos INTEGER, erros INTEGER, ultima TEXT
);
"""
INTERVALO_MAX = 120


def _db_revisao():
    conn = _db()
    conn.executescript(SCHEMA_REVISAO)
    return conn


def cartoes(cfg: dict, fonte: str | None = None, quantos: int = 5, hoje: str | None = None) -> list[dict]:
    """Fichas para revisar hoje: primeiro as nunca revisadas e as vencidas, a mais atrasada antes.
    Cada cartão traz a pergunta (das perguntas de autoavaliação ou da descrição) e o que lembrar
    (conceitos principais, definições do autor), sem chamada de IA."""
    hoje = hoje or _agora()
    with _lock:
        conn = _db_revisao()
        try:
            estado = {r["ficha"]: dict(r) for r in conn.execute("SELECT * FROM revisao_acervo").fetchall()}
        finally:
            conn.close()
    candidatos = []
    for m in fontes(cfg, incluir_retiradas=False):
        if fonte and m["slug"] != fonte:
            continue
        try:
            dados = ler_dados(cfg, m["slug"])
        except (OSError, ValueError):
            continue
        por_num = {c["numero"]: c for c in dados.get("capitulos") or []}
        for c in m.get("capitulos") or []:
            e = estado.get(c["ficha"])
            if e and e["proxima"] > hoje:
                continue
            cap = por_num.get(c["numero"]) or {}
            if not (cap.get("ideias") or cap.get("definicoes") or cap.get("descricao")):
                continue
            perguntas = cap.get("perguntas") or []
            pergunta = perguntas[(e["acertos"] + e["erros"]) % len(perguntas)] if (perguntas and e) else (
                perguntas[0] if perguntas else f"O que o capítulo “{cap.get('titulo')}” diz? Tente lembrar antes de abrir.")
            candidatos.append(((e["proxima"] if e else ""), {
                "ficha": c["ficha"], "fonte": m["slug"], "livro": m.get("livro"), "capitulo": c["numero"],
                "titulo": cap.get("titulo"), "paginas": cap.get("paginas") or "", "pergunta": pergunta,
                "resumo": cap.get("descricao") or "", "ideias": cap.get("ideias") or [],
                "definicoes": [{k: d.get(k) for k in ("conceito", "definicao", "citacao", "pagina")}
                               for d in cap.get("definicoes") or []],
                "revisoes": (e["acertos"] + e["erros"]) if e else 0}))
    candidatos.sort(key=lambda x: x[0])  # "" (nunca revisada) vem antes de qualquer data
    return [c for _, c in candidatos[:max(1, min(quantos, 30))]]


def registrar_revisao(cfg: dict, ficha: str, lembrei: bool, hoje: str | None = None) -> dict:
    """Lembrou: o intervalo dobra (1, 2, 4, 8… até 120 dias). Não lembrou: volta para amanhã."""
    ler_ficha(cfg, ficha)  # só fichas do acervo
    hoje_d = _dt.date.fromisoformat(hoje or _agora())
    with _lock:
        conn = _db_revisao()
        try:
            r = conn.execute("SELECT * FROM revisao_acervo WHERE ficha = ?", (ficha,)).fetchone()
            intervalo, acertos, erros = (r["intervalo"], r["acertos"], r["erros"]) if r else (0, 0, 0)
            if lembrei:
                intervalo, acertos = min(max(intervalo * 2, 1), INTERVALO_MAX), acertos + 1
            else:
                intervalo, erros = 1, erros + 1
            proxima = (hoje_d + _dt.timedelta(days=intervalo)).isoformat()
            conn.execute("INSERT OR REPLACE INTO revisao_acervo (ficha, proxima, intervalo, acertos, erros, ultima) "
                         "VALUES (?, ?, ?, ?, ?, ?)", (ficha, proxima, intervalo, acertos, erros, hoje_d.isoformat()))
            conn.commit()
        finally:
            conn.close()
    return {"ficha": ficha, "proxima": proxima, "intervalo": intervalo, "acertos": acertos, "erros": erros}


def revisoes_pendentes(cfg: dict, hoje: str | None = None) -> int:
    return len(cartoes(cfg, quantos=30, hoje=hoje))


# ------------------------------------------------------------------ aplicar a uma ideia (ótica de um livro)

APLICAR_SISTEMA = """Você passa uma ideia ou projeto do usuário pela ótica dos livros da biblioteca dele. Use SÓ as \
fichas dadas em <fichas>. Estrutura da resposta, em Markdown, em português do Brasil:
## O que os livros dizem que se aplica
Pontos concretos da ideia que um conceito das fichas ilumina, cada um com a etiqueta da ficha, por exemplo [F1].
## Riscos e sinais de alerta
Sinais observáveis e limites das fichas que valem para esta ideia [F2].
## Perguntas para você
Até 3 perguntas de autoavaliação das fichas, adaptadas à ideia.
Regras: cite livro e página como estão nas fichas; não invente conceito, citação ou página; se as fichas não \
tocam a ideia, diga isso em uma frase. Não dê notas nem mexa no placar: isso é do sistema. Diga quando a fonte é \
opinião do autor e quando é base científica."""
_F_RE = re.compile(r"\[(F\d{1,2})\]")


def aplicar(cfg: dict, nota: str, fonte: str | None = None, chamar=None) -> dict:
    """Analisa uma nota (ideia, projeto, decisão) pela ótica de uma fonte, ou das mais ligadas ao assunto."""
    vp = cfg["obsidian_vault_path"]
    n = vault.read_note(vp, nota)
    _, corpo = vault.split_frontmatter(n["content"])
    pergunta = f"{n['title']}\n{corpo[:3000]}"
    achados = buscar(cfg, pergunta, limite=4, fonte=fonte)
    if not achados and fonte:  # o livro escolhido não bate por palavra: usa os primeiros capítulos dele
        m = ler_mapa(cfg, fonte)
        if m["peso"] <= 0:
            raise AcervoErro("Essa fonte está retirada ou em rascunho.")
        achados = [{"fonte": fonte, "livro": m.get("livro"), "autor": m.get("autor"), "base": m.get("base"),
                    "capitulo": c["numero"], "paginas": c.get("paginas") or "", "ficha": c["ficha"],
                    "propria": propria(m)} for c in (m.get("capitulos") or [])[:3]]
    if not achados:
        raise AcervoErro("Nenhuma ficha da biblioteca toca este assunto. Escolha um livro ou adicione uma fonte.")
    blocos, fontes_ = [], []
    for i, a in enumerate(achados, 1):
        fid = f"F{i}"
        texto = ler_ficha(cfg, a["ficha"])[:4000]
        base = "reflexão própria" if a.get("propria") else f"base {a.get('base')}"
        blocos.append(f'<ficha id="{fid}" livro="{a["livro"]}" capitulo="{a["capitulo"]}" '
                      f'paginas="{a.get("paginas") or ""}" {base}>\n{texto}\n</ficha>')
        fontes_.append({"id": fid, "ficha": a["ficha"], "livro": a["livro"], "capitulo": a["capitulo"],
                        "paginas": a.get("paginas") or ""})
    pedido = (f"<ideia caminho=\"{n['path']}\">\n# {n['title']}\n{corpo[:6000]}\n</ideia>\n\n"
              f"<fichas>\n" + "\n\n".join(blocos) + "\n</fichas>")
    texto = (chamar or _chamar_forte)(cfg, APLICAR_SISTEMA, pedido)
    citadas = {m.group(1) for m in _F_RE.finditer(texto or "")}
    usadas = [f for f in fontes_ if f["id"] in citadas]
    registrar_uso([f["ficha"] for f in usadas])
    return {"nota": n["path"], "titulo": n["title"], "texto": (texto or "").strip(), "fontes": usadas,
            "consultadas": fontes_}


def _chamar_forte(cfg: dict, sistema: str, pedido: str) -> str:
    import providers  # import tardio: providers depende de config
    chain = [x for x in providers.chat_chain(cfg) if x in providers.STRONG]
    if not chain:
        raise AcervoErro("Aplicar a uma ideia precisa de um modelo forte (Claude ou Gemini) configurado.")
    return providers.chat(cfg, system=sistema, messages=[{"role": "user", "content": pedido}], temperature=0.3,
                          reasoning="longo", role="orquestrador", chain=chain).text


def salvar_aplicacao(cfg: dict, nota: str, texto: str, fontes_: list[dict]) -> str:
    """Acrescenta a análise no fim da nota, com as fontes por extenso. Não mexe no frontmatter nem no placar."""
    vp = cfg["obsidian_vault_path"]
    n = vault.read_note(vp, nota)
    texto = (texto or "").strip()
    if not texto or len(texto) > 20000:
        raise AcervoErro("Análise vazia ou longa demais.")
    livros = sorted({f.get("livro") or "" for f in fontes_ or [] if isinstance(f, dict)} - {""})
    for f in fontes_ or []:
        if isinstance(f, dict) and f.get("id") and f.get("ficha", "").startswith(PASTA + "/"):
            texto = texto.replace(f"[{f['id']}]", f"([[{f['ficha'][:-3]}|{f.get('livro')}, cap. {f.get('capitulo')}"
                                  + (f", p. {f['paginas']}" if f.get("paginas") else "") + "]])")
    titulo = "Pela ótica da biblioteca" + (f" ({', '.join(livros)})" if livros else "")
    secao = f"\n\n## {titulo} — {_agora()}\n\n{texto}\n"
    # Compare-and-swap: se a nota mudou no Obsidian enquanto o modelo pensava, a seção entra no texto novo.
    return vault.modificar_nota(vp, n["path"], lambda atual: atual.rstrip() + secao)
