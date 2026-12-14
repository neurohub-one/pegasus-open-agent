"""Pegasus — backup e restauração dos dados locais (100% stdlib).

O que entra no backup:
- Tudo que está em PEGASUS_DATA_DIR (banco de conversas `pegasus.db` e os dados que as
  próximas fases guardarem lá), exceto logs e a própria pasta de backups.
- As configurações (`.env`), a menos que se use --sem-env. Atenção: o `.env` tem as chaves
  de API. Guarde o backup só em lugar seu (HD externo, pasta local), nunca em repositório.

As notas do Obsidian (Vault) não entram: elas já ficam no OneDrive.

Uso (na pasta do app):
    python scripts/backup_pegasus.py backup [--destino PASTA] [--sem-env] [--manter 10]
    python scripts/backup_pegasus.py listar [--destino PASTA]
    python scripts/backup_pegasus.py restaurar ARQUIVO.zip [--sim]

Restaurar exige o Pegasus fechado e, antes de sobrescrever, faz um backup do estado atual.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config  # noqa: E402

FORMAT_VERSION = 1
PREFIX = "pegasus-backup-"
BACKUPS_DIRNAME = "backups"
SKIP_SUFFIXES = (".log", "-wal", "-shm", "-journal", ".migrando", ".tmp")


def default_backup_dir() -> Path:
    return config.DATA_DIR / BACKUPS_DIRNAME


def _skip(rel: PurePosixPath) -> bool:
    if rel.parts and rel.parts[0] == BACKUPS_DIRNAME:
        return True
    name = rel.name
    return ".log" in name or name.endswith(SKIP_SUFFIXES)


def _sqlite_copy(src: Path, dst: Path) -> None:
    """Cópia consistente de um banco SQLite, mesmo com o servidor aberto."""
    src_conn = sqlite3.connect(f"file:{src.as_posix()}?mode=ro", uri=True, timeout=10.0)
    try:
        dst_conn = sqlite3.connect(str(dst))
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
    finally:
        src_conn.close()


def _is_sqlite(path: Path) -> bool:
    try:
        with open(path, "rb") as fh:
            return fh.read(16) == b"SQLite format 3\x00"
    except OSError:
        return False


def create_backup(dest_dir=None, include_env: bool = True, keep: int = 10) -> Path:
    """Gera um .zip com os dados e (opcionalmente) o .env. Retorna o caminho do arquivo."""
    data_dir = Path(config.DATA_DIR)
    dest_dir = Path(dest_dir) if dest_dir else default_backup_dir()
    dest_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    target = dest_dir / f"{PREFIX}{stamp}.zip"
    n = 1
    while target.exists():
        n += 1
        target = dest_dir / f"{PREFIX}{stamp}-{n}.zip"

    files = []
    tmp = target.with_name(target.name + ".tmp")
    with tempfile.TemporaryDirectory() as work, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zf:
        if data_dir.is_dir():
            for path in sorted(data_dir.rglob("*")):
                if not path.is_file():
                    continue
                rel = PurePosixPath(path.relative_to(data_dir).as_posix())
                if _skip(rel):
                    continue
                arc = "data/" + str(rel)
                if _is_sqlite(path):
                    snap = Path(work) / ("snap-" + str(len(files)))
                    _sqlite_copy(path, snap)
                    zf.write(snap, arc)
                else:
                    zf.write(path, arc)
                files.append(arc)
        if include_env and config.ENV_PATH.is_file():
            zf.write(config.ENV_PATH, "env/.env")
            files.append("env/.env")
        manifest = {
            "app": config.APP_NAME,
            "format": FORMAT_VERSION,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "includes_env": "env/.env" in files,
            "files": files,
        }
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    os.replace(tmp, target)
    if keep and keep > 0:
        prune(dest_dir, keep)
    return target


def list_backups(dest_dir=None) -> list:
    dest_dir = Path(dest_dir) if dest_dir else default_backup_dir()
    if not dest_dir.is_dir():
        return []
    return sorted(p for p in dest_dir.glob(PREFIX + "*.zip") if p.is_file())


def prune(dest_dir, keep: int) -> list:
    """Apaga os backups mais antigos, mantendo os `keep` mais recentes (só arquivos deste script)."""
    items = list_backups(dest_dir)
    removed = items[:-keep] if len(items) > keep else []
    for p in removed:
        p.unlink()
    return removed


def server_running(timeout: float = 1.0) -> bool:
    try:
        port = config.load_config()["pegasus_port"]
        with urllib.request.urlopen(f"http://{config.LOOPBACK}:{port}/api/health", timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8")).get("app") == config.APP_NAME
    except Exception:
        return False


def _safe_member(name: str):
    """Valida um nome do zip e devolve o caminho relativo seguro (ou None)."""
    p = PurePosixPath(name)
    if p.is_absolute() or ".." in p.parts or "\\" in name or ":" in name:
        return None
    return p


def restore_backup(zip_path, check_running: bool = True, safety_backup: bool = True) -> dict:
    zip_path = Path(zip_path)
    if check_running and server_running():
        raise RuntimeError("O Pegasus está aberto. Feche o Pegasus antes de restaurar.")
    with zipfile.ZipFile(zip_path) as zf:
        try:
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        except KeyError:
            raise RuntimeError("Arquivo não é um backup do Pegasus (sem manifest.json).")
        if manifest.get("app") != config.APP_NAME or int(manifest.get("format", 0)) > FORMAT_VERSION:
            raise RuntimeError("Backup de outro app ou de uma versão mais nova do Pegasus.")

        members = []
        for name in zf.namelist():
            if name == "manifest.json" or name.endswith("/"):
                continue
            rel = _safe_member(name)
            if rel is None or rel.parts[0] not in ("data", "env") or (rel.parts[0] == "env" and name != "env/.env"):
                raise RuntimeError(f"Entrada inválida no backup: {name!r}")
            members.append((name, rel))

        safety = create_backup(include_env=True, keep=0) if safety_backup else None

        data_dir = Path(config.DATA_DIR)
        data_dir.mkdir(parents=True, exist_ok=True)
        restored = []
        for name, rel in members:
            if rel.parts[0] == "env":
                target = config.ENV_PATH
            else:
                target = data_dir.joinpath(*rel.parts[1:])
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_name(target.name + ".tmp")
            with zf.open(name) as src, open(tmp, "wb") as dst:
                shutil.copyfileobj(src, dst)
            if target.suffix == ".db":
                for extra in ("-wal", "-shm", "-journal"):
                    side = target.with_name(target.name + extra)
                    if side.exists():
                        side.unlink()
            os.replace(tmp, target)
            restored.append(name)
    return {"restored": restored, "safety_backup": str(safety) if safety else None}


def _main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Backup e restauração dos dados do Pegasus.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("backup", help="gera um backup .zip")
    b.add_argument("--destino", help="pasta onde salvar (padrão: PEGASUS_DATA_DIR/backups)")
    b.add_argument("--sem-env", action="store_true", help="não inclui o .env (chaves de API)")
    b.add_argument("--manter", type=int, default=10, help="quantos backups manter na pasta (0 = todos)")
    ls = sub.add_parser("listar", help="lista os backups")
    ls.add_argument("--destino")
    r = sub.add_parser("restaurar", help="restaura um backup .zip")
    r.add_argument("arquivo")
    r.add_argument("--sim", action="store_true", help="não pede confirmação")
    args = ap.parse_args(argv)

    try:
        if args.cmd == "backup":
            dest = Path(args.destino) if args.destino else default_backup_dir()
            if not args.sem_env and config.is_cloud_synced(dest):
                print("Aviso: o destino parece sincronizado na nuvem e o backup inclui o .env (chaves de API).")
                print("Use --sem-env ou outro destino se não quiser as chaves fora do computador.")
            path = create_backup(dest, include_env=not args.sem_env, keep=args.manter)
            print(f"Backup criado: {path}")
            return 0
        if args.cmd == "listar":
            items = list_backups(args.destino)
            for p in items:
                print(f"{p.name}  ({p.stat().st_size // 1024} KB)")
            if not items:
                print("Nenhum backup encontrado.")
            return 0
        if args.cmd == "restaurar":
            if not args.sim:
                ans = input(f"Restaurar {args.arquivo}? Os dados atuais serão substituídos "
                            "(um backup deles é feito antes). Digite 'sim': ")
                if ans.strip().lower() != "sim":
                    print("Cancelado.")
                    return 1
            result = restore_backup(args.arquivo)
            print(f"Restaurados {len(result['restored'])} arquivo(s).")
            if result["safety_backup"]:
                print(f"Backup do estado anterior: {result['safety_backup']}")
            return 0
    except (RuntimeError, OSError, zipfile.BadZipFile, sqlite3.Error) as e:
        print(f"Erro: {config.redact(e)}", file=sys.stderr)
        return 2
    return 1


if __name__ == "__main__":
    sys.exit(_main())
