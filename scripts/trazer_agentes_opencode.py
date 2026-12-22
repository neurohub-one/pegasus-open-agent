"""Traz os 6 agentes do OpenCode do seu PC para agentes/opencode/ (Fase 3), sem chaves e sem caminhos do PC.

Uso (na pasta do app, no seu PC):
    python scripts/trazer_agentes_opencode.py                    # só mostra o que faria (nada é gravado)
    python scripts/trazer_agentes_opencode.py --fundir-video     # idem, juntando o video.md no copy.md
    python scripts/trazer_agentes_opencode.py --fundir-video --gravar

O que faz:
- lê gerente, estrategista, copy, pesquisador, dev e revisor de OPENCODE_AGENTS_DIR (ou de --origem);
- troca chaves de API por "<CHAVE_REMOVIDA>" e caminhos do PC (C:\\Users\\<nome>\\..., /home/<nome>/...) por
  "<PASTA_DO_USUARIO>";
- com --fundir-video, acrescenta ao copy.md uma seção com as instruções do video.md (uma vez só);
- confere o resultado com scripts/check_secrets.py e NÃO grava um arquivo que ainda tenha algo suspeito.

O que não faz: não apaga nem muda nada na pasta do OpenCode (o copy.md fundido fica só em agentes/opencode/;
copie de volta para o OpenCode quando quiser) e não faz commit. Confira os arquivos à mão antes do commit.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))
if str(RAIZ / "scripts") not in sys.path:
    sys.path.insert(0, str(RAIZ / "scripts"))

import check_secrets  # noqa: E402
import config  # noqa: E402

DESTINO = RAIZ / "agentes" / "opencode"
MARCA_VIDEO = "<!-- pegasus: fundido do video.md (Fase 3) -->"
_FM_RE = re.compile(r"^\ufeff?---\s*\n.*?\n---\s*\n?", re.S)


def limpar(texto: str) -> str:
    """Tira chaves de API e caminhos com nome de usuário. O resto fica como está."""
    for _nome, rx in check_secrets.SECRET_PATTERNS:
        texto = rx.sub("<CHAVE_REMOVIDA>", texto)

    def _caminho(m: re.Match) -> str:
        user = m.group(1).strip().lower()
        if user in check_secrets.PATH_ALLOWED_USERS or user.startswith(("{", "<")):
            return m.group(0)
        return "<PASTA_DO_USUARIO>"
    return check_secrets.PATH_PATTERN.sub(_caminho, texto)


def corpo_sem_frontmatter(texto: str) -> str:
    return _FM_RE.sub("", texto, count=1).strip()


def fundir_video(copy_md: str, video_md: str) -> str:
    """copy.md + uma seção com o corpo do video.md (sem o frontmatter dele). Não repete se já foi fundido."""
    if MARCA_VIDEO in copy_md:
        return copy_md
    corpo = corpo_sem_frontmatter(video_md)
    if not corpo:
        return copy_md
    return (copy_md.rstrip() + "\n\n" + MARCA_VIDEO + "\n## Roteiros de vídeo (instruções do antigo agente Vídeo)\n\n"
            + corpo + "\n")


def preparar(origem: Path, fundir: bool) -> tuple[dict[str, str], list[str]]:
    """Devolve ({arquivo: texto limpo}, [avisos]). Arquivo com algo suspeito depois da limpeza fica de fora."""
    saida, avisos = {}, []
    for agente in config.AGENT_IDS:
        p = origem / f"{agente}.md"
        if not p.is_file():
            avisos.append(f"{agente}.md não existe em {origem.name}/ (pulei).")
            continue
        texto = p.read_text(encoding="utf-8", errors="replace")
        if agente == "copy" and fundir:
            video = origem / "video.md"
            if video.is_file():
                texto = fundir_video(texto, video.read_text(encoding="utf-8", errors="replace"))
            else:
                avisos.append("video.md não existe: o copy.md vai sem a fusão.")
        limpo = limpar(texto)
        achados = check_secrets.scan_text(f"{agente}.md", limpo)
        if achados:
            avisos.append(f"{agente}.md ainda tem {len(achados)} trecho(s) suspeito(s) depois da limpeza: não gravei. "
                          "Limpe à mão e rode de novo.")
            continue
        saida[f"{agente}.md"] = limpo
    return saida, avisos


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--origem", help="pasta de agentes do OpenCode (padrão: OPENCODE_AGENTS_DIR do .env)")
    ap.add_argument("--destino", default=str(DESTINO), help="padrão: agentes/opencode/ do repositório")
    ap.add_argument("--fundir-video", action="store_true", help="junta o video.md no copy.md (uma vez só)")
    ap.add_argument("--gravar", action="store_true", help="grava de verdade (sem isto, só mostra o que faria)")
    args = ap.parse_args(argv)
    origem = Path(args.origem or config.load_config().get("opencode_agents_dir") or "").expanduser()
    if not origem.is_dir():
        print("Não achei a pasta de agentes do OpenCode. Use --origem ou confira OPENCODE_AGENTS_DIR no .env.")
        return 1
    arquivos, avisos = preparar(origem, args.fundir_video)
    destino = Path(args.destino)
    for nome, texto in arquivos.items():
        print(("Gravando " if args.gravar else "Gravaria ") + f"{nome} ({len(texto)} caracteres)")
        if args.gravar:
            destino.mkdir(parents=True, exist_ok=True)
            (destino / nome).write_text(texto, encoding="utf-8")
    for a in avisos:
        print("Aviso: " + a)
    if not args.gravar:
        print("Nada foi gravado. Rode de novo com --gravar.")
    return 0 if arquivos else 1


if __name__ == "__main__":
    raise SystemExit(main())
