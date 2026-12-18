"""Pegasus — Fase 4: mãos no computador.

A IA age no computador só por estas ferramentas, sempre dentro das pastas permitidas (MAOS_PASTAS):

- `permissoes`: quais pastas e arquivos a IA enxerga, e quais comandos são sempre bloqueados.
- `aprovacoes`: fila de pedidos (escrever, editar, mover, rodar comando) que só rodam com o "ok" da pessoa.
- `arquivos`: listar, ler e buscar (livres) e as propostas de escrita (com diff).
- `terminal`: propostas de comando e a execução depois da aprovação.
- `registro`: tudo o que a IA leu, propôs e fez fica num arquivo local, para conferir depois.
- `ferramentas`: as definições que o modelo vê e o despacho das chamadas.
"""
