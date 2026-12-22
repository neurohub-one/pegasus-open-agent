# PROMPT_EVOLUCAO_CLAUDE.md — 2 Prompts Cirúrgicos para o Claude Code

> **Documento histórico.** O estado atual (Fase 3, 22/12/2026): **6 agentes** no OpenCode (`gerente`, `estrategista`, `copy`, `pesquisador`, `dev`, `revisor`; o `video` foi fundido ao `copy` e um pedido com `video` vai para o `copy`); o **Notion saiu**: o cofre do Obsidian é a única fonte; o `--auto` do OpenCode só entra conforme `OPENCODE_AUTO` (padrão `pasta`). Contratos atuais em [CONTRATOS.md](CONTRATOS.md), seção 7.

**Pasta do projeto (rodar o Claude Code aqui):**
`C:\Users\SEU_USUARIO\OneDrive\Documentos\Pegasus\app`

**Vault Obsidian real:**
`C:\Users\SEU_USUARIO\OneDrive\Documentos\Pegasus`

**Assets já preparados no projeto:**
- `static/pegasus-logo.png` (512×512 monocromático em alta definição)
- `static/pegasus.ico` (ícone multi-resolução Windows — já aplicado ao atalho da Área de Trabalho)
- `..\MEMORIA.md` (arquivo inicial de memória persistente)
- `..\03-Decisoes\DOSSIE_TENDENCIAS_IA_2026.md` (já copiado para o Vault oficial)

---

## Como rodar no Claude Code
Abra o PowerShell na pasta do app:
```powershell
cd "C:\Users\SEU_USUARIO\OneDrive\Documentos\Pegasus\app"
claude
```
Rode o **Prompt A** primeiro (deixe terminar e validar os testes) e depois rode o **Prompt B** (pode ser na mesma sessão ou em nova sessão com `/clear`).

---

## PROMPT A — Redesign Preto & Branco + Neon Branco + Zero Emojis + Logo Pegasus

```text
Você está trabalhando no projeto Pegasus dentro de `C:\Users\SEU_USUARIO\OneDrive\Documentos\Pegasus\app` (Vault Obsidian em `C:\Users\SEU_USUARIO\OneDrive\Documentos\Pegasus`).

Execute um redesign visual completo do frontend (`static/index.html`, `static/styles.css`, `static/app.js`) e remova todos os emojis residuais de textos de UI/erro no backend (`server.py`, `groq_client.py`, `brain.py`, `opencode_bridge.py`) sem quebrar nenhum endpoint nem nenhum dos 22 testes existentes.

### Regras visuais absolutas (NÃO negociáveis)
1. **100% Preto & Branco com Neon Branco sutil — ZERO cores:**
   - Canvas principal: `#060608`
   - Superfícies (sidebar, cards, composer, drawers, modais): `#0e0f12` e `#15171c`
   - Bordas: `1px solid rgba(255, 255, 255, 0.08)` (hover: `rgba(255, 255, 255, 0.22)`)
   - Textos: `#ffffff` (primário), `#a1a1aa` (secundário), `#6b7280` (terciário)
   - Acento e brilho **neon branco**: `#ffffff` com `box-shadow: 0 0 18px rgba(255, 255, 255, 0.16)` em foco do composer, botões primários, item ativo e estado de gravação/execução.
   - Remova QUALQUER cor azul, verde, roxa, amarela, laranja ou vermelha do CSS/JS (inclusive nos badges de status, agentes do OpenCode e gravação de microfone — diferencie estados usando contraste branco sólido vs contorno tracejado/opacidade + pulso neon branco).
2. **ZERO emojis em todo o aplicativo:**
   - Remova 100% dos emojis (`🪽`, `💡`, `⚖️`, `🎯`, `🚀`, `⚡`, `🎙️`, `⚙️`, `📥`, `📋`, `📝`, `🧠`, `✍️`, `💻`, `🔍`, `📚`, `🎬`, `✅`, `⚠️`, etc.) do HTML, JS e rótulos de agentes/pastas.
   - Substitua todos por ícones **SVG inline minimalistas monocromáticos** (`width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"`).
3. **Logo real do Pegasus (já existe em `static/`):**
   - Troque o `<link rel="icon">` para `/pegasus.ico`.
   - Topo da sidebar: mostre `/pegasus-logo.png` (26×26 arredondado) + tipografia `PEGASUS` com `letter-spacing: 0.12em`.
   - Estado vazio (Hero central estilo minimalista): exiba `/pegasus-logo.png` (88×88) dentro de um emblema circular com halo **neon branco radial sutil**, título limpo em branco (`PEGASUS` / subtítulo discreto `O que vamos capturar ou decidir hoje?`), o composer escuro minimalista logo abaixo (que acende borda neon branca suave no foco) e **3 cards monocromáticos** clicáveis abaixo do composer:
     1. `Capturar Ideia` — "Anote ou dite uma ideia direto na Inbox do Vault"
     2. `Avaliar & Decidir` — "Compare suas ideias por Retorno, Velocidade e Esforço"
     3. `Executar no OpenCode` — "Transforme uma nota em SPEC e acione sua equipe"
4. **Estrutura limpa (fusão minimalista):**
   - **Sidebar esquerda recolhível (`264px`):** topo com logo + botão recolher, botão `+ Nova conversa` em alto contraste, campo de busca rápida, lista de **Conversas** agrupadas por data (`Hoje`, `Últimos 7 dias`, `Anteriores`), árvore compacta do **Vault** (`01-Inbox`, `02-Ideias-Avaliadas`, `03-Decisoes`, `04-Projetos-OpenCode` com contadores cinza) e rodapé com indicador `Groq` + botão `Configurações`.
   - **Topbar minimalista:** botão expandir (quando recolhida), **seletor de abas `Chat` | `Vault`** (pílula branca sólida com texto preto no ativo; transparente no inativo) e, no **canto superior direito**, pílula fixa **`OpenCode`** com pontinho branco (pulso neon branco quando houver sessão `working` — abre o Drawer OpenCode em 1 clique).
   - **Aba `Vault` (visão monocromática limpa):** quando o usuário clicar em `Vault` na topbar, mostra uma visão em grade/lista limpa de todas as notas agrupadas/filtráveis pelas 4 pastas + busca instantânea + botão `Nova nota`, mantendo o clique na nota abrindo o Drawer de visualização/edição.
5. **Segurança e integridade:**
   - Mantenha 100% dos endpoints de `docs/CONTRATOS.md`, o renderizador Markdown seguro contra XSS, o microfone (`MediaRecorder` → `/api/transcribe`), o Modal de SPEC e o Drawer OpenCode funcionando perfeitamente.
   - Em `brain.py`, corrija a linha 21 do `SYSTEM_PROMPT` removendo o nome incorreto `"do Diego"` (troque por `"pessoal de brainstorm, memória e decisões do usuário"`).

Ao finalizar:
1. Rode `python -m unittest discover -s tests -v` e garanta que todos os 22 testes passem.
2. Verifique com grep/busca que não sobrou nenhum emoji em `static/`.
3. Resuma objetivamente o que foi alterado.
```

---

## PROMPT B — 4 Melhorias Reais do Dossiê (Memória, @nota + Wikilinks, Pipeline 1-Clique e Diff de Edição)

```text
Você está trabalhando no projeto Pegasus em `C:\Users\SEU_USUARIO\OneDrive\Documentos\Pegasus\app` (Vault Obsidian em `C:\Users\SEU_USUARIO\OneDrive\Documentos\Pegasus`).
Mantenha 100% Python 3.11 stdlib (zero pip install), visual 100% Preto & Branco + Neon Branco e zero emojis.

Implemente estas 4 melhorias cirúrgicas e de baixo risco no backend e frontend:

### 1. Memória Persistente Leve (`MEMORIA.md` na raiz do Vault)
- Arquivo já existe em `C:\Users\SEU_USUARIO\OneDrive\Documentos\Pegasus\MEMORIA.md`.
- `vault.py`: adicione `read_memory(vault_path) -> str` (cria padrão se faltar; limita leitura para contexto em ~2.500 chars) e `update_memory(vault_path, content=None, append=None) -> str` (escrita atômica UTF-8).
- `server.py`: adicione `GET /api/vault/memory` (retorna `{"ok": true, "path": "MEMORIA.md", "content": "..."}`) e `PUT /api/vault/memory` (salva edição manual do usuário).
- `brain.py`: injete `<memoria>...</memoria>` no contexto enviado à Groq em toda conversa (antes de `<vault>`), e adicione suporte à ação `{"type": "update_memory", "append": "- ..."}` no bloco `pegasus_action` (para quando o usuário disser *"lembra que eu..."*, *"salva na memória..."*).
- `static/app.js` + `index.html`: adicione um botão discreto `Memória` na sidebar/aba Vault que abre `MEMORIA.md` no Drawer de visualização/edição e salva via `PUT /api/vault/memory`.

### 2. Autocomplete `@nota` no Composer + `[[Wikilinks]]` automáticos no Vault
- **Frontend (`app.js` + `styles.css`):** ao digitar `@` seguido de texto no textarea do composer, abra um popover monocromático acima do campo listando as notas do Vault filtradas pelo título/caminho. Navegação por teclado (`ArrowUp`, `ArrowDown`, `Enter`, `Escape`) ou clique: ao escolher, remove o `@termo` do texto e fixa a nota em `pinned_notes`.
- **Backend (`vault.py`, `brain.py`, `opencode_bridge.py`):**
  - Quando uma nota for criada em `02-Ideias-Avaliadas` ou `03-Decisoes` a partir de notas existentes (ou com `source_notes` / notas fixadas), insira automaticamente uma seção `## Referências` com links reais do Obsidian no formato `[[01-Inbox/nome-sem-extensao]]`.
  - Em `opencode_bridge.py` (`start_run`), inclua `[[caminho-sem-extensao]]` em `## Contexto do Vault` no SPEC e no resumo de entrega (`save_summary`) ligando ao SPEC original.

### 3. Pipeline 1-Clique no Drawer da Nota (`Inbox -> Avaliar -> Decidir -> OpenCode`)
- No rodapé do Drawer de Nota (`index.html` + `app.js`), exiba um botão de próximo passo contextual conforme a pasta da nota aberta:
  - Se `01-Inbox/`: botão **`Avaliar esta ideia`** → fecha o drawer, troca para aba `Chat`, fixa a nota em `pinned_notes`, seleciona modo `avaliar` e preenche o composer com `"Avalie a ideia fixada nos critérios Retorno, Velocidade e Esforço e salve em 02-Ideias-Avaliadas."` (pronto para enviar ou envia direto).
  - Se `02-Ideias-Avaliadas/`: botões **`Comparar & Decidir`** (fixa a nota em modo `avaliar` pedindo matriz comparativa) e **`Executar no OpenCode`** (abre Modal de SPEC já com essa nota selecionada).
  - Se `03-Decisoes/`: botão **`Gerar SPEC OpenCode`** (abre Modal de SPEC já com essa decisão selecionada).

### 4. Confirmação com Preview/Diff antes de sobrescrever nota existente
- Em `brain.py`:
  - `create_note` e `update_note` simples (só `status` ou `append` sem substituir texto) continuam executando automaticamente.
  - Quando o modelo emitir `update_note` com `body` (sobrescrita total de uma nota que já existe no disco), **NÃO sobrescreva silenciosamente**: devolva o item em `pending_updates` na resposta de `POST /api/chat` com `{ "path", "title", "old_content", "new_content" }` (e salve isso no registro da mensagem ou exiba na resposta imediata).
- Em `static/app.js` + `styles.css`:
  - Quando `pending_updates` vier não vazio, renderize um card monocromático abaixo da resposta mostrando o caminho da nota, um diff simples linha a linha (removidas com prefixo `-` e adicionadas com `+` em escala de cinza/branco) e dois botões: **`Aplicar alteração`** (chama `PUT /api/vault/note` e marca como aplicado) e **`Descartar`**.

### Validação obrigatória ao final
1. Adicione testes unitários em `tests/test_backend.py` cobrindo:
   - Leitura/escrita de `MEMORIA.md` e ação `update_memory`.
   - Geração de `[[wikilinks]]`.
   - `update_note` com `body` retornando `pending_updates` sem sobrescrever o arquivo antes da confirmação.
2. Rode `python -m unittest discover -s tests -v` e garanta 100% de aprovação.
3. Confirme que não há nenhum emoji nem regressão nos endpoints existentes.
```


---

## PROMPT C — Gatilho Rápido OpenCode no Chat + Emblema Pegasus sem Quadrado + Pulso Neon Reativo à Voz

```text
Você está trabalhando na pasta local `C:\Users\SEU_USUARIO\OneDrive\Documentos\Pegasus\app`.
Mantenha 100% HTML/CSS/JS vanilla (zero biblioteca externa, respeite a CSP `default-src 'self'`), visual 100% Preto & Branco com Neon Branco sutil e ZERO emojis.

Implemente estas 2 evoluções cirúrgicas em `static/index.html`, `static/styles.css` e `static/app.js` (sem quebrar nenhum endpoint nem nenhum dos 25 testes existentes):

### 1. Gatilho Rápido `OpenCode` no Composer (estilo seletor de modelo) + Preservar Modal Detalhado
- Na barra inferior do composer (`.mode-switch`), adicione a 3ª pílula minimalista ao lado de `Rápido` e `Avaliar & Decidir`:
  - **`OpenCode`** (`data-mode="opencode"`, ícone SVG `rocket`).
- Quando `OpenCode` estiver selecionado:
  - Exiba de forma limpa e integrada logo ao lado das pílulas um mini-seletor monocromático customizado/estilizado de agente (sem cara de `<select>` nativo feio do Windows: fundo `#15171c`, borda `1px solid rgba(255,255,255,0.14)`, texto branco, compacto) preenchido com `state.agents` (padrão `gerente`, fácil de alternar para `pesquisador`, `estrategista`, `copy`, `dev`, `revisor`; o `video` foi fundido ao `copy`), salvando a escolha em `localStorage`.
  - Atualize o placeholder do textarea para `"Envie uma pesquisa ou missão direta para o OpenCode"`.
- **Comportamento ao enviar em modo `opencode` (Enter ou botão Enviar — funciona também com ditado por voz):**
  - NÃO abra o modal de 6 campos. Dispare direto `POST /api/opencode/run` usando:
    - `title`: resumo curto da mensagem (primeiros 54 caracteres limpos)
    - `agent`: agente selecionado no mini-seletor
    - `spec_markdown`: `# Missão Direta\n\n<mensagem do usuário>` (incluindo seção de referências se houver notas fixadas em `state.pinned`)
    - `source_notes`: caminhos de `state.pinned`
    - `workdir`: `state.config.opencode_workdir`
  - Mostre a mensagem do usuário no feed e, logo abaixo, um card monocromático limpo do assistente confirmando o disparo (`Missão enviada ao OpenCode · Agente: <label> · SPEC salvo em <spec_path>`) com dois botões discretos: **`Acompanhar ao vivo`** (abre o Drawer OpenCode focado nessa run) e **`Abrir SPEC`**.
  - Dispare `pollOpencode()` imediatamente para a pílula `OpenCode` no canto superior direito acender o pulso neon branco ao vivo.
- **Preservar os 3 cards do Hero e o Modal detalhado:**
  - Mantenha intactos os 3 cards (`Capturar Ideia`, `Avaliar & Decidir`, `Executar no OpenCode` → continua abrindo o Modal detalhado `Gerar SPEC` para projetos maiores) e o botão de SPEC no Drawer de notas.

### 2. Emblema Pegasus Perfeito (Zero Quadrado) + Pulso Neon Branco Reativo à Voz
- Nota: `static/pegasus-logo.png` já foi recriado como PNG 512×512 de traços brancos em **fundo 100% transparente**.
- **Visual do emblema (`.emblem`, `.emblem-ring`, `.emblem-logo`):**
  - Remova qualquer sensação de quadrado dentro do círculo: `.emblem-ring` com `overflow: hidden`, fundo radial suave que se funde ao canvas (`#060608`), borda fina branca translúcida e `.emblem-logo` (`width: 108px; height: 108px; filter: drop-shadow(0 0 10px rgba(255, 255, 255, 0.25))`) centralizada com respiro elegante.
- **Pulso Neon Branco Reativo à Voz (100% Web Audio API nativa — zero lib externa):**
  - Em `startRecording()`, conecte `rec.stream` a um `AudioContext` + `AnalyserNode` (`fftSize = 256`, `smoothingTimeConstant = 0.78`) e calcule o nível RMS normalizado (`0..1`) via `requestAnimationFrame`.
  - Atualize a variável CSS `--voice-level` (com suavização) no `#hero .emblem` e no `#btn-mic` (para pulsar tanto na tela inicial quanto quando o chat já tem mensagens!).
  - No CSS, quando `.recording` estiver ativo:
    - O anel `.emblem-ring` e o halo `.emblem-halo` expandem e brilham em **neon branco** proporcionalmente a `--voice-level` (escala sutil `1 + level * 0.12`, anel externo pulsante e `drop-shadow` intenso na constelação do Pegasus).
    - O botão `#btn-mic.recording` também pulsa seu anel neon branco acompanhando `--voice-level`.
  - Em `stopStream()` / `onRecordingStop()`, cancele o `requestAnimationFrame`, feche o `AudioContext` com segurança (`try/catch`) e zere `--voice-level` para não vazar memória nem manter o microfone preso.
  - Adicione também um estado sutil `.thinking` no emblema/botão enquanto transcreve ou aguarda resposta.

### Validação obrigatória ao final
1. Rode `python -m unittest discover -s tests -v` e confirme que todos os 25 testes continuam passando.
2. Confirme que não foi inserido nenhum emoji nem cor fora da paleta P&B/neon branco em `static/`.
3. Teste no navegador (ou cheque sintaxe JS sem erros) o seletor `OpenCode` + agente e o estado de gravação/emblema.
```


---

## PROMPT D — Sessões Contínuas do OpenCode no Chat + Seção "Projetos OpenCode" na Sidebar (estilo Claude)

```text
Você está trabalhando na pasta local `C:\Users\SEU_USUARIO\OneDrive\Documentos\Pegasus\app` (Vault Obsidian em `C:\Users\SEU_USUARIO\OneDrive\Documentos\Pegasus`).
Mantenha 100% Python 3.11 stdlib (zero pip install), visual 100% Preto & Branco com Neon Branco sutil e ZERO emojis.

Resolva 3 problemas reais descobertos no uso do modo OpenCode:
1. Conversas disparadas no modo `OpenCode` sumiam ao fechar o chat e nunca traziam a resposta completa do OpenCode para o feed principal.
2. Não era possível continuar conversando na mesma sessão do OpenCode (enviar novas mensagens no mesmo projeto).
3. Disparo rápido no modo `OpenCode` embrulhava perguntas simples como SPEC formal de software, fazendo o agente reclamar de "SPEC incompleto" ou criar código no Vault.

Implemente esta arquitetura limpa e testada:

### 1. Backend: Sessões Contínuas do OpenCode vinculadas ao Histórico (`chat_store.py`, `opencode_bridge.py`, `server.py`)
- **`chat_store.py`:**
  - Adicione migração segura em `init()` na tabela `chats` (usando `PRAGMA table_info(chats)`):
    - `kind TEXT DEFAULT 'chat'` (`'chat'` para conversas Groq ou `'opencode'` para projetos/sessões OpenCode)
    - `pinned INTEGER DEFAULT 0` (permite fixar projetos/conversas no topo, estilo Claude)
    - `opencode_session_id TEXT`
    - `opencode_agent TEXT`
    - `opencode_run_id TEXT`
  - Atualize `list_chats`, `get_chat`, `create_chat` para devolver esses campos, e adicione `update_chat(chat_id, **fields)` (para fixar/desafixar, atualizar `opencode_session_id` e `opencode_run_id`).
- **`opencode_bridge.py`:**
  - Adicione função `chat_turn(cfg: dict, payload: dict) -> dict` para conversa direta e contínua no modo OpenCode:
    - Aceita `chat_id` (opcional), `message` (obrigatório), `agent` (padrão `"pesquisador"` se não informado), `pinned_notes` (lista opcional de caminhos do Vault), `workdir` (opcional).
    - Cria (ou reutiliza) um chat com `kind='opencode'`, `opencode_agent=agent`, salva a mensagem do usuário em `messages` (role=`user`, mode=`opencode`).
    - Se o chat já tem `opencode_session_id`, executa:
      `opencode-cli.exe run --session <session_id> --agent <agent> [--auto] <mensagem_limpa>` (`--auto` conforme `OPENCODE_AUTO`)
      (sem embrulhar como SPEC formal de software! Se houver `pinned_notes`, passa `--file <abs_path>` para cada nota fixada).
    - Se for a primeira mensagem da sessão (sem `opencode_session_id`), executa:
      `opencode-cli.exe run --agent <agent> --title "[Pegasus] <título_curto>" [--auto] [--file ...] <mensagem_limpa>`
      (sem forçar "SPEC de software": a mensagem vai natural!).
    - Registra a run em `opencode_runs` (vinculada ao `chat_id`) e roda em thread daemon com `CREATE_NO_WINDOW`.
    - **Captura automática da resposta completa:** quando o processo do CLI termina (ou via sincronização em `get_session_messages`), busca o texto final completo do assistente (de `session_part` onde `type='text'` no `opencode.db` em `mode=ro` para a sessão correlacionada — ou `stdout` limpo como fallback se o DB não tiver texto), grava o `opencode_session_id` no `chat` e grava a **resposta completa em Markdown** como mensagem `role='assistant'` em `messages` (com `mode='opencode'`, `model=f'opencode/{agent}'`)! Assim o usuário lê tudo no chat normal e nunca perde o resultado ao fechar a janela.
  - Adicione `get_chat_live(cfg: dict, chat_id: str) -> dict` que retorna estado ao vivo da run/sessão vinculada àquele chat (se ainda está `working`, agente ativo, último texto parcial, duração, tokens, e se já gravou a resposta final em `messages`).
- **`server.py`:**
  - `POST /api/opencode/chat` → chama `opencode_bridge.chat_turn(cfg, body)` (retorna `202` com `chat`, `user_message`, `run_id`, `status: "working"`).
  - `GET /api/opencode/chat/<chat_id>/live` → chama `opencode_bridge.get_chat_live(cfg, chat_id)`.
  - `PATCH /api/chats/<chat_id>` (ou `POST /api/chats/<chat_id>/pin`) → alterna `pinned` (`true`/`false`) e permite renomear.
  - Mantenha `POST /api/opencode/run` (do Modal detalhado `Executar no OpenCode`) funcionando 100%, criando também um chat `kind='opencode'` vinculado para que até projetos grandes do Modal apareçam na sidebar e possam ser continuados depois!

### 2. Frontend: Sidebar estilo Claude (`Fixados` + `Projetos OpenCode` + `Conversas`) e Chat Contínuo (`static/index.html`, `static/styles.css`, `static/app.js`)
- **Sidebar esquerda (acima da seção `VAULT`):**
  1. **`FIXADOS`** (aparece quando houver chats/projetos fixados, com ícone SVG de pin — hover mostra botão fixar/desafixar em qualquer item).
  2. **`PROJETOS OPENCODE`** (chats com `kind === 'opencode'`): mostra ícone SVG discreto + título + ponto branco (pulso neon branco enquanto `working`, sólido quando `done`), clique abre o projeto no feed principal do chat e permite continuar enviando mensagens na mesma sessão!
  3. **`CONVERSAS`** (chats normais Groq agrupados por `Hoje`, `Últimos 7 dias`, `Anteriores`).
- **Feed principal para chats `kind === 'opencode'`:**
  - Ao abrir um projeto OpenCode (ou disparar uma nova missão pelo modo `OpenCode` do composer):
    - Mostra todas as mensagens da conversa normalmente em Markdown completo (inclusive tabelas e links das pesquisas!).
    - Quando a run ainda estiver `working`, exibe um bloco ao vivo limpo no final do feed (`OpenCode trabalhando · Agente: <nome> · <duração>` + prévia parcial + botão **`Ver agentes ao vivo`** que abre o Drawer técnico) fazendo polling leve (`2.5s`) em `/api/opencode/chat/<chat_id>/live` até a resposta final aparecer gravada no chat!
    - Automaticamente mantém o composer no modo `OpenCode` com o mesmo agente daquele projeto para o usuário continuar a conversa com um simples Enter (podendo trocar o agente se quiser).
- **Padrão seguro no modo rápido `OpenCode`:**
  - Se o usuário ainda não salvou preferência de agente no modo rápido, inicie com **`pesquisador`** (pesquisa web segura sem alterar arquivos do Vault), deixando fácil alternar para `gerente`, `estrategista`, `copy`, `dev`, `revisor` no seletor ao lado (o `video` foi fundido ao `copy`).
  - Em `config.py` / Modal `Executar no OpenCode`, deixe claro o diretório de trabalho (não poluir o Vault quando for projeto de código).

### Validação obrigatória ao final
1. Adicione testes unitários em `tests/test_opencode_bridge.py` e `tests/test_backend.py` cobrindo:
   - Migração `kind`/`pinned`/`opencode_session_id` em `chats`.
   - `POST /api/opencode/chat` criando sessão `kind='opencode'`, gravando resposta completa no histórico e continuando com `--session <id>` na segunda mensagem.
   - Pin/unpin de conversas/projetos.
2. Rode `python -m unittest discover -s tests -v` e garanta 100% de aprovação.
3. Confirme 0 emojis e 0 cores fora da paleta P&B + neon branco.
```


---

## PROMPT E — Polimento Final V2 (Conversa por Voz estilo Gemini Live + Botão Ouvir + Exportar PDF + Top 3 Score + Pré-score)

```text
Você está trabalhando na pasta local `C:\Users\SEU_USUARIO\OneDrive\Documentos\Pegasus\app` (Vault Obsidian em `C:\Users\SEU_USUARIO\OneDrive\Documentos\Pegasus`).
Mantenha 100% Python 3.11 stdlib, 100% HTML/CSS/JS vanilla (zero CDN, zero biblioteca externa, respeite a CSP `default-src 'self'`), visual 100% Preto & Branco + Neon Branco e ZERO emojis.

Implemente este pacote final de 4 ajustes enxutos e sem bugs (sem quebrar nenhum endpoint nem nenhum dos 29 testes existentes):

### 1. Botão `Ouvir` (TTS nativo PT-BR) + Modo "Conversa por Voz" estilo Gemini Live (`static/index.html`, `static/styles.css`, `static/app.js`)
- **Motor TTS (`window.speechSynthesis`):**
  - Crie helper `speakText(rawMarkdown, { onEnd, onError })` e `stopSpeaking()` que limpa sintaxe Markdown (`#`, `**`, `*`, `` ` ``, links `[txt](url)` → `txt`, tabelas/blocos de código resumidos) para leitura natural em português.
  - Selecione automaticamente a melhor voz `pt-BR` disponível no Microsoft Edge/Windows (preferindo vozes Microsoft Natural/Neural `pt-BR`, fallback qualquer `pt-BR`/`pt`).
  - Em toda resposta do assistente no feed (`.msg.assistant .msg-actions`), adicione botão discreto **`Ouvir`** (ícone SVG de alto-falante; alterna para **`Parar`** enquanto lê aquele card).
- **Modo "Conversa por Voz" contínua (estilo Gemini Live):**
  - Ao lado do botão de microfone (`#btn-mic`) no composer, adicione botão circular discreto **`Conversa por voz`** (ícone SVG de ondas sonoras `waveform`).
  - Ao clicar, entra em modo `voiceLive` (sempre usando o chat atual ou criando um novo chat real em `pegasus.db` — tudo que vocês conversarem fica salvo normalmente no histórico e o Pegasus continua podendo anotar na Inbox/Memória se você pedir falando!):
    - Exibe uma barra/overlay minimalista monocromática limpa (com anel neon branco pulsante reativo à voz e status claro: `Ouvindo...` → `Transcrevendo...` → `Pensando...` → `Falando...`, botão **`Enviar agora`** caso queira interromper manualmente a fala e botão **`Encerrar`** / tecla `Escape`).
    - **Ciclo automático mãos-livres (usando Web Audio API `AnalyserNode` que já existe):**
      1. Começa a gravar e monitora o volume RMS.
      2. Após detectar fala acima do limiar por ≥ 400ms seguida de ~1,8s de silêncio contínuo (VAD simples e estável), encerra a captura automaticamente (também permite clique manual em `Enviar agora`).
      3. Transcreve via `POST /api/transcribe` (Groq Whisper `pt`) → envia automaticamente para `POST /api/chat` (modo `rapido`) → exibe usuário + resposta no feed normal do chat.
      4. Lê a resposta em voz alta via `speakText(...)` (com botão para interromper/pular a fala).
      5. Assim que `speakText` termina (`onend`), se `voiceLive` continuar ativo, volta automaticamente para o passo 1 (`Ouvindo...`).
    - Ao clicar em **`Encerrar`** (ou `Escape`), cancela `speechSynthesis`, para `MediaRecorder`, fecha `AudioContext`, libera trilhas do microfone e zera `--voice-level` (zero vazamento de recursos).
    - Se a gravação ficar vazia/curta no silêncio, apenas volta a ouvir sem encher a tela de toasts de erro.

### 2. Exportar PDF limpo no Drawer da Nota (`static/index.html`, `static/styles.css`, `static/app.js`)
- No Drawer da Nota (`.drawer-foot`), adicione botão discreto **`Exportar PDF`** (ícone SVG de documento/download).
- Ao clicar, preenche um container oculto `#print-sheet` com layout editorial limpo (título, caminho/data/frontmatter resumido e o HTML seguro renderizado da nota), adiciona classe `printing-note` ao `body` e chama `window.print()`, limpando em `afterprint`.
- No CSS `@media print`, oculte `.app`, drawers e modais, e exiba apenas `#print-sheet` em tipografia editorial limpa (texto preto em fundo branco, tabelas bem formatadas com bordas cinza, `page-break-inside: avoid` em blocos/tabelas).

### 3. Mini-Resumo Executivo + Top 3 por Score no topo da aba `Vault` (`static/index.html`, `static/styles.css`, `static/app.js`)
- No topo da visão `Vault` (acima dos filtros `.vault-filters`), adicione uma faixa minimalista monocromática (`.vault-summary`) contendo:
  - 4 contadores enxutos (`Inbox`, `Avaliadas`, `Decisões`, `OpenCode`).
  - Bloco **Top 3 por Score** (lendo automaticamente as notas com `score` numérico de `02-Ideias-Avaliadas` ordenadas do maior para o menor; se não houver nenhuma avaliada ainda, exibe mensagem discreta `Nenhuma ideia pontuada ainda`). Clicar em qualquer item do Top 3 abre a nota no Drawer.

### 4. Pré-score automático na captura (`brain.py`)
- No `SYSTEM_PROMPT` em `brain.py` (regra de captura simples em `01-Inbox`), adicione 2 linhas orientando que, ao salvar uma ideia nova em `01-Inbox`, o Pegasus inclua ao final da resposta textual uma **estimativa inicial em 1 linha** (`Estimativa inicial: Retorno X/10 · Velocidade Y/10 · Esforço Z/10 — quer que eu já avalie e mova para 02-Ideias-Avaliadas?`), sem criar nota em `02-Ideias-Avaliadas` até o usuário confirmar.

### Validação obrigatória ao final
1. Rode `python -m unittest discover -s tests -v` e garanta 100% de aprovação (todos os 29+ testes passando).
2. Confirme 0 emojis e 0 cores fora da paleta P&B + neon branco em `static/` e `brain.py`.
3. Valide no navegador (ou cheque sintaxe JS sem erros) o botão `Ouvir`, o modo `Conversa por voz`, `Exportar PDF` e a faixa Top 3 na aba `Vault`.
```
