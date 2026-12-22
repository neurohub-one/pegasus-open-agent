"""Fase 3: o atalho abre o app desktop (Tauri) quando ele existe, e a janela do Edge quando não."""
import importlib.machinery
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_desktop_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(ROOT))


def _launcher():
    path = ROOT / "scripts" / "launch_pegasus.pyw"
    loader = importlib.machinery.SourceFileLoader("launch_pegasus", str(path))
    spec = importlib.util.spec_from_loader("launch_pegasus", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class TestLauncherDesktop(unittest.TestCase):
    def setUp(self):
        self.m = _launcher()

    def test_ordem_dos_candidatos(self):
        with mock.patch.dict(os.environ, {"PEGASUS_DESKTOP_EXE": "/opt/x/pegasus", "LOCALAPPDATA": "/dados/EXEMPLO/AppData"}):
            c = self.m.desktop_candidates()
        self.assertEqual(c[0], Path("/opt/x/pegasus"))
        self.assertEqual(c[1].parent, ROOT / "desktop" / "src-tauri" / "target" / "release")
        self.assertEqual(c[2].parent, Path("/dados/EXEMPLO/AppData") / "Pegasus")

    def test_abre_o_app_com_a_pasta_do_pegasus(self):
        with tempfile.TemporaryDirectory() as d:
            exe = Path(d) / "pegasus"
            exe.write_text("")
            with mock.patch.object(self.m, "desktop_candidates", return_value=[Path(d) / "nao-existe", exe]), \
                 mock.patch.object(self.m.subprocess, "Popen") as popen, \
                 mock.patch.object(self.m, "browser_candidates") as browsers:
                self.m.open_window()
            args, kwargs = popen.call_args
            self.assertEqual(args[0], [str(exe)])
            self.assertEqual(kwargs["env"]["PEGASUS_HOME"], str(self.m.ROOT))
            browsers.assert_not_called()

    def test_sem_app_cai_no_navegador(self):
        with mock.patch.object(self.m, "desktop_candidates", return_value=[]), \
             mock.patch.object(self.m, "browser_candidates", return_value=[]), \
             mock.patch.object(self.m.webbrowser, "open") as wb:
            self.m.open_window()
        wb.assert_called_once()


if __name__ == "__main__":
    unittest.main()
