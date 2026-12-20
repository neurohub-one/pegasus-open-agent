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

# Conselho (Fase 6)

O Conselho (`conselho.py`) passa uma ideia ou projeto por vários modos em fila e dá a opinião por último.

1. **Escolher e ordenar:** a pessoa marca os modos ou o orquestrador (modelo forte) escolhe. O Python garante
   pelo menos um modo de entender e um de questionar, tira a conversa livre e ordena as etapas.
2. **Entender:** Socrático e Estudo, em fila. Cada um termina listando o que falta de essencial; se faltar algo,
   a rodada **para e pergunta** (a pessoa responde ou segue sem responder).
3. **Ampliar:** Criativo, Literário e Visionário, em paralelo, cada um sem ver os outros.
4. **Questionar:** Filosófico e Crítico leem tudo o que veio antes e listam até 2 perguntas de fato.
5. **Buscar fatos:** essas perguntas vão para a Hyper Research (auxiliares), se a pesquisa estiver ligada.
   Sem pesquisa, o parecer avisa o que ficou sem verificar.
6. **Opinião final:** o modelo forte mostra onde os modos concordam e se chocam, qual modo levantou cada ponto,
   os fatos com [S1] e a recomendação ("Minha leitura:").

**Saída:** nota em `08-Conselho/` com o parecer, a leitura de cada modo (em blocos recolhíveis do Obsidian) e as
fontes da web. A nota de origem ganha um link na seção `## Conselho`; o frontmatter e o placar dela não mudam.

**Custo:** uma chamada ao modelo forte por modo, mais a opinião final e a escolha (se o Pegasus escolher), mais
até 2 pesquisas. A tela mostra a estimativa antes de começar. O Conselho só roda quando pedido.

Rotas: `GET /api/conselho/estimativa?modos=a,b`, `POST /api/conselho` (`nota` ou `texto`, `modos`, `perguntar`),
`GET /api/conselho/{id}`, `POST /api/conselho/{id}/responder` (`respostas` ou `seguir: true`).
A rodada fica na memória do Pegasus: se ele reiniciar no meio, é só reunir o Conselho de novo.

Na tela: **Modos e Conselho** na barra lateral, ou o botão **Conselho** numa nota.

# Questionamento por óticas (Fase 6)

`oticas.py` faz as perguntas essenciais antes de construir uma ideia.

1. **Escolher as óticas:** o modelo forte escolhe de 2 a 5 olhares para aquela ideia (sem lista fixa) e diz por
   que cada um importa.
2. **Perguntar:** até 5 perguntas por ótica, cada uma marcada como **sua** (só você sabe) ou **de dados** (a web
   responde).
3. **Buscar fontes:** até 3 perguntas de dados vão para a Hyper Research enquanto você responde as suas.
4. **Cruzar** e 5. **Concluir:** o modelo forte mostra onde as óticas se reforçam e se chocam, o que ficou em
   aberto e dá o veredito de viabilidade ("Minha leitura:"), com as fontes [S1].

Você pode guardar respostas aos poucos e concluir quando quiser: o que faltar aparece como **em aberto**, nunca
como respondido. A nota vai para `08-Conselho/` com as óticas em lista de tarefas (respondida = marcada) e
ganha link na seção `## Conselho` da nota de origem.

Rotas: `POST /api/oticas` (`nota` ou `texto`), `GET /api/oticas/{id}`, `POST /api/oticas/{id}/responder`
(`respostas` por id da pergunta, `concluir`).
