# SPEC.md — Pegasus (Secretária Pessoal de Brainstorm, Memória e Decisões)

> **Fase 3 (22/12/2026):** fonte única = cofre do Obsidian (o Notion saiu); 6 agentes no OpenCode; contratos atuais em
> [CONTRATOS.md](CONTRATOS.md), seção 7.

## 1. Visão do Produto
**Pegasus** é um aplicativo desktop pessoal local para Windows, ultraleve em RAM e custo operacional **\$0**, com visual minimalista **Gemini Dark**. Ele atua como secretária pessoal de produtividade com quatro pilares:

1. **Captura ultrarrápida (Texto + Voz PT-BR):** anotar ideias soltas em segundos via chat ou microfone (transcrição fiel com Groq Whisper).
2. **Memória real persistente no Obsidian:** toda ideia, avaliação, decisão e SPEC vive em arquivos Markdown (`.md`) reais no Vault `C:\Users\SEU_USUARIO\Documents\Pegasus-Vault`. A IA sempre lê o índice e os arquivos reais do Vault — zero perda de memória entre dias e zero invenção de notas.
3. **Avaliação e Matriz de Decisão:** compara ideias salvas com critérios objetivos (**Retorno/Dinheiro × Velocidade × Esforço**) para indicar o que executar primeiro.
4. **Ponte sob demanda com o OpenCode:** a partir de qualquer ideia/decisão, gera prévia de SPEC em `04-Projetos-OpenCode/`, permite confirmação em 1 clique (com escolha do agente, padrão `gerente`; o chat contínuo do OpenCode começa no `pesquisador`, veja `CONTRATOS.md` 1.0) e acompanha a execução ao vivo lendo o `opencode.db` em modo somente leitura.

---

## 2. Decisões Fechadas (Não Negociáveis)
- **Nome do aplicativo:** `Pegasus`
- **Sem Electron, Tauri, Node build ou `pip install` pesado:** backend 100% **Python 3.11 stdlib** + frontend **HTML/CSS/JS vanilla** (zero bundler, zero dependência externa de runtime).
- **Modo App Nativo Windows:** abre via Microsoft Edge (`--app=http://127.0.0.1:4790`), com fallback para Chrome (`--app=...`) ou navegador padrão.
- **Execução silenciosa:** zero janela preta de terminal (`pythonw.exe` via `.vbs` + subprocessos do OpenCode com `CREATE_NO_WINDOW`).
- **Porta fixa exclusiva:** `127.0.0.1:4790` (não conflita com a Hub Visual do OpenCode na porta `4789`).
- **Dois motores custo \$0:**
  - **Modo Rápido (Secretária):** Groq API (`openai/gpt-oss-120b`, fallback `qwen/qwen3.8-27b`) + Groq Whisper (`whisper-large-v3-turbo`, `language=pt`).
  - **Modo Profundo (Execução/Auditoria):** OpenCode CLI (`opencode-cli.exe run ...`, rodando grátis na chave NVIDIA já configurada no OpenCode).
- **Tema:** Gemini Dark fixo no MVP.
- **Segurança da chave Groq:** armazenada exclusivamente em `.env` local (fora do Git), com modal de configuração na interface para inserir/atualizar caso falte.

---

## 3. Interface do Usuário (Layout Gemini Clássico — Dark)

### 3.1 Paleta Visual (Gemini Dark)
| Token CSS | Valor | Uso |
|---|---|---|
| `--bg-canvas` | `#131314` | Fundo principal do chat |
| `--bg-surface` | `#1e1f20` | Barra lateral, caixa de input (composer), modais |
| `--bg-elevated` | `#282a2c` | Cards, hover, chips, blocos de código |
| `--border-subtle` | `#333537` | Divisórias finas e bordas |
| `--text-primary` | `#e3e3e3` | Texto principal |
| `--text-secondary` | `#c4c7c5` | Metadados, placeholders, rótulos |
| `--accent` | `#8ab4f8` | Ações primárias, links, foco |
| `--accent-soft` | `rgba(138, 180, 248, 0.14)` | Pills selecionadas e badges |
| `--status-ok` | `#81c995` | Nota salva / tarefa concluída |
| `--status-warn` | `#fdd663` | Atenção / em processamento |
| `--status-err` | `#f28b82` | Erro / gravação de microfone ativa |

Tipografia: `'Inter', 'Segoe UI', system-ui, -apple-system, sans-serif` (sem dependência de fonte externa).

### 3.2 Estrutura da Tela (2 regiões + drawers sob demanda)
1. **Barra Lateral Esquerda Recolhível (`268px`, recolhe para botão hambúrguer `☰` no topo):**
   - **Topo:** Logo minimalista `🪽 Pegasus` + botão `+ Nova conversa`.
   - **Bloco 1 — Conversas:** lista das conversas recentes (clique troca, ícone lixeira exclui).
   - **Bloco 2 — Vault Obsidian:** árvore expansível das 4 pastas com contador de arquivos e busca rápida por título/texto:
     - `📥 01-Inbox`
     - `⚖️ 02-Ideias-Avaliadas`
     - `🎯 03-Decisoes`
     - `🚀 04-Projetos-OpenCode`
     - Clicar em uma nota abre o **Drawer de Nota (Visualizar / Editar Markdown)** à direita (sem poluir o chat quando fechado). Botão `📎 Fixar no chat` anexa a nota ao contexto da próxima mensagem.
   - **Bloco 3 — OpenCode (Ao Vivo):** mini-card de status mostrando se há sessão ativa (`working`), última concluída ou erro. Clicar abre o **Drawer OpenCode Ao Vivo**.
   - **Rodapé:** indicador de status da chave Groq (`Groq OK` / `Configurar chave`) + botão `⚙️ Configurações`.

2. **Área Central de Conversa (coluna única centralizada `max-width: 780px`):**
   - **Estado vazio (nova conversa):** saudação limpa (`Olá! O que vamos capturar ou decidir hoje?`) + 4 chips clicáveis:
     - `💡 Capturar nova ideia`
     - `⚖️ Avaliar ideias da Inbox`
     - `🎯 Comparar e decidir melhor opção`
     - `🚀 Enviar projeto ao OpenCode`
   - **Feed de mensagens:**
     - Mensagens do usuário: bolha discreta alinhada à direita (`#282a2c`).
     - Respostas do Pegasus: texto limpo sem caixa pesada (estilo Gemini), renderizando Markdown (títulos, listas, negrito, tabelas da Matriz de Decisão e blocos de código).
     - **Barra de ações discretas em toda mensagem:**
       - `📥 Salvar na Inbox` (salva imediatamente o conteúdo em `01-Inbox/` com 1 clique — parte manual do fluxo híbrido).
       - `📋 Copiar`
       - `🚀 Enviar ao OpenCode` (nas mensagens do assistente ou ao abrir uma nota).
     - **Chips de confirmação do Vault:** sempre que o Pegasus criar ou atualizar uma nota automaticamente, exibir abaixo da resposta um chip clicável verde: `✅ Salvo em 01-Inbox/2026-12-13-minha-ideia.md · Abrir`.
   - **Composer Flutuante Inferior (estilo pílula Gemini):**
     - Linha de chips acima do campo (se houver notas fixadas com `📎`, com botão `×` para desafixar).
     - Textarea autoexpansível (`Enter` envia, `Shift+Enter` quebra linha).
     - Barra inferior do composer:
       - Seletor de modo: `⚡ Rápido` (padrão: brainstorm, captura, organização) | `⚖️ Avaliar & Decidir` (injeta notas da Inbox/Ideias e orienta matriz comparativa).
       - Botão Microfone `🎙️`: clique inicia gravação (`MediaRecorder`), exibe indicador vermelho pulsante + timer `00:12`; segundo clique para, envia áudio para Groq Whisper (`pt`) e preenche o texto no composer (com opção configurável de envio automático após transcrever).
       - Botão Enviar `➤`.

---

## 4. Fluxos Principais do MVP

### 4.1 Captura Híbrida de Ideias (Texto ou Voz)
- **Automático por intenção:** quando o usuário escreve ou dita comandos como *"anota essa ideia..."*, *"salva na inbox..."*, *"registra isso..."*, *"avalia essa ideia..."*, *"compara minhas ideias e monta decisão..."*, o Pegasus responde em português claro e emite um bloco estruturado `pegasus_action` que o backend executa criando/atualizando o `.md` real no Vault.
- **Manual em 1 clique:** qualquer mensagem do usuário ou resposta do Pegasus possui o botão `📥 Salvar na Inbox`, que chama `/api/vault/quick-save` sem precisar gastar nova chamada de LLM se o usuário quiser salvar o texto bruto imediatamente.
- **Edição bidirecional:** editar um arquivo no Obsidian ou pelo Drawer do Pegasus atualiza o mesmo `.md` em disco; na próxima mensagem, o Pegasus já lê o conteúdo atualizado.

### 4.2 Avaliação e Matriz de Decisão (Fórmula Determinística)
Toda ideia avaliada em `02-Ideias-Avaliadas/` e comparada em `03-Decisoes/` usa três notas de **1 a 10**:
- **Retorno / Dinheiro (`1..10`):** potencial financeiro direto (peso **45%**).
- **Velocidade (`1..10`):** quão rápido dá para lançar e ver resultado; `10` = muito rápido (peso **35%**).
- **Esforço (`1..10`):** complexidade, tempo e atrito técnico; `10` = muito difícil/demorado (peso **20%**, invertido como `11 - esforco`).

**Fórmula calculada deterministicamente no backend Python:**
```text
score = round((retorno * 0.45) + (velocidade * 0.35) + ((11 - esforco) * 0.20), 2)
```
**Faixas de recomendação:**
- `>= 7.50` → `Prioridade Alta (Executar)`
- `5.50 – 7.49` → `Validar Antes`
- `< 5.50` → `Congelar / Descartar`

### 4.3 Ponte sob Demanda com OpenCode (Modo Profundo)
1. O usuário clica em `🚀 Enviar ao OpenCode` (a partir de uma nota do Vault, de uma decisão ou do chip inicial).
2. O Pegasus abre o **Modal de Prévia de SPEC**:
   - Botão/auto-geração usa o Modo Rápido (Groq) para transformar as notas selecionadas em um SPEC objetivo (Objetivo, Contexto do Vault, Entregáveis, Critérios de Pronto).
   - O usuário revisa/edita o texto livremente, escolhe o **Agente** (padrão `gerente`; lista os 6 agentes configurados: `gerente`, `estrategista`, `copy`, `pesquisador`, `dev`, `revisor`; o `video` foi fundido ao `copy` na Fase 2) e confirma o diretório de trabalho.
3. Ao clicar em **Confirmar e Disparar OpenCode**:
   - O backend grava o arquivo final em `04-Projetos-OpenCode/YYYY-MM-DD-<slug>-spec.md`.
   - Dispara `opencode-cli.exe run --agent <agente> --title "[Pegasus] <título>" --file "<caminho_spec>" [--auto] "<mensagem>"` em background (Fase 3: `--auto` só conforme `OPENCODE_AUTO`) silencioso (`CREATE_NO_WINDOW`).
4. O **Drawer OpenCode Ao Vivo** faz polling a cada `2.5s` em `/api/opencode/status`, exibindo:
   - Status geral (`working`, `done`, `error`), duração, tokens, alertas de travamento/erro do provedor.
   - Cards compactos dos 6 agentes envolvidos e timeline de ferramentas/delegações.
   - Ao finalizar (`done`), botão `📝 Salvar Resumo no Vault` anexa o resumo final da entrega na pasta `04-Projetos-OpenCode/`.

### 4.4 Configurações e Inicialização Windows
- **Modal `⚙️ Configurações`:**
  - Campo **Groq API Key** (mascarada na leitura, grava em `.env` local; botão "Testar chave").
  - **Modelo Rápido** (padrão `openai/gpt-oss-120b`, opções `qwen/qwen3.8-27b`, `llama-3.3-70b-versatile`).
  - **Auto-enviar após transcrição de voz** (liga/desliga, padrão desligado para o usuário revisar o texto antes de enviar).
  - **Iniciar com o Windows** (liga/desliga criando/removendo atalho em `shell:startup`).
  - Exibição do caminho atual do **Vault Obsidian** e botão para abrir a pasta no Windows Explorer.
- **Atalho na Área de Trabalho:** `Pegasus.lnk` executa `scripts/launch_pegasus.vbs` (zero janela preta). Se o servidor já estiver rodando em `127.0.0.1:4790`, apenas abre a janela do app sem duplicar processo.

---

## 5. Fora de Escopo do MVP (Evitar Complexidade Desnecessária)
- Sincronização em nuvem, login/contas de usuário ou multiusuário.
- Modo claro (dark theme fixo no MVP; fácil de estender depois).
- Plugin nativo dentro do Obsidian (o acesso direto ao filesystem do Vault já garante sincronização instantânea).
- Streaming token-a-token complexo via WebSocket (Groq responde em ~0,5–1,5s; POST JSON simples elimina dezenas de bugs de estado no frontend).
