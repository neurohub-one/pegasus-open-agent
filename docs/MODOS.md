# Modos de conversa (Fase 6)

Cada modo é uma skill que muda o **ângulo de olhar**, não os fatos. Os modos ficam em `modos/<id>.md` e
seguem todos o mesmo molde (PEGASUS-REFINAMENTO.md, "Molde de cada modo"):

| Parte do molde | Onde fica |
| --- | --- |
| 1. Propósito, quando usar | `## Propósito`, `## Quando usar` no arquivo do modo |
| 2. Perguntas-guia | `## Perguntas-guia` (lista) |
| 3. Referências oficiais | Sugeridas pela Hyper Research (temas em `## Referências a buscar`) ou à mão; **só valem depois que a pessoa aprova** |
| 4. Fichas na biblioteca | Cada referência aprovada pode apontar para uma fonte da Biblioteca (Fase 5); as fichas dela entram primeiro quando o modo está ativo |
| 5. Formato da resposta | `## Formato da resposta` |
| 6. Limites | `## Limites` (lista) |

O arquivo de modo é versionado (vale para todos). As referências e o vínculo com a biblioteca são da pessoa e
ficam em `PEGASUS_DATA_DIR/modos/referencias.json`, fora do repositório.

## Os 8 modos

| Modo | Grupo (Conselho) | O que faz |
| --- | --- | --- |
| Estudo | entender | Ensina com perguntas, em vez de entregar a resposta pronta |
| Socrático | entender | Só pergunta, para você chegar à conclusão sozinho |
| Literário | ampliar | História, emoção, símbolos e valor cultural da ideia |
| Criativo | ampliar | Conexões inesperadas e variações |
| Visionário | ampliar | A ideia daqui a 10 anos, em cenários |
| Filosófico | questionar | Sentido, valores e consequências |
| Crítico | questionar | Procura os furos de propósito |
| Conversa livre | livre | Pensa junto, sem cobrar decisão |

O grupo é a etapa em que o modo entra no Conselho (entender, ampliar, questionar).

## Regras que o Python garante

- Com um modo ativo, a conversa roda no modo Rápido: **o placar não muda**. Ferramenta com `scores`, `matrix`
  ou `escolhida`, ou nota nova em `02-Ideias-Avaliadas`/`03-Decisoes`, é recusada pelo sistema.
- O que o modo diz é interpretação, marcada como "Leitura <modo>:"; fatos seguem com as etiquetas [N1], [S1].
- Referência sugerida pela pesquisa sem uma fonte do relatório é descartada. Nenhuma referência é aprovada
  sem a pessoa: a IA não tem ferramenta para isso.
- Modos do grupo "ampliar" usam temperatura 0,8; os outros, 0,5.

## Rotas

- `GET /api/modos`: os modos, com molde e referências.
- `POST /api/modos/{id}/referencias`: referência à mão (`aprovar: true` aprova já, porque foi a pessoa que digitou).
- `POST /api/modos/{id}/referencias/pesquisar`: Hyper Research busca, o modelo forte escolhe, entram como sugeridas.
- `PATCH /api/modos/{id}/referencias/{rid}`: `situacao` (aprovada, recusada) e `fonte` (slug da biblioteca).
- `DELETE /api/modos/{id}/referencias/{rid}`.
- Na conversa: `modo_conversa` no corpo de `/api/chat` e `/api/chat/stream`.

## Na tela

- Campo de mensagem: seletor "Olhar" ao lado de Rápido/Avaliar. Escolher Avaliar desliga o modo.
- Barra lateral: **Modos de conversa**, com o molde de cada modo, as referências (aprovar, recusar, ligar à
  biblioteca) e o botão de pesquisa.
