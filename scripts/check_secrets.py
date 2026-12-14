"""Pegasus — varredura de segredos e dados pessoais antes de commit/push (100% stdlib).

Uso:
  python scripts/check_secrets.py --staged          # arquivos no stage (hook pre-commit)
  python scripts/check_secrets.py --all             # todos os arquivos versionados (CI)
  python scripts/check_secrets.py --range A..B      # linhas adicionadas entre commits (CI / pre-push)

Sai com código 1 se encontrar algo. Nunca imprime o segredo inteiro, só o começo mascarado.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys

# Arquivos que nunca podem entrar no repositório, seja qual for o conteúdo.
FORBIDDEN_FILES = [
    re.compile(r"(^|/)\.env$"),
    re.compile(r"(^|/)\.env\.(?!example$)[^/]+$"),  # .env.local, .env.lucas... (só .env.example é permitido)
    re.compile(r"\.(pem|key|p12|pfx|keystore|jks)$", re.I),
    re.compile(r"(^|/)id_(rsa|ed25519|ecdsa|dsa)$"),
    re.compile(r"\.(db|sqlite|sqlite3)$", re.I),
    re.compile(r"(^|/)(data|logs)/"),
    re.compile(r"(^|/)credentials?\.json$", re.I),
    re.compile(r"(^|/)\.obsidian/"),
]

# Padrões de segredo: (nome, regex). O grupo inteiro é o valor encontrado.
SECRET_PATTERNS = [
    ("Groq", re.compile(r"gsk_[A-Za-z0-9]{20,}")),
    ("Anthropic", re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}")),
    ("OpenAI", re.compile(r"sk-(?:proj-)?[A-Za-z0-9_\-]{32,}")),
    ("NVIDIA", re.compile(r"nvapi-[A-Za-z0-9_\-]{20,}")),
    ("Google", re.compile(r"AIza[0-9A-Za-z_\-]{35}")),
    ("GitHub", re.compile(r"(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}")),
    ("Slack", re.compile(r"xox[abposr]-[A-Za-z0-9\-]{10,}")),
    ("Hugging Face", re.compile(r"hf_[A-Za-z0-9]{30,}")),
    ("Chave privada", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
]

# Caminho pessoal do Windows/macOS/Linux com nome de usuário real.
PATH_PATTERN = re.compile(r"(?:[A-Za-z]:[\\/]+Users[\\/]+|/Users/|/home/)([A-Za-z0-9][^\\/\s\"'`<>%$|()\[\]]*)", re.I)
PATH_ALLOWED_USERS = {
    "seu_usuario", "usuario", "user", "username", "voce", "você", "nome", "public", "default",
    "runner", "claude", "...", "<usuario>",
}

# Valores claramente falsos (exemplos e testes) que não são segredo.
PLACEHOLDER = re.compile(r"TEST|FAKE|EXEMPLO|EXAMPLE|DUMMY|SEGREDO|COLOQUE|SUA_CHAVE|XXXX|PLACEHOLDER", re.I)

# Arquivos ignorados pela varredura de conteúdo (binários).
BINARY_EXT = re.compile(r"\.(png|ico|jpg|jpeg|gif|webp|pdf|zip|exe|dll|woff2?|ttf|mp3|wav|ogg|mp4)$", re.I)

# Linha com este marcador é ignorada (use só quando tiver certeza de que não é segredo).
ALLOW_MARK = "pegasus:allow-secret"


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True,
                          encoding="utf-8", errors="replace").stdout


def _mask(value: str) -> str:
    return value[:8] + "…(" + str(len(value)) + " caracteres)"


def scan_text(path: str, text: str):
    """Devolve lista de (path, linha, tipo, trecho mascarado)."""
    found = []
    for n, line in enumerate(text.splitlines(), 1):
        if ALLOW_MARK in line:
            continue
        for name, rx in SECRET_PATTERNS:
            for m in rx.finditer(line):
                if PLACEHOLDER.search(m.group(0)):
                    continue
                found.append((path, n, f"chave {name}", _mask(m.group(0))))
        for m in PATH_PATTERN.finditer(line):
            user = m.group(1).strip().lower()
            if user in PATH_ALLOWED_USERS or user.startswith("{") or user.startswith("<"):
                continue
            found.append((path, n, "caminho pessoal", m.group(0)[:-len(m.group(1))] + "<" + "?" * 3 + ">"))
    return found


def check_filename(path: str):
    p = path.replace("\\", "/")
    for rx in FORBIDDEN_FILES:
        if rx.search(p):
            return [(path, 0, "arquivo proibido", "não versione este arquivo")]
    return []


def scan_files(paths, reader):
    found = []
    for path in paths:
        found += check_filename(path)
        if BINARY_EXT.search(path):
            continue
        try:
            text = reader(path)
        except (subprocess.CalledProcessError, OSError):
            continue
        found += scan_text(path, text)
    return found


def mode_staged():
    paths = [p for p in _git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z").split("\0") if p]
    return scan_files(paths, lambda p: _git("show", f":{p}"))


def mode_all():
    paths = [p for p in _git("ls-files", "-z").split("\0") if p]
    return scan_files(paths, lambda p: open(p, encoding="utf-8", errors="replace").read())


def mode_range(rng: str):
    found = []
    names = [p for p in _git("diff", "--name-only", "--diff-filter=ACMR", "-z", rng).split("\0") if p]
    for p in names:
        found += check_filename(p)
    current = None
    added = {}
    for line in _git("diff", "-U0", "--no-color", rng).splitlines():
        if line.startswith("+++ "):
            current = line[6:] if line.startswith("+++ b/") else None
        elif line.startswith("+") and current and not BINARY_EXT.search(current):
            added.setdefault(current, []).append(line[1:])
    for p, lines in added.items():
        found += scan_text(p, "\n".join(lines))
    return found


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--staged", action="store_true")
    g.add_argument("--all", action="store_true")
    g.add_argument("--range")
    a = ap.parse_args(argv)
    found = mode_staged() if a.staged else mode_all() if a.all else mode_range(a.range)
    if not found:
        print("check_secrets: nenhum segredo ou caminho pessoal encontrado.")
        return 0
    print("check_secrets: BLOQUEADO. Encontrei possíveis credenciais ou dados pessoais:\n", file=sys.stderr)
    for path, n, kind, snippet in found:
        loc = f"{path}:{n}" if n else path
        print(f"  - {loc}  [{kind}]  {snippet}", file=sys.stderr)
    print("\nCredenciais ficam só no .env local de cada pessoa (veja BRANCHES.md).\n"
          "Se for um exemplo falso, use um valor com EXEMPLO/TEST ou SEU_USUARIO.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
