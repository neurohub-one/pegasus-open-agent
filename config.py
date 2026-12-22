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
ENV_PATH = Path(os.environ.get("PEGASUS_ENV_PATH") or (ROOT_DIR / ".env"))
# Pasta antiga dos dados (dentro do app). Só é lida para migrar para DATA_DIR.
LEGACY_DATA_DIR = ROOT_DIR / "data"
ENV_EXAMPLE_PATH = ROOT_DIR / ".env.example"

APP_NAME = "Pegasus"
LOOPBACK = "127.0.0.1"
IS_WINDOWS = os.name == "nt"
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if IS_WINDOWS else 0

AVAILABLE_MODELS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"]  # console.groq.com, dez/2026
CHAT_PROVIDERS = ["auto", "claude", "gemini", "groq", "nvidia", "local", "opencode"]
MODELOS_RESERVA = ["todos", "privados"]
BIBLIOTECA_VETORES = ["local", "desligado"]  # "nuvem" (serviço de embeddings) fica para depois
CONFERENTE_MODOS = ["auto", "sempre", "desligado"]
PESQUISA_MODOS = ["auto", "desligado"]
LEITORES = ["auto", "crawl4ai", "simples"]
PESQUISA_RESERVAS = ["ddgs", "desligado"]
MAOS_MODOS = ["auto", "desligado"]
# Fase 3: quando o OpenCode roda com --auto (aprova sozinho o que o opencode.json não nega). "pasta" = só na pasta de
# trabalho do OpenCode ou numa pasta de MAOS_PASTAS (nunca no Vault); "sempre" = como antes; "nunca" = sem --auto.
OPENCODE_AUTO_MODOS = ["pasta", "sempre", "nunca"]
# Chaves de API: nunca aparecem em resposta, log, nota ou commit (só mascaradas).
# Fase 3: o Notion saiu (o cofre do Obsidian é a única fonte); NOTION_* que sobrar num .env antigo é ignorado.
SECRET_KEYS = ("groq_api_key", "anthropic_api_key", "gemini_api_key", "nvidia_api_key")
KEY_PREFIX = {"groq_api_key": "gsk_", "anthropic_api_key": "sk-ant-", "gemini_api_key": "AIza",
              "nvidia_api_key": "nvapi-"}
AGENT_IDS = ["gerente", "estrategista", "copy", "pesquisador", "dev", "revisor"]
# Fase 2: o agente "video" foi fundido ao "copy" (roteiro é texto; não havia ferramenta de mídia). Pedido antigo
# com "video" vai para o "copy" (docs/MAOS.md e agentes/opencode/README.md).
AGENT_ALIASES = {"video": "copy"}

_HOME = Path.home()
_APPDATA = Path(os.environ.get("APPDATA") or (_HOME / "AppData" / "Roaming"))

DEFAULTS = {
    "groq_api_key": "",
    "groq_chat_model": "openai/gpt-oss-120b",
    "groq_fallback_model": "qwen/qwen3.8-27b",
    "groq_whisper_model": "whisper-large-v3-turbo",
    # Fase 1: provedores fortes. O Claude é opcional (sem chave, fica desligado).
    "anthropic_api_key": "",
    "gemini_api_key": "",
    "chat_provedor": "auto",
    "claude_modelo_orquestrador": "claude-opus-5-5",
    "claude_modelo_especialista": "claude-sonnet-5-5",
    "claude_modelo_rapido": "claude-haiku-5-5",
    "gemini_modelo": "gemini-3.8-flash",
    # Decisão em aberto (docs/PRIVACIDADE.md): o Groq recebe a conversa se o modelo forte cair?
    "groq_reserva_conversa": "false",
    # Cérebro (providers/__init__.py): "todos" = se um modelo falhar, a conversa segue em qualquer outro que
    # estiver ligado (Groq, NVIDIA, OpenCode inclusive); "privados" = só Claude, Gemini ou modelo local.
    "modelos_reserva": "todos",
    "groq_tpm": "8000",  # limite de tokens por minuto da conta Groq (grátis: 8 mil); o Pegasus corta o contexto para caber
    # NVIDIA (build.nvidia.com): chave nvapi-..., modelo no formato da NVIDIA. Pedido do Lucas (22/12/2026):
    # Nemotron 3.5 Super (com visão) na frente e o Kimi K3.1 Pro de reserva, os dois na mesma chave.
    "nvidia_api_key": "",
    "nvidia_modelo": "nvidia/nemotron-3.5-super-vl-120b-a12b",
    "nvidia_modelo_reserva": "moonshotai/kimi-k3.1-pro",  # "desligado" = sem segundo modelo
    # Modelo local (Ollama, LM Studio, NIM local): vazio = o Pegasus procura sozinho; "desligado" = não procura.
    "local_ia_url": "",
    "local_ia_modelo": "",
    # OpenCode como último recurso da conversa (só texto): vazio = o modelo padrão do OpenCode.
    "opencode_modelo": "",
    # Busca por significado nas notas (índice local; o modelo é baixado uma vez para a pasta de dados).
    "busca_semantica": "true",
    # Custo: limite mensal em dólar (0 = sem limite) e preço do Gemini se usar a camada paga.
    "limite_mensal_usd": "10",
    "gemini_preco_entrada_usd": "0",
    "gemini_preco_saida_usd": "0",
    # Cota por provedor (cota.py): chamadas por minuto, chamadas por dia (24 h) e tokens por dia.
    # 0 = sem limite. Passou do limite, o provedor sai da cadeia e a conversa segue no próximo.
    "cota_claude_por_minuto": "0",
    "cota_claude_por_dia": "0",
    "cota_claude_tokens_dia": "0",
    "cota_gemini_por_minuto": "10",
    "cota_gemini_por_dia": "250",
    "cota_gemini_tokens_dia": "0",
    "cota_groq_por_minuto": "30",
    "cota_groq_por_dia": "1000",
    "cota_groq_tokens_dia": "0",
    # Conferente (controle de alucinação): auto, sempre ou desligado.
    "conferente": "auto",
    # Fase 2: pesquisa na web (Hyper Research). Sem SEARXNG_URL respondendo, a ferramenta fica de fora.
    "pesquisa": "auto",
    "searxng_url": "http://127.0.0.1:8888",
    "searxng_buscadores": "google,bing,duckduckgo,brave,startpage,mojeek",
    "pesquisa_buscas_por_minuto": "15",
    "pesquisa_cache_horas": "24",
    "pesquisa_paginas_por_consulta": "3",
    "pesquisa_leitor": "auto",
    # Sem o SearXNG, a pesquisa usa a busca reserva (ddgs, sem Docker e sem chave). "desligado" = só SearXNG.
    "pesquisa_reserva": "ddgs",
    # Pergunta sobre algo atual (preço, notícia, "quem é", "hoje"): o Pegasus faz a pesquisa leve ANTES do
    # modelo e entrega os trechos junto da mensagem, em vez de esperar o modelo decidir pesquisar. "desligado" volta
    # ao jeito antigo (só a dica do roteador).
    "pesquisa_antecipada": "ligado",
    "embeddings_modelo": "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
    # Biblioteca: busca pelo sentido nos livros enviados. "local" = vetores gerados neste computador com o modelo
    # acima (o texto do livro não sai do PC); "desligado" = só a busca por palavra. Um serviço na nuvem vem depois.
    "biblioteca_vetores": "local",
    # Fase 1: limite de uma rodada de "Ler livro" (chamadas ao modelo e minutos). Chegou no limite, a leitura para
    # e guarda o que já leu; clicar em Ler livro continua de onde parou. 0 = sem limite. E quantos livros por vez.
    "ler_livro_max_chamadas": "400",
    "ler_livro_max_minutos": "120",
    "ler_livro_simultaneos": "1",
    # Fase 2: limite dos insights de cada fonte da biblioteca (chamadas e minutos; 0 = sem limite) e teto de
    # chamadas ao modelo por pesquisa (0 = o padrão de cada modo: 40 na rápida, 150 na profunda).
    "insights_max_chamadas": "4",
    "insights_max_minutos": "10",
    "pesquisa_max_chamadas": "0",
    "pegasus_host": LOOPBACK,
    "pegasus_port": "4790",
    "obsidian_vault_path": str(_HOME / "Documents" / "Pegasus-Vault"),
    "opencode_cli_path": str(_APPDATA / "ai.opencode.desktop" / "cli" / "2.5.1-x64" / "opencode-cli.exe"),
    "opencode_db_path": str(_HOME / ".local" / "share" / "opencode" / "opencode.db"),
    "opencode_agents_dir": str(_HOME / ".config" / "opencode" / "agents"),
    "opencode_default_agent": "gerente",
    "opencode_auto": "pasta",
    "opencode_workdir": str(_HOME / ".gemini" / "antigravity" / "scratch"),
    "auto_send_voice": "false",
    # Fase 4: mãos no computador. A IA só enxerga as pastas listadas em MAOS_PASTAS (separadas por ;).
    # Vazio = ferramentas de arquivos e terminal desligadas. Ler é livre dentro delas; escrever, mover
    # e rodar comando sempre pedem aprovação, um por um.
    "maos": "auto",
    "maos_pastas": "",
    "maos_tempo_limite": "120",
    # Fase 6: terminal por conversa e por projeto (docs/TERMINAL_POR_CONVERSA.md).
    "terminal_max_sessoes": "6",
    "terminal_ocioso_min": "60",  # minutos sem nenhuma janela conectada até o shell fechar sozinho
    "terminal_buffer_kb": "256",  # histórico que volta ao reconectar
    "terminal_shell": "powershell",  # powershell ou gitbash (Git Bash do Git para Windows)
    "claude_code_caminho": "",  # vazio = procurar o `claude` no PATH
    # Fase 7: diário de sinais do espelho (perfil.py). Local, fora do OneDrive; desligado até a pessoa ligar.
    "perfil_ativo": "false",
    # Fase 8: voz (voz.py). auto = Kokoro local quando o modelo estiver baixado, senão a voz do navegador.
    "voz_motor": "auto",
    "voz_kokoro": "pf_dora",
    "voz_velocidade": "1.0",
    # Fase 8: Pegasus no celular pelo `tailscale serve` (celular.py, docs/CELULAR.md). Desligado por padrão.
    # A senha não fica aqui: só o hash, em PEGASUS_DATA_DIR/celular.json.
    "celular_ativo": "false",
    "celular_endereco": "",
}
KEYS = list(DEFAULTS.keys())
VOZ_MOTORES = ("auto", "kokoro", "navegador")
TERMINAL_SHELLS = ("powershell", "gitbash")
VOZES_KOKORO = ("pf_dora", "pm_alex", "pm_santa")

_lock = threading.RLock()
_SECRET_RES = (
    (re.compile(r"gsk_[A-Za-z0-9]{6,}"), "gsk_••••"),
    (re.compile(r"sk-ant-[A-Za-z0-9_\-]{6,}"), "sk-ant-••••"),
    (re.compile(r"AIza[0-9A-Za-z_\-]{20,}"), "AIza••••"),
)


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


# ------------------------------------------------------------ Pasta de dados (PEGASUS_DATA_DIR)

def default_data_dir(environ=None, windows=None) -> Path:
    """Padrão fora do OneDrive: %LOCALAPPDATA%\\Pegasus no Windows, ~/.local/share/pegasus nos outros."""
    environ = os.environ if environ is None else environ
    windows = IS_WINDOWS if windows is None else windows
    if windows:
        base = environ.get("LOCALAPPDATA") or str(_HOME / "AppData" / "Local")
        return Path(base) / APP_NAME
    base = environ.get("XDG_DATA_HOME") or str(_HOME / ".local" / "share")
    return Path(base) / APP_NAME.lower()


def _expand_path(value: str) -> Path:
    return Path(os.path.expanduser(os.path.expandvars(value.strip())))


def resolve_data_dir(environ=None, env_file_values=None, windows=None) -> Path:
    """Ordem: variável de ambiente PEGASUS_DATA_DIR > PEGASUS_DATA_DIR no .env > padrão."""
    environ = os.environ if environ is None else environ
    from_env = (environ.get("PEGASUS_DATA_DIR") or "").strip()
    if from_env:
        return _expand_path(from_env)
    values = _read_env() if env_file_values is None else env_file_values
    from_file = (values.get("pegasus_data_dir") or "").strip()
    if from_file:
        return _expand_path(from_file)
    return default_data_dir(environ, windows)


def is_cloud_synced(path) -> bool:
    """True se o caminho parece estar numa pasta sincronizada (OneDrive, Dropbox, Google Drive, iCloud)."""
    s = str(path).lower().replace("\\", "/")
    return any(m in s for m in ("onedrive", "dropbox", "google drive", "googledrive", "icloud"))


DATA_DIR = resolve_data_dir()

# Arquivos de dados conhecidos (banco SQLite e seus arquivos auxiliares).
DB_FILENAME = "pegasus.db"


def migrate_legacy_data(legacy_dir=None, data_dir=None) -> bool:
    """Copia o banco da pasta antiga (app/data) para DATA_DIR uma única vez.

    Usa a API de backup do SQLite (cópia consistente). Não apaga nada da pasta antiga.
    Retorna True se copiou.
    """
    import sqlite3

    legacy_dir = Path(legacy_dir or LEGACY_DATA_DIR)
    data_dir = Path(data_dir or DATA_DIR)
    src = legacy_dir / DB_FILENAME
    dst = data_dir / DB_FILENAME
    try:
        if legacy_dir.resolve() == data_dir.resolve() or not src.is_file() or dst.exists():
            return False
    except OSError:
        return False
    data_dir.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".migrando")
    src_conn = sqlite3.connect(f"file:{src.as_posix()}?mode=ro", uri=True, timeout=10.0)
    try:
        dst_conn = sqlite3.connect(str(tmp))
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
    finally:
        src_conn.close()
    os.replace(tmp, dst)
    try:
        (legacy_dir / "LEIA-ME-DADOS-MOVIDOS.txt").write_text(
            "O Pegasus agora guarda o banco de conversas em PEGASUS_DATA_DIR (fora do OneDrive).\n"
            "Esta pasta foi copiada para lá e não é mais usada. Depois de conferir que está tudo certo,\n"
            "você pode apagá-la.\n", encoding="utf-8")
    except OSError:
        pass
    return True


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
                    # Caminhos de exemplo (SEU_USUARIO) não valem para ninguém: fica o padrão do Pegasus.
                    if v and k not in SECRET_KEYS and "SEU_USUARIO" not in v.upper():
                        values[k] = v
        except (OSError, UnicodeDecodeError):
            pass
        for k in SECRET_KEYS:
            values[k] = ""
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
        env = _read_env()
        for k, v in env.items():
            if v != "" or k in SECRET_KEYS:
                raw[k] = v
        if not (raw.get("gemini_api_key") or "").strip() and env.get("google_api_key"):
            raw["gemini_api_key"] = env["google_api_key"]  # nome alternativo usado pelo Google
    cfg = {k: raw[k] for k in KEYS}
    for k in SECRET_KEYS:
        cfg[k] = (cfg[k] or "").strip()
    if cfg["chat_provedor"] not in CHAT_PROVIDERS:
        cfg["chat_provedor"] = "auto"
    if cfg["conferente"] not in CONFERENTE_MODOS:
        cfg["conferente"] = "auto"
    if cfg["pesquisa"] not in PESQUISA_MODOS:
        cfg["pesquisa"] = "auto"
    if cfg["pesquisa_reserva"] not in PESQUISA_RESERVAS:
        cfg["pesquisa_reserva"] = "ddgs"
    if cfg["pesquisa_antecipada"] not in ("ligado", "desligado"):
        cfg["pesquisa_antecipada"] = "ligado"
    if cfg["pesquisa_leitor"] not in LEITORES:
        cfg["pesquisa_leitor"] = "auto"
    for k, padrao, minimo, maximo in (("pesquisa_buscas_por_minuto", 15, 1, 120),
                                      ("pesquisa_cache_horas", 24, 0, 24 * 30),
                                      ("pesquisa_paginas_por_consulta", 3, 1, 8),
                                      ("terminal_max_sessoes", 6, 1, 20),
                                      ("terminal_ocioso_min", 60, 1, 24 * 60),
                                      ("terminal_buffer_kb", 256, 16, 4096),
                                      ("ler_livro_max_chamadas", 400, 0, 100000),
                                      ("ler_livro_max_minutos", 120, 0, 24 * 60),
                                      ("ler_livro_simultaneos", 1, 1, 4),
                                      ("insights_max_chamadas", 4, 0, 100),
                                      ("insights_max_minutos", 10, 0, 24 * 60),
                                      ("pesquisa_max_chamadas", 0, 0, 2000)):
        try:
            cfg[k] = min(max(int(str(raw[k]).strip()), minimo), maximo)
        except ValueError:
            cfg[k] = padrao
    # Fase 6: o leitor da pesquisa usa o navegador como reserva só com NAVEGADOR=ligado. Fica fora de DEFAULTS de
    # propósito: a tela (save_config) não liga o navegador; só o .env ou a variável de ambiente, como no executor.
    bruto_nav = os.environ["NAVEGADOR"] if "NAVEGADOR" in os.environ else env.get("navegador", "")
    cfg["navegador"] = "ligado" if str(bruto_nav or "").strip().lower() == "ligado" else "desligado"
    cfg["groq_reserva_conversa"] = _as_bool(raw["groq_reserva_conversa"])
    if cfg["modelos_reserva"] not in MODELOS_RESERVA:
        cfg["modelos_reserva"] = "todos"
    cfg["busca_semantica"] = _as_bool(raw["busca_semantica"])
    cfg["biblioteca_vetores"] = str(cfg.get("biblioteca_vetores") or "").strip().lower()
    if cfg["biblioteca_vetores"] not in BIBLIOTECA_VETORES:
        cfg["biblioteca_vetores"] = "local"
    cfg["perfil_ativo"] = _as_bool(raw["perfil_ativo"])
    if cfg.get("terminal_shell") not in TERMINAL_SHELLS:
        cfg["terminal_shell"] = "powershell"
    if cfg["voz_motor"] not in VOZ_MOTORES:
        cfg["voz_motor"] = "auto"
    if cfg["voz_kokoro"] not in VOZES_KOKORO:
        cfg["voz_kokoro"] = "pf_dora"
    try:
        cfg["voz_velocidade"] = min(max(float(str(raw["voz_velocidade"]).replace(",", ".")), 0.5), 2.0)
    except ValueError:
        cfg["voz_velocidade"] = 1.0
    cfg["celular_ativo"] = _as_bool(raw["celular_ativo"])
    cfg["pegasus_host"] = LOOPBACK  # bind exclusivo em loopback, independente do .env
    try:
        cfg["pegasus_port"] = int(str(raw["pegasus_port"]).strip())
    except ValueError:
        cfg["pegasus_port"] = 4790
    cfg["auto_send_voice"] = _as_bool(raw["auto_send_voice"])
    if cfg["maos"] not in MAOS_MODOS:
        cfg["maos"] = "auto"
    try:
        cfg["maos_tempo_limite"] = min(max(int(str(raw["maos_tempo_limite"]).strip()), 5), 1800)
    except ValueError:
        cfg["maos_tempo_limite"] = 120
    cfg["opencode_default_agent"] = AGENT_ALIASES.get(cfg["opencode_default_agent"], cfg["opencode_default_agent"])
    if cfg["opencode_default_agent"] not in AGENT_IDS:
        cfg["opencode_default_agent"] = "gerente"
    if cfg["opencode_auto"] not in OPENCODE_AUTO_MODOS:
        cfg["opencode_auto"] = "pasta"
    return cfg


def mask_key(key: str, name: str = "groq_api_key") -> str:
    key = (key or "").strip()
    return (KEY_PREFIX.get(name, "") + "••••" + key[-4:]) if key else ""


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
            if key in SECRET_KEYS:
                value = str(value).strip()
                if not value or "•" in value or value == mask_key(merged.get(key, ""), key):
                    continue
                if not re.fullmatch(r"[A-Za-z0-9_\-]{10,300}", value):
                    nome = {"groq_api_key": "Groq", "anthropic_api_key": "do Claude", "nvidia_api_key": "da NVIDIA",
                            "gemini_api_key": "do Gemini"}[key]
                    raise ValueError(f"Chave {nome} em formato inválido.")
            elif key == "chat_provedor":
                value = str(value).strip()
                if value not in CHAT_PROVIDERS:
                    raise ValueError("Provedor de IA inválido.")
            elif key == "modelos_reserva":
                value = str(value).strip()
                if value not in MODELOS_RESERVA:
                    raise ValueError("Opção de reserva inválida.")
            elif key in ("nvidia_modelo", "nvidia_modelo_reserva", "local_ia_modelo", "opencode_modelo"):
                value = str(value or "").strip()
                if value and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/\-]{0,149}", value):
                    raise ValueError("Nome de modelo inválido.")
                merged[key] = value  # vazio = padrão
                changed = True
                continue
            elif key == "local_ia_url":
                value = str(value or "").strip().rstrip("/")
                if value and value != "desligado" and not re.fullmatch(r"https?://(127\.0\.0\.1|localhost|\[::1\])(:\d+)?(/[^\s]*)?", value):
                    raise ValueError("O modelo local precisa de um endereço deste PC (ex.: http://127.0.0.1:11434/v1).")
                merged[key] = value
                changed = True
                continue
            elif key == "pesquisa_reserva":
                value = str(value).strip()
                if value not in PESQUISA_RESERVAS:
                    raise ValueError("Opção de busca reserva inválida.")
            elif key in ("pesquisa", "pesquisa_leitor"):
                value = str(value).strip()
                if value not in (PESQUISA_MODOS if key == "pesquisa" else LEITORES):
                    raise ValueError("Opção de pesquisa inválida.")
            elif key == "searxng_url":
                value = str(value).strip().rstrip("/")
                if not re.fullmatch(r"https?://[^\s/]+(/[^\s]*)?", value):
                    raise ValueError("Endereço do SearXNG inválido (ex.: http://127.0.0.1:8888).")
            elif key == "conferente":
                value = str(value).strip()
                if value not in CONFERENTE_MODOS:
                    raise ValueError("Modo do conferente inválido.")
            elif key == "limite_mensal_usd":
                try:
                    num = float(str(value).replace(",", "."))
                except ValueError:
                    raise ValueError("Limite mensal inválido.")
                if num < 0 or num > 10000:
                    raise ValueError("Limite mensal deve ficar entre 0 e 10.000 dólares.")
                value = f"{num:g}"
            elif key.startswith("cota_") or key == "groq_tpm":
                try:
                    num = int(str(value).strip() or "0")
                except ValueError:
                    raise ValueError("Limite de cota inválido (use um número inteiro; 0 = sem limite).")
                if num < 0 or num > 1_000_000_000:
                    raise ValueError("Limite de cota fora do intervalo.")
                value = str(num)
            elif key == "terminal_shell":
                value = str(value).strip().lower()
                if value not in TERMINAL_SHELLS:
                    raise ValueError("Terminal inválido (use powershell ou gitbash).")
            elif key == "voz_motor":
                value = str(value).strip()
                if value not in VOZ_MOTORES:
                    raise ValueError("Motor de voz inválido.")
            elif key == "voz_kokoro":
                value = str(value).strip()
                if value not in VOZES_KOKORO:
                    raise ValueError("Voz inválida.")
            elif key == "voz_velocidade":
                try:
                    num = float(str(value).replace(",", "."))
                except ValueError:
                    raise ValueError("Velocidade da voz inválida.")
                if not 0.5 <= num <= 2.0:
                    raise ValueError("A velocidade da voz vai de 0,5 a 2.")
                value = f"{num:g}"
            elif key in ("groq_reserva_conversa", "busca_semantica", "perfil_ativo", "celular_ativo"):
                value = "true" if _as_bool(value) else "false"
            elif key == "groq_chat_model":
                value = str(value).strip()
                if value not in AVAILABLE_MODELS:
                    raise ValueError("Modelo não suportado.")
            elif key == "opencode_default_agent":
                value = AGENT_ALIASES.get(value, value)
                if value not in AGENT_IDS:
                    raise ValueError("Agente inválido.")
            elif key == "opencode_auto":
                value = str(value).strip()
                if value not in OPENCODE_AUTO_MODOS:
                    raise ValueError("OPENCODE_AUTO inválido (use pasta, sempre ou nunca).")
            elif key == "auto_send_voice":
                value = "true" if _as_bool(value) else "false"
            elif key == "maos":
                value = str(value).strip()
                if value not in MAOS_MODOS:
                    raise ValueError("Modo das mãos no computador inválido.")
            elif key == "maos_pastas":
                value = str(value).replace("\r", "").replace("\n", ";").strip().strip(";")
                if len(value) > 4000:
                    raise ValueError("Lista de pastas longa demais.")
                # Vazio é válido aqui: desliga as ferramentas de arquivos e terminal.
                merged[key] = value
                changed = True
                continue
            elif key == "celular_endereco":
                import celular
                merged[key] = celular.validar_endereco(value)  # vazio desliga
                changed = True
                continue
            elif key == "maos_tempo_limite":
                try:
                    num = int(str(value).strip())
                except ValueError:
                    raise ValueError("Tempo limite inválido.")
                if num < 5 or num > 1800:
                    raise ValueError("Tempo limite deve ficar entre 5 e 1800 segundos.")
                value = str(num)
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
    """Remove qualquer chave de API (Groq, Claude, Gemini) de um texto (logs e mensagens de erro)."""
    s = str(text)
    env = _read_env()
    for name in SECRET_KEYS + ("google_api_key",):
        key = (env.get(name) or "").strip()
        if len(key) >= 8:
            s = s.replace(key, KEY_PREFIX.get(name, "") + "••••")
    for rx, repl in _SECRET_RES:
        s = rx.sub(repl, s)
    return s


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

def _ai_status(cfg: dict) -> dict:
    import providers  # import tardio: providers depende de config
    return providers.status(cfg)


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
        "claude_key_configured": bool(cfg["anthropic_api_key"]),
        "claude_key_masked": mask_key(cfg["anthropic_api_key"], "anthropic_api_key"),
        "gemini_key_configured": bool(cfg["gemini_api_key"]),
        "gemini_key_masked": mask_key(cfg["gemini_api_key"], "gemini_api_key"),
        "chat_provedor": cfg["chat_provedor"],
        "chat_providers": list(CHAT_PROVIDERS),
        "claude_modelos": {"orquestrador": cfg["claude_modelo_orquestrador"],
                           "especialista": cfg["claude_modelo_especialista"],
                           "rapido": cfg["claude_modelo_rapido"]},
        "gemini_modelo": cfg["gemini_modelo"],
        "groq_reserva_conversa": cfg["groq_reserva_conversa"],
        "modelos_reserva": cfg["modelos_reserva"],
        "nvidia_key_configured": bool(cfg["nvidia_api_key"]),
        "nvidia_key_masked": mask_key(cfg["nvidia_api_key"], "nvidia_api_key"),
        "nvidia_modelo": cfg["nvidia_modelo"],
        "nvidia_modelo_reserva": cfg["nvidia_modelo_reserva"],
        "local_ia_url": cfg["local_ia_url"],
        "local_ia_modelo": cfg["local_ia_modelo"],
        "opencode_modelo": cfg["opencode_modelo"],
        "ai": _ai_status(cfg),
        "limite_mensal_usd": cfg["limite_mensal_usd"],
        "cotas": {p: {c: cfg[f"cota_{p}_{c}"] for c in ("por_minuto", "por_dia", "tokens_dia")}
                  for p in ("claude", "gemini", "groq")},
        "conferente": cfg["conferente"],
        "conferente_modos": list(CONFERENTE_MODOS),
        "pesquisa": cfg["pesquisa"],
        "searxng_url": cfg["searxng_url"],
        "pesquisa_reserva": cfg["pesquisa_reserva"],
        "vault_path": cfg["obsidian_vault_path"],
        "opencode_default_agent": cfg["opencode_default_agent"],
        "opencode_workdir": cfg["opencode_workdir"],
        "opencode_auto": cfg["opencode_auto"],
        "auto_send_voice": cfg["auto_send_voice"],
        "perfil_ativo": cfg["perfil_ativo"],
        "voz_motor": cfg["voz_motor"],
        "terminal_shell": cfg["terminal_shell"],
        "voz_kokoro": cfg["voz_kokoro"],
        "voz_velocidade": cfg["voz_velocidade"],
        "celular_ativo": cfg["celular_ativo"],
        "celular_endereco": cfg["celular_endereco"],
        "maos": cfg["maos"],
        "maos_pastas": cfg["maos_pastas"],
        "maos_tempo_limite": cfg["maos_tempo_limite"],
        "startup_enabled": is_startup_enabled(),
        "data_dir": str(DATA_DIR),
        "data_dir_cloud_synced": is_cloud_synced(DATA_DIR),
    }
