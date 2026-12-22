# Biblioteca: busca pelo sentido e Ler livro

Tela **Biblioteca** no menu lateral (código: `biblioteca.py`; testes: `tests/test_biblioteca_sentido.py`).

## Busca pelo sentido

- Ao enviar um arquivo, o Pegasus guarda o texto por capítulo e página (`paginas.json`) e corta em pedaços de
  ~900 caracteres (`trechos.json`). Cada pedaço guarda a página onde começa (PDF) ou a seção/parágrafo (ePub,
  `.txt`, `.md`, `.docx`).
- Cada pedaço vira um vetor de significado com o mesmo modelo local da busca nas notas
  (`EMBEDDINGS_MODELO`, fastembed/ONNX). O modelo é baixado uma vez para `PEGASUS_DATA_DIR/modelos`; depois,
  tudo roda no computador. O texto do livro não sai do PC. Os vetores ficam em
  `PEGASUS_DATA_DIR/biblioteca/<id>/vetores.npy`, fora do Obsidian.
- Fontes enviadas antes desta versão ganham os vetores na primeira conversa, em segundo plano.
- `BIBLIOTECA_VETORES=desligado` (no `.env`) volta à busca só por palavra. Um serviço na nuvem fica para depois.

## Na conversa

- Busca mista: parecença de sentido + palavra exata (nomes e termos raros do livro).
- Nota mínima (`SIMILARIDADE_MIN`): um pedaço só conta se passar dela, ou se tiver um termo raro em comum, ou duas
  palavras da pergunta (metade delas). Se nenhum pedaço de um livro passa, o livro não entra na conversa.
- Entram até 5 pedaços, cada um com livro e página, e o resumo do livro (se ele já foi lido). A resposta cita
  assim: (Título, p. 12).

## Ler livro

- Botão **Ler livro** em cada fonte, ou a caixa "Ler o livro inteiro ao enviar". Roda em segundo plano, com o
  progresso na tela.
- O modelo lê por blocos (~12 mil caracteres, cabe no limite do Groq grátis) e preenche sempre a mesma ficha:
  ideia principal, conceitos e até duas citações. Cada citação é conferida no texto do livro
  (`leitura.achar_pagina`); a que não aparece sai, e o resumo avisa quantas saíram.
- No Obsidian: `09-Biblioteca/<Título>/<Título> (resumo).md` (resumo, pontos principais, links dos capítulos) e
  uma nota por capítulo, `<Título> - Cap 01 - <capítulo>.md`, com as fichas dos blocos.
- Quando a cota por minuto acaba, a leitura espera e segue. Chegou no limite de chamadas ou de tempo, a cota do
  dia acabou ou o Pegasus fechou: a leitura fica **pausada** (não é erro), mostra quantos blocos já leu e o botão
  vira **Continuar leitura**, que segue de onde parou. Sem modelo configurado ela **falha** e mostra o aviso.
- Apagar a fonte apaga também a pasta do livro no Obsidian (notas que você criou lá dentro ficam).
