# Espelho e evolução (Fase 7)

O plano (Notas de refinamento, "Espelho e termômetro de perfil" e "Ciclo de evolução") pede que o Pegasus
trace e atualize o perfil do usuário com o tempo, para autoconhecimento, sem diagnóstico e sem mudar o projeto.
A fase vem em 4 partes:

| Parte | O que faz | Situação |
|---|---|---|
| 1. Diário de sinais | Anota sinais de cada mensagem num banco local | **feita** (`perfil.py`, tela Espelho) |
| 2. Retrato semanal e termômetro | O modelo forte lê o resumo do diário uma vez por semana; o termômetro compara a semana com o normal | a fazer |
| 3. Espelho na conversa | O perfil aparece só como comentário separado ("Pelo seu padrão: ...") | a fazer |
| 4. Ciclo de evolução e lembretes | Sugestões que só valem com o seu ok, e lembretes no app | a fazer |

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
