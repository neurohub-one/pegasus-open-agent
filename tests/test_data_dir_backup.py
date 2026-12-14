"""Testes da pasta de dados (PEGASUS_DATA_DIR) e do backup/restauração (Fase 0)."""
import importlib.util
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_TMP_ROOT = Path(tempfile.mkdtemp(prefix="pegasus_backup_test_"))
os.environ.setdefault("PEGASUS_DATA_DIR", str(_TMP_ROOT / "data"))
os.environ.setdefault("PEGASUS_ENV_PATH", str(_TMP_ROOT / ".env"))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config  # noqa: E402

_SPEC = importlib.util.spec_from_file_location("backup_pegasus", ROOT / "scripts" / "backup_pegasus.py")
bk = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(bk)

FAKE_ENV = "GROQ_API_KEY=gsk_TESTSECRETKEY1234567890abcd\nPEGASUS_PORT=4790\n"


def _make_db(path: Path, title: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE IF NOT EXISTS chats (id TEXT PRIMARY KEY, title TEXT)")
    conn.execute("DELETE FROM chats")
    conn.execute("INSERT INTO chats VALUES ('c1', ?)", (title,))
    conn.commit()
    conn.close()


def _db_title(path: Path) -> str:
    conn = sqlite3.connect(path)
    try:
        return conn.execute("SELECT title FROM chats WHERE id='c1'").fetchone()[0]
    finally:
        conn.close()


class TestDataDir(unittest.TestCase):
    def test_1_default_windows_uses_localappdata(self):
        d = config.default_data_dir({"LOCALAPPDATA": r"X:\Local"}, windows=True)
        self.assertEqual(d.name, "Pegasus")
        self.assertTrue(str(d).startswith(r"X:\Local"))
        self.assertFalse(config.is_cloud_synced(d))

    def test_2_default_other_os_uses_xdg(self):
        d = config.default_data_dir({"XDG_DATA_HOME": "/srv/dados"}, windows=False)
        self.assertEqual(d, Path("/srv/dados/pegasus"))

    def test_3_priority_env_var_then_env_file_then_default(self):
        env = {"PEGASUS_DATA_DIR": "/a", "XDG_DATA_HOME": "/x"}
        self.assertEqual(config.resolve_data_dir(env, {"pegasus_data_dir": "/b"}, windows=False), Path("/a"))
        env = {"XDG_DATA_HOME": "/x"}
        self.assertEqual(config.resolve_data_dir(env, {"pegasus_data_dir": "/b"}, windows=False), Path("/b"))
        self.assertEqual(config.resolve_data_dir(env, {}, windows=False), Path("/x/pegasus"))

    def test_4_cloud_detection(self):
        self.assertTrue(config.is_cloud_synced(r"C:\Users\SEU_USUARIO\OneDrive\Documentos\Pegasus"))
        self.assertTrue(config.is_cloud_synced("/home/SEU_USUARIO/Dropbox/pegasus"))
        self.assertFalse(config.is_cloud_synced("/home/SEU_USUARIO/.local/share/pegasus"))

    def test_5_migrate_legacy_copies_once_and_keeps_source(self):
        tmp = Path(tempfile.mkdtemp(dir=_TMP_ROOT))
        legacy, new = tmp / "app_data", tmp / "novo"
        _make_db(legacy / "pegasus.db", "antigo")
        self.assertTrue(config.migrate_legacy_data(legacy, new))
        self.assertEqual(_db_title(new / "pegasus.db"), "antigo")
        self.assertTrue((legacy / "pegasus.db").exists())  # nada é apagado
        _make_db(legacy / "pegasus.db", "mudou")
        self.assertFalse(config.migrate_legacy_data(legacy, new))  # não sobrescreve
        self.assertEqual(_db_title(new / "pegasus.db"), "antigo")
        self.assertFalse(config.migrate_legacy_data(tmp / "nao_existe", tmp / "outro"))


class TestBackup(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(dir=_TMP_ROOT))
        self._old = (config.DATA_DIR, config.ENV_PATH)
        config.DATA_DIR = self.tmp / "data"
        config.ENV_PATH = self.tmp / ".env"
        _make_db(config.DATA_DIR / "pegasus.db", "original")
        (config.DATA_DIR / "pegasus.log").write_text("log", encoding="utf-8")
        (config.DATA_DIR / "perfil").mkdir()
        (config.DATA_DIR / "perfil" / "notas.json").write_text("{}", encoding="utf-8")
        config.ENV_PATH.write_text(FAKE_ENV, encoding="utf-8")

    def tearDown(self):
        config.DATA_DIR, config.ENV_PATH = self._old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_1_backup_contents(self):
        path = bk.create_backup()
        self.assertEqual(path.parent, config.DATA_DIR / "backups")
        names = set(zipfile.ZipFile(path).namelist())
        self.assertEqual(names, {"manifest.json", "data/pegasus.db", "data/perfil/notas.json", "env/.env"})
        path2 = bk.create_backup(self.tmp / "fora", include_env=False)
        self.assertNotIn("env/.env", zipfile.ZipFile(path2).namelist())

    def test_2_restore_roundtrip_with_safety_backup(self):
        path = bk.create_backup(self.tmp / "fora")
        _make_db(config.DATA_DIR / "pegasus.db", "estragado")
        config.ENV_PATH.write_text("PEGASUS_PORT=1\n", encoding="utf-8")
        result = bk.restore_backup(path, check_running=False)
        self.assertEqual(_db_title(config.DATA_DIR / "pegasus.db"), "original")
        self.assertEqual(config.ENV_PATH.read_text(encoding="utf-8"), FAKE_ENV)
        self.assertTrue(Path(result["safety_backup"]).is_file())
        # o backup de segurança guarda o estado de antes da restauração
        bk.restore_backup(result["safety_backup"], check_running=False, safety_backup=False)
        self.assertEqual(_db_title(config.DATA_DIR / "pegasus.db"), "estragado")

    def test_3_prune_keeps_most_recent(self):
        dest = self.tmp / "rot"
        dest.mkdir()
        for i in range(5):
            (dest / f"pegasus-backup-2026010{i}-000000.zip").write_bytes(b"x")
        (dest / "outro-arquivo.zip").write_bytes(b"x")
        bk.prune(dest, 2)
        left = sorted(p.name for p in dest.iterdir())
        self.assertEqual(left, ["outro-arquivo.zip", "pegasus-backup-20260103-000000.zip",
                                "pegasus-backup-20260104-000000.zip"])

    def test_4_restore_rejects_unsafe_zip(self):
        bad = self.tmp / "mal.zip"
        with zipfile.ZipFile(bad, "w") as zf:
            zf.writestr("manifest.json", '{"app": "Pegasus", "format": 1}')
            zf.writestr("data/../../fora.txt", "x")
        with self.assertRaises(RuntimeError):
            bk.restore_backup(bad, check_running=False)
        self.assertFalse((self.tmp / "fora.txt").exists())
        notbk = self.tmp / "nao.zip"
        with zipfile.ZipFile(notbk, "w") as zf:
            zf.writestr("x.txt", "x")
        with self.assertRaises(RuntimeError):
            bk.restore_backup(notbk, check_running=False)


if __name__ == "__main__":
    unittest.main(verbosity=2)
