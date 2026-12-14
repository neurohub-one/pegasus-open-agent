# CHECKLIST_TESTES.md — Critérios de Aceite do MVP (Pegasus)

Antes de considerar o MVP concluído, todos os itens abaixo devem passar sem erros no Windows.

---

## 1. Ambiente, Segurança e Zero Dependências
- [ ] Depois de `uv sync`, o backend inicia com `uv run python server.py` (ou pelo atalho, que usa a `.venv`).
- [ ] `GET http://127.0.0.1:4790/api/health` responde `200 OK` com `vault_ok: true`, `opencode_cli_ok: true`, `opencode_db_ok: true`.
- [ ] Servidor faz bind **somente** em `127.0.0.1:4790` (não conflita com a Hub na porta `4789`).
- [ ] Com `.env` ausente ou sem `GROQ_API_KEY`, o app abre normalmente sem crash e orienta configurar a chave em `⚙️ Configurações`.
- [ ] `GET /api/config` nunca expõe a chave Groq em texto puro (somente `gsk_••••xxxx`).
- [ ] Tentativa de path traversal (`GET /api/vault/note?path=../../Windows/win.ini` ou caminho fora do Vault) retorna HTTP `400`.
- [ ] `.env`, `data/` e logs não aparecem no `git status` (cobertos por `.gitignore`).

---

## 2. Visual Gemini Dark & Experiência Desktop Windows
- [ ] Abrir `scripts/launch_pegasus.vbs` inicia o backend silenciosamente (**nenhuma janela preta de CMD/PowerShell** aparece) e abre janela nativa Edge/Chrome `--app=http://127.0.0.1:4790`.
- [ ] Clicar novamente no atalho enquanto o Pegasus já está rodando **não** cria processo duplicado nem erro de porta — apenas abre a janela do app.
- [ ] `scripts/install_shortcuts.ps1` cria `Pegasus.lnk` na Área de Trabalho funcionando.
- [ ] Toggle "Iniciar com o Windows" em `⚙️ Configurações` cria e remove corretamente o atalho em `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\`.
- [ ] Layout Gemini Dark limpo: chat centralizado (`max-width: 780px`), barra lateral esquerda recolhível sem quebra visual em janelas de `900px` a `1920px`.

---

## 3. Chat Rápido (Groq) e Memória Real do Vault
- [ ] Enviar mensagem em modo `⚡ Rápido` retorna resposta coerente em PT-BR via `openai/gpt-oss-120b` (sem tags `<think>` vazando na tela e sem JSON `pegasus_action` visível).
- [ ] Simular erro/indisponibilidade do modelo primário aciona automaticamente o fallback (`qwen/qwen3.8-27b`).
- [ ] Reiniciar o app mantém todas as conversas anteriores na barra lateral (`pegasus.db` em `PEGASUS_DATA_DIR`, padrão `%LOCALAPPDATA%\Pegasus`).
- [ ] Criar uma nota manualmente no Vault (simulando o Obsidian) e perguntar sobre ela no Pegasus confirma que a secretária lê o conteúdo real do disco sem alucinar.

---

## 4. Captura por Voz (Microfone + Groq Whisper PT-BR)
- [ ] Clicar em `🎙️` solicita permissão de microfone e mostra estado de gravação ativo (indicador pulsante + contador de tempo).
- [ ] Clicar novamente envia o áudio (`audio/webm`) para `/api/transcribe` e insere a transcrição fiel em PT-BR no campo do composer.
- [ ] Gravação vazia/muito curta ou sem chave Groq exibe mensagem de erro amigável sem travar o botão do microfone.

---

## 5. Captura Híbrida & Matriz de Decisão no Obsidian
- [ ] **Fluxo automático:** dizer *"Anota essa ideia: criar um micro-SaaS de agendamentos para barbearias"* cria arquivo real em `C:\Users\SEU_USUARIO\Documents\Pegasus-Vault\01-Inbox\YYYY-MM-DD-*.md` com frontmatter YAML válido e exibe chip clicável `✅ Salvo em ...`.
- [ ] **Fluxo manual (1 clique):** clicar em `📥 Salvar na Inbox` em qualquer mensagem salva imediatamente em `01-Inbox/` sem duplicar/sobrescrever arquivos existentes.
- [ ] **Visualizar e editar nota:** clicar em uma nota na barra lateral abre o Drawer Markdown, permite editar e salvar (`PUT /api/vault/note`) persistindo no disco.
- [ ] **Matriz de Decisão:** em modo `⚖️ Avaliar & Decidir`, pedir para avaliar/comparar ideias da Inbox gera notas estruturadas em `02-Ideias-Avaliadas/` e/ou `03-Decisoes/` com tabela Markdown e **score calculado deterministicamente pelo Python** (`retorno*0.45 + velocidade*0.35 + (11-esforco)*0.20`).

---

## 6. Ponte sob Demanda com OpenCode (Modo Profundo)
- [ ] Clicar em `🚀 Enviar ao OpenCode` abre o Modal de Prévia de SPEC preenchido a partir da nota selecionada, listando os 7 agentes (`gerente` como padrão).
- [ ] Confirmar o envio:
  - Grava o arquivo `04-Projetos-OpenCode/YYYY-MM-DD-*-spec.md`.
  - Dispara `opencode-cli.exe` **sem abrir janela preta de terminal**.
- [ ] O Drawer **OpenCode Ao Vivo** exibe o progresso em tempo real lendo `opencode.db` em `mode=ro` (agentes ativos, ferramentas/delegações, duração, tokens e erros de provedor se ocorrerem).
- [ ] Ao concluir uma execução, o botão `📝 Salvar Resumo no Vault` grava a entrega em `04-Projetos-OpenCode/`.
- [ ] Durante o monitoramento, o OpenCode Desktop/CLI continua operando normalmente sem erro de `database is locked`.
