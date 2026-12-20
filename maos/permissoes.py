"""Mãos no computador: pastas permitidas, arquivos protegidos e comandos sempre bloqueados.

Três níveis (Fase 4, PR 1):
1. **Ler** (listar, ler, buscar) dentro das pastas permitidas: livre.
2. **Escrever, mover, rodar comando** dentro das pastas permitidas: só com aprovação da pessoa, um por um.
3. **Fora das pastas**, arquivos de credenciais e comandos perigosos: sempre negado, mesmo com aprovação.

A IA nunca vê o caminho completo das pastas (ele tem o nome do usuário do Windows). Ela usa caminhos
relativos que começam pelo **apelido** da pasta, por exemplo `pegasus-open-agent/server.py`. O apelido
é o nome da última pasta do caminho; nomes repetidos ganham sufixo (`docs-2`).
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


class PermissaoNegada(Exception):
    """Pedido fora das regras (pasta não permitida, arquivo protegido, comando bloqueado)."""


@dataclass(frozen=True)
class Raiz:
    nome: str      # apelido que a IA usa
    caminho: Path  # caminho real (resolvido), nunca vai para o modelo


def _expandir(valor: str) -> Path:
    return Path(os.path.expanduser(os.path.expandvars(valor.strip().strip('"').strip("'"))))


def _apelido(path: Path) -> str:
    nome = re.sub(r"[^\w.\- ]+", "-", path.name or path.anchor.strip(":\\/") or "raiz").strip(" .-")
    return (nome or "pasta")[:60]


def _e_perfil_claude(path: Path) -> bool:
    try:
        perfil = (Path.home() / ".claude").resolve()
    except (OSError, RuntimeError):
        return False
    return path == perfil or path.is_relative_to(perfil)


def raizes(cfg: dict) -> list[Raiz]:
    """Pastas permitidas (MAOS_PASTAS). Ignora as que não existem e a raiz de um disco inteiro."""
    if str(cfg.get("maos") or "auto") == "desligado":
        return []
    out, vistos, nomes = [], set(), set()
    for parte in re.split(r"[;\n]", str(cfg.get("maos_pastas") or "")):
        if not parte.strip():
            continue
        try:
            path = _expandir(parte).resolve()
        except (OSError, RuntimeError):
            continue
        # A raiz de um disco (C:\ ou /) daria acesso a tudo: nunca vale como pasta permitida. Nem a pasta do
        # perfil do Claude Code (~/.claude), onde fica o login da assinatura (Fase 6, S4).
        if not path.is_dir() or path.parent == path or str(path).lower() in vistos or _e_perfil_claude(path):
            continue
        vistos.add(str(path).lower())
        base = _apelido(path)
        nome, n = base, 2
        while nome.lower() in nomes:
            nome, n = f"{base}-{n}", n + 1
        nomes.add(nome.lower())
        out.append(Raiz(nome, path))
    # Cópias de trabalho da autoedição segura (autoedicao.py): entram sozinhas, com o apelido pegasus-<id>.
    try:
        import autoedicao
        for apelido, caminho in autoedicao.pastas_ativas():
            if caminho.is_dir() and apelido.lower() not in nomes:
                nomes.add(apelido.lower())
                out.append(Raiz(apelido, caminho))
    except Exception:  # a autoedição nunca derruba as pastas normais
        pass
    return out


def ativo(cfg: dict) -> bool:
    return bool(raizes(cfg))


# ------------------------------------------------------------------ arquivos protegidos

# Nunca lidos nem escritos pela IA, mesmo dentro de uma pasta permitida: credenciais e chaves.
_SEGREDO_NOMES = re.compile(
    r"^(\.env(?!\.example$)(\..*)?|.*\.pem|.*\.key|.*\.pfx|.*\.p12|.*\.kdbx|id_(rsa|dsa|ecdsa|ed25519)(\.pub)?|"
    r"known_hosts|authorized_keys|\.netrc|\.pgpass|\.npmrc|\.pypirc|\.?credentials(\.json)?|"
    r"secrets?(\.json|\.ya?ml|\.toml)?|.*\.keystore|.*\.jks|token(s)?\.json|pegasus\.db(-wal|-shm)?)$",
    re.I,
)
_SEGREDO_PASTAS = {".ssh", ".gnupg", ".aws", ".azure", ".kube", ".docker"}
# Escrita: além dos segredos, nada dentro das entranhas do Git (dá para quebrar o repositório) nem nas
# configurações do Claude Code (Fase 6, S5): mudariam as permissões ou as instruções do Claude Code que a pessoa
# roda no terminal. Leitura continua livre.
_PASTAS_SO_LEITURA = {".git", ".claude"}
_ARQUIVOS_SO_LEITURA = {"claude.md", "claude.local.md"}
# Ignoradas na listagem recursiva e na busca (pesadas e sem interesse).
PASTAS_PESADAS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".mypy_cache", ".pytest_cache",
                  "dist", "build", "target", ".next", ".turbo", ".cache"}


def _partes(path: Path, raiz: Path) -> tuple[str, ...]:
    return path.relative_to(raiz).parts


def e_segredo(path: Path, raiz: Path) -> bool:
    partes = _partes(path, raiz)
    if any(p.lower() in _SEGREDO_PASTAS for p in partes):
        return True
    return bool(partes) and bool(_SEGREDO_NOMES.match(partes[-1]))


def _normalizar_rel(rel: str) -> PurePosixPath:
    rel = str(rel or "").strip().replace("\\", "/")
    if not rel:
        raise PermissaoNegada("Informe um caminho que comece pelo nome de uma pasta permitida.")
    if re.match(r"^[A-Za-z]:", rel) or rel.startswith("/") or rel.startswith("~"):
        raise PermissaoNegada("Use caminhos relativos que começam pelo nome da pasta permitida, "
                              "não caminhos completos do computador.")
    partes = [p for p in rel.split("/") if p not in ("", ".")]
    if any(p == ".." for p in partes):
        raise PermissaoNegada("Caminho com '..' não é permitido.")
    if not partes:
        raise PermissaoNegada("Caminho vazio.")
    return PurePosixPath(*partes)


def resolver(cfg: dict, rel: str, *, para_escrita: bool = False, raizes_cache=None) -> tuple[Raiz, Path]:
    """Converte `apelido/sub/arquivo` no caminho real, garantindo que fica dentro da pasta permitida
    (inclusive depois de seguir atalhos/links simbólicos) e que não é arquivo protegido."""
    lista = raizes_cache if raizes_cache is not None else raizes(cfg)
    if not lista:
        raise PermissaoNegada("Nenhuma pasta permitida. Configure MAOS_PASTAS nas Configurações.")
    pure = _normalizar_rel(rel)
    primeiro = pure.parts[0].lower()
    raiz = next((r for r in lista if r.nome.lower() == primeiro), None)
    if raiz is None:
        nomes = ", ".join(r.nome for r in lista)
        raise PermissaoNegada(f"'{pure.parts[0]}' não é uma pasta permitida. Pastas permitidas: {nomes}.")
    alvo = raiz.caminho.joinpath(*pure.parts[1:])
    try:
        real = alvo.resolve()
    except (OSError, RuntimeError):
        raise PermissaoNegada("Caminho inválido.")
    if real != raiz.caminho and not real.is_relative_to(raiz.caminho):
        raise PermissaoNegada("O caminho sai da pasta permitida (link ou atalho). Negado.")
    if real != raiz.caminho and e_segredo(real, raiz.caminho):
        raise PermissaoNegada("Arquivo protegido (credenciais ou chaves): a IA não lê nem escreve.")
    if para_escrita:
        if real == raiz.caminho:
            raise PermissaoNegada("Não dá para substituir a própria pasta permitida.")
        partes = _partes(real, raiz.caminho)
        if any(p.lower() == ".git" for p in partes):
            raise PermissaoNegada("A pasta .git só pode ser lida. Use comandos git (com aprovação).")
        if any(p.lower() in _PASTAS_SO_LEITURA for p in partes) or (partes and partes[-1].lower() in _ARQUIVOS_SO_LEITURA):
            raise PermissaoNegada("Configurações e instruções do Claude Code (.claude/ e CLAUDE.md) só podem ser "
                                  "lidas pela IA. Quem muda é você.")
    return raiz, real


def relativo(raiz: Raiz, path: Path) -> str:
    """Caminho que a IA vê: `apelido/sub/arquivo` (sempre com /)."""
    if path == raiz.caminho:
        return raiz.nome
    return raiz.nome + "/" + "/".join(path.relative_to(raiz.caminho).parts)


# ------------------------------------------------------------------ comandos

# Sempre bloqueados, mesmo com aprovação: apagam o disco, mexem no sistema, desligam a máquina,
# baixam e executam código da internet, ou leem credenciais. A lista é conservadora de propósito;
# a pessoa ainda pode rodar qualquer coisa no próprio terminal.
_COMANDOS_BLOQUEADOS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"(^|[\s;|&(])(format(\.com)?\s+[a-z]:|format-volume\b)|\b(diskpart|mkfs(\.\w+)?|fdisk|parted|clear-disk|initialize-disk)\b", re.I),
     "formatar ou particionar discos"),
    (re.compile(r"\b(shutdown|restart-computer|stop-computer|reboot|halt|poweroff|logoff)\b", re.I),
     "desligar ou reiniciar o computador"),
    (re.compile(r"\b(bcdedit|bootrec|vssadmin|wbadmin|cipher\s+/w|sdelete|takeown|icacls|cacls)\b", re.I),
     "mexer no boot, nas cópias de sombra ou nas permissões do sistema"),
    (re.compile(r"\breg(\.exe)?\s+(add|delete|import|load|unload|restore)\b|\b(new|set|remove)-itemproperty\b"
                r"|\bHK(LM|CU|CR|U|CC)[:\\]", re.I),
     "alterar o registro do Windows"),
    (re.compile(r"\bset-executionpolicy\b|\bset-mppreference\b|\bnetsh\s+(advfirewall|firewall)\b"
                r"|(^|[\s;|(&])disable-\w|\bsc(\.exe)?\s+(delete|config|stop)\b|\bstop-service\b|\bnew-service\b", re.I),
     "desligar proteções, serviços ou o firewall"),
    (re.compile(r"\bnet(\.exe)?\s+(user|localgroup|share)\b|\b(new|remove|set)-localuser\b"
                r"|\badd-localgroupmember\b|\brunas\b|\bstart-process\b[^|;]*-verb\s+runas", re.I),
     "mexer em contas de usuário ou pedir administrador"),
    (re.compile(r"\b(iex|invoke-expression)\b|\b(iwr|irm|curl|wget|invoke-webrequest|invoke-restmethod)\b"
                r"[^|;]*\|\s*(iex|invoke-expression|sh|bash|python|powershell|pwsh|cmd)\b"
                r"|-encodedcommand\b|\s-enc\s", re.I),
     "baixar e executar código da internet ou comandos codificados"),
    (re.compile(r"\brm\s+-[a-z]*r[a-z]*f?[a-z]*\s+(/|~|\*|\.\.?)(\s|$)|\brm\s+-[a-z]*f[a-z]*r[a-z]*\s+(/|~|\*)(\s|$)",
                re.I), "apagar pastas inteiras"),
    (re.compile(r"\b(remove-item|rm|del|erase|rd|rmdir|ri)\b[^|;]*\s([a-z]:\\?|\\|/|~|\$env:\w+)(\s|$|\")", re.I),
     "apagar a raiz de um disco ou pastas do sistema"),
    (re.compile(r"\b(del|erase)\b[^|;]*\s/s\b|\b(rd|rmdir)\b[^|;]*\s/s\b", re.I),
     "apagar pastas inteiras"),
    (re.compile(r"\bdd\s+[^|;]*of=/dev/|>\s*/dev/sd[a-z]|:\(\)\s*\{\s*:\|:&\s*\};:", re.I),
     "escrever direto no disco"),
    (re.compile(r"\bgit\s+push\b[^|;]*(--force|-f\b|--mirror|--delete|\s:\S)", re.I),
     "forçar push ou apagar branches no repositório remoto"),
    (re.compile(r"\bgit\s+(clean\s+-[a-z]*[fdx]|reset\s+--hard\s+origin|filter-branch|filter-repo)\b", re.I),
     "apagar trabalho do Git sem volta"),
    (re.compile(r"(^|[\\/\s\"'])(\.env(?!\.example)(\.[\w.-]+)?|id_rsa|id_ed25519|\.ssh|\.aws|\.gnupg|pegasus\.db)"
                r"([\\/\s\"']|$)", re.I),
     "ler ou mexer em credenciais"),
    (re.compile(r"\b(mimikatz|procdump|lsass|sekurlsa|vaultcmd|cmdkey)\b|\bget-credential\b", re.I),
     "ler senhas guardadas"),
    (re.compile(r"\b(schtasks|register-scheduledtask|new-scheduledtask)\b|\\startup\\|shell:startup", re.I),
     "criar tarefas que rodam sozinhas"),
]
MAX_COMANDO = 4000


def checar_comando(comando: str) -> str | None:
    """Motivo do bloqueio, ou None se o comando pode ir para aprovação."""
    cmd = str(comando or "")
    if not cmd.strip():
        return "comando vazio"
    if len(cmd) > MAX_COMANDO:
        return "comando longo demais"
    if "\x00" in cmd:
        return "comando com caractere inválido"
    for rx, motivo in _COMANDOS_BLOQUEADOS:
        if rx.search(cmd):
            return motivo
    return None
