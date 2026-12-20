"""Liberar uma pasta para as mãos e o terminal colando o caminho, sem editar a lista à mão.

Aceita o caminho como o Windows Explorer copia ("Copiar como caminho", com aspas), um link file:///, um
caminho com ~ ou com barra no fim. A pasta precisa existir e não pode ser perigosa: a raiz de um disco, a
pasta do usuário inteira, pastas do sistema, a pasta de dados do Pegasus nem o perfil do Claude Code.

Liberar só põe a pasta em MAOS_PASTAS: dentro dela, ler continua livre e escrever ou rodar comando continua
pedindo aprovação, um por um. Cada pasta liberada ou removida vai para o registro das mãos.
"""
from __future__ import annotations

import os
import re
import urllib.parse
from pathlib import Path

import config
from maos import permissoes, registro

_SISTEMA = ("windows", "program files", "program files (x86)", "programdata", "system32", "$recycle.bin",
            "system volume information", "boot", "recovery", "etc", "usr", "bin", "sbin", "var", "proc", "sys",
            "dev", "system", "library", "applications")


class LiberarErro(ValueError):
    pass


def normalizar(texto: str) -> Path:
    t = str(texto or "").strip().strip('"').strip("'").strip()
    if not t:
        raise LiberarErro("Cole o caminho da pasta.")
    if len(t) > 1000 or "\n" in t or "\r" in t:
        raise LiberarErro("Caminho inválido.")
    if t.lower().startswith("file:"):
        resto = urllib.parse.unquote(t[5:])
        drive = re.match(r"^/*([A-Za-z]:[/\\].*)$", resto)
        if drive:  # file:///C:/pasta, file://C:\pasta -> C:/pasta
            t = drive.group(1)
        else:
            t = urllib.parse.unquote(urllib.parse.urlparse(t).path)
    t = t.rstrip("/\\") or t
    if re.match(r"^[A-Za-z]:$", t):
        t += "\\"
    p = Path(os.path.expandvars(t)).expanduser()
    if not (p.is_absolute() or re.match(r"^[A-Za-z]:[\\/]", t)):
        raise LiberarErro("Use o caminho completo da pasta (no Explorer: botão direito › Copiar como caminho).")
    return p


def _perigosa(p: Path) -> str | None:
    if p.parent == p:
        return "A raiz de um disco inteiro não pode ser liberada. Escolha uma pasta dentro dele."
    home = Path.home().resolve()
    if p == home:
        return "A pasta do usuário inteira não pode ser liberada. Escolha uma pasta dentro dela."
    if p.name.lower() in _SISTEMA and p.parent.parent == p.parent:  # C:\Windows, /usr ...
        return "Pastas do sistema não podem ser liberadas."
    if permissoes._e_perfil_claude(p):
        return "A pasta do perfil do Claude Code não pode ser liberada (é onde fica o login)."
    dados = Path(config.DATA_DIR).resolve()
    if p == dados or dados in p.parents or p in dados.parents:
        return "A pasta de dados do Pegasus não pode ser liberada (tem o banco e as chaves)."
    return None


def _lista(cfg: dict) -> list[str]:
    return [x.strip() for x in re.split(r"[;\n]", str(cfg.get("maos_pastas") or "")) if x.strip()]


def liberar(texto: str) -> dict:
    """Põe a pasta em MAOS_PASTAS e devolve {nome, ja_estava}. `nome` é o apelido que o vínculo usa."""
    cfg = config.load_config()
    if str(cfg.get("maos") or "auto") == "desligado":
        raise LiberarErro("As mãos no computador estão desligadas no .env (MAOS=desligado).")
    p = normalizar(texto)
    try:
        real = p.resolve()
    except (OSError, RuntimeError):
        raise LiberarErro("Não consegui abrir esse caminho.")
    if not real.is_dir():
        raise LiberarErro("Essa pasta não existe neste PC (ou é um arquivo, não uma pasta).")
    motivo = _perigosa(real)
    if motivo:
        raise LiberarErro(motivo)
    atuais = _lista(cfg)
    ja_estava = any(_mesma(x, real) for x in atuais)
    if not ja_estava:
        config.save_config({"maos_pastas": ";".join(atuais + [str(real)])})
        registro.anotar("pasta_liberada", pasta=permissoes._apelido(real))
    for r in permissoes.raizes(config.load_config()):
        if _mesma(str(r.caminho), real):
            return {"nome": r.nome, "ja_estava": ja_estava}
    raise LiberarErro("A pasta foi salva, mas não entrou na lista de permitidas. Veja Configurações › Mãos.")


def remover(nome: str) -> bool:
    cfg = config.load_config()
    alvo = next((r for r in permissoes.raizes(cfg) if r.nome.lower() == str(nome or "").lower()), None)
    if alvo is None:
        raise LiberarErro("Pasta não encontrada na lista de permitidas.")
    resto = [x for x in _lista(cfg) if not _mesma(x, alvo.caminho)]
    config.save_config({"maos_pastas": ";".join(resto)})
    registro.anotar("pasta_removida", pasta=alvo.nome)
    return True


def _mesma(texto: str | Path, real: Path) -> bool:
    try:
        return os.path.normcase(str(permissoes._expandir(str(texto)).resolve())) == os.path.normcase(str(real))
    except (OSError, RuntimeError):
        return False
