# Guia de uso do Pegasus

Como operar o Pegasus no dia a dia, do jeito que você usa o Claude, e o que ele faz de diferente.

## Em uma frase

O Pegasus é uma secretária que mora no seu PC: conversa com os modelos de IA que você tiver chave, mas
lembra de tudo pelo seu Vault do Obsidian, calcula as decisões no Python (e não no palpite do modelo) e
confere o que o modelo diz antes de te entregar.

## Antes de usar: o mínimo

1. **Uma chave de IA** em Configurações › Chaves de IA. Com Claude ou Gemini a conversa é boa; só com o
   Groq ela funciona, mas é mais fraca e não recebe o seu perfil.
2. **O Vault** do Obsidian no `OBSIDIAN_VAULT_PATH`.
3. Abra **Status do Pegasus** (barra lateral). Ele mostra peça por peça o que funciona, o que falta
   configurar e como resolver. Quando o chat falha, o aviso embaixo da mensagem diz o motivo e leva para lá.

## O caminho de um pedido

Quando você manda uma mensagem, acontece isto, nesta ordem:

1. **Roteador** (Python, sem custo): decide se a pergunta pede raciocínio curto ou longo. Palavras de
   decisão, dinheiro, contrato, saúde, comparação ou mensagens longas viram "longo". O botão **Pensar mais**
   força o longo.
2. **Montador de contexto** (Python): junta só o que importa, em camadas separadas: memória (`MEMORIA.md`),
   índice do Vault, notas fixadas, notas mais parecidas com a pergunta (busca por significado e por palavra),
   a cópia do Notion, as fichas da biblioteca e as instruções do projeto. Cada pedaço leva uma etiqueta
   (`N1`, `N2`...) para virar fonte citada.
3. **Regra de privacidade**: cada pedaço tem um nível (público, forte, perfil). O Python só manda para cada
   modelo o que ele pode receber (docs/PRIVACIDADE.md). O Groq nunca recebe o seu perfil.
4. **Cadeia de modelos**: tenta o modelo escolhido (`CHAT_PROVEDOR`, ou o seletor da tela); se ele cair,
   passa para o próximo. Sem cota ou acima do limite mensal, o pago sai da fila.
5. **O modelo escreve e pode usar ferramentas**: criar nota, atualizar nota (você aprova antes), atualizar a
   memória, pesquisar na web, ler arquivos nas pastas liberadas, pedir para rodar comando (você aprova).
6. **Python confere**: as fontes citadas viram links; o placar das ideias é calculado pelo Python
   (retorno 45%, velocidade 35%, esforço 20%), nunca pelo modelo; em raciocínio longo, o **conferente** (um
   segundo modelo) checa se as afirmações batem com as notas e avisa na resposta se não baterem.
7. **Depois da resposta**: se o diário do espelho estiver ligado, ele anota só sinais (horário, tema,
   energia), nunca o texto.

## Qual modelo entra quando

| Trabalho | Quem faz | Por quê |
| --- | --- | --- |
| Conversa e decisão | Orquestrador: Claude Opus, ou Gemini, ou Groq (o que tiver chave, na ordem escolhida) | É quem pesa e responde |
| Conferir a resposta | Especialista: Claude Sonnet (no Gemini, o mesmo modelo) | Segunda opinião barata |
| Retrato semanal do espelho | Especialista, só modelo forte | Perfil nunca vai para o Groq |
| Pesquisa na web: plano, filtro, resumo | Auxiliar: Groq (grátis) | Achar e organizar não precisa de julgamento |
| Pesquisa sobre dinheiro, saúde ou contrato | Modelo forte faz tudo | Assunto sério |
| Ditado | Groq Whisper | Rápido e grátis |
| Ler em voz alta | Kokoro no PC, ou a voz do navegador | Sem internet |
| Imagem e vídeo | Gemini (pago, com confirmação) ou ComfyUI (local) | Você escolhe |

## Os modos

- **Rápido** (padrão): conversa do dia a dia, captura de ideias, perguntas sobre as notas.
- **Avaliar & Decidir**: dá notas às ideias e monta a matriz; o placar é sempre do Python.
- **Modos de conversa** (menu +): Estudo, Socrático, Literário, Criativo, Visionário, Filosófico, Crítico e
  Conversa livre. Mudam o ângulo de olhar, não os fatos, e nunca mexem no placar (docs/MODOS.md).
- **Conselho**: passa uma ideia por vários modos em fila (entender, ampliar, questionar) e dá a opinião no fim.
- **Óticas**: lista as perguntas essenciais antes de construir uma ideia e separa o que só você sabe do que
  dá para pesquisar.
- **Pensar mais**: força raciocínio longo; o conferente entra quando a resposta usa notas.

## Uso do dia a dia

| Quero... | Faça |
| --- | --- |
| Anotar uma ideia | Escreva ou dite "anota: ...". Vai para o `01-Inbox`. |
| Perguntar sobre minhas notas | Pergunte normalmente; as fontes aparecem embaixo da resposta. |
| Fixar notas na conversa | Fixe pelo painel do Vault; elas entram sempre no contexto. |
| Saber algo atual | Pergunte; a pesquisa na web entra sozinha (ou peça "pesquisa a fundo"). |
| Decidir entre ideias | Use Avaliar & Decidir. |
| Mexer em arquivos ou rodar comando | Libere a pasta em Configurações › Mãos; cada escrita e comando pede aprovação. |
| Trabalhar num projeto | Crie um projeto com instruções, arquivos e notas fixas. |
| O que meus livros dizem | Biblioteca: as fichas entram com livro e página. |
| Usar no celular | Tailscale + senha (docs/CELULAR.md); ideias do celular com o PC desligado vão pela pasta de pendentes. |

## Pegasus e Claude: o que é diferencial e o que é igual

| Igual ao Claude (o Pegasus usa o modelo para isso) | Diferencial do Pegasus |
| --- | --- |
| Conversar, explicar, escrever, resumir | Memória de verdade no seu Vault: lê as notas reais a cada mensagem, sem inventar notas |
| Ler e comentar arquivos | Fontes citadas e conferidas pelo Python; conferente que avisa quando a resposta não bate com as notas |
| Pesquisar na web | Placar de decisão calculado no Python (retorno × velocidade × esforço) |
| Rodar código e comandos | Regra de privacidade por pedaço de contexto; modelo fraco nunca recebe o perfil |
| Projetos com instruções | Vários modelos na mesma conversa, com reserva automática e limite de gasto mensal |
| Gerar imagem | Modos de conversa, Conselho e Óticas, com referências que só valem depois que você aprova |
| | Espelho: diário de sinais, termômetro e retrato semanal, com regra anti-viés |
| | Ditado, voz local, pasta de pendentes do celular e acesso pelo Tailscale |
| | Tudo local: dados no PC, Vault no Obsidian, nada fica preso num serviço |

Na prática: para uma pergunta solta e difícil, o Claude direto é tão bom quanto. O Pegasus vale quando a
resposta depende do que **você** já pensou, anotou e decidiu, quando a decisão precisa de um placar que não
muda com o humor do modelo, e quando você quer controlar o que sai do PC.

## Quando algo falha

1. Leia o aviso embaixo da mensagem: ele diz o que houve e como resolver.
2. Abra **Status do Pegasus**: cada peça mostra o que falta e o nome da configuração.
3. Para conferir se uma chave ainda vale, use **Testar** em Configurações.
4. O erro técnico completo fica em "Ver detalhes" no aviso e no `pegasus.log`, na pasta de dados.
