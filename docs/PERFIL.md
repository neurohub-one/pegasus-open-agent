# Espelho e evolução (Fase 7)

O plano (Notas de refinamento, "Espelho e termômetro de perfil" e "Ciclo de evolução") pede que o Pegasus
trace e atualize o perfil do usuário com o tempo, para autoconhecimento, sem diagnóstico e sem mudar o projeto.
A fase vem em 4 partes, todas feitas. O "pronto quando" do plano é o primeiro retrato semanal e as primeiras sugestões aprovadas, no seu uso:

| Parte | O que faz | Situação |
|---|---|---|
| 1. Diário de sinais | Anota sinais de cada mensagem num banco local | **feita** (`perfil.py`, tela Espelho) |
| 2. Retrato semanal e termômetro | O modelo forte lê o resumo do diário uma vez por semana; o termômetro compara a semana com o normal | **feita** (`perfil.termometro`, `perfil.gerar_retrato`) |
| 3. Espelho na conversa | O perfil aparece só como comentário separado ("Pelo seu padrão: ...") | **feita** (`perfil.comentario`) |
| 4. Ciclo de evolução e lembretes | Sugestões que só valem com o seu ok, e lembretes no app | **feita** (`evolucao.py`) |

## Parte 1: diário de sinais

- **Liga e desliga:** Configurações > "Diário do espelho" (`PERFIL_ATIVO`, desligado por padrão).
- **O que anota, por mensagem sua:** data, hora e dia da semana; até 4 palavras de tema; a energia que as
  palavras mostram (animado, cansado, travado, ansioso ou sem sinal); o modo; quantas palavras; e se a mensagem
  começou uma ideia (nota nova no Inbox) ou fez uma andar (avaliação, decisão ou SPEC).
- **O que nunca anota:** o texto da mensagem, a resposta da IA ou o conteúdo das notas.
- **Onde fica:** `PEGASUS_DATA_DIR/perfil.db`, um banco só do diário, fora do OneDrive e do Vault. Entra no
  backup como o resto da pasta de dados.
- **Energia:** sai de uma lista de palavras ("cansado", "travei", "bora"...), calculada pelo Python, sem modelo.
  É o que as palavras mostram, não um diagnóstico.
- **Ver e apagar:** a tela **Espelho** (menu lateral, grupo Ferramentas) mostra o resumo do período e cada sinal.
  Dá para apagar um sinal ou o diário inteiro; o arquivo é compactado depois, para o apagado não ficar nele.

## Parte 2: termômetro e retrato semanal

**Termômetro** (contas do Python, sem modelo): compara os últimos 7 dias com o seu normal, que é a média das até
6 semanas anteriores com pelo menos 3 mensagens. Só aponta "fora do padrão" com 5 mensagens ou mais na semana e
2 semanas ou mais no normal. Uma medida por frente do plano:

| Frente | O que mede | Fora do padrão quando |
|---|---|---|
| Energia e rotina | % das mensagens entre 22h e 6h | muda 20 pontos ou mais |
| Foco e execução | % das ideias começadas que andaram | muda 20 pontos ou mais |
| Jeito de decidir | ideias avaliadas ou decididas na semana | muda 2 ou mais e metade do normal |
| Estado emocional | % das mensagens com cansaço, trava ou ansiedade | muda 20 pontos ou mais |
| Temas que puxam | temas da semana fora dos 8 do seu normal | 2 ou mais temas novos |
| Comunicação | palavras por mensagem | muda 5 ou mais e metade do normal |
| Sinais de autossabotagem | % das mensagens em que você diz estar travado | muda 20 pontos ou mais |

As medidas são aproximações a partir dos sinais. "Jeito de decidir" e "Comunicação", por exemplo, só olham quantas
ideias andaram e o tamanho das mensagens.

**Retrato semanal:** uma vez por semana (o Pegasus confere a cada 6 horas, e o botão "Atualizar retrato" da tela
Espelho faz na hora), o Claude ou o Gemini recebe só as contas do diário (8 semanas resumidas, o termômetro e o
retrato anterior) e escreve de 3 a 6 itens curtos e uma pergunta "Para observar". Vai com o nível de privacidade
`perfil`, que o cliente de IA recusa mandar ao Groq. Precisa de pelo menos 10 sinais. O retrato fica no mesmo
`perfil.db` e some quando o diário é apagado.

O texto pede padrões, sem diagnóstico, sem conselho e sem opinar sobre ideias ou projetos.

## Parte 3: espelho na conversa

Às vezes, abaixo da resposta, aparece uma caixa "Pelo seu padrão", separada do texto da IA.

- **Quem escreve:** o Python, a partir das contas do diário. O perfil **nunca** entra no pedido ao modelo, então
  não tem como mudar a resposta, as notas, a avaliação ou o placar.
- **Quando aparece:** só com o diário ligado, no modo Rápido, sem modo de conversa ativo, em mensagens de planejar,
  começar ou decidir ("quero começar", "próximo passo", "vale a pena", "qual escolher"...). No máximo uma vez por
  conversa a cada 24 horas.
- **O que pode dizer**, sempre com o número do diário:
  - um tema que voltou 4 vezes ou mais nas últimas 4 semanas sem nenhuma ideia andar, com a pergunta "O que está
    travando?";
  - o horário em que 60% ou mais das suas ideias andaram, quando você está escrevendo em outro horário.
- **Onde fica:** só na mensagem (no campo de metadados), fora do texto da resposta. Não vai para o Vault nem volta
  para a IA no histórico.

## Parte 4: ciclo de evolução e lembretes

O ciclo do plano: observar, propor e aplicar só com a sua aprovação (`evolucao.py`, com o diário ligado).

- **Pedidos que se repetem:** o Python conta, nas suas mensagens dos últimos 30 dias, pedidos de formato
  ("resumo", "em tópicos", "tabela", "mais curto", "um exemplo", "próximo passo"). Com 5 mensagens ou mais em
  3 conversas ou mais, a tela Espelho pergunta se vira padrão. Com o seu "Sim", vira uma linha de formato no pedido
  à IA (por exemplo, "Termine respostas longas com um resumo de 2 ou 3 linhas"). Nunca entra no modo Avaliar.
- **Ideias paradas:** avaliadas há mais de 14 dias sem uma decisão que as cite, ou no Inbox há mais de 21 dias
  ainda como "nova". A tela pergunta se você quer um lembrete semanal.
- **Lembretes:** os aprovados aparecem numa faixa no alto do app quando vencem. "Feito" empurra para a semana
  seguinte; dá para remover no Espelho.
- **Recusou ("Agora não"):** a mesma sugestão só volta depois de 60 dias. Remover um padrão ou lembrete faz o
  mesmo.
- Fica tudo no `perfil.db`. Mudanças de tela ou de código continuam pelo processo seguro de autoedição.

## Regras que valem para a fase inteira

- **Privacidade** ([PRIVACIDADE.md](PRIVACIDADE.md)): o diário é nível local. A única saída prevista é a leitura
  semanal pelo modelo forte (Claude ou Gemini), na parte 2. Nunca vai para modelos gratuitos, buscadores, notas,
  decisões, SPECs ou documentação.
- **Anti-viés:** o perfil só descreve padrões. Não muda notas de 1 a 10, o placar da matriz nem a análise do
  projeto. Ele registra como a pessoa é, não como deveria ser.

## Sobre a branch `marcos`

O commit "Cérebro adaptativo: perfil evolutivo" (18/12) grava preferências na `MEMORIA.md` do Vault e pede que
cada resposta se ajuste ao perfil. É uma personalização do Marcos e segue na branch dele. A Fase 7 é separada:
o perfil fica fora do Vault e não muda a análise.
