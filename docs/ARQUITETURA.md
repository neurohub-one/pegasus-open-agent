# ARQUITETURA.md — Pegasus

> **Fase 3 (22/12/2026):** o cofre do Obsidian é a única fonte da verdade (o Notion saiu do código, das rotas e da
> configuração); 6 agentes no OpenCode (o `video` foi fundido ao `copy`); o chat virou um fluxo de etapas
> (`preparar -> conversar -> revisar -> entregar`) com a avaliação do placar como etapa própria. Detalhes em
> [CONTRATOS.md](CONTRATOS.md), seção 7, e [INTENCAO_E_NAVEGADOR.md](INTENCAO_E_NAVEGADOR.md).

## 1. Visão Geral e Princípios
- **Runtime:** Python `3.11` (`C:\Users\SEU_USUARIO\AppData\Local\Programs\Python\Python311\python.exe` / `pythonw.exe`).
- **Dependências externas Python:** a partir da Fase 1, FastAPI + Uvicorn no servidor, com versões travadas no `uv.lock` e instaladas com `uv sync`. O resto continua na biblioteca padrão (`sqlite3`, `urllib`, `subprocess`, `json`, `pathlib`...).
- **Dependências externas Frontend:** **ZERO** (HTML5 + CSS3 + JS ES2020 vanilla servido localmente por `server.py`).
- **RAM esperada:** ~25–35 MB no backend Python + janela leve `--app` reaproveitando o processo do Edge/Chrome já existente no Windows.
- **Segurança:** bind exclusivo em `127.0.0.1:4790`, sem exposição na rede local, sem secrets no Vault ou logs, validação estrita contra path traversal no Vault.

```text
┌─────────────────────────────────────────────────────────────────────────┐
│  Janela Nativa Windows (Edge/Chrome --app=http://127.0.0.1:4790)       │
│  Frontend Minimalista Gemini Dark (index.html + styles.css + app.js)    │
│  • Chat + Markdown + Matriz   • Microfone (MediaRecorder WebM)          │
│  • Árvore/Editor Vault        • Modal SPEC + Drawer OpenCode Ao Vivo    │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │ HTTP JSON / Multipart (127.0.0.1:4790)
┌───────────────────────────────▼─────────────────────────────────────────┐
│  Backend Python 3.11 (pegasus/server.py — FastAPI + Uvicorn)            │
│  ├── config.py          (.env local + configurações + startup Windows)  │
│  ├── chat_store.py      (histórico em PEGASUS_DATA_DIR/pegasus.db)     │
│  ├── vault.py           (Obsidian Vault CRUD + Frontmatter + Índice)    │
│  ├── providers/         (Claude, Gemini, Groq: streaming + ferramentas)  │
│  ├── brain.py           (Prompt Secretária + Contexto + Action Parser)  │
│  └── opencode_bridge.py (Subprocess CLI silencioso + DB read-only)      │
└───────┬──────────────────────────┬──────────────────────────┬───────────┘
        │ HTTPS (urllib)           │ Filesystem UTF-8         │ Subprocess + SQLite RO
        ▼                          ▼                          ▼
┌──────────────────┐   ┌────────────────────────┐   ┌───────────────────────────┐
│ Groq API ($0)    │   │ Obsidian Vault (.md)   │   │ OpenCode Desktop v2.5.1   │
│ • gpt-oss-120b   │   │ C:\Users\SEU_USUARIO\        │   │ • opencode-cli.exe run    │
│ • qwen3.8-27b    │   │ Documents\Pegasus-Vault│   │ • opencode.db (mode=ro)   │
│ • whisper-v3-trb │   │ 01..04 pastas reais    │   │ • 6 agentes NVIDIA ($0)   │
└──────────────────┘   └────────────────────────┘   └───────────────────────────┘
```

---

## 2. Estrutura de Diretórios do Projeto
Caminho raiz do projeto: `C:\Users\SEU_USUARIO\.gemini\antigravity\scratch\pegasus\`

```text
pegasus/
├── .env                         # Criado localmente (ignorado pelo Git)
├── .env.example                 # Modelo versionado (já criado)
├── .gitignore                   # Ignora .env, data/, logs/, __pycache__/ (já criado)
├── docs/
│   ├── SPEC.md
│   ├── ARQUITETURA.md
│   ├── CONTRATOS.md
│   └── CHECKLIST_TESTES.md
├── server.py                    # Ponto de entrada HTTP (127.0.0.1:4790)
├── config.py                    # Leitura/escrita atômica de .env e caminhos
├── chat_store.py                # Persistência de conversas em PEGASUS_DATA_DIR/pegasus.db
├── vault.py                     # Operações seguras no Vault Obsidian + índice compacto
├── providers/                   # Fase 1: Claude, Gemini e Groq (streaming, ferramentas nativas, reserva)
├── custos.py                    # Custo em dólar por chamada e limite mensal
├── cota.py                      # Cota por provedor (chamadas/minuto, chamadas/dia, tokens/dia, pausa após 429)
├── groq_client.py               # Atalho de compatibilidade para providers/groq.py
├── brain.py                     # Orquestração da secretária, contexto e pegasus_action
├── opencode_bridge.py           # Disparo CLI silencioso + leitura read-only opencode.db
├── static/
│   ├── index.html               # Estrutura semântica Gemini Dark
│   ├── styles.css               # Design tokens e layout responsivo
│   └── app.js                   # Estado da UI, microfone, render Markdown, drawers
├── scripts/
│   ├── launch_pegasus.vbs       # Launcher silencioso (zero janela preta)
│   ├── launch_pegasus.pyw       # Helper Python silencioso (single-instance + --app)
│   ├── install_shortcuts.ps1    # Cria atalho na Área de Trabalho e gerencia Startup
│   └── backup_pegasus.py        # Backup e restauração (dados + .env)
└── (fora do app) PEGASUS_DATA_DIR  # Padrão %LOCALAPPDATA%\Pegasus, fora do OneDrive
    ├── pegasus.db               # Histórico de chats e execuções disparadas
    ├── pegasus.log              # Log rotativo simples para diagnóstico (sem segredos)
    └── backups/                 # Backups gerados por scripts/backup_pegasus.py
```

---

## 3. Ambiente Verificado no Windows (Fatos Reais da Máquina)
Todos os caminhos abaixo foram auditados diretamente nesta máquina:

| Componente | Caminho / Valor Verificado |
|---|---|
| Python 3.11 (CLI) | `C:\Users\SEU_USUARIO\AppData\Local\Programs\Python\Python311\python.exe` |
| Python 3.11 (Silencioso) | `C:\Users\SEU_USUARIO\AppData\Local\Programs\Python\Python311\pythonw.exe` |
| Microsoft Edge (preferencial) | `C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe` |
| Google Chrome (fallback) | `C:\Program Files\Google\Chrome\Application\chrome.exe` |
| Obsidian Vault Pegasus | `C:\Users\SEU_USUARIO\Documents\Pegasus-Vault` |
| OpenCode CLI v2.5.1 | `C:\Users\SEU_USUARIO\AppData\Roaming\ai.opencode.desktop\cli\2.5.1-x64\opencode-cli.exe` |
| OpenCode SQLite DB | `C:\Users\SEU_USUARIO\.local\share\opencode\opencode.db` |
| OpenCode Agentes | `C:\Users\SEU_USUARIO\.config\opencode\agents\*.md` |
| Agentes configurados (6) | `gerente`, `estrategista`, `copy`, `pesquisador`, `dev`, `revisor` (Fase 2: `video` fundido ao `copy`) |
| Hub Visual existente | Porta `4789` (NÃO usar) |
| Porta fixa do Pegasus | `4790` (`http://127.0.0.1:4790`) |

---

## 4. Detalhamento Técnico dos Módulos (Prevenção de Bugs)

### 4.1 `config.py` — Gerenciamento de `.env`
- Lê `.env` linha a linha (`KEY=VALUE`, ignorando comentários `#` e aspas externas).
- Se `.env` não existir ainda, inicializa com os valores padrão de `.env.example` (com `GROQ_API_KEY=""`) sem quebrar o servidor — a interface abre normalmente e destaca o botão para colar a chave Groq.
- Escrita atômica: grava em `.env.tmp` com `encoding="utf-8"` e faz `os.replace(".env.tmp", ".env")`.
- Ao retornar configuração para a UI (`GET /api/config`), **NUNCA** devolver a chave em texto claro; retornar `groq_key_configured: bool` e `groq_key_masked: "gsk_••••abcd"`.

### 4.2 `vault.py` — Cérebro Persistente no Obsidian
- **Pastas canônicas:**
  1. `01-Inbox`
  2. `02-Ideias-Avaliadas`
  3. `03-Decisoes`
  4. `04-Projetos-OpenCode`
- Garante a existência das 4 pastas no startup (`mkdir(parents=True, exist_ok=True)`).
- **Proteção contra Path Traversal:** toda função que recebe um caminho relativo de nota (`rel_path`) faz:
  ```python
  target = (vault_root / rel_path).resolve()
  if not target.is_relative_to(vault_root.resolve()) or target.suffix.lower() != ".md":
      raise ValueError("Caminho de nota inválido")
  ```
- **Geração de slug seguro para Windows:** normaliza acentos (`unicodedata.normalize("NFKD", ...)`), converte para minúsculas, substitui não-alfanuméricos por `-`, limita a 60 caracteres e prefixa com `YYYY-MM-DD-`. Se o arquivo já existir ao criar nova nota, adiciona sufixo `-2`, `-3`, etc. (nunca sobrescreve ideia anterior por acidente).
- **Índice Compacto do Vault (Anti-Alucinação com Baixo Consumo de Tokens):**
  - Antes de chamar a Groq, `vault.build_context_index()` gera um resumo compacto de todas as notas (caminho, título, status, score se houver, e 1 linha de resumo — ~30 tokens por nota).
  - Além do índice, injeta o conteúdo completo de:
    1. Notas explicitamente fixadas pelo usuário (`pinned_notes`).
    2. Até 5 notas mais relevantes por correspondência de palavras-chave com a mensagem do usuário (ou até 8 notas de `01-Inbox` + `02-Ideias-Avaliadas` quando o modo for `avaliar`).
  - Limite rígido de contexto de Vault injetado: `~16.000 caracteres` (~4.000 tokens), mantendo a Groq ultrarrápida (<1,5s) e longe de qualquer limite de rate-limit.

### 4.3 `providers/groq.py` (antigo `groq_client.py`) — Chat Completions & Whisper
- **Chat Completions:** `POST https://api.groq.com/openai/v1/chat/completions`
  - Headers: `Authorization: Bearer <GROQ_API_KEY>`, `Content-Type: application/json`, `User-Agent: Pegasus/1.0` (evita bloqueios de User-Agent padrão do `urllib`!).
  - Timeout: `35s`.
  - **Fallback automático:** se o modelo primário (`openai/gpt-oss-120b`) retornar HTTP `429`, `503` ou `404`/`400` de modelo indisponível, tenta automaticamente uma vez com `GROQ_FALLBACK_MODEL` (`qwen/qwen3.8-27b`).
  - Se o modelo retornar tags `<think>...</think>` no início do texto (comum em modelos de raciocínio como Qwen/GPT-OSS), `brain.py` remove blocos `<think>...</think>` antes de exibir ao usuário, preservando a resposta limpa.
- **Whisper Transcrição:** `POST https://api.groq.com/openai/v1/audio/transcriptions`
  - Monta payload `multipart/form-data` com boundary aleatório (`uuid.uuid4().hex`) em bytes puros:
    - Campo `file`: bytes do áudio (ex.: `gravacao.webm`, `audio/webm`)
    - Campo `model`: `whisper-large-v3-turbo`
    - Campo `language`: `pt`
    - Campo `response_format`: `json`
    - Campo `temperature`: `0`
  - **Nota sobre Secure Context no Windows:** `http://127.0.0.1:4790` é tratado pelo Edge/Chrome como *Secure Context*, permitindo `navigator.mediaDevices.getUserMedia({ audio: true })` e `MediaRecorder` (`audio/webm;codecs=opus`) sem HTTPS e sem FFmpeg!
  - Validação de tamanho: rejeitar arquivos vazios (`< 500 bytes`) ou acima de `20 MB` com mensagem amigável.

### 4.4 `opencode_bridge.py` — Execução Silenciosa & Monitoramento Read-Only

#### Disparo do OpenCode CLI (Verificado via `opencode-cli.exe run --help`)
Comando exato:
```python
cmd = [
    str(opencode_cli_path),
    "run",
    "--agent", agent,                         # ex.: "gerente"
    "--title", f"[Pegasus] {title}",          # permite correlação determinística no SQLite
    "--file", str(spec_abs_path),             # anexa o arquivo .md salvo em 04-Projetos-OpenCode/
    *flag_auto,                               # Fase 3: ["--auto"] só se OPENCODE_AUTO deixar (padrão: pasta de trabalho
                                              # permitida, nunca o Vault); auto-aprova o que o opencode.json não nega
    prompt_message,                           # instrução curta referenciando o SPEC anexado
]
```
Execução em thread daemon dedicada:
- `creationflags = subprocess.CREATE_NO_WINDOW` (0x08000000 no Windows — impede qualquer janela de console!).
- `cwd = str(workdir)` (padrão `C:\Users\SEU_USUARIO\.gemini\antigravity\scratch`).
- `stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace"`.
- Salva registro da execução em `PEGASUS_DATA_DIR/pegasus.db` (tabela `opencode_runs`: `id, title, agent, spec_path, session_id, status, started_at, finished_at, exit_code, output_tail`).

#### Monitoramento Read-Only do `opencode.db` (Esquema Real Verificado)
Reutiliza exatamente o padrão provado da Hub Visual (`hub-agentes-opencode/server.py`):
- Conexão estritamente read-only:
  ```python
  uri = f"file:{db_path.as_posix()}?mode=ro"
  conn = sqlite3.connect(uri, uri=True, timeout=2.0)
  conn.row_factory = sqlite3.Row
  ```
- **Tabelas e colunas reais verificadas:**
  - `session_v2`: `id, parent_id, title, agent, model, directory, time_created, time_updated, time_busy, time_idle, idle_outcome, tokens_input, tokens_output, tokens_reasoning, cost, time_archived`
  - `session_part`: `session_id, type, data, time_created, time_updated, ordinal` (`type` em `'text'`, `'reasoning'`, `'tool'`; `data` é JSON)
  - `session_message`: `session_id, type, data, seq` (**Importante:** erros de provedor ficam em `session_message.data.error` onde `type = 'assistant'`, e NÃO em `session_part`!)
- **Regra exata de estado de sessão (`session_state`):**
  - `time_busy is not None and (time_idle is None or time_busy > time_idle)` → `"working"`
  - `idle_outcome in ("failed", "error")` → `"error"`
  - `time_idle is not None or idle_outcome == "succeeded"` → `"done"`
  - caso contrário → `"idle"`
- **Correlação Pegasus → OpenCode:** busca em `session_v2` onde `parent_id IS NULL` e `title = '[Pegasus] ...'` com `time_created >= started_at - 10000` (timestamps do OpenCode estão em **milissegundos**). Uma vez encontrado o `session_id`, vincula na tabela `opencode_runs` e lê a sessão pai + subagentes (`WHERE parent_id = ?`).
- **Alertas automáticos (mesmo padrão da Hub):**
  - `working` há mais de 5 min → alerta de possível fila 503/travamento.
  - `status == "error"` → extrai `session_message.data.error`.
  - `>= 8` subagentes filhos → alerta de possível loop `dev`/`revisor`.

### 4.5 `chat_store.py` — Histórico Local (`PEGASUS_DATA_DIR/pegasus.db`)
SQLite local dedicado ao Pegasus (separado do `opencode.db` e fora do Vault Obsidian):
- Tabela `chats`: `id TEXT PRIMARY KEY, title TEXT, created_at INTEGER, updated_at INTEGER`
- Tabela `messages`: `id TEXT PRIMARY KEY, chat_id TEXT, role TEXT, content TEXT, mode TEXT, actions_json TEXT, model TEXT, created_at INTEGER`
- Tabela `opencode_runs`: `id TEXT PRIMARY KEY, title TEXT, agent TEXT, spec_path TEXT, session_id TEXT, status TEXT, started_at INTEGER, finished_at INTEGER, exit_code INTEGER, output_tail TEXT, summary_path TEXT`

### 4.5.1 `cota.py` — Cota e limite de uso por provedor
O limite mensal em dólar (`custos.py`) cuida do dinheiro; `cota.py` cuida da cota de cada provedor:
- Limites no `.env`: `COTA_<CLAUDE|GEMINI|GROQ>_POR_MINUTO`, `_POR_DIA` (últimas 24 h) e `_TOKENS_DIA`; 0 = sem limite.
- O uso é contado pelo Python a partir da tabela `uso_ia` (a mesma do painel de custo).
- Antes de cada chamada, `providers.chat` tira da cadeia quem está sem cota e segue no próximo. Se todos estão
  sem cota, responde o erro `cota_esgotada`.
- Um HTTP 429 do provedor deixa ele de fora por 1 min, dobrando a cada 429 seguido (até 1 h); uma resposta boa zera.
- Para usar o Gemini primeiro enquanto houver cota: `CHAT_PROVEDOR=gemini`. Sem cota, a conversa passa para o Claude.
- A tela de Configurações mostra o uso e a situação de cada provedor (`/api/custos` → `cotas`).

### 4.6 Launcher Windows Silencioso & Single-Instance
Para eliminar bugs comuns no Windows (janela preta piscando, porta 4790 ocupada ao clicar 2x no ícone):
1. `scripts/launch_pegasus.vbs` executa `pythonw.exe scripts/launch_pegasus.pyw` com estilo de janela `0` (oculto).
2. `scripts/launch_pegasus.pyw`:
   - Testa `GET http://127.0.0.1:4790/api/health` (timeout `0.8s`).
   - Se **não** estiver respondendo: inicia `pythonw.exe server.py` com `CREATE_NO_WINDOW` e aguarda até `6s` (polling a cada `0.2s`) o `/api/health` responder `200 OK`.
   - Se **já** estiver respondendo: não abre segundo servidor!
   - Abre a janela nativa (exceto se chamado com `--daemon-only`, usado na inicialização automática do Windows para apenas subir o backend silenciosamente ou abrir conforme preferência):
     - Tenta `C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe --app=http://127.0.0.1:4790`
     - Fallback `C:\Program Files\Google\Chrome\Application\chrome.exe --app=http://127.0.0.1:4790`
     - Fallback `webbrowser.open("http://127.0.0.1:4790")`.
3. `scripts/install_shortcuts.ps1`:
   - Cria atalho `Pegasus.lnk` na Área de Trabalho apontando para `wscript.exe //nologo "<caminho>\scripts\launch_pegasus.vbs"`.
   - Aceita flags `-EnableStartup` / `-DisableStartup` (também acionáveis pelo backend via `POST /api/config`) para gerenciar o atalho em `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Pegasus.lnk`.
