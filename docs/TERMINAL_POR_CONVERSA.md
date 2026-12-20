# Terminal por conversa e por projeto (especificação, Fase 6)

> Status: **em implementação na Fase 6.** Decidido pelo Lucas: painel **embaixo** da conversa e encerramento
> depois de **60 minutos sem janela aberta** (`TERMINAL_OCIOSO_MIN`). PR 1 (pasta vinculada e painel encaixado)
> PR 2 (sessões que sobrevivem) e PR 3 (Claude Code e proteções) prontos. Funcionalidade geral: vai para a `main` por PR e vale para as duas branches pessoais.

## 1. Objetivo

Cada conversa e cada projeto ganha o **seu próprio terminal**, sempre visível na tela, que abre na **pasta
vinculada** àquela conversa ou projeto. Nesse terminal a pessoa pode rodar o `claude` (Claude Code) usando a
**assinatura dela** (login claude.ai), nunca a chave de API do Pegasus.

Hoje (Fase 4) já existe um terminal real (`maos/pty_terminal.py`, WebSocket `/api/terminal/ws`, tela
"Terminal e editor"), mas ele:

- fica numa tela separada, não junto da conversa;
- começa numa pasta escolhida na hora, sem saber de que conversa ou projeto se trata;
- morre quando a tela fecha ou o WebSocket cai (não dá para sair e voltar);
- tem limite fixo de 3 sessões.

Esta especificação estende esse terminal. A regra da Fase 4 continua: **o que a pessoa digita roda direto; o
que a IA do Pegasus quiser rodar continua sendo pedido com aprovação** (`maos/terminal.py`).

## 2. Necessidades

### N1. Pasta vinculada (registro da conversa e do projeto)

- Projeto ganha o campo `pasta`; conversa ganha o campo `pasta`.
- **Herança:** conversa dentro de um projeto usa a pasta do projeto, a menos que tenha a própria. Conversa solta
  sem pasta usa a primeira pasta permitida e mostra "sem pasta vinculada · escolher".
- A pasta é guardada como **caminho relativo com apelido** (`meu-projeto/src`), igual ao que a IA já usa. Nunca
  o caminho completo (ele tem o nome do usuário do Windows).
- Só vale pasta **dentro de `MAOS_PASTAS`** (ou uma das cópias da autoedição). Escolha pela mesma listagem do
  editor (`GET /api/maos/pasta`), sem campo de texto livre.
- Se a pasta deixar de ser permitida ou sumir, o vínculo fica guardado, mas o terminal não abre e mostra o motivo
  ("a pasta saiu da lista de permitidas").
- Onde aparece: cabeçalho da conversa ("Pasta: meu-projeto/src ▾") e tela do projeto (campo "Pasta do projeto").

### N2. Terminal sempre visível

- Painel encaixado **embaixo** da conversa e da tela do projeto (como o terminal do VS Code), com recolher e
  expandir. A altura e o estado (aberto/recolhido) ficam salvos por navegador.
- Atalho `Ctrl+'` alterna o painel.
- Barra do painel: pasta atual, estado (conectado, reconectando, encerrado), botões **Claude Code**,
  **Continuar Claude Code**, **Reiniciar** e **Encerrar**.
- A tela "Terminal e editor" da Fase 4 continua, para terminais avulsos.

### N3. Uma sessão por conversa e por projeto, que sobrevive à troca de tela

- Cada terminal tem uma **chave**: `chat:<id>`, `projeto:<id>` ou `avulso:<n>`.
- Fechar a aba, trocar de conversa ou cair o WebSocket **não mata o shell**. Ao voltar, a interface reconecta
  pela chave e recebe o histórico guardado (últimos `TERMINAL_BUFFER_KB`, padrão 256 KB) antes da saída nova.
- O shell só é encerrado quando:
  - a pessoa clica em **Encerrar**;
  - a conversa ou o projeto é excluído;
  - fica `TERMINAL_OCIOSO_MIN` minutos (padrão 60) **sem nenhuma janela conectada**;
  - o Pegasus fecha ou reinicia (inclusive pela autoedição).
- Encerrar mata a **árvore inteira** de processos (no Windows, `taskkill /T`), para não sobrar `claude`, `node`
  ou `pwsh` órfão.
- Limite configurável `TERMINAL_MAX_SESSOES` (padrão 6). Ao bater o limite, a mensagem lista os terminais
  abertos e oferece encerrar o mais antigo sem janela.
- Uma chave tem no máximo **uma janela escrevendo** por vez. Uma segunda janela na mesma chave entra só
  olhando, com o botão "Assumir".
- A lista dos terminais abertos aparece na tela Computador (chave, pasta, desde quando, se há janela).

### N4. Claude Code com a assinatura

- **Detecção:** o Pegasus procura o `claude` no `PATH` (instalador oficial: `irm https://claude.ai/install.ps1 | iex`,
  ou `winget install Anthropic.ClaudeCode`). Se não achar, aceita `CLAUDE_CODE_CAMINHO` no `.env`. Sem o
  binário, o botão vira "Como instalar" com o link da documentação oficial.
- **Botão Claude Code:** escreve `claude` + Enter no terminal daquela conversa. É um clique da pessoa, então vale
  como digitado por ela. **Continuar Claude Code** escreve `claude --continue`, que retoma a última sessão do
  Claude Code **naquela pasta**; por isso cada conversa com sua pasta tem seu próprio histórico no Claude Code.
- **Assinatura, não API:** pela ordem de credenciais do Claude Code, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_API_KEY`
  e as variáveis de nuvem ganham do login claude.ai. O ambiente do terminal **remove** essas variáveis (além das
  chaves que já remove hoje):
  `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_BASE_URL`, `CLAUDE_CODE_USE_BEDROCK`,
  `CLAUDE_CODE_USE_VERTEX`, `CLAUDE_CODE_USE_FOUNDRY`.
  Assim a chave do `.env` do Pegasus nunca vira cobrança por API no Claude Code.
- **Indicador de login:** `GET /api/terminal/claude` roda `claude auth status` com o mesmo ambiente do terminal
  e mostra um selo: "Assinatura (claude.ai)" em verde; "Sem login, rode /login" em amarelo; "Usando chave de
  API" em vermelho, com a explicação (o `authMethod` é `api_key`, `api_key_helper` ou `third_party`, que vem
  de configuração do próprio Claude Code, fora do Pegasus). O Pegasus nunca lê nem guarda o token.
- O login é feito uma vez, pela própria pessoa, dentro do terminal (`/login` no Claude Code). O Pegasus não
  automatiza o login.

### N5. Enviar trecho do terminal para a conversa (opcional, recomendado)

- A pessoa seleciona um trecho do terminal e clica **Enviar para a conversa**. O trecho entra no campo de
  mensagem (passa pelo `config.redact`), para ela revisar antes de mandar.
- Nada da saída do terminal vai para um modelo sem esse clique.

### N6. Registro

- `maos/registro.jsonl` ganha `terminal_aberto`, `terminal_reconectado`, `terminal_fechado` (com motivo:
  pessoa, ocioso, exclusão, desligamento) e `claude_code_iniciado`, sempre com a chave e a pasta relativa.
- **Nunca** registra o que foi digitado nem a saída.

### Fora desta etapa

- A IA do Pegasus mandar tarefas para o Claude Code. Se vier, será um tipo novo de pedido com aprovação
  (`rodar_claude_code`), com o texto do pedido no card, e pede nova especificação.
- Abrir o Claude Code no app desktop (`claude --desktop`) e o app Tauri.

## 3. Segurança

| # | Risco | Regra |
|---|---|---|
| S1 | Uma página qualquer no navegador abrir um shell | Mantém a checagem de `Host` e `Origin` (só `127.0.0.1`/`localhost` na porta do Pegasus) também na reconexão. A chave da sessão não substitui essa checagem. |
| S2 | Pasta vinculada apontar para fora | Só pastas dentro de `MAOS_PASTAS`, conferidas de novo **a cada abertura** pelo `resolver` (que já nega atalhos e links simbólicos que saem da pasta). Raiz de disco nunca vale. |
| S3 | Claude Code cobrar pela chave de API do Pegasus | Ambiente do terminal sem as chaves e sem as variáveis que desviam do login (N4). Teste automático confere. |
| S4 | IA ler o login do Claude Code | Hoje `.credentials.json` **não** cai na lista de segredos (a regra pega `credentials.json`, sem o ponto). Corrigir: `.credentials.json` vira segredo, e a pasta `.claude` do perfil (`~/.claude`) nunca vale como pasta permitida. |
| S5 | IA ganhar poder pelo Claude Code | A IA do Pegasus fica **proibida de escrever** em `.claude/` e em `CLAUDE.md` dentro das pastas (mudaria as permissões ou as instruções do Claude Code que a pessoa vai rodar). Leitura continua livre. |
| S6 | IA digitar no terminal | Não existe ferramenta da IA que escreva no terminal. Só a pessoa (teclado ou botões). Teste confere que nenhuma ferramenta registrada chega à sessão. |
| S7 | Saída do terminal vazar para um modelo | Saída só sai pelo clique de N5, passa pelo `redact` e segue a regra de privacidade: nível **forte**, nunca vai para o Groq. |
| S8 | Processos órfãos e consumo | Limite de sessões, buffer limitado, encerramento por ociosidade, mata a árvore de processos, encerra tudo ao desligar. |
| S9 | Botão iniciar o Claude Code sem as permissões dele | O botão nunca passa `--dangerously-skip-permissions` nem muda o modo de permissão. O que a pessoa digitar por conta própria é escolha dela. |
| S10 | Repositório público | Nada de caminho pessoal no código, testes ou docs. Configurações novas só no `.env`. |

## 4. Mudanças técnicas previstas

| Onde | O quê |
|---|---|
| `chat_store.py` | Colunas `pasta` em `chats` e `projects` (migração com `_migrate`). Excluir conversa ou projeto avisa o gerenciador de terminais. |
| `projetos.py` | Validar e salvar `pasta`; função `pasta_efetiva(chat)` com a herança. |
| `maos/pty_terminal.py` | `Gerenciador` de sessões por chave: buffer circular, janela escritora, ociosidade, limite configurável, encerrar árvore. Ambiente sem as variáveis de S3. |
| `maos/permissoes.py` | `.credentials.json` como segredo; `.claude/` e `CLAUDE.md` só leitura para a IA; recusar `~/.claude` como raiz. |
| `server.py` | `WS /api/terminal/ws?chave=chat:<id>` (mantém `?pasta=` para avulsos), `GET /api/terminal/sessoes`, `DELETE /api/terminal/sessoes/<chave>`, `GET /api/terminal/claude`, `PATCH` de conversa e projeto aceitando `pasta`. |
| `config.py` / `.env.example` | `TERMINAL_MAX_SESSOES=6`, `TERMINAL_OCIOSO_MIN=60`, `TERMINAL_BUFFER_KB=256`, `CLAUDE_CODE_CAMINHO=` (vazio = procurar no PATH). |
| `ui/` | `TerminalDock.tsx` (painel encaixado), seletor de pasta no cabeçalho da conversa e na tela do projeto, `terminalws.ts` com chave e reconexão, selo do Claude Code, lista de terminais na tela Computador. |
| `docs/MAOS.md` | Seção nova explicando o terminal por conversa e o Claude Code. |

Plano em 3 PRs pequenos, cada um usado no dia a dia antes do próximo:

1. **Pasta vinculada e painel encaixado** (N1, N2, S2), ainda com o terminal de hoje.
2. **Sessões que sobrevivem** (N3, N6, S1, S8).
3. **Claude Code e proteções** (N4, N5, S3 a S7, S9).

## 5. Testes

### Automáticos (Python, `tests/test_fase6_terminal.py`)

1. Conversa sem pasta, dentro de projeto com pasta: `pasta_efetiva` devolve a do projeto; com pasta própria, a própria.
2. Vincular pasta fora de `MAOS_PASTAS`, com `..`, ou por link simbólico que sai: recusa.
3. Pasta removida da lista depois do vínculo: abrir o terminal devolve erro com o motivo, sem abrir shell.
4. Migração: banco antigo sem a coluna `pasta` sobe sem erro e mantém as conversas.
5. Sessão por chave: escrever `echo marca`, desconectar, reconectar pela mesma chave e receber `marca` no histórico.
6. Buffer passa de `TERMINAL_BUFFER_KB`: guarda só o final.
7. Limite de sessões: a sessão N+1 é recusada com a lista das abertas.
8. Ociosidade (relógio falso): sem janela por `TERMINAL_OCIOSO_MIN`, a sessão é encerrada e registrada como "ocioso".
9. Excluir a conversa encerra o terminal dela.
10. Encerrar mata os filhos (no Linux, um `sleep` filho some do `ps`).
11. Segunda janela na mesma chave entra só olhando; "Assumir" troca a escritora.
12. Ambiente do terminal: com as seis variáveis de S3 e as chaves do Pegasus definidas, nenhuma aparece no `env` do shell.
13. Detecção do Claude Code: com um `claude` falso no `PATH`, a rota responde instalado; com `CLAUDE_CODE_CAMINHO`, usa ele; sem nada, "não instalado".
14. Selo de login: `claude` falso devolvendo `authMethod` `claude.ai`, `none` e `api_key` gera os três selos.
15. WebSocket com `Origin` de outro site, na abertura e na reconexão por chave: fechado com 1008.
16. Permissões: `.credentials.json` negado para ler; escrita da IA em `.claude/settings.json` e `CLAUDE.md` negada; `~/.claude` recusada como pasta permitida.
17. Nenhuma ferramenta da IA chega ao gerenciador de terminais.
18. Registro: tem abertura, reconexão e fechamento com chave e pasta; não tem o texto digitado.

### Automáticos (interface, vitest)

1. `urlTerminal` monta `?chave=chat:<id>`.
2. O painel guarda altura e estado recolhido.
3. Botão Claude Code envia `claude\r`; Continuar envia `claude --continue\r`.
4. Reconexão com espera crescente quando o WebSocket cai, e "encerrado" quando o servidor manda `fim`.

### Testes de conexão no Windows do Lucas (manual, antes do merge de cada PR)

1. Vincular uma pasta a um projeto, abrir uma conversa nele: o terminal aparece embaixo e `Get-Location` mostra a pasta.
2. Rodar `ping -t 127.0.0.1`, trocar para outra conversa e voltar: o ping continua e o histórico está lá.
3. Fechar a aba do navegador e abrir de novo em 5 minutos: o terminal reconecta na mesma sessão.
4. `echo $env:ANTHROPIC_API_KEY` no terminal: vazio.
5. Clicar em **Claude Code**: abre na pasta certa; `/status` mostra login claude.ai (assinatura), não chave de API. O selo está verde.
6. Sair do Claude Code, clicar em **Continuar Claude Code**: volta para a conversa anterior daquela pasta.
7. Duas conversas com pastas diferentes, cada uma com seu Claude Code aberto ao mesmo tempo, sem misturar.
8. Abrir um arquivo `.html` qualquer no navegador que tente conectar em `ws://127.0.0.1:<porta>/api/terminal/ws`: recusado.
9. Fechar o Pegasus: no Gerenciador de Tarefas não sobra `pwsh`, `powershell`, `claude` ou `node` aberto por ele.
10. Pedir à IA do Pegasus para "rodar um comando": continua aparecendo o card de aprovação, nada vai para o terminal encaixado.

## 6. Texto proposto para o PEGASUS-REFINAMENTO.md

(Proposta para o Lucas aprovar; o arquivo não foi alterado.)

Na seção **Terminal e editor dentro do app**, acrescentar:

> - **Terminal por conversa e por projeto (Fase 6):** cada conversa e cada projeto tem o próprio terminal,
>   sempre visível embaixo da conversa, aberto na pasta vinculada a ela (a conversa herda a do projeto). O
>   terminal continua vivo ao trocar de tela e volta com o histórico. Um botão abre o Claude Code naquela pasta
>   com a assinatura da pessoa: o terminal nunca leva a chave de API do Pegasus. Especificação em
>   `docs/TERMINAL_POR_CONVERSA.md`.

Na tabela de fases, linha **6. Modos e Conselho**, coluna "Entregas principais", acrescentar ao final:

> , terminal por conversa e por projeto com Claude Code pela assinatura
