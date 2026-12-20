"""Pegasus — autoedição segura (Fase 4, PR 2).

O código que está rodando nunca é editado direto: se quebrasse no meio, o app não abriria mais para consertar.
O fluxo é sempre:

1. **Iniciar:** o Pegasus cria uma cópia de trabalho (git worktree numa branch `autoedicao/<id>`, dentro da pasta
   de dados). Ela entra nas pastas permitidas com o apelido `pegasus-<id>`, e a IA edita lá com as mãos de sempre
   (cada gravação com aprovação).
2. **Testar:** a pessoa clica em "Rodar testes". Roda a suíte inteira na cópia, com dados e `.env` descartáveis.
   A IA não dispara os testes: eles executam o código que ela escreveu.
3. **Aplicar e reiniciar:** só a pessoa, só com os testes passando no estado exato atual da cópia. O Pegasus faz
   o commit da cópia, avança a versão em uso (`git merge --ff-only`, sem sobrescrever nada) e reinicia o servidor.
4. **Reverter:** volta ao commit de antes, se a versão nova não agradar.

A IA só tem uma ferramenta daqui: `autoedicao_iniciar`. Testar, aplicar, reverter e descartar são botões.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path

import config
from maos import registro

log = logging.getLogger("pegasus.autoedicao")

_lock = threading.RLock()
_testes: dict[str, dict] = {}  # id -> estado da rodada de testes em andamento
TEMPO_TESTES = 900
MAX_SESSOES = 5
MAX_DIFF = 200_000
_GIT_ID = ["-c", "user.name=Pegasus", "-c", "user.email=pegasus@localhost"]


class AutoedicaoErro(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


# ------------------------------------------------------------------ git

def _git(cwd, *args, check=True, timeout=60) -> str:
    try:
        r = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, creationflags=config.CREATE_NO_WINDOW)
    except FileNotFoundError:
        raise AutoedicaoErro("O Git não está instalado ou não está no PATH.")
    except subprocess.TimeoutExpired:
        raise AutoedicaoErro("O Git demorou demais e foi interrompido.")
    if check and r.returncode != 0:
        raise AutoedicaoErro("Git: " + config.redact((r.stderr or r.stdout).strip())[:400])
    return r.stdout.strip() if check else (r.returncode, r.stdout.strip(), r.stderr.strip())


def raiz_do_app() -> Path:
    """Pasta do código em uso (precisa ser um repositório Git)."""
    root = config.ROOT_DIR
    try:
        top = _git(root, "rev-parse", "--show-toplevel")
    except AutoedicaoErro:
        raise AutoedicaoErro("A pasta do Pegasus não é um repositório Git. Faça `git init` e um commit (Fase 0).")
    return Path(top)


# ------------------------------------------------------------------ sessões (arquivo JSON local)

def _base() -> Path:
    return config.DATA_DIR / "autoedicao"


def _arquivo() -> Path:
    return _base() / "sessoes.json"


def _carregar() -> list[dict]:
    try:
        dados = json.loads(_arquivo().read_text(encoding="utf-8"))
        return [d for d in dados if isinstance(d, dict) and d.get("id")] if isinstance(dados, list) else []
    except (OSError, ValueError):
        return []


def _gravar(itens: list[dict]) -> None:
    _base().mkdir(parents=True, exist_ok=True)
    tmp = _arquivo().with_name("sessoes.json.tmp")
    tmp.write_text(json.dumps(itens, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(_arquivo())


def _atualizar(aid: str, **campos) -> dict:
    with _lock:
        itens = _carregar()
        for d in itens:
            if d["id"] == aid:
                d.update(campos)
                _gravar(itens)
                return d
    raise AutoedicaoErro("Sessão de autoedição não encontrada.", 404)


def obter(aid: str) -> dict:
    d = next((d for d in _carregar() if d["id"] == aid), None)
    if d is None:
        raise AutoedicaoErro("Sessão de autoedição não encontrada.", 404)
    return d


def _pasta(d: dict) -> Path:
    return _base() / "copias" / d["id"]


def apelido(aid: str) -> str:
    return f"pegasus-{aid}"


def pastas_ativas() -> list[tuple[str, Path]]:
    """(apelido, caminho) das cópias de trabalho ativas: entram sozinhas nas pastas permitidas da IA."""
    out = []
    for d in _carregar():
        if d.get("status") == "ativa":
            p = _pasta(d)
            if p.is_dir():
                out.append((apelido(d["id"]), p.resolve()))
    return out


# ------------------------------------------------------------------ estado da cópia

def _estado(d: dict) -> str:
    """Impressão digital do que está na cópia agora (commit base + todas as mudanças). Os testes valem para ela."""
    p = _pasta(d)
    _git(p, "add", "-A")
    diff = subprocess.run(["git", "diff", "--cached", "HEAD", "--binary"], cwd=str(p), capture_output=True,
                          timeout=60, creationflags=config.CREATE_NO_WINDOW).stdout
    head = _git(p, "rev-parse", "HEAD")
    return hashlib.sha256(head.encode() + b"\0" + diff).hexdigest()


def _arquivos_mudados(d: dict) -> list[dict]:
    p = _pasta(d)
    _git(p, "add", "-A")
    saida = _git(p, "diff", "--cached", "HEAD", "--numstat")
    out = []
    for linha in saida.splitlines():
        partes = linha.split("\t")
        if len(partes) == 3:
            out.append({"caminho": partes[2], "adicionadas": partes[0], "removidas": partes[1]})
    return out


def publico(d: dict) -> dict:
    """Visão para a tela. Nunca devolve o caminho completo da cópia (tem o nome de usuário do Windows)."""
    item = {k: d.get(k) for k in ("id", "titulo", "status", "criado_em", "branch", "apelido", "testes", "aplicado")}
    item["apelido"] = apelido(d["id"])
    t = _testes.get(d["id"])
    if t and t.get("rodando"):
        item["testes_rodando"] = True
    item["testes_validos"] = False
    item["diff_visto"] = False
    item["arquivos"] = []
    if d.get("status") == "ativa" and _pasta(d).is_dir():
        try:
            item["arquivos"] = _arquivos_mudados(d)
            ult = d.get("testes") or {}
            estado = _estado(d)
            item["testes_validos"] = bool(ult.get("passou")) and ult.get("estado") == estado
            item["diff_visto"] = d.get("visto") == estado
        except AutoedicaoErro as e:
            item["erro"] = e.message
    return item


def listar() -> list[dict]:
    return [publico(d) for d in sorted(_carregar(), key=lambda x: x.get("criado_em", 0), reverse=True)]


# ------------------------------------------------------------------ ciclo

def iniciar(titulo: str) -> dict:
    titulo = re.sub(r"\s+", " ", str(titulo or "")).strip()[:100]
    if not titulo:
        raise AutoedicaoErro("Dê um título à mudança.")
    with _lock:
        if sum(1 for d in _carregar() if d.get("status") == "ativa") >= MAX_SESSOES:
            raise AutoedicaoErro(f"Já existem {MAX_SESSOES} cópias de trabalho ativas. Aplique ou descarte alguma.")
        raiz = raiz_do_app()
        aid = uuid.uuid4().hex[:8]
        d = {"id": aid, "titulo": titulo, "status": "ativa", "criado_em": int(time.time() * 1000),
             "branch": f"autoedicao/{aid}", "base": _git(raiz, "rev-parse", "HEAD"), "testes": None, "aplicado": None}
        destino = _pasta(d)
        destino.parent.mkdir(parents=True, exist_ok=True)
        _git(raiz, "worktree", "add", "-b", d["branch"], str(destino), "HEAD", timeout=180)
        _gravar(_carregar() + [d])
    registro.anotar("autoedicao_iniciada", id=aid, titulo=titulo)
    return publico(d)


def _tem_raiz_limpa(raiz: Path) -> None:
    if _git(raiz, "status", "--porcelain", "--untracked-files=no"):
        raise AutoedicaoErro("A versão em uso tem mudanças ainda não commitadas. Faça o commit (ou guarde-as) antes de aplicar.", 409)
    if _git(raiz, "rev-parse", "--abbrev-ref", "HEAD") == "HEAD":
        raise AutoedicaoErro("A versão em uso está num commit solto (sem branch). Entre numa branch antes de aplicar.", 409)


# O que merece um olhar antes de rodar os testes: eles executam o código da cópia com as permissões da pessoa.
_ARQUIVOS_DE_RISCO = (
    (re.compile(r"^(tests/|conftest\.py$|.*/conftest\.py$)"), "mexe nos testes (eles rodam quando você clica em Rodar testes)"),
    (re.compile(r"^\.githooks/|^\.github/"), "mexe nos ganchos do Git ou no CI"),
    (re.compile(r"^scripts/"), "mexe em scripts do Pegasus"),
    (re.compile(r"(^|/)(pyproject\.toml|uv\.lock|package(-lock)?\.json)$"), "mexe nas dependências"),
)
_LINHAS_DE_RISCO = (
    (re.compile(r"\bsubprocess\b|\bos\.(system|popen|exec\w*|spawn\w*)\b|\bPopen\b"), "roda programas"),
    (re.compile(r"\b(eval|exec|__import__|compile)\s*\("), "executa código montado na hora"),
    (re.compile(r"\b(urllib|requests|httpx|socket|http\.client|aiohttp)\b"), "acessa a rede"),
    (re.compile(r"\b(shutil\.rmtree|os\.remove|os\.unlink|rmdir)\b|\.unlink\("), "apaga arquivos"),
    (re.compile(r"\bb(ase)?64\b|\bcodecs\.decode\b|\bmarshal\b|\bpickle\.loads?\b"), "decodifica dados escondidos"),
    (re.compile(r"\.env\b|API_KEY|_TOKEN\b|\bLOCALAPPDATA\b|\.ssh\b"), "mexe com chaves ou pastas pessoais"),
)


def alertas(texto_diff: str) -> list[str]:
    """Pontos do diff que pedem atenção antes de rodar os testes (nunca bloqueia; só avisa)."""
    out: list[str] = []
    atual = ""
    for linha in str(texto_diff or "").splitlines():
        if linha.startswith("+++ b/"):
            atual = linha[6:]
            for rx, motivo in _ARQUIVOS_DE_RISCO:
                if rx.search(atual) and f"{atual}: {motivo}" not in out:
                    out.append(f"{atual}: {motivo}")
            continue
        if not linha.startswith("+") or linha.startswith("+++"):
            continue
        for rx, motivo in _LINHAS_DE_RISCO:
            if rx.search(linha) and f"{atual}: {motivo}" not in out:
                out.append(f"{atual}: {motivo}")
    return out[:30]


def diff(aid: str) -> dict:
    """Mostra o diff e marca que a pessoa viu ESTE estado da cópia: os testes só rodam depois disso."""
    d = obter(aid)
    if d.get("status") != "ativa":
        raise AutoedicaoErro("Esta cópia de trabalho já foi encerrada.", 409)
    p = _pasta(d)
    _git(p, "add", "-A")
    texto = _git(p, "diff", "--cached", "HEAD", timeout=60)
    _atualizar(aid, visto=_estado(d))
    return {"ok": True, "diff": texto[:MAX_DIFF], "cortado": len(texto) > MAX_DIFF, "alertas": alertas(texto)}


def _ambiente_testes(tmp: Path) -> dict:
    from maos.terminal import _VARIAVEIS_SECRETAS
    env = {k: v for k, v in os.environ.items()
           if k.upper() not in _VARIAVEIS_SECRETAS and not k.upper().startswith("PEGASUS_")}
    env["PEGASUS_DATA_DIR"] = str(tmp / "data")
    env["PEGASUS_ENV_PATH"] = str(tmp / ".env")
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def _rodar_testes(aid: str) -> None:
    estado_teste = _testes[aid]
    tmp = Path(tempfile.mkdtemp(prefix="pegasus_autoedicao_"))
    try:
        d = obter(aid)
        p = _pasta(d)
        estado = _estado(d)
        inicio = time.monotonic()
        try:
            r = subprocess.run([sys.executable, "-I", "-m", "unittest", "discover", "-s", "tests"], cwd=str(p),
                               env={**_ambiente_testes(tmp), "PYTHONPATH": str(p)}, capture_output=True,
                               timeout=TEMPO_TESTES, creationflags=config.CREATE_NO_WINDOW)
            saida = config.redact((r.stdout + b"\n" + r.stderr).decode("utf-8", errors="replace"))
            passou = r.returncode == 0
        except subprocess.TimeoutExpired:
            saida, passou = f"Passou de {TEMPO_TESTES} s e foi interrompido.", False
        resumo = re.findall(r"^(Ran \d+ tests?.*|OK.*|FAILED.*)$", saida, re.M)
        resultado = {"passou": passou, "estado": estado, "em": int(time.time() * 1000),
                     "duracao_s": round(time.monotonic() - inicio, 1), "resumo": " · ".join(resumo)[:200],
                     "saida": saida[-6000:]}
        _atualizar(aid, testes=resultado)
        registro.anotar("autoedicao_testes", id=aid, passou=passou, resumo=resultado["resumo"])
    except Exception as e:  # nunca deixa a sessão presa em "rodando"
        log.exception("Falha ao rodar os testes da autoedição")
        try:
            _atualizar(aid, testes={"passou": False, "estado": "", "em": int(time.time() * 1000), "duracao_s": 0,
                                    "resumo": "falha ao rodar", "saida": config.redact(str(e))[:500]})
        except AutoedicaoErro:
            pass
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        estado_teste["rodando"] = False


def rodar_testes(aid: str, sincrono: bool = False) -> dict:
    d = obter(aid)
    if d.get("status") != "ativa" or not _pasta(d).is_dir():
        raise AutoedicaoErro("Esta cópia de trabalho já foi encerrada.", 409)
    if d.get("visto") != _estado(d):  # os testes rodam o código da cópia: a pessoa vê o que mudou antes
        raise AutoedicaoErro("Veja as mudanças (botão Ver mudanças) antes de rodar os testes: eles executam o "
                             "código da cópia neste PC.", 409)
    with _lock:
        if _testes.get(aid, {}).get("rodando"):
            raise AutoedicaoErro("Os testes já estão rodando.", 409)
        _testes[aid] = {"rodando": True}
    if sincrono:
        _rodar_testes(aid)
    else:
        threading.Thread(target=_rodar_testes, args=(aid,), name=f"autoedicao-testes-{aid}", daemon=True).start()
    return publico(obter(aid))


# Os testes trocam `reiniciar` por um dublê.
def _reiniciar_processo() -> None:
    """Sobe um servidor novo depois de uns segundos (a porta precisa ser liberada) e encerra este."""
    flags = (config.CREATE_NO_WINDOW | 0x00000008) if config.IS_WINDOWS else 0  # DETACHED_PROCESS no Windows
    ajudante = ("import subprocess, sys, time; time.sleep(3); "
                f"subprocess.Popen(sys.argv[1:], close_fds=True, creationflags={flags})")
    cmd = [sys.executable, str(config.ROOT_DIR / "server.py"), *sys.argv[1:]]
    kw: dict = {"cwd": str(config.ROOT_DIR), "close_fds": True}
    if config.IS_WINDOWS:
        kw["creationflags"] = flags
    else:
        kw["start_new_session"] = True
    subprocess.Popen([sys.executable, "-c", ajudante, *cmd], **kw)
    time.sleep(0.5)
    try:  # Fase 6: os._exit pula o atexit; fecha os terminais (e o que rodava neles) antes
        from maos import sessoes
        sessoes.gerenciador.encerrar_todas("desligamento")
    except Exception:
        pass
    os._exit(0)


reiniciar = _reiniciar_processo


def agendar_reinicio(atraso: float = 1.0) -> None:
    def _go():
        time.sleep(atraso)
        reiniciar()
    threading.Thread(target=_go, name="autoedicao-reinicio", daemon=True).start()


def _checar_segredos(p: Path) -> None:
    """Roda scripts/check_secrets.py da versão em uso (não o da cópia) sobre o que vai entrar no commit."""
    script = Path(__file__).resolve().parent / "scripts" / "check_secrets.py"
    if not script.is_file():
        raise AutoedicaoErro("Não achei scripts/check_secrets.py na versão em uso; nada foi aplicado.", 409)
    _git(p, "add", "-A")
    try:
        r = subprocess.run([sys.executable, "-I", str(script), "--staged"], cwd=str(p), capture_output=True,
                           timeout=120, creationflags=config.CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError) as e:
        raise AutoedicaoErro(f"A checagem de chaves não rodou ({type(e).__name__}); nada foi aplicado.", 409)
    if r.returncode != 0:
        saida = config.redact((r.stdout + b"\n" + r.stderr).decode("utf-8", errors="replace")).strip()
        registro.anotar("autoedicao_barrada", motivo="check_secrets")
        raise AutoedicaoErro("A checagem de chaves e caminhos pessoais barrou a mudança; nada foi aplicado.\n"
                             + saida[-1500:], 409)


def aplicar(aid: str) -> dict:
    """Passa a cópia para a versão em uso e agenda o reinício. Exige testes passando no estado atual."""
    d = obter(aid)
    if d.get("status") != "ativa":
        raise AutoedicaoErro("Esta cópia de trabalho já foi encerrada.", 409)
    if _testes.get(aid, {}).get("rodando"):
        raise AutoedicaoErro("Espere os testes terminarem.", 409)
    p = _pasta(d)
    if not p.is_dir():
        raise AutoedicaoErro("A cópia de trabalho sumiu. Descarte e comece de novo.", 409)
    if not _arquivos_mudados(d):
        raise AutoedicaoErro("A cópia não tem nenhuma mudança para aplicar.", 409)
    ult = d.get("testes") or {}
    if not ult.get("passou") or ult.get("estado") != _estado(d):
        raise AutoedicaoErro("Os testes precisam passar no estado atual da cópia. Rode os testes de novo.", 409)
    with _lock:
        raiz = raiz_do_app()
        _tem_raiz_limpa(raiz)
        branch = _git(raiz, "rev-parse", "--abbrev-ref", "HEAD")
        antes = _git(raiz, "rev-parse", "HEAD")
        _checar_segredos(p)
        # --no-verify: os ganchos do Git da cópia são arquivos que a IA pode ter mudado, então não rodam aqui. A
        # checagem de chaves e caminhos pessoais roda acima, com o script da versão em uso (que a IA não mexe).
        _git(p, *_GIT_ID, "commit", "-q", "-m", f"Autoedição: {d['titulo']}\n\nFeita na cópia de trabalho do Pegasus; "
             f"testes passaram antes de aplicar.", "--no-verify")
        novo = _git(p, "rev-parse", "HEAD")
        rc, _, err = _git(raiz, "merge", "--ff-only", d["branch"], check=False, timeout=120)
        if rc != 0:
            raise AutoedicaoErro("A versão em uso mudou depois que a cópia foi criada, então não dá para avançar sem "
                                 "misturar. Nada foi alterado na versão em uso. Descarte e refaça a partir da atual.", 409)
        _atualizar(aid, status="aplicada", aplicado={"antes": antes, "depois": novo, "em": int(time.time() * 1000)})
        _limpar_copia(aid, manter_branch=False)
    registro.anotar("autoedicao_aplicada", id=aid, titulo=d["titulo"], antes=antes[:10], depois=novo[:10])
    agendar_reinicio()
    return {"ok": True, "reiniciando": True, "branch": branch,
            "mensagem": f"Aplicado na branch {branch} deste PC. O Pegasus vai reiniciar em instantes; recarregue a "
                        "página. A mudança ainda não está no GitHub: para levar para a main, faça o push e abra um PR "
                        "(BRANCHES.md)."}


def reverter(aid: str) -> dict:
    d = obter(aid)
    ap = d.get("aplicado") or {}
    if d.get("status") != "aplicada" or not ap.get("antes"):
        raise AutoedicaoErro("Só dá para reverter uma mudança já aplicada.", 409)
    with _lock:
        raiz = raiz_do_app()
        _tem_raiz_limpa(raiz)
        if _git(raiz, "rev-parse", "HEAD") != ap["depois"]:
            raise AutoedicaoErro("A versão em uso já mudou depois desta autoedição. Reverta pelo Git, com cuidado.", 409)
        _git(raiz, "reset", "--hard", ap["antes"])
        _atualizar(aid, status="revertida")
    registro.anotar("autoedicao_revertida", id=aid, titulo=d["titulo"])
    agendar_reinicio()
    return {"ok": True, "mensagem": "Revertido. O Pegasus vai reiniciar em instantes.", "reiniciando": True}


def _limpar_copia(aid: str, manter_branch: bool = False) -> None:
    d = obter(aid)
    p = _pasta(d)
    try:
        raiz = raiz_do_app()
    except AutoedicaoErro:
        raiz = None
    base = (_base() / "copias").resolve()
    if p.exists() and p.resolve().is_relative_to(base):  # só apaga dentro da pasta das cópias
        if raiz is not None:
            _git(raiz, "worktree", "remove", "--force", str(p), check=False)
        shutil.rmtree(p, ignore_errors=True)
    if raiz is not None:
        _git(raiz, "worktree", "prune", check=False)
        if not manter_branch:
            _git(raiz, "branch", "-D", d["branch"], check=False)


def descartar(aid: str) -> dict:
    d = obter(aid)
    if d.get("status") != "ativa":
        raise AutoedicaoErro("Esta cópia de trabalho já foi encerrada.", 409)
    if _testes.get(aid, {}).get("rodando"):
        raise AutoedicaoErro("Espere os testes terminarem.", 409)
    with _lock:
        _limpar_copia(aid)
        _atualizar(aid, status="descartada")
    registro.anotar("autoedicao_descartada", id=aid, titulo=d["titulo"])
    return {"ok": True}
