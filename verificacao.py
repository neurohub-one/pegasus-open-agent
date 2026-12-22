"""Pegasus — ciclo de verificação do OpenCode (Fase 4).

Fecha o ciclo "tentar, ver o erro e corrigir" entre o Pegasus e o OpenCode, que antes terminava na pessoa:

1. **Critérios de aceite:** todo SPEC termina com `## Critérios de Aceite`, uma lista conferível:
       - [comando] python -m pytest -q          -> roda na pasta do projeto; passa com código 0
       - [arquivo] src/app.py                   -> o arquivo existe
       - [contem] README.md :: Como instalar    -> o arquivo existe e tem o texto
       - [manual] A tela mostra o preço total   -> o modelo forte julga pelo relato do OpenCode
   Os comandos fazem parte do SPEC que a pessoa revisa e manda executar: mandar o SPEC é aprovar esses
   comandos. Mesmo assim, a lista de comandos sempre bloqueados (maos/permissoes.py) vale aqui.
2. **Conferência:** quando o OpenCode termina, o Python confere o que é medível. O modelo forte só julga os
   critérios [manual]. Sem modelo forte, eles ficam "a conferir" pela pessoa (não travam o ciclo).
3. **Retorno:** se algo falhar, o Pegasus devolve ao OpenCode, na mesma sessão, com o erro exato. No máximo
   MAX_DEVOLUCOES vezes; depois para e mostra o que faltou.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path, PurePosixPath

import chat_store
import config
import vault
from maos import permissoes, terminal

log = logging.getLogger("pegasus.verificacao")

MAX_DEVOLUCOES = 3
MAX_CRITERIOS = 20
TEMPO_COMANDO_PADRAO = 300
SAIDA_NO_RETORNO = 3000
TIPOS = ("comando", "arquivo", "contem", "manual")

_SECAO_RE = re.compile(r"^##\s+Crit[ée]rios\s+de\s+Aceite\s*$", re.M | re.I)
_ITEM_RE = re.compile(r"^\s*[-*]\s*\[(comando|arquivo|cont[ée]m|manual)\]\s*(.+?)\s*$", re.I)

SPEC_INSTRUCOES = """
## Critérios de Aceite
- [comando] <comando que prova que funciona, ex.: python -m pytest -q>
- [arquivo] <caminho relativo de um arquivo que precisa existir>
- [contem] <caminho relativo> :: <texto que precisa aparecer nele>
- [manual] <critério que não dá para medir por comando ou arquivo>
"""


@dataclass
class Criterio:
    tipo: str
    texto: str
    arquivo: str = ""
    trecho: str = ""


@dataclass
class Resultado:
    tipo: str
    texto: str
    ok: bool | None  # None = a conferir pela pessoa
    detalhe: str = ""
    saida: str = ""


@dataclass
class Conferencia:
    resultados: list = field(default_factory=list)

    @property
    def falhas(self) -> list:
        return [r for r in self.resultados if r.ok is False]

    @property
    def aprovada(self) -> bool:
        return bool(self.resultados) and not self.falhas

    def resumo(self) -> dict:
        ok = sum(1 for r in self.resultados if r.ok)
        return {"total": len(self.resultados), "ok": ok, "falhas": len(self.falhas),
                "a_conferir": sum(1 for r in self.resultados if r.ok is None)}

    def to_json(self) -> str:
        return json.dumps({"resumo": self.resumo(), "resultados": [asdict(r) for r in self.resultados]},
                          ensure_ascii=False)


# ------------------------------------------------------------------ 1. critérios

def extrair_criterios(spec_md: str) -> list[Criterio]:
    """Lê a seção `## Critérios de Aceite` do SPEC. Linhas fora do formato são ignoradas."""
    m = _SECAO_RE.search(spec_md or "")
    if not m:
        return []
    resto = spec_md[m.end():]
    prox = re.search(r"^##?\s+", resto, re.M)
    secao = resto[: prox.start()] if prox else resto
    out = []
    for linha in secao.splitlines():
        im = _ITEM_RE.match(linha)
        if not im:
            continue
        tipo = im.group(1).lower().replace("contém", "contem")
        texto = im.group(2).strip()
        if len(texto) >= 2 and texto[0] == texto[-1] == "`":
            texto = texto[1:-1].strip()
        c = Criterio(tipo=tipo, texto=texto)
        if tipo in ("arquivo", "contem"):
            alvo, _, trecho = texto.partition("::")
            c.arquivo = alvo.strip().strip("`").strip()
            c.trecho = trecho.strip().strip("`").strip()
            if tipo == "contem" and not c.trecho:
                continue
        if texto:
            out.append(c)
        if len(out) >= MAX_CRITERIOS:
            break
    return out


# ------------------------------------------------------------------ 2. conferência

def _dentro(workdir: Path, rel: str) -> Path:
    rel = rel.replace("\\", "/").strip()
    if not rel or re.match(r"^[A-Za-z]:", rel) or rel.startswith(("/", "~")):
        raise permissoes.PermissaoNegada("use um caminho relativo à pasta do projeto")
    pure = PurePosixPath(rel)
    if ".." in pure.parts:
        raise permissoes.PermissaoNegada("caminho com '..'")
    alvo = (workdir / Path(*pure.parts)).resolve()
    if not alvo.is_relative_to(workdir.resolve()):
        raise permissoes.PermissaoNegada("o caminho sai da pasta do projeto")
    return alvo


def conferir_medivel(c: Criterio, workdir: Path, tempo_limite: int) -> Resultado:
    if c.tipo == "comando":
        bloqueio = permissoes.checar_comando(c.texto)
        if bloqueio:
            return Resultado(c.tipo, c.texto, False, f"comando bloqueado pelo Pegasus ({bloqueio})")
        r = terminal.rodar(c.texto, workdir, tempo_limite)
        if r["estourou_tempo"]:
            return Resultado(c.tipo, c.texto, False, f"passou de {tempo_limite} s", r["saida"])
        ok = r["codigo_saida"] == 0
        return Resultado(c.tipo, c.texto, ok, f"código de saída {r['codigo_saida']}", r["saida"])
    try:
        alvo = _dentro(workdir, c.arquivo)
    except permissoes.PermissaoNegada as e:
        return Resultado(c.tipo, c.texto, False, f"caminho inválido: {e}")
    if not alvo.is_file():
        return Resultado(c.tipo, c.texto, False, f"o arquivo {c.arquivo} não existe")
    if c.tipo == "arquivo":
        return Resultado(c.tipo, c.texto, True, "o arquivo existe")
    try:
        conteudo = alvo.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        return Resultado(c.tipo, c.texto, False, f"não consegui ler o arquivo ({type(e).__name__})")
    if c.trecho.lower() in conteudo.lower():
        return Resultado(c.tipo, c.texto, True, "o texto aparece no arquivo")
    return Resultado(c.tipo, c.texto, False, f"o texto \"{c.trecho}\" não aparece em {c.arquivo}")


JUIZ_SYSTEM = """Você é o revisor do Pegasus. Julgue, para cada critério de aceite, se o trabalho do OpenCode o
cumpre, usando SÓ o relato final do OpenCode e os resultados das conferências automáticas. Sem evidência clara,
o critério não está cumprido. Responda APENAS com JSON, sem cercas de código, neste formato:
{"criterios": [{"n": 1, "ok": true, "motivo": "uma frase"}]}"""


def julgar_manuais(cfg: dict, manuais: list[Criterio], relato: str, medidos: list[Resultado]) -> list[Resultado]:
    """O modelo forte julga o que não dá para medir. Sem modelo forte, fica "a conferir" pela pessoa."""
    if not manuais:
        return []
    import providers  # import tardio: providers depende de config
    chain = [n for n in providers.chat_chain(cfg) if n in providers.STRONG]
    pendentes = [Resultado(c.tipo, c.texto, None, "a conferir por você (sem modelo forte configurado)")
                 for c in manuais]
    if not chain:
        return pendentes
    lista = "\n".join(f"{i}. {c.texto}" for i, c in enumerate(manuais, 1))
    medido = "\n".join(f"- [{r.tipo}] {r.texto}: {'ok' if r.ok else 'falhou'} ({r.detalhe})" for r in medidos) or "(nenhuma)"
    user = (f"Critérios a julgar:\n{lista}\n\nConferências automáticas:\n{medido}\n\n"
            f"Relato final do OpenCode:\n{(relato or '(sem relato)')[-12000:]}")
    try:
        res = providers.chat(cfg, system=JUIZ_SYSTEM, messages=[{"role": "user", "content": user}], temperature=0,
                             reasoning="curto", role="especialista", chain=chain)
        texto = re.sub(r"^\s*```[a-z]*\s*|\s*```\s*$", "", res.text or "").strip()
        dados = json.loads(texto[texto.find("{"): texto.rfind("}") + 1])
        por_n = {int(x.get("n")): x for x in dados.get("criterios", []) if isinstance(x, dict) and x.get("n")}
    except Exception as e:  # juiz fora do ar ou resposta torta: não trava, a pessoa confere
        log.warning("Juiz dos critérios manuais falhou: %s", type(e).__name__)
        return [Resultado(c.tipo, c.texto, None, "a conferir por você (o revisor não respondeu)") for c in manuais]
    out = []
    for i, c in enumerate(manuais, 1):
        x = por_n.get(i)
        if x is None or not isinstance(x.get("ok"), bool):
            out.append(Resultado(c.tipo, c.texto, None, "a conferir por você (o revisor não julgou)"))
        else:
            out.append(Resultado(c.tipo, c.texto, x["ok"], "revisor: " + str(x.get("motivo") or "")[:300]))
    return out


def conferir(cfg: dict, criterios: list[Criterio], workdir: Path, relato: str = "",
             tempo_limite: int = TEMPO_COMANDO_PADRAO) -> Conferencia:
    medidos = [conferir_medivel(c, workdir, tempo_limite) for c in criterios if c.tipo != "manual"]
    manuais = julgar_manuais(cfg, [c for c in criterios if c.tipo == "manual"], relato, medidos)
    # Mantém a ordem do SPEC.
    fila_m, fila_j = iter(medidos), iter(manuais)
    return Conferencia([next(fila_j) if c.tipo == "manual" else next(fila_m) for c in criterios])


# ------------------------------------------------------------------ 3. relatório e retorno

_ICONE = {True: "✅", False: "❌", None: "❔"}


def relatorio_md(conf: Conferencia, tentativa: int) -> str:
    s = conf.resumo()
    cab = (f"**Conferência automática do Pegasus** (entrega {tentativa + 1}): "
           f"{s['ok']} de {s['total']} critério(s) ok")
    if s["falhas"]:
        cab += f", {s['falhas']} falhou(aram)"
    if s["a_conferir"]:
        cab += f", {s['a_conferir']} para você conferir"
    linhas = [cab + ".", "", "| | Critério | Resultado |", "|---|---|---|"]
    for r in conf.resultados:
        texto = r.texto.replace("|", "/")
        linhas.append(f"| {_ICONE[r.ok]} | `{r.tipo}` {texto} | {r.detalhe.replace('|', '/')} |")
    return "\n".join(linhas)


def mensagem_de_retorno(conf: Conferencia, tentativa: int) -> str:
    """O que o Pegasus manda ao OpenCode quando algo falhou: só os erros exatos, sem enfeite."""
    partes = [f"A conferência automática do Pegasus encontrou {len(conf.falhas)} critério(s) de aceite sem cumprir "
              f"(devolução {tentativa} de {MAX_DEVOLUCOES}). Corrija só isto, sem mudar o que já está certo:"]
    for r in conf.falhas:
        item = f"\n- [{r.tipo}] {r.texto}: {r.detalhe}"
        if r.saida:
            saida = r.saida[-SAIDA_NO_RETORNO:]
            item += f"\n  Saída (final):\n```\n{saida}\n```"
        partes.append(item)
    partes.append("\nAo terminar, responda com um resumo do que mudou e como conferir.")
    return "".join(partes)


def _marcar_spec(cfg: dict, spec_path: str | None, status: str) -> None:
    if not spec_path:
        return
    try:
        vp = cfg["obsidian_vault_path"]

        def marcar(atual: str) -> str:
            fm, body = vault.split_frontmatter(atual)
            if not fm or fm.get("conferencia") == status:
                return atual  # nada a mudar: modificar_nota não regrava
            fm["conferencia"] = status
            return vault.compose_note(fm, body)
        vault.modificar_nota(vp, spec_path, marcar)
    except (OSError, ValueError, KeyError) as e:  # NotaMudou é ValueError
        log.warning("Não consegui marcar a conferência no SPEC: %s", type(e).__name__)


def _spec_da_execucao(run: dict) -> str | None:
    if run.get("spec_path"):
        return run["spec_path"]
    origem = chat_store.get_opencode_run(run.get("origem_run_id") or "") if run.get("origem_run_id") else None
    return (origem or {}).get("spec_path")


def depois_da_execucao(cfg: dict, run_id: str, devolver=None) -> dict | None:
    """Chamado quando uma execução com `verificar` termina. Confere, registra no chat e, se faltar algo,
    devolve ao OpenCode (função `devolver(cfg, run, mensagem, tentativa)`), até MAX_DEVOLUCOES vezes."""
    run = chat_store.get_opencode_run(run_id)
    if not run or not run.get("verificar") or run.get("verificacao_json"):
        return None
    chat_id = run.get("chat_id")
    tentativa = int(run.get("tentativa") or 0)

    def avisar(texto: str):
        if chat_id:
            chat_store.add_message(chat_id, "assistant", config.redact(texto), mode="opencode", model="pegasus/conferente")

    if run.get("status") == "error" or run.get("exit_code") not in (None, 0):
        chat_store.update_opencode_run(run_id, verificacao_json=json.dumps({"pulada": "opencode_erro"}))
        avisar("> Não fiz a conferência automática porque o OpenCode terminou com erro. Veja a mensagem acima.")
        return {"status": "pulada"}
    spec_path = _spec_da_execucao(run)
    try:
        spec_md = vault.read_note(cfg["obsidian_vault_path"], spec_path)["content"] if spec_path else ""
    except (OSError, ValueError):
        spec_md = ""
    criterios = extrair_criterios(spec_md)
    workdir = Path(run.get("workdir") or "")
    if not criterios or not str(run.get("workdir") or "").strip() or not workdir.is_dir():
        chat_store.update_opencode_run(run_id, verificacao_json=json.dumps({"pulada": "sem_criterios"}))
        avisar("> Conferência automática pulada: o SPEC não tem `## Critérios de Aceite` ou a pasta do projeto sumiu.")
        return {"status": "pulada"}

    relato = ""
    if run.get("reply_msg_id"):
        relato = next((m["content"] for m in chat_store.get_messages(chat_id) if m["id"] == run["reply_msg_id"]), "")
    conf = conferir(cfg, criterios, workdir, relato, int(cfg.get("maos_tempo_limite") or 120) * 2 + 60)
    chat_store.update_opencode_run(run_id, verificacao_json=conf.to_json())
    texto = relatorio_md(conf, tentativa)

    if conf.aprovada:
        _marcar_spec(cfg, spec_path, "aprovada")
        extra = " Os itens com ❔ ficam para você conferir." if conf.resumo()["a_conferir"] else ""
        avisar(texto + "\n\nEntrega aprovada na conferência automática." + extra)
        return {"status": "aprovada", "conferencia": conf}
    if tentativa >= MAX_DEVOLUCOES or devolver is None:
        _marcar_spec(cfg, spec_path, "falhou")
        avisar(texto + f"\n\nParei aqui: já devolvi {tentativa} vez(es) ao OpenCode e ainda falta o que está com ❌. "
               "Confira acima o que faltou e decida o próximo passo.")
        return {"status": "parada", "conferencia": conf}
    avisar(texto + f"\n\nDevolvi ao OpenCode com os erros exatos (devolução {tentativa + 1} de {MAX_DEVOLUCOES}).")
    try:
        devolver(cfg, run, mensagem_de_retorno(conf, tentativa + 1), tentativa + 1)
    except Exception as e:
        log.warning("Não consegui devolver ao OpenCode: %s", e)
        avisar(f"> Não consegui devolver ao OpenCode ({config.redact(str(e))[:200]}). Confira o que faltou acima.")
        return {"status": "parada", "conferencia": conf}
    return {"status": "devolvida", "conferencia": conf}
