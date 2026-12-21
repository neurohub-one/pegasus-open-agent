"""Terminal real dentro do app (Fase 4, PR 2).

No Windows, abre o PowerShell de verdade por um pseudo-terminal (pywinpty); nos outros sistemas, usa o `pty`
da biblioteca padrão com o bash (só para desenvolvimento e testes). O que a PESSOA digita roda direto: é o mesmo
terminal dela, com acesso ao computador inteiro. Por isso o servidor só abre o terminal para a própria janela do
Pegasus (checagem de Host e Origin na rota) e só quando há pastas permitidas, começando numa delas.

Os comandos que a IA quer rodar NÃO passam por aqui: eles continuam sendo pedidos com aprovação
(`maos/terminal.py`).
"""
from __future__ import annotations

import codecs
import os
import shutil
import threading
from pathlib import Path

import config
from maos.terminal import _VARIAVEIS_SECRETAS

MAX_SESSOES = 6  # padrão de TERMINAL_MAX_SESSOES (Fase 6); quem abre passa o limite da configuração
_sessoes = 0
_lock = threading.Lock()

# Fase 6 (docs/TERMINAL_POR_CONVERSA.md, S3): além das chaves do Pegasus, saem as variáveis que fariam o Claude
# Code usar chave de API ou nuvem em vez do login da assinatura (claude.ai).
VARIAVEIS_DESVIO = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "CLAUDE_CODE_USE_BEDROCK",
                    "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY")


def total() -> int:
    """Terminais abertos agora (de conversa, de projeto e avulsos)."""
    with _lock:
        return _sessoes


class TerminalIndisponivel(Exception):
    pass


def _ambiente() -> dict:
    fora = {*_VARIAVEIS_SECRETAS, *VARIAVEIS_DESVIO}
    env = {k: v for k, v in os.environ.items() if k.upper() not in fora}
    env.setdefault("TERM", "xterm-256color")
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def git_bash() -> str | None:
    """Caminho do bash.exe do Git para Windows (não o bash do WSL, que fica em System32)."""
    candidatos = []
    git = shutil.which("git.exe") or shutil.which("git")
    if git:
        raiz = Path(git).resolve().parent.parent  # ...\Git\cmd\git.exe -> ...\Git
        candidatos.append(raiz / "bin" / "bash.exe")
    for var in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)", "LOCALAPPDATA"):
        base = os.environ.get(var)
        if base:
            candidatos += [Path(base) / "Git" / "bin" / "bash.exe", Path(base) / "Programs" / "Git" / "bin" / "bash.exe"]
    return next((str(c) for c in candidatos if c.is_file()), None)


class Sessao:
    """Um shell em andamento. `ler()` bloqueia (chame fora do loop de eventos) e devolve texto ou None no fim."""

    def __init__(self, cwd: str, linhas: int = 24, colunas: int = 80, limite: int | None = None,
                 shell: str | None = None):
        global _sessoes
        limite = limite or MAX_SESSOES
        with _lock:
            if _sessoes >= limite:
                raise TerminalIndisponivel(f"Já existem {limite} terminais abertos. Feche um antes de abrir outro.")
            _sessoes += 1
        self._fechado = False
        self._decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        try:
            if config.IS_WINDOWS:
                self._abrir_windows(cwd, linhas, colunas, shell)
            else:
                self._abrir_posix(cwd, linhas, colunas)
        except BaseException:
            self._liberar()
            raise

    # -- Windows (pywinpty)
    def _abrir_windows(self, cwd, linhas, colunas, shell_escolhido=None):
        try:
            from winpty import PtyProcess
        except ImportError:
            raise TerminalIndisponivel("O pacote pywinpty não está instalado. Rode `uv sync` e abra o Pegasus de novo.")
        if shell_escolhido == "gitbash":
            bash = git_bash()
            if not bash:
                raise TerminalIndisponivel("Não achei o Git Bash. Instale o Git para Windows ou volte para o PowerShell.")
            comando = [bash, "--login", "-i"]
        else:
            comando = [shutil.which("pwsh.exe") or shutil.which("powershell.exe") or "powershell.exe", "-NoLogo"]
        self._win = PtyProcess.spawn(comando, cwd=cwd, env=_ambiente(), dimensions=(linhas, colunas))
        self.posix = False

    # -- outros sistemas (pty)
    def _abrir_posix(self, cwd, linhas, colunas):
        import fcntl  # noqa: F401  (só existe fora do Windows)
        import pty
        import subprocess
        import termios  # noqa: F401
        self.posix = True
        mestre, escravo = pty.openpty()
        self._mestre = mestre
        shell = shutil.which("bash") or "/bin/sh"
        self._proc = subprocess.Popen([shell, "--norc", "--noprofile", "-i"], cwd=cwd, env=_ambiente(), stdin=escravo,
                                      stdout=escravo, stderr=escravo, start_new_session=True, close_fds=True)
        os.close(escravo)
        self.redimensionar(linhas, colunas)

    def redimensionar(self, linhas: int, colunas: int) -> None:
        linhas, colunas = max(2, min(int(linhas), 500)), max(2, min(int(colunas), 1000))
        if self._fechado:
            return
        if self.posix:
            import fcntl
            import struct
            import termios
            fcntl.ioctl(self._mestre, termios.TIOCSWINSZ, struct.pack("HHHH", linhas, colunas, 0, 0))
        else:
            self._win.setwinsize(linhas, colunas)

    def escrever(self, texto: str) -> None:
        if self._fechado or not texto:
            return
        try:
            if self.posix:
                os.write(self._mestre, texto.encode("utf-8"))
            else:
                self._win.write(texto)
        except (OSError, EOFError):
            pass

    def ler(self):
        """Próximo pedaço de saída (str), ou None quando o shell terminou."""
        while not self._fechado:
            try:
                if self.posix:
                    dados = os.read(self._mestre, 65536)
                    if not dados:
                        return None
                    texto = self._decoder.decode(dados)
                else:
                    texto = self._win.read(65536)
            except (OSError, EOFError):
                return None
            if texto:
                return texto
        return None

    def viva(self) -> bool:
        if self._fechado:
            return False
        return self._proc.poll() is None if self.posix else self._win.isalive()

    def fechar(self) -> None:
        if self._fechado:
            return
        self._fechado = True
        try:
            if self.posix:
                import signal
                _matar_sessao_posix(self._proc.pid)  # inclusive jobs em segundo plano (outro grupo)
                try:
                    os.killpg(self._proc.pid, signal.SIGKILL)
                except OSError:
                    pass
                try:
                    os.close(self._mestre)
                except OSError:
                    pass
                self._proc.wait(timeout=5)
            else:
                _matar_arvore_windows(getattr(self._win, "pid", None))
                self._win.terminate(force=True)
        except Exception:  # fechar nunca derruba o servidor
            pass
        self._liberar()

    def _liberar(self) -> None:
        global _sessoes
        with _lock:
            _sessoes = max(0, _sessoes - 1)


def _matar_arvore_windows(pid) -> None:
    """Mata o shell e tudo o que ele abriu (claude, node...), para não sobrar processo órfão."""
    if not pid:
        return
    import subprocess
    try:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(int(pid))], capture_output=True, timeout=10,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, ValueError, subprocess.SubprocessError):
        pass


def _matar_sessao_posix(sid: int) -> None:
    """O shell abre numa sessão própria (start_new_session); tudo o que ele lançou herda essa sessão, mesmo os
    jobs com `&`, que ficam em outro grupo de processos. Mata todos (Linux; sem /proc, só o grupo)."""
    import signal
    from pathlib import Path
    proc = Path("/proc")
    if not proc.is_dir():
        return
    for d in proc.iterdir():
        if not d.name.isdigit() or int(d.name) == os.getpid():
            continue
        try:
            campos = (d / "stat").read_text().rsplit(")", 1)[1].split()
            if int(campos[3]) == sid:  # campo 6 do stat: id da sessão
                os.kill(int(d.name), signal.SIGKILL)
        except (OSError, ValueError, IndexError):
            continue
