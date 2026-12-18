"""Ferramentas de arquivos (Fase 4, PR 2).

Ler é livre dentro das pastas permitidas: listar, ler e buscar rodam na hora. Escrever, editar e mover viram
**pedidos** na fila de aprovações, com o diff pronto para a tela mostrar; só gravam depois do "ok".
Não existe ferramenta de apagar: para isso a IA precisa pedir um comando (que também passa por aprovação).

Antes de gravar, o arquivo é conferido de novo: se mudou desde a proposta, nada é gravado (conflito).
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
from pathlib import Path

import config
from maos import aprovacoes, registro
from maos.permissoes import PASTAS_PESADAS, PermissaoNegada, e_segredo, raizes, relativo, resolver

MAX_LER_BYTES = 2 * 1024 * 1024     # arquivo maior que isso não é lido
MAX_TEXTO_MODELO = 60_000           # caracteres devolvidos à IA por leitura
MAX_LINHAS_PADRAO = 400
MAX_ESCRITA = 1024 * 1024           # conteúdo novo de um arquivo
MAX_LISTAGEM = 300
MAX_BUSCA_RESULTADOS = 60
MAX_BUSCA_ARQUIVOS = 4000
MAX_BUSCA_TAMANHO = 1024 * 1024


class ArquivoErro(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def _hash(data: bytes | None) -> str | None:
    return hashlib.sha256(data).hexdigest() if data is not None else None


def _e_binario(data: bytes) -> bool:
    return b"\x00" in data[:8192]


def _decodificar(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("cp1252", errors="replace")  # arquivos antigos do Windows


def _ler_bytes(path: Path) -> bytes:
    if not path.is_file():
        raise ArquivoErro("Arquivo não encontrado.")
    if path.stat().st_size > MAX_LER_BYTES:
        raise ArquivoErro(f"Arquivo grande demais para ler ({path.stat().st_size // 1024} KB; máximo "
                          f"{MAX_LER_BYTES // 1024} KB).")
    return path.read_bytes()


def _texto_normalizado(data: bytes) -> str:
    return _decodificar(data).replace("\r\n", "\n").replace("\r", "\n")


# ------------------------------------------------------------------ leitura (livre)

def listar(cfg: dict, pasta: str | None = None) -> dict:
    lista = raizes(cfg)
    if not pasta:
        return {"pasta": "", "itens": [{"nome": r.nome, "tipo": "pasta"} for r in lista]}
    raiz, real = resolver(cfg, pasta, raizes_cache=lista)
    if not real.is_dir():
        raise ArquivoErro("Não é uma pasta.")
    itens = []
    try:
        filhos = sorted(real.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
    except OSError as e:
        raise ArquivoErro(f"Não consegui listar a pasta ({type(e).__name__}).")
    total = 0
    for p in filhos:
        try:
            if e_segredo(p, raiz.caminho):
                continue
            if p.is_symlink() and not p.resolve().is_relative_to(raiz.caminho):
                continue
            total += 1
            if len(itens) >= MAX_LISTAGEM:
                continue
            if p.is_dir():
                itens.append({"nome": p.name, "tipo": "pasta"})
            else:
                itens.append({"nome": p.name, "tipo": "arquivo", "tamanho": p.stat().st_size})
        except OSError:
            continue
    registro.anotar("listar", caminho=relativo(raiz, real))
    return {"pasta": relativo(raiz, real), "itens": itens, "total": total, "cortado": total > len(itens)}


def ler(cfg: dict, caminho: str, linha_inicial: int = 1, max_linhas: int = MAX_LINHAS_PADRAO) -> dict:
    raiz, real = resolver(cfg, caminho)
    data = _ler_bytes(real)
    if _e_binario(data):
        raise ArquivoErro("Arquivo binário: não dá para ler como texto.")
    linhas = _texto_normalizado(data).split("\n")
    inicio = max(1, int(linha_inicial or 1))
    qtd = max(1, min(int(max_linhas or MAX_LINHAS_PADRAO), 2000))
    trecho = linhas[inicio - 1: inicio - 1 + qtd]
    texto = "\n".join(trecho)
    if len(texto) > MAX_TEXTO_MODELO:
        texto = texto[:MAX_TEXTO_MODELO] + "\n… (cortado)"
    fim = inicio + len(trecho) - 1
    registro.anotar("ler", caminho=relativo(raiz, real), bytes=len(data))
    return {"caminho": relativo(raiz, real), "conteudo": config.redact(texto), "linha_inicial": inicio,
            "linha_final": fim, "total_linhas": len(linhas)}


def buscar(cfg: dict, texto: str, pasta: str | None = None, arquivos: str | None = None,
           regex: bool = False) -> dict:
    """Procura `texto` dentro dos arquivos de texto (ignora .git, node_modules, binários e segredos)."""
    texto = str(texto or "")
    if not texto.strip():
        raise ArquivoErro("Informe o texto a buscar.")
    try:
        rx = re.compile(texto if regex else re.escape(texto), re.I)
    except re.error as e:
        raise ArquivoErro(f"Expressão regular inválida: {e}")
    lista = raizes(cfg)
    if pasta:
        raiz, real = resolver(cfg, pasta, raizes_cache=lista)
        alvos = [(raiz, real)]
    else:
        alvos = [(r, r.caminho) for r in lista]
    filtro = None
    if arquivos:
        import fnmatch
        padroes = [p.strip() for p in str(arquivos).split(",") if p.strip()]
        filtro = lambda nome: any(fnmatch.fnmatch(nome.lower(), p.lower()) for p in padroes)  # noqa: E731
    resultados, vistos, cortado = [], 0, False
    for raiz, base in alvos:
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if d not in PASTAS_PESADAS and not d.startswith(".")
                                 or d in (".github",))
            for nome in sorted(filenames):
                if filtro and not filtro(nome):
                    continue
                p = Path(dirpath) / nome
                try:
                    if p.is_symlink() or e_segredo(p, raiz.caminho) or p.stat().st_size > MAX_BUSCA_TAMANHO:
                        continue
                    vistos += 1
                    if vistos > MAX_BUSCA_ARQUIVOS:
                        cortado = True
                        break
                    data = p.read_bytes()
                except OSError:
                    continue
                if _e_binario(data):
                    continue
                for n, linha in enumerate(_texto_normalizado(data).split("\n"), 1):
                    if rx.search(linha):
                        resultados.append({"caminho": relativo(raiz, p), "linha": n,
                                           "texto": config.redact(linha.strip()[:200])})
                        if len(resultados) >= MAX_BUSCA_RESULTADOS:
                            cortado = True
                            break
                if cortado:
                    break
            if cortado:
                break
        if cortado:
            break
    registro.anotar("buscar", texto=texto, pasta=pasta or "*", resultados=len(resultados))
    return {"resultados": resultados, "arquivos_lidos": min(vistos, MAX_BUSCA_ARQUIVOS), "cortado": cortado}


# ------------------------------------------------------------------ editor (a própria pessoa mexe)

def abrir(cfg: dict, caminho: str) -> dict:
    """Arquivo inteiro para o editor da tela. Quem edita é a pessoa, então não passa por aprovação e não mascara
    nada; as regras de pasta permitida e de arquivo protegido valem igual."""
    raiz, real = resolver(cfg, caminho)
    data = _ler_bytes(real)
    if _e_binario(data):
        raise ArquivoErro("Arquivo binário: o editor só abre texto.")
    return {"caminho": relativo(raiz, real), "conteudo": _texto_normalizado(data), "hash": _hash(data),
            "fim_de_linha": "crlf" if b"\r\n" in data else "lf", "bytes": len(data)}


def salvar_manual(cfg: dict, caminho: str, conteudo: str, hash_antigo: str | None, criar: bool = False) -> dict:
    """Grava o que a pessoa editou. Se o arquivo mudou no disco desde que foi aberto, não grava (conflito)."""
    conteudo = str(conteudo if conteudo is not None else "").replace("\r\n", "\n")
    if len(conteudo.encode("utf-8")) > MAX_ESCRITA:
        raise ArquivoErro("Conteúdo grande demais para o editor (máximo 1 MB).")
    raiz, real = resolver(cfg, caminho, para_escrita=True)
    if not real.exists() and not criar:
        raise ArquivoErro("O arquivo não existe mais.")
    data, eol = _estado_atual(real)
    if data is not None and _hash(data) != hash_antigo:
        raise ArquivoErro("O arquivo mudou no disco depois que você o abriu. Nada foi gravado; abra de novo.")
    payload = {"caminho": relativo(raiz, real), "hash_antigo": _hash(data), "conteudo_novo": conteudo,
               "fim_de_linha": "crlf" if eol == "\r\n" else "lf",
               "bom": bool(data and data.startswith(b"\xef\xbb\xbf"))}
    r = executar_escrita(cfg, payload)
    novo = real.read_bytes()
    registro.anotar("editor_salvou", caminho=payload["caminho"], bytes=len(novo))
    return {"ok": True, "caminho": r["caminho"], "hash": _hash(novo)}


# ------------------------------------------------------------------ escrita (com aprovação)

def _estado_atual(real: Path) -> tuple[bytes | None, str]:
    """Bytes atuais (None se não existe) e o fim de linha usado ("\\r\\n" ou "\\n")."""
    if real.exists():
        if real.is_dir():
            raise ArquivoErro("Esse caminho é uma pasta, não um arquivo.")
        data = _ler_bytes(real)
        if _e_binario(data):
            raise ArquivoErro("Arquivo binário: a IA não edita binários.")
        return data, ("\r\n" if b"\r\n" in data else "\n")
    return None, ("\r\n" if config.IS_WINDOWS else "\n")


def _payload_escrita(raiz, real: Path, novo: str) -> dict:
    data, eol = _estado_atual(real)
    antigo = _texto_normalizado(data) if data is not None else ""
    if data is not None and antigo == novo:
        raise ArquivoErro("O conteúdo novo é igual ao atual: nada para mudar.")
    return {"caminho": relativo(raiz, real), "existia": data is not None, "hash_antigo": _hash(data),
            "conteudo_antigo": antigo, "conteudo_novo": novo, "fim_de_linha": "crlf" if eol == "\r\n" else "lf",
            "bom": bool(data and data.startswith(b"\xef\xbb\xbf"))}


def propor_escrita(cfg: dict, chat_id, caminho: str, conteudo: str, motivo: str = "") -> dict:
    conteudo = str(conteudo if conteudo is not None else "").replace("\r\n", "\n")
    if len(conteudo.encode("utf-8")) > MAX_ESCRITA:
        raise ArquivoErro("Conteúdo grande demais para um arquivo (máximo 1 MB).")
    raiz, real = resolver(cfg, caminho, para_escrita=True)
    payload = _payload_escrita(raiz, real, conteudo)
    verbo = "Substituir" if payload["existia"] else "Criar"
    return aprovacoes.criar(chat_id, "escrever_arquivo", f"{verbo} {payload['caminho']}", payload, motivo)


def propor_edicao(cfg: dict, chat_id, caminho: str, trecho_antigo: str, trecho_novo: str,
                  todas: bool = False, motivo: str = "") -> dict:
    raiz, real = resolver(cfg, caminho, para_escrita=True)
    if not real.is_file():
        raise ArquivoErro("Arquivo não encontrado. Para criar, use escrever_arquivo.")
    data, _ = _estado_atual(real)
    atual = _texto_normalizado(data)
    velho = str(trecho_antigo or "").replace("\r\n", "\n")
    novo_trecho = str(trecho_novo or "").replace("\r\n", "\n")
    if not velho:
        raise ArquivoErro("Informe o trecho_antigo exato que será trocado.")
    n = atual.count(velho)
    if n == 0:
        raise ArquivoErro("O trecho_antigo não aparece no arquivo. Leia o arquivo de novo e copie o trecho exato.")
    if n > 1 and not todas:
        raise ArquivoErro(f"O trecho_antigo aparece {n} vezes. Inclua mais linhas para ficar único, ou use todas=true.")
    novo = atual.replace(velho, novo_trecho) if todas else atual.replace(velho, novo_trecho, 1)
    if len(novo.encode("utf-8")) > MAX_ESCRITA:
        raise ArquivoErro("O arquivo ficaria grande demais (máximo 1 MB).")
    payload = _payload_escrita(raiz, real, novo)
    return aprovacoes.criar(chat_id, "editar_arquivo", f"Editar {payload['caminho']}", payload, motivo)


def propor_mover(cfg: dict, chat_id, origem: str, destino: str, motivo: str = "") -> dict:
    lista = raizes(cfg)
    r1, src = resolver(cfg, origem, para_escrita=True, raizes_cache=lista)
    r2, dst = resolver(cfg, destino, para_escrita=True, raizes_cache=lista)
    if not src.exists():
        raise ArquivoErro("A origem não existe.")
    if dst.exists():
        raise ArquivoErro("Já existe algo no destino. Escolha outro nome.")
    if src.is_dir() and dst.is_relative_to(src):
        raise ArquivoErro("Não dá para mover uma pasta para dentro dela mesma.")
    payload = {"origem": relativo(r1, src), "destino": relativo(r2, dst), "pasta": src.is_dir()}
    return aprovacoes.criar(chat_id, "mover_arquivo", f"Mover {payload['origem']} para {payload['destino']}",
                            payload, motivo)


# ------------------------------------------------------------------ execução (depois do "ok")

def executar_escrita(cfg: dict, payload: dict) -> dict:
    raiz, real = resolver(cfg, payload.get("caminho", ""), para_escrita=True)
    atual = real.read_bytes() if real.is_file() else None
    if real.exists() and not real.is_file():
        raise ArquivoErro("O caminho virou uma pasta desde a proposta. Nada foi gravado.")
    if _hash(atual) != payload.get("hash_antigo"):
        raise ArquivoErro("O arquivo mudou desde a proposta. Nada foi gravado; peça uma nova proposta.")
    texto = str(payload.get("conteudo_novo") or "")
    if payload.get("fim_de_linha") == "crlf":
        texto = texto.replace("\n", "\r\n")
    real.parent.mkdir(parents=True, exist_ok=True)
    tmp = real.with_name(real.name + ".pegasus-tmp")
    tmp.write_bytes((b"\xef\xbb\xbf" if payload.get("bom") else b"") + texto.encode("utf-8"))
    os.replace(tmp, real)
    return {"ok": True, "mensagem": f"Gravado: {relativo(raiz, real)}", "caminho": relativo(raiz, real),
            "bytes": len(texto.encode("utf-8"))}


def executar_mover(cfg: dict, payload: dict) -> dict:
    lista = raizes(cfg)
    r1, src = resolver(cfg, payload.get("origem", ""), para_escrita=True, raizes_cache=lista)
    r2, dst = resolver(cfg, payload.get("destino", ""), para_escrita=True, raizes_cache=lista)
    if not src.exists():
        raise ArquivoErro("A origem não existe mais. Nada foi movido.")
    if dst.exists():
        raise ArquivoErro("Apareceu algo no destino desde a proposta. Nada foi movido.")
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dst))
    return {"ok": True, "mensagem": f"Movido para {relativo(r2, dst)}", "caminho": relativo(r2, dst)}


aprovacoes.registrar_executor("escrever_arquivo", executar_escrita)
aprovacoes.registrar_executor("editar_arquivo", executar_escrita)
aprovacoes.registrar_executor("mover_arquivo", executar_mover)

__all__ = ["ArquivoErro", "PermissaoNegada", "listar", "ler", "buscar", "abrir", "salvar_manual", "propor_escrita", "propor_edicao",
           "propor_mover", "executar_escrita", "executar_mover"]
