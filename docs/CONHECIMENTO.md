# Biblioteca de conhecimento (Fase 5)

A biblioteca guarda fichas de livros e textos curados, para o Pegasus responder "o que meus livros dizem
sobre isso?" com livro e página, em vez de inventar. Código: `conhecimento.py`. Testes:
`tests/test_fase5_conhecimento.py`.

## Onde fica

Pasta `06-Conhecimento` do Vault (a `05` já é dos assets da Fase 3):

| Caminho | O que é |
| --- | --- |
| `_conceitos/<conceito>.md` | Camada 1: o conceito padrão (seção "Definição padrão") |
| `<fonte>/fonte.md` | Ficha de origem: autor, ano, tipo, base e situação |
| `<fonte>/mapa.json` | Mapa de navegação: capítulos, conceitos, palavras-chave e definições do autor |
| `<fonte>/cap-01.md`... | Fichas de capítulo: conceitos principais, sinais, perguntas, limites e definições |
| `<fonte>/dados.json` | A fonte inteira, estruturada; mapa e fichas são gerados dela |

Rascunhos (o que ainda não foi aprovado) ficam fora do Vault, em `PEGASUS_DATA_DIR/conhecimento/rascunhos`.
Arquivos completos (PDF, ePub) ficam só em `PEGASUS_DATA_DIR/conhecimento/originais`, nunca no Vault.

As fichas são geradas: para mudar uma fonte, use **Revisar** (abre um rascunho com tudo) e aprove de novo.
Edição feita direto na ficha pelo Obsidian é sobrescrita na próxima revisão. A nota do conceito padrão
(`_conceitos/`) é do usuário e pode ser editada à vontade.

## Conceitos em duas camadas

| Camada | Onde | Quando aparece |
| --- | --- | --- |
| Conceito padrão | `_conceitos/<conceito>.md` | Sempre; é a âncora |
| Definição por autor | `mapa.json` → capítulo → `definicoes` | Na lente `comparar` ou `fonte:<nome>` |

Cada definição de autor tem: conceito, definição, citação curta, página e a **posição** em relação ao
padrão: `alinhada`, `amplia` ou `diverge` (com o "afastamento", obrigatório quando diverge).

Lentes (`/api/conhecimento/conceito?nome=...&lente=...`): `padrao` (só o padrão e quantos ângulos existem),
`fonte:<nome>` (a visão de uma fonte) e `comparar` (todos os autores, do maior peso para o menor).

## Regras do acervo (aplicadas pelo Python)

- **Direitos autorais:** citação com até 300 caracteres, sempre com página em livro e artigo; no máximo
  1.500 caracteres citados por capítulo. A biblioteca guarda fichas, não o texto do livro.
- **Aprovação:** só fonte aprovada entra nas respostas. Rascunho com erro de regra não pode ser aprovado.
- **Peso da fonte:** científica 3, mista 2, opinião 1. Rebaixada vale metade; retirada vale 0 e sai das
  respostas. O peso ordena a busca e a comparação.
- **Rebaixar e retirar:** pedem um motivo e mostram antes o impacto: fichas, conceitos, notas do Vault
  que citam a fonte e conceitos que ficariam sem nenhuma fonte.
- **Reflexões próprias:** tipo `reflexao-propria`, base `propria`. Aparecem sempre separadas dos autores e
  não contam como fonte de autor para tapar lacuna.
- **Concordâncias e conflitos:** se um autor diverge do padrão e outro não, o conceito fica marcado como
  conflito, com os dois lados.
- **Lacunas:** conceitos sem definição padrão, sem fonte de autor ou só com fontes de opinião.
  "Sugerir o que buscar" (`/api/conhecimento/sugestoes`) diz o que procurar para cada lacuna (livro ou estudo
  de referência; ou pesquisa científica, quando só há opinião), do tema mais citado nas suas notas para o menos.
  "Pesquisar no chat" leva o pedido para a conversa, onde a Hyper Research busca candidatos com fonte e você
  escolhe o que adicionar. A ordem e o texto são calculados pelo Python, sem IA.
- **Medir o uso:** cada ficha citada numa resposta é registrada (`uso_acervo`); `/api/conhecimento/uso`
  mostra as usadas e as que nunca apareceram.

## Perguntar ao acervo

A cada mensagem, o montador de contexto consulta só os mapas (leves), escolhe até 3 capítulos e manda as
fichas num bloco `<biblioteca>` separado do Vault, cada uma com livro, capítulo e páginas. O modelo cita a
etiqueta `[N…]`, que vira a fonte da mensagem na tela.

## Tratamento de leitura (adicionar conhecimento)

Tela **Biblioteca** → "Adicionar conhecimento" (código: `leitura.py`; testes: `tests/test_fase5_leitura.py`).

1. Envie um PDF, ePub, `.txt` ou `.md`, um link ou cole anotações. O arquivo vai só para
   `PEGASUS_DATA_DIR/conhecimento/originais`.
2. Confirme a ficha de origem: título, autor, ano, tipo e nível de base (científica, mista, opinião).
3. O texto é dividido em capítulos (sumário do PDF, capítulos do ePub, títulos `#` do texto ou blocos de
   20 páginas) e cada capítulo vai para o modelo forte (Claude ou Gemini, papel "especialista").
4. O Python confere toda citação no texto e acha a página sozinho; citação que não aparece no texto é
   removida, com aviso. ePub e texto não têm página fixa: a citação usa seção e parágrafo (`s. 3.12`, `§4`).
5. O resultado é um rascunho. Revise na própria tela (capítulos, conceitos, definições, citações) e aprove.

PDF escaneado (sem texto) ainda não é lido.

## Importador de conversas (ChatGPT, Claude e Gemini)

Tela **Biblioteca** → "Importar conversas de outros chats" (código: `importador.py`; testes:
`tests/test_fase5_importador.py`).

- Envie o `.zip` da exportação oficial (ou o `.json` de dentro dele): `conversations.json` do ChatGPT e do
  Claude, ou `MyActivity.json` dos apps do Gemini no Google Takeout (as perguntas do mesmo dia viram uma
  conversa, porque o Takeout não traz o id da conversa).
- Escolha as conversas. Cada uma vira uma nota em `07-Conversas/<origem>/`, com o id de origem no
  frontmatter: importar de novo não duplica.
- Com "Resumir", o modelo forte (papel "rápido") põe no topo da nota o resumo, os temas (viram tags), as
  ideias e as decisões do usuário. Com "Mandar as ideias para a Inbox", cada ideia vira uma nota na Inbox,
  com link para a conversa, para ser avaliada.
- As conversas importadas entram na busca por significado, então aparecem no contexto quando o assunto
  bate ("isso tem a ver com aquela conversa de março").

## Mapa, revisão e aplicar a uma ideia

Na tela **Biblioteca**, depois da primeira fonte aprovada:

- **Mapa de conceitos** (`/api/conhecimento/grafo`): conceitos, livros, reflexões próprias e as notas ou
  conversas que citam o conceito pelo nome. Borda vermelha = autores discordam; linha tracejada = o autor
  diverge do padrão. Calculado pelo Python, sem IA.
- **Revisar o que leu** (`/api/conhecimento/revisar`): cartões com a pergunta de autoavaliação da ficha e,
  ao abrir, o resumo, os conceitos principais e as definições. Repetição espaçada feita pelo Python: lembrou,
  o intervalo dobra (1, 2, 4… até 120 dias); não lembrou, volta amanhã.
- **Aplicar a uma ideia** (`/api/conhecimento/aplicar`): o modelo forte lê uma nota do Vault e as fichas
  (de um livro escolhido ou das mais ligadas ao assunto) e escreve o que se aplica, riscos e perguntas,
  citando `[F1]`… "Salvar na nota" acrescenta a análise no fim da nota, com links para as fichas, sem mexer
  no frontmatter nem no placar.
