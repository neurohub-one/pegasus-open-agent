"""Fase 8: pasta de pendentes.

Com o PC desligado, o celular salva ideias (.md/.txt) e áudios numa pasta sincronizada (ex.: OneDrive).
Quando o Pegasus abre, e depois de tempos em tempos, ele lê essa pasta, transforma cada arquivo numa
nota do 01-Inbox e move o original para `processados/AAAA-MM/`. Nada é apagado.

- Texto vira nota como está (o título sai da primeira linha).
- Áudio é transcrito pelo Whisper da Groq, o mesmo do botão de ditado. Sem chave Groq, o áudio fica
  na fila até a chave existir.
- Arquivo mexido há menos de `IDADE_MINIMA_S` fica para a próxima rodada: o OneDrive pode estar
  terminando de baixar.
- Um arquivo que falha `MAX_FALHAS` vezes vai para `com-erro/`, para não travar a fila.

O estado (última rodada e os últimos resultados) fica em DATA_DIR/pendentes.json, só com nomes de
arquivo e caminhos de nota, nunca o conteúdo.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import threading
import time
from datetime import datetime
from pathlib import Path

import config
import groq_client
import vault

log = logging.getLogger("pegasus.pendentes")

TEXTO = {".md", ".txt"}
AUDIO = {".m4a": "audio/mp4", ".mp4": "audio/mp4", ".mp3": "audio/mpeg", ".ogg": "audio/ogg",
         ".opus": "audio/ogg", ".webm": "audio/webm", ".wav": "audio/wav"}
PASTA_PROCESSADOS = "processados"
PASTA_ERRO = "com-erro"
IDADE_MINIMA_S = 60
MAX_FALHAS = 3
MAX_TEXTO_BYTES = 512 * 1024
MAX_RECENTES = 30
INTERVALO_S = 10 * 60
ORIGEM = "celular"

_lock = threading.Lock()
_ciclo_iniciado = False


class PendentesErro(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


# ------------------------------------------------------------------ estado

def _estado_path() -> Path:
    return Path(config.DATA_DIR) / "pendentes.json"


def _ler_estado() -> dict:
    try:
        data = json.loads(_estado_path().read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("falhas", {})
            data.setdefault("recentes", [])
            return data
    except (OSError, ValueError):
        pass
    return {"ultima_rodada": None, "falhas": {}, "recentes": []}


def _gravar_estado(estado: dict) -> None:
    p = _estado_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(estado, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


# ------------------------------------------------------------------ fila

def pasta(cfg: dict) -> Path | None:
    raw = str(cfg.get("pendentes_pasta") or "").strip()
    return Path(raw).expanduser() if raw else None


def _tipo(p: Path) -> str | None:
    ext = p.suffix.lower()
    if ext in TEXTO:
        return "texto"
    if ext in AUDIO:
        return "audio"
    return None


def fila(cfg: dict) -> list[Path]:
    """Arquivos de texto ou áudio na raiz da pasta, do mais antigo para o mais novo."""
    base = pasta(cfg)
    if not base or not base.is_dir():
        return []
    itens = []
    for p in base.iterdir():
        if p.is_file() and not p.name.startswith((".", "~")) and _tipo(p):
            itens.append(p)
    return sorted(itens, key=lambda p: (p.stat().st_mtime, p.name))


def _destino(base: Path, sub: str, nome: str, quando: datetime) -> Path:
    alvo = base / sub / quando.strftime("%Y-%m")
    alvo.mkdir(parents=True, exist_ok=True)
    final = alvo / nome
    n = 2
    while final.exists():
        final = alvo / f"{Path(nome).stem} ({n}){Path(nome).suffix}"
        n += 1
    return final


def _mover(base: Path, arq: Path, sub: str, quando: datetime) -> str:
    final = _destino(base, sub, arq.name, quando)
    shutil.move(str(arq), str(final))
    return final.relative_to(base).as_posix()


# ------------------------------------------------------------------ conversão

def _nota(cfg: dict, titulo: str, corpo: str, quando: datetime, arquivo: str, tipo: str) -> str:
    titulo = (titulo or "").strip()[:60] or vault.title_from_text(corpo)
    fm = vault._default_inbox_fm(titulo, ORIGEM)
    fm["criado_em"] = quando.strftime("%Y-%m-%d")
    fm["capturado_em"] = quando.isoformat(timespec="minutes")
    fm["arquivo_original"] = arquivo
    if tipo == "audio":
        fm["formato"] = "audio"
    body = f"# {titulo}\n\n{corpo.strip()}\n"
    return vault.create_note(cfg["obsidian_vault_path"], "01-Inbox", titulo, vault.compose_note(fm, body))


def _texto(arq: Path) -> tuple[str, str]:
    if arq.stat().st_size > MAX_TEXTO_BYTES:
        raise PendentesErro("Arquivo de texto grande demais (máx. 512 KB).")
    corpo = arq.read_bytes().decode("utf-8", errors="replace").lstrip("\ufeff").strip()
    if not corpo:
        raise PendentesErro("Arquivo vazio.")
    titulo = vault.title_from_text(corpo)
    if titulo == "Nota rápida":
        titulo = arq.stem
    return titulo, corpo


def _audio(cfg: dict, arq: Path, quando: datetime) -> tuple[str, str]:
    dados = arq.read_bytes()
    out = groq_client.transcribe_audio(cfg, dados, AUDIO[arq.suffix.lower()], arq.name)
    fala = str(out.get("text") or "").strip()
    if not fala:
        raise PendentesErro("A transcrição voltou vazia.")
    titulo = vault.title_from_text(fala)
    corpo = f"{fala}\n\n> Áudio gravado no celular em {quando.strftime('%d/%m/%Y %H:%M')} ({arq.name})."
    return titulo, corpo


# ------------------------------------------------------------------ rodada

def _definitivo(e: Exception) -> bool:
    """Falha que se repetiria igual com o mesmo arquivo (vazio, grande demais, formato ruim)."""
    if isinstance(e, PendentesErro):
        return True
    return isinstance(e, groq_client.GroqError) and getattr(e, "status", None) in (400, 413, 415)


def processar(cfg: dict | None = None, agora: float | None = None) -> dict:
    """Processa a fila uma vez. Seguro para chamar de vários lugares: só uma rodada roda por vez."""
    cfg = cfg or config.load_config()
    base = pasta(cfg)
    if not base:
        return {"ok": True, "ativo": False, "processados": [], "esperando": [], "erros": []}
    if not base.is_dir():
        raise PendentesErro("A pasta de pendentes não existe ou não está acessível.", status=404)
    if not _lock.acquire(blocking=False):
        return {"ok": True, "ativo": True, "ocupado": True, "processados": [], "esperando": [], "erros": []}
    try:
        return _rodada(cfg, base, time.time() if agora is None else agora)
    finally:
        _lock.release()


def _rodada(cfg: dict, base: Path, agora: float) -> dict:
    estado = _ler_estado()
    falhas: dict = estado["falhas"]
    feitos, esperando, erros = [], [], []
    tem_groq = bool(cfg.get("groq_api_key"))
    for arq in fila(cfg):
        st = arq.stat()
        quando = datetime.fromtimestamp(st.st_mtime)
        if agora - st.st_mtime < IDADE_MINIMA_S:
            esperando.append({"arquivo": arq.name, "motivo": "ainda sincronizando"})
            continue
        tipo = _tipo(arq)
        if tipo == "audio" and not tem_groq:
            esperando.append({"arquivo": arq.name, "motivo": "falta a chave Groq para transcrever"})
            continue
        chave = f"{arq.name}|{int(st.st_mtime)}|{st.st_size}"
        try:
            titulo, corpo = _texto(arq) if tipo == "texto" else _audio(cfg, arq, quando)
            nota = _nota(cfg, titulo, corpo, quando, arq.name, tipo)
            movido = _mover(base, arq, PASTA_PROCESSADOS, quando)
            falhas.pop(chave, None)
            feitos.append({"arquivo": arq.name, "tipo": tipo, "nota": nota, "movido_para": movido})
        except Exception as e:  # um arquivo ruim não pode travar a fila
            msg = getattr(e, "message", None) or str(e) or type(e).__name__
            if not _definitivo(e):
                # rede, cota ou chave: o arquivo está bom, tenta de novo na próxima rodada sem contar falha
                esperando.append({"arquivo": arq.name, "motivo": msg[:200]})
                log.info("Pendentes: %s fica para a próxima rodada: %s", arq.name, msg)
                continue
            n = int(falhas.get(chave, 0)) + 1
            falhas[chave] = n
            item = {"arquivo": arq.name, "tipo": tipo, "erro": msg[:200], "tentativas": n}
            if n >= MAX_FALHAS:
                try:
                    item["movido_para"] = _mover(base, arq, PASTA_ERRO, quando)
                    falhas.pop(chave, None)
                except OSError as e2:
                    log.warning("Pendentes: não consegui mover %s para %s: %s", arq.name, PASTA_ERRO, e2)
            erros.append(item)
            log.warning("Pendentes: falha em %s (%s/%s): %s", arq.name, n, MAX_FALHAS, msg)
    em = datetime.fromtimestamp(agora).isoformat(timespec="seconds")
    novos = [{**x, "em": em, "ok": True} for x in feitos] + [{**x, "em": em, "ok": False} for x in erros]
    estado["recentes"] = (novos + estado["recentes"])[:MAX_RECENTES]
    estado["ultima_rodada"] = em
    estado["falhas"] = falhas
    _gravar_estado(estado)
    if feitos:
        log.info("Pendentes: %s arquivo(s) viraram nota no 01-Inbox.", len(feitos))
    return {"ok": True, "ativo": True, "processados": feitos, "esperando": esperando, "erros": erros}


def status(cfg: dict | None = None) -> dict:
    cfg = cfg or config.load_config()
    base = pasta(cfg)
    estado = _ler_estado()
    existe = bool(base and base.is_dir())
    return {
        "ativo": bool(base),
        "pasta": str(base) if base else "",
        "pasta_existe": existe,
        "na_fila": len(fila(cfg)) if existe else 0,
        "transcreve_audio": bool(cfg.get("groq_api_key")),
        "ultima_rodada": estado.get("ultima_rodada"),
        "recentes": estado.get("recentes", [])[:10],
        "intervalo_min": INTERVALO_S // 60,
    }


def _laco() -> None:
    while True:
        try:
            cfg = config.load_config()
            if pasta(cfg) and pasta(cfg).is_dir() and Path(cfg["obsidian_vault_path"]).is_dir():
                processar(cfg)
        except Exception as e:
            log.warning("Pendentes: rodada falhou: %s", e)
        time.sleep(INTERVALO_S)


def iniciar_ciclo() -> None:
    """Primeira rodada logo ao abrir e depois a cada INTERVALO_S, numa thread de fundo."""
    global _ciclo_iniciado
    if _ciclo_iniciado:
        return
    _ciclo_iniciado = True
    threading.Thread(target=_laco, name="pegasus-pendentes", daemon=True).start()
