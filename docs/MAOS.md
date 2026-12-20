# Mãos no computador (Fase 4)

O Pegasus agora age no computador, sempre com a pessoa no controle. Este documento explica as regras de
segurança, como ligar e o ciclo de verificação do OpenCode.

## Como ligar

Em **Configurações > Mãos no computador**, liste as pastas que a IA pode ver, uma por linha (no `.env`:
`MAOS_PASTAS`, separadas por `;`). Vazio = desligado. `MAOS=desligado` desliga de vez, mesmo com pastas.

As ferramentas só entram na conversa quando:
- há pelo menos uma pasta permitida que existe; e
- quem conversa é um modelo forte (Claude ou Gemini). O conteúdo de arquivos e a saída de comandos são nível
  **forte** em [PRIVACIDADE.md](PRIVACIDADE.md): nunca vão para o Groq, nem como reserva.

## Os três níveis

| Nível | O que é | Como funciona |
|---|---|---|
| Livre | Listar pasta, ler arquivo, buscar texto | Roda na hora, só dentro das pastas permitidas |
| Com aprovação | Criar, editar, mover arquivo; rodar comando | Vira um **pedido**. A pessoa vê o diff ou o comando num card e aprova ou recusa, um por um |
| Negado sempre | Fora das pastas, credenciais, comandos perigosos | Nem vira pedido |

Detalhes:
- A IA nunca vê o caminho completo (tem o nome do usuário do Windows). Ela usa o **apelido** da pasta:
  `meu-projeto/src/app.py`. O apelido é o nome da última pasta do caminho.
- Arquivos protegidos, nem para ler: `.env` (o `.env.example` pode), chaves (`*.pem`, `*.key`, `id_rsa`...),
  pastas `.ssh`, `.aws`, `.gnupg` e o próprio `pegasus.db`. A pasta `.git` só pode ser lida.
- Atalhos e links simbólicos que saem da pasta permitida são negados.
- Não existe ferramenta de apagar. Se precisar, a IA pede um comando e explica.
- Comandos sempre bloqueados (`maos/permissoes.py`): formatar ou particionar disco, desligar ou reiniciar,
  registro do Windows, proteções e firewall, contas de usuário, baixar e executar da internet, comandos
  codificados, apagar raiz de disco ou pastas inteiras (`rm -rf /`, `del /s`, `rd /s`), `git push --force`,
  `git clean -fdx`, ler credenciais e criar tarefas agendadas.
- Antes de rodar o que foi aprovado, tudo é conferido de novo: se a pessoa tirou a pasta da lista ou o
  arquivo mudou desde a proposta, nada é feito (o card mostra o motivo).
- O comando roda no PowerShell, sem janela, com tempo limite (`MAOS_TEMPO_LIMITE`, padrão 120 s), sem as
  chaves de API no ambiente e com a saída cortada e sem chaves.
- Pedido não decidido em 24 horas expira.
- No máximo 5 pedidos por mensagem.

## Depois de aprovar

O resultado (gravado, saída do comando, recusado) volta para a IA na mensagem seguinte da mesma conversa.
O botão **Continuar com o resultado** manda essa mensagem por você.

## Registro

Tudo o que a IA leu, propôs e fez fica em `PEGASUS_DATA_DIR/maos/registro.jsonl` (só no computador). O
conteúdo dos arquivos não entra no registro; a saída dos comandos entra resumida e sem chaves.
`GET /api/maos/registro?limite=100` mostra as últimas linhas.

## Ciclo de verificação do OpenCode

1. **Critérios de aceite.** Todo SPEC termina com:
   ```
   ## Critérios de Aceite
   - [comando] python -m pytest -q
   - [arquivo] src/app.py
   - [contem] README.md :: Como instalar
   - [manual] A tela mostra o preço total
   ```
   Caminhos são relativos à pasta de trabalho do SPEC. A prévia do SPEC já vem com essa seção; revise as
   linhas `[comando]` antes de executar, porque **mandar o SPEC é aprovar esses comandos**. A lista de
   comandos bloqueados vale aqui também.
2. **Conferência.** Quando o OpenCode termina, o Python confere `[comando]` (código de saída 0), `[arquivo]`
   e `[contem]`. O modelo forte só julga os `[manual]`; sem modelo forte, eles ficam com ❔ para a pessoa.
3. **Retorno.** Se algo falhar, o Pegasus devolve ao OpenCode, na mesma sessão, com o erro exato (inclusive o
   final da saída do comando). No máximo 3 devoluções; depois para e mostra o que faltou.
4. O resultado aparece como mensagem na conversa do projeto, e a nota do SPEC no Vault ganha
   `conferencia: aprovada` ou `conferencia: falhou`.

SPEC sem a seção `## Critérios de Aceite` não passa pela conferência (o comportamento antigo continua).

## Curadoria dos agentes

Em **Fichas dos agentes** (barra lateral), cada agente tem uma ficha: papel, modelo, ferramentas, permissões,
instruções e entregas no ciclo de verificação. A regra:

| Papel | Modelo recomendado | Exemplos |
|---|---|---|
| Decide | forte | Orquestrador, gerente, estrategista |
| Revisa | forte | Revisor, conferente |
| Executa | qualquer um que dê conta | Dev, copy, vídeo |
| Busca | barato | Pesquisador, auxiliares da pesquisa |
| Resume | barato | Roteador e resumos |

A ficha avisa quando o modelo configurado não bate com o papel. O Pegasus não troca modelo sozinho: para os
agentes do OpenCode, edite o arquivo do agente na pasta de agentes do OpenCode.

**Especialistas salvos:** quando um agente entrega bem (2 ou mais entregas conferidas, sem nenhuma parada),
a ficha oferece salvá-lo como especialista. Também dá para criar um do zero. O botão **Exportar para o
OpenCode** grava `<OPENCODE_AGENTS_DIR>/<id>.md`, e o especialista passa a valer nas execuções de SPEC. O
Pegasus nunca sobrescreve um agente que ele não criou.

## Rotas

| Rota | O que faz |
|---|---|
| `GET /api/maos` | Modo, pastas permitidas (apelido e caminho), se as ferramentas entram na conversa |
| `GET /api/maos/aprovacoes?chat_id=&status=` | Lista os pedidos |
| `GET /api/maos/aprovacoes/<id>` | Um pedido, com diff ou comando e o resultado |
| `POST /api/maos/aprovacoes/<id>/aprovar` | Roda o pedido (409 se já foi decidido) |
| `POST /api/maos/aprovacoes/<id>/recusar` | Recusa |
| `GET /api/maos/registro?limite=` | Últimas linhas do registro |
| `GET /api/agentes` | Fichas dos agentes do Pegasus e do OpenCode e os especialistas salvos |
| `POST /api/agentes/especialistas` | Salva um especialista |
| `DELETE /api/agentes/especialistas/<id>` | Apaga um especialista (o arquivo no OpenCode fica) |
| `POST /api/agentes/especialistas/<id>/exportar` | Grava o especialista na pasta de agentes do OpenCode |

## Terminal e editor (Fase 4, parte 2)

Tela "Terminal e editor" na barra lateral (aparece com as mãos ativas).

- **Terminal:** PowerShell real (pywinpty no Windows; `bash` em Linux/macOS) via WebSocket em
  `/api/terminal/ws?pasta=<apelido>`. Começa na pasta permitida escolhida, no máximo 3 abertos. O ambiente
  não leva as chaves de API. **É o terminal do seu computador: o que você digita roda sem pedir aprovação.**
  O servidor só aceita a conexão se `Host` e `Origin` forem `127.0.0.1`/`localhost` na porta do Pegasus, para
  que uma página qualquer aberta no navegador não consiga abrir um shell.
- **Editor (Monaco):** abre e salva arquivos das pastas permitidas (`GET/PUT /api/maos/arquivo`, listagem em
  `GET /api/maos/pasta`). Ctrl+S salva. O salvamento confere o hash do que foi aberto: se o arquivo mudou
  por fora, recusa em vez de sobrescrever. Os mesmos bloqueios de `.env`, chaves e `.ssh` valem. As
  gravações ficam no registro.

## Autoedição segura

O Pegasus nunca edita o código em uso. Tela "Autoedição":

1. **Nova mudança** cria uma cópia de trabalho (git worktree em `PEGASUS_DATA_DIR/autoedicao/copias/<id>`,
   branch `autoedicao/<id>`), que aparece como pasta permitida `pegasus-<id>`. A IA tem a ferramenta
   `autoedicao_iniciar`; editar a cópia segue o fluxo normal (diff e aprovação por gravação).
2. **Rodar testes** executa `unittest` dentro da cópia, com dados e `.env` descartáveis e sem chaves.
3. **Aplicar e reiniciar** só habilita com testes passando **no estado exato atual** da cópia (hash do
   estado). Faz commit na cópia, `git merge --ff-only` na pasta em uso e reinicia o Pegasus. Exige a pasta em
   uso sem mudanças pendentes.
4. **Reverter** volta a pasta em uso ao commit de antes (só se nada mudou depois) e reinicia.
   **Descartar** apaga a cópia.

A IA não tem ferramenta para testar, aplicar ou reverter: isso é sempre um clique seu. Só os testes de Python
rodam; mudanças em `ui/` não são recompiladas pela autoedição. Se o app não subir depois de aplicar, volte
pelo git (`git reset --hard <commit anterior>`).

Limite: 5 cópias ativas.

## Terminal por conversa e por projeto (Fase 6)

Especificação completa em `docs/TERMINAL_POR_CONVERSA.md`. Em resumo:

- Cada conversa e cada projeto tem uma **pasta vinculada** (escolhida no topo da conversa ou na tela do projeto,
  só dentro de `MAOS_PASTAS`). A conversa herda a pasta do projeto.
- O **terminal fica embaixo da conversa** (Ctrl+' abre e fecha). Ele continua vivo quando você troca de tela ou
  fecha a aba e volta com o histórico. Fecha sozinho depois de `TERMINAL_OCIOSO_MIN` (60) minutos sem nenhuma
  janela aberta, e sempre que o Pegasus fecha. Encerrar mata o shell e tudo o que rodava nele.
- **Claude Code pela assinatura:** os botões escrevem `claude` ou `claude --continue` no terminal. O terminal não
  leva as chaves do Pegasus nem `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_BASE_URL` e as variáveis
  de Bedrock, Vertex e Foundry. O selo mostra se o Claude Code está na assinatura, sem login ou com chave de API.
- **Enviar para a conversa:** o trecho selecionado vai para o campo de mensagem, sem chaves, para você revisar.
- **Proteções novas para a IA:** `.credentials.json` é segredo; `.claude/` e `CLAUDE.md` só podem ser lidos pela
  IA; `~/.claude` nunca vale como pasta permitida. Nenhuma ferramenta da IA escreve no terminal: o que a IA quer
  rodar continua sendo pedido com aprovação.


## Liberar uma pasta colando o caminho

Não precisa mais editar a lista de pastas à mão. Em três lugares dá para colar o caminho de uma pasta e
clicar em **Liberar**:

- no seletor de pasta da conversa ou do projeto ("Pasta: … ▾"): a pasta é liberada e já fica vinculada ali;
- em Configurações › Mãos no computador;
- na tela Terminal e editor, quando ainda não há nenhuma pasta.

Vale o caminho do Explorer (botão direito › **Copiar como caminho**, com aspas), um link `file:///` ou um
caminho com `~`. A pasta precisa existir. Não podem ser liberadas: a raiz de um disco, a pasta do usuário
inteira, pastas do sistema (Windows, Program Files...), a pasta de dados do Pegasus e o perfil do Claude
Code. Rotas: `POST /api/maos/pastas` e `DELETE /api/maos/pastas/{nome}`. Pelo celular, nenhuma das duas
funciona.

## Registro do que foi feito

Em Terminal e editor, **Registro do que foi feito** mostra os últimos eventos de `maos/registro.jsonl`: o
que a IA pediu, o que você aprovou ou recusou, cada comando com o código de saída e o tempo, as falhas com
a mensagem, as pastas liberadas e os terminais abertos e fechados. O conteúdo dos arquivos nunca entra no
registro. O que você mesmo digita no terminal não é registrado (é o seu terminal); o que a IA roda é.
