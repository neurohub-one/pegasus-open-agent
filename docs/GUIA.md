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
   as fichas da biblioteca e as instruções do projeto (o Notion saiu na Fase 3: o Obsidian é a única fonte). Cada pedaço leva uma etiqueta
   (`N1`, `N2`...) para virar fonte citada.
3. **Regra de privacidade**: cada pedaço tem um nível (público, forte, perfil). O Python só manda para cada
   modelo o que ele pode receber (docs/PRIVACIDADE.md). O Groq nunca recebe o seu perfil.
4. **Cadeia de modelos**: tenta o modelo escolhido (`CHAT_PROVEDOR`, ou o seletor da tela); se ele cair,
   passa para o próximo. Sem cota ou acima do limite mensal, o pago sai da fila.
5. **O modelo escreve e pode usar ferramentas**: criar nota, atualizar nota (você aprova antes), atualizar a
   memória, pesquisar na web, ler arquivos nas pastas liberadas, pedir para rodar comando (você aprova).
6. **Python confere**: as fontes citadas viram links; o placar das ideias é calculado pelo Python
   (retorno 45%, velocidade 35%, esforço 20%), nunca pelo modelo, numa etapa própria de avaliação antes de gravar;
   em raciocínio longo, o **conferente** (um segundo modelo) checa se as afirmações batem com as notas e avisa na
   resposta se não baterem. Se a resposta veio de um modelo gratuito de fora porque o principal caiu, a mensagem
   avisa (`MODELOS_RESERVA=privados` evita isso).
7. **Depois da resposta**: se o diário do espelho estiver ligado, ele anota só sinais (horário, tema,
   energia), nunca o texto.

Por baixo, desde a Fase 3, esse caminho é um fluxo de quatro etapas com o mesmo contrato de entrada e saída
(`preparar -> conversar -> revisar -> entregar`, docs/CONTRATOS.md 7.2). Se uma nota que o Pegasus gera (conversa,
ficha de livro) foi editada por você no Obsidian, a sua edição fica e a versão nova vai para uma cópia; uma barra
discreta no topo da tela avisa, com **Abrir as duas** e **Dispensar**.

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
| Escolher raciocínio curto ou longo | Roteador: regras em Python, sem modelo | Sem custo e sempre igual |
| Resumir conversa importada de outro chat | Modelo rápido (Claude Haiku) | Resumir não precisa de modelo forte |

## Os modos

- **Rápido** (padrão): conversa do dia a dia, captura de ideias, perguntas sobre as notas.
- **Avaliar & Decidir**: dá notas às ideias e monta a matriz; o placar é sempre do Python.
- **Modos de conversa** (menu +): Estudo, Socrático, Literário, Criativo, Visionário, Filosófico, Crítico e
  Conversa livre. Mudam o ângulo de olhar, não os fatos, e nunca mexem no placar (docs/MODOS.md).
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
| Usar no celular | Tailscale + senha (docs/CELULAR.md), com o PC ligado. |

## Pegasus e Claude: o que é diferencial e o que é igual

| Igual ao Claude (o Pegasus usa o modelo para isso) | Diferencial do Pegasus |
| --- | --- |
| Conversar, explicar, escrever, resumir | Memória de verdade no seu Vault: lê as notas reais a cada mensagem, sem inventar notas |
| Ler e comentar arquivos | Fontes citadas e conferidas pelo Python; conferente que avisa quando a resposta não bate com as notas |
| Pesquisar na web | Placar de decisão calculado no Python (retorno × velocidade × esforço) |
| Rodar código e comandos | Regra de privacidade por pedaço de contexto; modelo fraco nunca recebe o perfil |
| Projetos com instruções | Vários modelos na mesma conversa, com reserva automática e limite de gasto mensal |
| | Modos de conversa: ângulos diferentes que nunca mexem no placar |
| | Espelho: diário de sinais, termômetro e retrato semanal, com regra anti-viés |
| | Ditado, voz local e acesso pelo Tailscale |
| | Tudo local: dados no PC, Vault no Obsidian, nada fica preso num serviço |

Na prática: para uma pergunta solta e difícil, o Claude direto é tão bom quanto. O Pegasus vale quando a
resposta depende do que **você** já pensou, anotou e decidiu, quando a decisão precisa de um placar que não
muda com o humor do modelo, e quando você quer controlar o que sai do PC.

## Trazer os 6 agentes do OpenCode para o repositório (uma vez, no seu PC)

Os 6 agentes (`gerente`, `estrategista`, `copy`, `pesquisador`, `dev`, `revisor`) vivem na pasta de agentes do
OpenCode (`OPENCODE_AGENTS_DIR`). Este passo a passo guarda uma cópia limpa deles em `agentes/opencode/` e junta o
antigo agente Vídeo no Copy. Rode no PowerShell, na pasta do app, com o Pegasus fechado ou aberto (tanto faz).

1. **Simulação** (não grava nada):

   ```powershell
   python scripts/trazer_agentes_opencode.py --fundir-video
   ```

   Confira a saída: deve aparecer "Gravaria" para os 6 arquivos e nenhum "Aviso". Um aviso de "trecho suspeito"
   quer dizer que sobrou chave ou caminho do PC depois da limpeza: limpe o arquivo na pasta do OpenCode e rode de
   novo. "video.md não existe" quer dizer que a fusão já foi feita ou que o arquivo já foi apagado.

2. **Revisão manual** (o script não substitui o seu olho):
   - o `copy.md` que será gravado tem, no fim, a marca `<!-- pegasus: fundido do video.md (Fase 3) -->` e a seção
     "Roteiros de vídeo (instruções do antigo agente Vídeo)" com o que vale a pena do `video.md` (formato de
     roteiro, duração, chamada para ação); corte o que repetir o próprio Copy;
   - nenhum arquivo tem chave de API, token ou senha (`sk-...`, `gsk_...`, `nvapi-...`), caminho com o seu nome de
     usuário (`C:\Users\<nome>\...`), nome de cliente ou e-mail. Onde havia chave deve estar `<CHAVE_REMOVIDA>`;
     onde havia caminho, `<PASTA_DO_USUARIO>`.

3. **Gravação**:

   ```powershell
   python scripts/trazer_agentes_opencode.py --fundir-video --gravar
   ```

   Abra os 6 arquivos em `agentes/opencode/` e repita a revisão do passo 2 nos arquivos gravados. O script não
   mexe na pasta do OpenCode: para o OpenCode usar o Copy fundido, copie `agentes/opencode/copy.md` de volta para
   a pasta de agentes do OpenCode e, só depois de conferir, apague o `video.md` de lá.

4. **Sanity check e limpeza opcional**:

   ```powershell
   git switch -c agentes-opencode            # nunca direto na main (veja BRANCHES.md)
   git add agentes/opencode
   python scripts/check_secrets.py --staged  # tem que terminar sem nenhum achado
   uv run python -m unittest discover -s tests
   ```

   Não há linter configurado no projeto: o `check_secrets.py` e os testes são a verificação. Depois, faça o commit
   e abra o PR para a `main` (ajuste só seu, como um modelo pago, vai para a sua branch pessoal).

   Limpeza opcional do Notion (o Pegasus não usa mais nada disso desde a Fase 3 e não apaga sozinho). Confira o
   caminho antes; `-Confirm` pergunta antes de apagar:

   ```powershell
   # Pasta de dados: PEGASUS_DATA_DIR do .env; sem ela, %LOCALAPPDATA%\Pegasus
   Remove-Item -Recurse -Confirm "$env:LOCALAPPDATA\Pegasus\indice-notion"
   ```

   O cofre antigo do Notion no disco (a pasta que estava em `NOTION_VAULT_PATH`) só pode ser apagado depois de
   conferir que tudo o que importa já está no cofre do Obsidian; na dúvida, mova a pasta para fora do OneDrive em
   vez de apagar. As linhas `NOTION_API_TOKEN`, `NOTION_WORKSPACE_ID` e `NOTION_VAULT_PATH` podem sair do `.env`
   (o Pegasus já as ignora). Apague também o token no site do Notion se ele não for usado em mais nada.

## Testar o navegador só de leitura (Fases 5 e 6, no seu PC)

O OpenCode Navegador vem **desligado**. Ele só abre e lê páginas públicas: nunca clica, digita, envia, baixa ou
entra em conta, e para quando o site mostra CAPTCHA, 403 ou 429. Ainda não aparece no chat. Ligado, ele vira a
última reserva da pesquisa: só lê as páginas que os outros leitores não conseguiram (no máximo 3 por pesquisa,
devagar de propósito). Para testar à mão:

1. Instale o navegador (uma vez): `uv sync --extra navegador` e `uv run playwright install chromium`.
2. No `.env`, troque para `NAVEGADOR=ligado`.
3. Rode `uv run python navegador_executor.py https://example.com` (ou `... --extrair h1`). Sai o texto da página e
   o caminho do log (`navegador/<sessao>.jsonl` na pasta de dados).
4. Abra **Status do Pegasus**: o item "Navegador (leitura pública)" diz se está ligado, se o navegador real está
   instalado e quanto log existe.
5. Faça uma pesquisa no chat sobre algo de um site que monta a página por JavaScript. Se o leitor simples não
   conseguir, o navegador tenta (veja o log com nome `pesquisa-...` em `navegador/`).
6. O log gira sozinho (`NAVEGADOR_LOG_MAX_KB`, `NAVEGADOR_LOG_MAX_ARQUIVOS`, `NAVEGADOR_LOG_DIAS` no `.env`).
7. Para desligar de novo: `NAVEGADOR=desligado`. Detalhes em [INTENCAO_E_NAVEGADOR.md](INTENCAO_E_NAVEGADOR.md),
   seções 4 e 5.

## Quando algo falha

1. Leia o aviso embaixo da mensagem: ele diz o que houve e como resolver.
2. Abra **Status do Pegasus**: cada peça mostra o que falta e o nome da configuração.
3. Para conferir se uma chave ainda vale, use **Testar** em Configurações.
4. O erro técnico completo fica em "Ver detalhes" no aviso e no `pegasus.log`, na pasta de dados.
