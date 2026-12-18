"""Pegasus — launcher silencioso (single-instance) para Windows.

Uso: pythonw.exe scripts/launch_pegasus.pyw [--daemon-only]
- Se o backend já responde em 127.0.0.1:4790, não sobe outro processo.
- Caso contrário, inicia `pythonw.exe server.py` sem janela e aguarda até 6s ficar saudável.
- Sem --daemon-only, abre a janela: o app desktop (Tauri, pasta desktop/) se estiver compilado ou
  instalado; senão Edge --app, fallback Chrome --app, fallback navegador padrão.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOST = "127.0.0.1"
PORT = 4790
URL = f"http://{HOST}:{PORT}"
HEALTH_URL = f"{URL}/api/health"


def _data_dir() -> Path:
    """Mesma pasta de dados do servidor (PEGASUS_DATA_DIR); fallback para app/data."""
    try:
        sys.path.insert(0, str(ROOT))
        import config  # stdlib apenas
        return config.DATA_DIR
    except Exception:
        return ROOT / "data"


DATA_DIR = _data_dir()
LOG_PATH = DATA_DIR / "launcher.log"
IS_WINDOWS = os.name == "nt"
CREATE_NO_WINDOW = 0x08000000
CREATE_NEW_PROCESS_GROUP = 0x00000200


def log(msg: str) -> None:
    try:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as fh:
            fh.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except OSError:
        pass


def read_port() -> int:
    env = ROOT / ".env"
    try:
        for line in env.read_text(encoding="utf-8").splitlines():
            key, _, value = line.strip().partition("=")
            if key.strip().upper() == "PEGASUS_PORT":
                return int(value.strip().strip('"').strip("'"))
    except (OSError, ValueError):
        pass
    return PORT


def is_healthy(timeout: float = 0.8) -> bool:
    req = urllib.request.Request(HEALTH_URL, headers={"User-Agent": "Pegasus-Launcher/1.0"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as resp:
            if resp.status != 200:
                return False
            data = json.loads(resp.read().decode("utf-8"))
            return bool(data.get("ok")) and data.get("app") == "Pegasus"
    except Exception:
        return False


def pythonw_path() -> str:
    exe = Path(sys.executable)
    candidates = [
        # Ambiente criado por `uv sync` (a partir da Fase 1 o servidor usa FastAPI e Uvicorn).
        ROOT / ".venv" / "Scripts" / "pythonw.exe",
        ROOT / ".venv" / "bin" / "python",
        exe.with_name("pythonw.exe"),
        exe,
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Python" / "Python311" / "pythonw.exe",
    ]
    for c in candidates:
        if c and c.is_file():
            return str(c)
    return sys.executable


VENV_HINT = ("Ambiente do Pegasus não encontrado (.venv). Desde a Fase 1 o servidor usa FastAPI: "
             "abra um terminal na pasta do app e rode `uv sync` uma vez.")


def venv_ok() -> bool:
    return (ROOT / ".venv" / "Scripts" / "pythonw.exe").is_file() or (ROOT / ".venv" / "bin" / "python").is_file()


def start_server() -> None:
    if not venv_ok():
        log(VENV_HINT)
    cmd = [pythonw_path(), str(ROOT / "server.py")]
    kwargs = {
        "cwd": str(ROOT),
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
    }
    if IS_WINDOWS:
        kwargs["creationflags"] = CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    subprocess.Popen(cmd, **kwargs)
    log("Backend iniciado: " + " ".join(cmd))


def wait_healthy(seconds: float = 6.0) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if is_healthy(0.8):
            return True
        time.sleep(0.2)
    return is_healthy(0.8)


def browser_candidates() -> list:
    pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    local = os.environ.get("LOCALAPPDATA", "")
    return [
        Path(pf86) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
        Path(pf) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
        Path(pf) / "Google" / "Chrome" / "Application" / "chrome.exe",
        Path(pf86) / "Google" / "Chrome" / "Application" / "chrome.exe",
        Path(local) / "Google" / "Chrome" / "Application" / "chrome.exe" if local else None,
    ]


def desktop_candidates() -> list:
    """App desktop (Fase 3): PEGASUS_DESKTOP_EXE, o compilado em desktop/ ou o instalado pelo instalador."""
    local = os.environ.get("LOCALAPPDATA", "")
    exe = "pegasus.exe" if IS_WINDOWS else "pegasus"
    out = [os.environ.get("PEGASUS_DESKTOP_EXE") or None,
           ROOT / "desktop" / "src-tauri" / "target" / "release" / exe]
    if local:
        out.append(Path(local) / "Pegasus" / exe)
    return [Path(p) for p in out if p]


def open_desktop_app() -> bool:
    for exe in desktop_candidates():
        if exe.is_file():
            try:
                env = {**os.environ, "PEGASUS_HOME": str(ROOT)}
                subprocess.Popen([str(exe)], cwd=str(ROOT), env=env, close_fds=True)
                return True
            except OSError as e:
                log(f"Falha ao abrir o app desktop {exe}: {e}")
    return False


def open_window() -> None:
    if open_desktop_app():
        return
    for exe in browser_candidates():
        if exe and exe.is_file():
            try:
                kwargs = {"close_fds": True}
                if IS_WINDOWS:
                    kwargs["creationflags"] = CREATE_NO_WINDOW
                subprocess.Popen([str(exe), f"--app={URL}", "--window-size=1280,860"], **kwargs)
                return
            except OSError as e:
                log(f"Falha ao abrir {exe}: {e}")
    webbrowser.open(URL)


def message_box(text: str) -> None:
    if not IS_WINDOWS:
        return
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, "Pegasus", 0x10)
    except Exception:
        pass


def main(argv: list) -> int:
    global PORT, URL, HEALTH_URL
    PORT = read_port()
    URL = f"http://{HOST}:{PORT}"
    HEALTH_URL = f"{URL}/api/health"
    daemon_only = "--daemon-only" in argv

    if not is_healthy():
        start_server()
        if not wait_healthy(6.0):
            log("Backend não respondeu em 6s.")
            if not venv_ok():
                message_box("O Pegasus não conseguiu iniciar.\n\n" + VENV_HINT)
                return 1
            message_box(
                "O Pegasus não conseguiu iniciar em 6 segundos.\n\n"
                f"Verifique {DATA_DIR / 'pegasus.log'} e se a porta {PORT} está livre."
            )
            return 1
    if not daemon_only:
        open_window()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
