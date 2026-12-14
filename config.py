"""Pegasus — configuração local (.env), caminhos e inicialização com o Windows (100% stdlib)."""
from __future__ import annotations

import os
import re
import subprocess
import threading
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
STATIC_DIR = ROOT_DIR / "static"
SCRIPTS_DIR = ROOT_DIR / "scripts"
DATA_DIR = Path(os.environ.get("PEGASUS_DATA_DIR") or (ROOT_DIR / "data"))
ENV_PATH = Path(os.environ.get("PEGASUS_ENV_PATH") or (ROOT_DIR / ".env"))
ENV_EXAMPLE_PATH = ROOT_DIR / ".env.example"

APP_NAME = "Pegasus"
LOOPBACK = "127.0.0.1"
IS_WINDOWS = os.name == "nt"
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if IS_WINDOWS else 0

AVAILABLE_MODELS = ["openai/gpt-oss-120b", "qwen/qwen3.8-27b", "llama-3.3-70b-versatile"]
AGENT_IDS = ["gerente", "estrategista", "copy", "pesquisador", "dev", "revisor", "video"]

_HOME = Path.home()
_APPDATA = Path(os.environ.get("APPDATA") or (_HOME / "AppData" / "Roaming"))

DEFAULTS = {
    "groq_api_key": "",
    "groq_chat_model": "openai/gpt-oss-120b",
    "groq_fallback_model": "qwen/qwen3.8-27b",
    "groq_whisper_model": "whisper-large-v3-turbo",
    "pegasus_host": LOOPBACK,
    "pegasus_port": "4790",
    "obsidian_vault_path": str(_HOME / "Documents" / "Pegasus-Vault"),
    "opencode_cli_path": str(_APPDATA / "ai.opencode.desktop" / "cli" / "2.5.1-x64" / "opencode-cli.exe"),
    "opencode_db_path": str(_HOME / ".local" / "share" / "opencode" / "opencode.db"),
    "opencode_agents_dir": str(_HOME / ".config" / "opencode" / "agents"),
    "opencode_default_agent": "gerente",
    "opencode_workdir": str(_HOME / ".gemini" / "antigravity" / "scratch"),
    "auto_send_voice": "false",
}
KEYS = list(DEFAULTS.keys())

_lock = threading.RLock()
_SECRET_RE = re.compile(r"gsk_[A-Za-z0-9]{6,}")


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    if " #" in value:
        value = value.split(" #", 1)[0].rstrip()
    return value


def _parse_env_text(text: str) -> dict:
    out = {}
    for raw in text.splitlines():
        line = raw.strip().lstrip("\ufeff")
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        key, _, value = line.partition("=")
        key = key.strip().lower()
        if key:
            out[key] = _unquote(value)
    return out


def _read_env() -> dict:
    try:
        return _parse_env_text(ENV_PATH.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return {}


def _format_value(value) -> str:
    value = str(value).replace("\r", "").replace("\n", " ").replace('"', "")
    if value == "" or re.search(r"[\s#']", value):
        return '"' + value + '"'
    return value


def _write_env(values: dict) -> None:
    ENV_PATH.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# Pegasus — configuração local (NÃO versionar)"]
    for key in KEYS + sorted(k for k in values if k not in DEFAULTS):
        if key in values:
            lines.append(f"{key.upper()}={_format_value(values[key])}")
    tmp = ENV_PATH.with_name(ENV_PATH.name + ".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, ENV_PATH)


def ensure_env() -> None:
    """Cria .env a partir de .env.example/padrões se não existir. Nunca derruba o servidor."""
    with _lock:
        if ENV_PATH.exists():
            return
        values = dict(DEFAULTS)
        try:
            if ENV_EXAMPLE_PATH.exists():
                for k, v in _parse_env_text(ENV_EXAMPLE_PATH.read_text(encoding="utf-8")).items():
                    if v and k != "groq_api_key":
                        values[k] = v
        except (OSError, UnicodeDecodeError):
            pass
        values["groq_api_key"] = ""
        try:
            _write_env(values)
        except OSError:
            pass


def _as_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "yes", "sim", "on")


def load_config() -> dict:
    with _lock:
        raw = dict(DEFAULTS)
        for k, v in _read_env().items():
            if v != "" or k == "groq_api_key":
                raw[k] = v
    cfg = {k: raw[k] for k in KEYS}
    cfg["groq_api_key"] = (cfg["groq_api_key"] or "").strip()
    cfg["pegasus_host"] = LOOPBACK  # bind exclusivo em loopback, independente do .env
    try:
        cfg["pegasus_port"] = int(str(raw["pegasus_port"]).strip())
    except ValueError:
        cfg["pegasus_port"] = 4790
    cfg["auto_send_voice"] = _as_bool(raw["auto_send_voice"])
    if cfg["opencode_default_agent"] not in AGENT_IDS:
        cfg["opencode_default_agent"] = "gerente"
    return cfg


def mask_key(key: str) -> str:
    key = (key or "").strip()
    return ("gsk_••••" + key[-4:]) if key else ""


def save_config(updates: dict) -> dict:
    """Atualiza somente os campos enviados no .env (escrita atômica). Retorna load_config()."""
    with _lock:
        current = _read_env()
        merged = dict(DEFAULTS)
        merged.update(current)
        changed = False
        for key, value in (updates or {}).items():
            key = str(key).lower()
            if key not in DEFAULTS or value is None:
                continue
            if key == "groq_api_key":
                value = str(value).strip()
                if not value or "•" in value or value == mask_key(merged.get("groq_api_key", "")):
                    continue
                if not re.fullmatch(r"[A-Za-z0-9_\-]{10,200}", value):
                    raise ValueError("Chave Groq em formato inválido.")
            elif key == "groq_chat_model":
                value = str(value).strip()
                if value not in AVAILABLE_MODELS:
                    raise ValueError("Modelo não suportado.")
            elif key == "opencode_default_agent":
                if value not in AGENT_IDS:
                    raise ValueError("Agente inválido.")
            elif key == "auto_send_voice":
                value = "true" if _as_bool(value) else "false"
            elif key == "pegasus_host":
                continue
            else:
                value = str(value).strip()
                if not value:
                    continue
            merged[key] = value
            changed = True
        if changed:
            _write_env(merged)
    return load_config()


def redact(text) -> str:
    """Remove qualquer chave Groq de um texto (logs e mensagens de erro)."""
    s = str(text)
    key = (_read_env().get("groq_api_key") or "").strip()
    if len(key) >= 8:
        s = s.replace(key, "gsk_••••")
    return _SECRET_RE.sub("gsk_••••", s)


# ------------------------------------------------------------ Inicialização com o Windows

def startup_shortcut_path() -> Path:
    return _APPDATA / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "Pegasus.lnk"


def is_startup_enabled() -> bool:
    return IS_WINDOWS and startup_shortcut_path().exists()


def _ps_quote(value: str) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def set_startup_enabled(enabled: bool) -> bool:
    """Cria/remove Pegasus.lnk na pasta Startup via PowerShell oculto. Retorna o estado final."""
    if not IS_WINDOWS:
        raise RuntimeError("Iniciar com o Windows só está disponível no Windows.")
    lnk = startup_shortcut_path()
    if not enabled:
        try:
            lnk.unlink()
        except FileNotFoundError:
            pass
        return is_startup_enabled()
    script = SCRIPTS_DIR / "install_shortcuts.ps1"
    if script.exists():
        cmd = ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
               "-WindowStyle", "Hidden", "-File", str(script), "-EnableStartup"]
    else:
        vbs = SCRIPTS_DIR / "launch_pegasus.vbs"
        lnk.parent.mkdir(parents=True, exist_ok=True)
        ps = (
            "$s=(New-Object -ComObject WScript.Shell).CreateShortcut(" + _ps_quote(str(lnk)) + ");"
            "$s.TargetPath=" + _ps_quote(str(Path(os.environ.get("WINDIR", r"C:\Windows")) / "System32" / "wscript.exe")) + ";"
            "$s.Arguments=" + _ps_quote('//nologo "' + str(vbs) + '" --daemon-only') + ";"
            "$s.WorkingDirectory=" + _ps_quote(str(ROOT_DIR)) + ";"
            "$s.Description='Pegasus';$s.Save()"
        )
        cmd = ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
               "-WindowStyle", "Hidden", "-Command", ps]
    result = subprocess.run(cmd, cwd=str(ROOT_DIR), capture_output=True, text=True, encoding="utf-8",
                            errors="replace", timeout=30, creationflags=CREATE_NO_WINDOW)
    if not is_startup_enabled():
        raise RuntimeError("Não foi possível criar o atalho de inicialização. " + redact(result.stderr or result.stdout)[-300:])
    return True


# ------------------------------------------------------------ Visão pública (GET /api/config)

def public_config(cfg=None) -> dict:
    cfg = cfg or load_config()
    return {
        "ok": True,
        "groq_key_configured": bool(cfg["groq_api_key"]),
        "groq_key_masked": mask_key(cfg["groq_api_key"]),
        "groq_chat_model": cfg["groq_chat_model"],
        "groq_fallback_model": cfg["groq_fallback_model"],
        "groq_whisper_model": cfg["groq_whisper_model"],
        "available_models": list(AVAILABLE_MODELS),
        "vault_path": cfg["obsidian_vault_path"],
        "opencode_default_agent": cfg["opencode_default_agent"],
        "opencode_workdir": cfg["opencode_workdir"],
        "auto_send_voice": cfg["auto_send_voice"],
        "startup_enabled": is_startup_enabled(),
    }
