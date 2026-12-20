"""Importa o Notion para o cofre do Obsidian configurado em NOTION_VAULT_PATH (só leitura no Notion).

Uso (na pasta do app):
    python scripts/notion_para_obsidian.py --simular      # só conta o que traria
    python scripts/notion_para_obsidian.py                # importa o que mudou desde a última vez
    python scripts/notion_para_obsidian.py --tudo         # refaz todas as páginas
    python scripts/notion_para_obsidian.py --contar       # só conta por área, em cerca de 1 min
    python scripts/notion_para_obsidian.py --so "Central de projetos" --pular DIVERSOS
Detalhes em notion_sync.py e docs/NOTION.md.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import notion_sync  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(notion_sync.main())
