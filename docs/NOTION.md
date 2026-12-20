# Importador do Notion para o Obsidian (Fase 5)

Traz o que a integração do Notion enxerga para um **cofre separado** do Obsidian (por exemplo, "Notion Central").
O Pegasus passa a ler esse cofre além do cofre das ideias. No cofre do Notion **só o conector escreve**.

## Configuração (no `.env` local, nunca no repositório)

| Variável | O que é |
| --- | --- |
| `NOTION_API_TOKEN` | Chave da integração interna do Notion (começa com `ntn_`). |
| `NOTION_VAULT_PATH` | Pasta do cofre do Obsidian que recebe o Notion. Tem de ser diferente de `OBSIDIAN_VAULT_PATH`. |
| `NOTION_WORKSPACE_ID` | Opcional, só informativo. |

No Notion: em *Configurações > Conexões > Desenvolver integrações*, abra a integração, ative *Ler conteúdo* e
*Ler comentários*, e na aba **Acesso** marque as páginas de topo. As subpáginas e os bancos de dentro vêm junto.

## Uso

```
python scripts/notion_para_obsidian.py --simular    # só conta o que traria
python scripts/notion_para_obsidian.py              # importa (as vezes seguintes só trazem o que mudou)
python scripts/notion_para_obsidian.py --tudo       # refaz todas as páginas
python scripts/notion_para_obsidian.py --sem-comentarios-blocos   # mais rápido: só comentários da página
python scripts/notion_para_obsidian.py --contar     # cerca de 1 min: só lista e conta por área, não lê as páginas
python scripts/notion_para_obsidian.py --so "Central de projetos"  # só o que está dentro desta página ou banco
python scripts/notion_para_obsidian.py --pular DIVERSOS            # tudo, menos o que está dentro de DIVERSOS
```

- `--so` e `--pular` aceitam o título exato da página ou do banco (maiúsculas não importam) ou o link/id do
  Notion, e podem ser repetidos. Valem para tudo o que está dentro daquele item. A estrutura de pastas continua a
  mesma; links para páginas que ficaram de fora só passam a abrir quando elas forem importadas.
- `--contar` mostra quantas páginas e bancos cada área de topo tem, sem gravar nada. Bom para decidir o escopo.
- A cada 10 páginas aparece o progresso (páginas, pedidos, tempo e quanto falta, no máximo), também no
  `--simular`. O `--simular` lê todas as páginas como a importação de verdade, só não grava: para só contar,
  use `--contar`.
- Comentários de blocos custam um pedido por parágrafo, título, item de lista, tabela ou imagem. Num Notion
  grande eles multiplicam o tempo: deixe para uma execução de madrugada ou use `--sem-comentarios-blocos`.

## Como o Pegasus usa o cofre do Notion

- A cada mensagem, as páginas do Notion mais ligadas ao assunto (busca por significado + palavra-chave, como no
  Vault) entram numa camada própria, `<notion>`, até 3 páginas e cerca de 6 mil caracteres.
- A resposta cita a página como as notas do Vault; a fonte aparece como "Notion: título" e não abre no painel,
  porque o cofre do Notion fica fora do Vault de ideias.
- **Só leitura:** o Pegasus nunca cria pasta nem grava nota nesse cofre. Quem escreve lá é só o importador.
- O índice do Notion fica separado, em `PEGASUS_DATA_DIR/indice-notion`, e é montado em segundo plano ao abrir
  o Pegasus. Pastas que começam com ponto (como `.notion/`, o estado do importador) ficam de fora.
- Privacidade: o conteúdo tem o mesmo nível das notas (só modelos fortes), como em `docs/PRIVACIDADE.md`.
- Sem `NOTION_VAULT_PATH`, ou com a mesma pasta do `OBSIDIAN_VAULT_PATH`, nada muda.

## O que vem e como

- **Estrutura:** pastas por página-mãe e por banco de dados; cada banco ganha `_banco.md` com as propriedades e as linhas.
  Bancos que ficam dentro de colunas, avisos ou toggles vão para a pasta da página onde estão (antes iam para `Soltas/`).
- **Propriedades** dos bancos vão para o frontmatter com o prefixo `p_`; menções e relações viram `[[wikilinks]]`.
- **Imagens e arquivos** vão para `Anexos/<página>/`. O link do Notion vale 1 hora: o arquivo é baixado na mesma
  passada em que o bloco é lido, e, se o link vencer, o bloco é lido de novo. O que falhar vai para
  `.notion/pendencias.json` e a nota mostra um aviso; uma nova execução tenta de novo.
- **Comentários** abertos (página e blocos) aparecem no fim da nota. A API do Notion não devolve os já resolvidos;
  por isso cada comentário visto é guardado em `.notion/comentarios/` e continua na nota, marcado como resolvido.
  Comentários novos não mudam a data de edição da página: use `--tudo` de vez em quando.
- **Limites da API:** cerca de 2,5 pedidos por segundo, espera o tempo que o Notion mandar e continua.
- **Não vem:** vistas dos bancos (filtros e ordenações), comentários que já estavam resolvidos antes da primeira
  sincronização, e páginas que não foram conectadas à integração.
