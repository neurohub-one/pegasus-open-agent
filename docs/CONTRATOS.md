# CONTRATOS.md — Endpoints HTTP, Protocolo LLM e Templates Markdown

Este documento congela todos os contratos entre frontend, backend, Groq LLM e arquivos do Obsidian Vault para garantir implementação sem ambiguidade.

---

## 1. Contratos HTTP (`http://127.0.0.1:4790`)

Todas as respostas JSON usam `Content-Type: application/json; charset=utf-8` e `Cache-Control: no-store`.
Em caso de erro, o formato padrão é:
```json
{ "ok": false, "error": "Mensagem clara em PT-BR" }
```

### 1.0 Índice das rotas (59 HTTP + 1 WebSocket)

Conferido com `server.py`. Algumas rotas estão descritas na seção 4 (sessões contínuas do OpenCode).

| Grupo | Qtd. | Rotas |
|---|---|---|
| Sistema | 7 | `GET /api/health`, `GET /api/custos`, `GET /api/config`, `POST /api/config`, `POST /api/config/test-groq`, `POST /api/config/test-provider`, `POST /api/system/open-vault-folder` |
| Chat | 8 | `GET /api/chats`, `POST /api/chats`, `GET /api/chats/<id>`, `PATCH /api/chats/<id>`, `DELETE /api/chats/<id>`, `POST /api/chats/<id>/pin`, `POST /api/chat`, `POST /api/chat/stream` |
| Voz | 1 | `POST /api/transcribe` |
| Vault | 8 | `GET /api/vault/tree`, `GET`/`POST`/`PUT`/`DELETE /api/vault/note`, `GET`/`PUT /api/vault/memory`, `POST /api/vault/quick-save` |
| Projetos | 7 | `GET`/`POST /api/projects`, `GET`/`PATCH`/`DELETE /api/projects/<id>`, `POST /api/projects/<id>/files`, `DELETE /api/projects/<id>/files/<file_id>` |
| OpenCode | 7 | `GET /api/opencode/agents`, `POST /api/opencode/prepare-spec`, `POST /api/opencode/run`, `GET /api/opencode/status`, `POST /api/opencode/save-summary`, `POST /api/opencode/chat`, `GET /api/opencode/chat/<id>/live` |
| Mãos no computador (Fase 4) | 6 | `GET /api/maos`, `GET /api/maos/aprovacoes`, `GET /api/maos/aprovacoes/<id>`, `POST /api/maos/aprovacoes/<id>/aprovar`, `POST /api/maos/aprovacoes/<id>/recusar`, `GET /api/maos/registro` |
| Agentes (Fase 4) | 4 | `GET /api/agentes`, `POST /api/agentes/especialistas`, `DELETE /api/agentes/especialistas/<id>`, `POST /api/agentes/especialistas/<id>/exportar` |

Quem citar "24 rotas" está usando a contagem antiga, de antes das sessões contínuas e da fixação de conversas. Até a Fase 0 eram **28**; a Fase 1 somou `POST /api/chat/stream` `POST /api/config/test-provider` e `GET /api/custos` (**31**). A Fase 3 somou as 7 rotas de projetos (**38**). A Fase 4 somou 6 rotas das mãos no computador e 4 da curadoria dos agentes (**48**). A parte 2 somou 3 do editor (`GET /api/maos/pasta`, `GET`/`PUT /api/maos/arquivo`), 8 da autoedição (`/api/autoedicao`: `GET`, `POST`, `GET /{id}`, `GET /{id}/diff`, `POST /{id}/testar|aplicar|reverter|descartar`; `id` com 8 hex) e o WebSocket `/api/terminal/ws` que não conta como rota HTTP (**59 HTTP + 1 WebSocket**); detalhes em [MAOS.md](MAOS.md).

### Agente padrão: dois modos, dois padrões

| Onde | Padrão | Por quê |
|---|---|---|
| Modal de SPEC e `POST /api/opencode/run` | `OPENCODE_DEFAULT_AGENT` do `.env` (`gerente`) | Execução de um SPEC: o gerente orquestra os outros agentes |
| Chat contínuo `POST /api/opencode/chat` (sem `agent` e sem preferência salva no navegador) | `pesquisador` (fixo no código) | Pesquisa segura, que não altera arquivos do Vault |

Não é inconsistência: são modos diferentes. Mudar `OPENCODE_DEFAULT_AGENT` não muda o padrão do chat contínuo.

### Pasta de trabalho do OpenCode (`OPENCODE_WORKDIR`)

É o `cwd` em que o `opencode-cli` roda: serve só para tarefas de **código**, não é o Vault.
Padrão no código (`config.py`) e no `.env.example`: `%USERPROFILE%\.gemini\antigravity\scratch`.
Cada pessoa pode apontar para outra pasta no `.env` (por exemplo, uma pasta de projetos fora do Vault).
Não use a pasta do Vault como `OPENCODE_WORKDIR`.

### 1.1 Saúde e Configuração

#### `GET /api/health`
Usado pelo launcher para detecção single-instance e pela UI para heartbeat.
```json
{
  "ok": true,
  "app": "Pegasus",
  "port": 4790,
  "groq_configured": true,
  "vault_ok": true,
  "opencode_cli_ok": true,
  "opencode_db_ok": true
}
```

#### `GET /api/config`
Retorna configurações atuais com a chave da Groq mascarada.
```json
{
  "ok": true,
  "groq_key_configured": true,
  "groq_key_masked": "gsk_••••9a1f",
  "groq_chat_model": "openai/gpt-oss-120b",
  "groq_fallback_model": "qwen/qwen3.8-27b",
  "groq_whisper_model": "whisper-large-v3-turbo",
  "available_models": [
    "openai/gpt-oss-120b",
    "qwen/qwen3.8-27b",
    "llama-3.3-70b-versatile"
  ],
  "vault_path": "C:\\Users\\SEU_USUARIO\\Documents\\Pegasus-Vault",
  "opencode_default_agent": "gerente",
  "opencode_workdir": "C:\\Users\\SEU_USUARIO\\.gemini\\antigravity\\scratch",
  "auto_send_voice": false,
  "startup_enabled": false,
  "data_dir": "C:\\Users\\SEU_USUARIO\\AppData\\Local\\Pegasus",
  "data_dir_cloud_synced": false
}
```

#### `POST /api/config`
Atualiza `.env` (somente campos enviados; `groq_api_key` só é atualizado se enviado não vazio e diferente da máscara) e opcionalmente liga/desliga inicialização automática no Windows.
- **Request:**
```json
{
  "groq_api_key": "gsk_...",
  "groq_chat_model": "openai/gpt-oss-120b",
  "auto_send_voice": false,
  "startup_enabled": true
}
```
- **Response (`200`):** mesmo formato de `GET /api/config`.

#### `POST /api/config/test-groq`
Valida a chave salva (ou chave enviada no body para teste prévio) chamando `GET https://api.groq.com/openai/v1/models`.
- **Response (`200`):** `{ "ok": true, "message": "Conexão com a Groq validada com sucesso." }`

#### `POST /api/system/open-vault-folder`
Abre a pasta do Vault no Windows Explorer (`os.startfile(vault_path)`).
- **Response (`200`):** `{ "ok": true }`

---

### 1.2 Conversas e Chat (Modo Rápido / Avaliar)

#### `GET /api/chats`
Lista conversas ordenadas por `updated_at DESC` (máx. 50).
```json
{
  "ok": true,
  "chats": [
    { "id": "chat_abc123", "title": "Ideias de micro-SaaS", "updated_at": 1765620000000 }
  ]
}
```

#### `POST /api/chats`
Cria nova conversa vazia.
- **Response (`201`):** `{ "ok": true, "chat": { "id": "chat_...", "title": "Nova conversa", "updated_at": 1765620000000 } }`

#### `GET /api/chats/<chat_id>`
Retorna metadados e todas as mensagens da conversa.
```json
{
  "ok": true,
  "chat": { "id": "chat_abc123", "title": "Ideias de micro-SaaS", "updated_at": 1765620000000 },
  "messages": [
    {
      "id": "msg_1",
      "role": "user",
      "content": "Anota essa ideia: gerador de propostas para clínicas",
      "mode": "rapido",
      "actions": [],
      "created_at": 1765620000000
    },
    {
      "id": "msg_2",
      "role": "assistant",
      "content": "Anotado na sua Inbox! Estruturei os próximos passos...",
      "mode": "rapido",
      "model": "openai/gpt-oss-120b",
      "actions": [
        { "type": "create_note", "path": "01-Inbox/2026-12-13-gerador-propostas-clinicas.md", "title": "Gerador de propostas para clínicas" }
      ],
      "created_at": 1765620001200
    }
  ]
}
```

#### `DELETE /api/chats/<chat_id>`
Manda a conversa para a **lixeira**: ela sai da lista, mas as mensagens ficam no `pegasus.db` por 30 dias
(`chat_store.LIXEIRA_DIAS`) e depois somem de vez. Os pedidos de aprovação ainda pendentes da conversa são
recusados. Não apaga notas do Obsidian Vault.
- **Response (`200`):** `{ "ok": true, "pedidos_recusados": 0 }`

#### `POST /api/chats/<chat_id>/guardar`
"Guardar e apagar": grava a conversa numa nota em `07-Conversas/pegasus/` (tipo `conversa-guardada`, com
resumo, temas, ideias e decisões do modelo forte, a lista das notas que a conversa criou ou mudou e a conversa
inteira) e manda para a lixeira. Guardar de novo regrava a mesma nota. Sem modelo forte, grava sem resumo e
avisa. Corpo: `{ "resumir"?: bool (padrão true), "ideias_na_inbox"?: bool (padrão false) }`.
- **Response (`200`):** `{ "ok": true, "nota": "07-Conversas/pegasus/...md", "resumo": bool, "ideias_na_inbox": 0,
  "pedidos_recusados": 0, "notas_ligadas": [...], "avisos": [...] }`

#### Lixeira
- `GET /api/lixeira` → `{ ok, dias, chats: [{ ...conversa, deleted_at, apaga_em, mensagens }] }` (limpa antes o
  que passou dos 30 dias).
- `POST /api/lixeira/<chat_id>/restaurar` → `{ ok, chat }`.
- `DELETE /api/lixeira/<chat_id>` → apaga de vez, sem volta (só conversa que já está na lixeira).

#### `POST /api/chat/stream` (Fase 1)
Mesmo corpo do `POST /api/chat`, mais `"raciocinio": "curto" | "longo"` (opcional; padrão: curto no modo Rápido,
longo no Avaliar). Responde em Server-Sent Events (`text/event-stream`), uma linha `data: {json}` por evento:
- `{"type": "delta", "text": "..."}`: pedaço da resposta enquanto o modelo escreve (sem raciocínio interno);
- `{"type": "actions", "actions": [...]}`: gravações feitas pelas ferramentas (mesmo formato de `actions`);
- `{"type": "done", ...}`: a resposta final, igual à do `POST /api/chat` (a tela troca o texto parcial por ela);
- `{"type": "error", "status": 400, "error": "..."}`: falha (o HTTP já respondeu 200 antes de começar).

#### `POST /api/config/test-provider` (Fase 1)
`{"provider": "claude" | "gemini" | "groq", "api_key"?: "..."}` → `{ok, message}` ou erro. Sem `api_key`, testa a
chave já salva.

#### `GET /api/custos` (Fase 1)
Gasto com IA no mês, calculado pelo Python a partir dos tokens de cada resposta e da tabela de preços
(`custos.py`). → `{ok, mes, total_usd, limite_usd, percentual, bloqueado, modelos: [{provider, model, chamadas,
input_tokens, output_tokens, custo_usd, preco_conhecido}]}`. Com `bloqueado: true`, só os provedores gratuitos
(Groq, Gemini sem preço configurado) continuam recebendo pedidos até o mês virar.

#### `POST /api/chat`
Envia mensagem para o Pegasus com contexto real do Vault e grava no Obsidian. Desde a Fase 1, o modelo é o
primeiro da cadeia de provedores (Claude, Gemini; Groq conforme docs/PRIVACIDADE.md) e grava pelas ferramentas
nativas `create_note`, `update_note` e `update_memory` (o bloco `pegasus_action` continua aceito como reserva).
A resposta ganhou `provider`, `used_fallback`, `reasoning` e `usage` (tokens de entrada e saída).
`raciocinio` (`curto` | `longo`) é opcional: sem ele, o roteador decide pelo modo e pela pergunta (botão "Pensar mais" envia `longo`).
No raciocínio longo com fontes, o conferente revisa a resposta e pode acrescentar um aviso (`CONFERENTE=auto|sempre|desligado`).
- **Request:**
```json
{
  "chat_id": "chat_abc123",
  "message": "Avalia minhas ideias da Inbox e monta a matriz de decisão",
  "mode": "avaliar",
  "pinned_notes": ["01-Inbox/2026-12-13-gerador-propostas-clinicas.md"],
  "raciocinio": "longo"
}
```
  - `mode`: `"rapido"` (padrão) ou `"avaliar"`.
  - Se `chat_id` for `null`/omitido, o backend cria um novo chat automaticamente e define o título a partir dos primeiros 48 caracteres da mensagem.
- **Response (`200`):**
```json
{
  "ok": true,
  "chat_id": "chat_abc123",
  "chat_title": "Avalia minhas ideias da Inbox...",
  "user_message_id": "msg_10",
  "assistant_message": {
    "id": "msg_11",
    "role": "assistant",
    "content": "Comparei suas 3 ideias reais da Inbox...",
    "mode": "avaliar",
    "model": "openai/gpt-oss-120b",
    "actions": [
      {
        "type": "create_note",
        "path": "03-Decisoes/2026-12-13-comparativo-ideias.md",
        "title": "Comparativo de Ideias",
        "score": 8.15
      }
    ],
    "created_at": 1765620005000
  },
  "pending_updates": [],
  "latency_ms": 920
}
```
- `pending_updates`: quando o modelo emite `update_note` com `body` (sobrescrita total de nota existente), o backend **não grava**. Cada item `{ "type": "pending_update", "path", "title", "old_content", "new_content" }` vem aqui e também em `assistant_message.actions` (persistido no histórico). A UI mostra o diff e só aplica via `PUT /api/vault/note` depois que o usuário clicar em `Aplicar alteração`.
- Outros tipos possíveis em `actions`: `update_note` (status/append/tags/scores, gravado direto), `update_memory` (`{"type": "update_memory", "path": "MEMORIA.md", "title": "Memória"}`) e `error`.

---

### 1.3 Transcrição de Voz (Groq Whisper)

#### `POST /api/transcribe`
Recebe áudio gravado pelo microfone (`MediaRecorder`).
- **Formato aceito:** corpo binário bruto com header `Content-Type: audio/webm` (ou `audio/ogg`, `audio/wav`, `audio/mp4`) e header opcional `X-Filename: gravacao.webm` *(enviar binário bruto evita parser multipart complexo no servidor stdlib e simplifica o `fetch` no frontend!)*.
- **Response (`200`):**
```json
{
  "ok": true,
  "text": "Anota uma ideia de criar um painel simples de controle financeiro para autônomos.",
  "model": "whisper-large-v3-turbo",
  "latency_ms": 640
}
```

---

### 1.4 Obsidian Vault (CRUD + Quick Save)

#### `GET /api/vault/tree?q=<opcional>`
Retorna a árvore das 4 pastas canônicas + metadados extraídos do frontmatter YAML.
```json
{
  "ok": true,
  "vault_path": "C:\\Users\\SEU_USUARIO\\Documents\\Pegasus-Vault",
  "folders": [
    {
      "name": "01-Inbox",
      "label": "Inbox",
      "count": 2,
      "notes": [
        {
          "path": "01-Inbox/2026-12-13-ideia-x.md",
          "filename": "2026-12-13-ideia-x.md",
          "title": "Ideia X",
          "status": "inbox",
          "score": null,
          "updated_at": 1765620000000
        }
      ]
    }
  ]
}
```

#### `GET /api/vault/note?path=01-Inbox/...md`
Lê o conteúdo Markdown bruto e frontmatter parseado de uma nota.
```json
{
  "ok": true,
  "path": "01-Inbox/2026-12-13-ideia-x.md",
  "title": "Ideia X",
  "frontmatter": { "tipo": "inbox", "criado_em": "2026-12-13", "status": "nova" },
  "content": "---\ntipo: inbox\n...\n---\n\n# Ideia X\n...",
  "hash": "sha256 do conteúdo (Fase 1: base do compare-and-swap)"
}
```

#### `POST /api/vault/note`
Cria nota manualmente em uma das 4 pastas canônicas.
- **Request:** `{ "folder": "01-Inbox", "title": "Nova Ideia", "content": "Texto..." }`
- **Response (`201`):** `{ "ok": true, "path": "01-Inbox/2026-12-13-nova-ideia.md" }`

#### `PUT /api/vault/note`
Atualiza conteúdo completo de uma nota existente (usado pelo editor no Drawer).
- **Request:** `{ "path": "01-Inbox/2026-12-13-nova-ideia.md", "content": "---\n...", "base"?: "conteúdo que a pessoa abriu", "base_hash"?: "hash do GET" }`
- **Response (`200`):** `{ "ok": true, "path": "01-Inbox/2026-12-13-nova-ideia.md" }`
- **Fase 1 (compare-and-swap):** com `base` ou `base_hash`, a nota só é gravada se o que está no disco ainda é o
  que a pessoa abriu. Se mudou (o Obsidian salvou no meio), **`409`** `{ "ok": false, "code": "nota_mudou" }` e
  nada é sobrescrito. O editor e o cartão de diff sempre mandam `base`. Sem nenhum dos dois, grava como antes.

#### `DELETE /api/vault/note?path=01-Inbox/...md`
Exclui uma nota do Vault (com confirmação na UI).
- **Response (`200`):** `{ "ok": true }`

#### `POST /api/vault/quick-save`
Botão de 1 clique `📥 Salvar na Inbox` presente em qualquer mensagem do chat.
- **Request:** `{ "title": "Opcional", "content": "Texto da mensagem", "source": "chat" }`
- Se `title` for omitido, gera automaticamente a partir da primeira linha limpa (máx. 60 chars).
- **Response (`201`):** `{ "ok": true, "path": "01-Inbox/2026-12-13-slug.md", "title": "..." }`

#### `GET /api/vault/memory`
Lê `MEMORIA.md` na raiz do Vault (cria o arquivo padrão se faltar). Conteúdo completo, sem truncar.
- **Response (`200`):** `{ "ok": true, "path": "MEMORIA.md", "content": "---\ntipo: memoria\n..." }`

#### `PUT /api/vault/memory`
Salva a edição manual do usuário (escrita atômica UTF-8).
- **Request:** `{ "content": "Markdown completo", "base"?: "conteúdo que a pessoa abriu" }`
- **Response (`200`):** `{ "ok": true, "path": "MEMORIA.md" }` · **`409` `nota_mudou`** se a memória mudou desde `base`.
- A memória entra em toda conversa como `<memoria>...</memoria>` antes de `<vault>` (limitada a ~2.500 caracteres).

---

### 1.5 Ponte OpenCode (Modo Profundo)

#### `GET /api/opencode/agents`
Lista os 6 agentes configurados e seus metadados (mesma ordem da Hub: `gerente`, `estrategista`, `copy`, `pesquisador`, `dev`, `revisor`). Fase 2: o `video` foi fundido ao `copy`; um pedido com `agent: "video"` (aqui, em `/api/opencode/run` e no chat do OpenCode) vai para o `copy`.
```json
{
  "ok": true,
  "default_agent": "gerente",
  "agents": [
    { "id": "gerente", "label": "Gerente", "role": "Orquestrador Principal", "icon": "🎯" }
  ]
}
```

#### `POST /api/opencode/prepare-spec`
Usa a Groq (Modo Rápido) para sintetizar um rascunho de SPEC limpo antes da confirmação do usuário.
- **Request:** `{ "note_paths": ["02-Ideias-Avaliadas/...md"], "extra_instructions": "Focar em MVP vendável em 48h", "chat_excerpt": "Opcional" }`
- **Response (`200`):**
```json
{
  "ok": true,
  "suggested_title": "MVP Gerador de Propostas",
  "suggested_agent": "gerente",
  "spec_markdown": "# SPEC — MVP Gerador de Propostas\n..."
}
```

#### `POST /api/opencode/run`
Salva o SPEC confirmado em `04-Projetos-OpenCode/` e dispara `opencode-cli.exe` em background silencioso.
- **Request:**
```json
{
  "title": "MVP Gerador de Propostas",
  "agent": "gerente",
  "spec_markdown": "# SPEC — ...",
  "workdir": "C:\\Users\\SEU_USUARIO\\.gemini\\antigravity\\scratch",
  "source_notes": ["02-Ideias-Avaliadas/2026-12-13-gerador-propostas.md"]
}
```
- **Response (`202`):**
```json
{
  "ok": true,
  "run_id": "run_xyz789",
  "spec_path": "04-Projetos-OpenCode/2026-12-13-mvp-gerador-de-propostas-spec.md",
  "status": "starting"
}
```

#### `GET /api/opencode/status?run_id=<opcional>`
Retorna estado ao vivo combinando execuções disparadas pelo Pegasus + leitura read-only do `opencode.db` (sessão correlacionada, 6 agentes, timeline recente, totais de tokens e alertas).
```json
{
  "ok": true,
  "runs": [
    {
      "run_id": "run_xyz789",
      "title": "MVP Gerador de Propostas",
      "agent": "gerente",
      "spec_path": "04-Projetos-OpenCode/2026-12-13-mvp-gerador-de-propostas-spec.md",
      "session_id": "ses_...",
      "status": "working",
      "started_at": 1765620100000,
      "finished_at": null,
      "exit_code": null,
      "summary_path": null
    }
  ],
  "live": {
    "session_id": "ses_...",
    "title": "[Pegasus] MVP Gerador de Propostas",
    "status": "working",
    "agents": [
      {
        "id": "gerente",
        "label": "Gerente",
        "icon": "🎯",
        "status": "working",
        "model": "Nemotron 3 Ultra 550B",
        "duration_sec": 24.3,
        "latest_text": "...",
        "tools": []
      }
    ],
    "timeline": [],
    "alerts": [],
    "totals": { "tokens_in": 12400, "tokens_out": 950, "working_count": 1 }
  }
}
```

#### `POST /api/opencode/save-summary`
Salva o resumo final da entrega da sessão OpenCode em `04-Projetos-OpenCode/` (ou anexa ao SPEC correspondente).
- **Request:** `{ "run_id": "run_xyz789" }`
- **Response (`200`):** `{ "ok": true, "summary_path": "04-Projetos-OpenCode/2026-12-13-mvp-gerador-de-propostas-entrega.md" }`

### 1.6 Projetos (Fase 3)

Um projeto junta instruções, arquivos de texto e notas fixas do Vault. Fica no banco local (`pegasus.db`), não no Vault. Toda conversa do projeto recebe esse contexto num bloco `<projeto>`, entre a memória e o Vault; os arquivos entram como fontes citáveis (`tipo="arquivo"`), e as notas fixas entram inteiras, antes das fixadas na mensagem.

- `GET /api/projects` → `{ "ok": true, "projects": [Projeto] }`
- `POST /api/projects` com `{ "name", "instructions"?, "notes"? }` → `201 { "ok": true, "project": Projeto }`
- `GET`/`PATCH`/`DELETE /api/projects/<id>`. O `PATCH` aceita `name`, `instructions` e `notes`. Excluir o projeto não apaga as conversas: elas só saem dele.
- `POST /api/projects/<id>/files` com `{ "name", "content" }` (só texto, até 200.000 caracteres, até 20 arquivos) → `201 { "ok": true, "project": Projeto }`
- `DELETE /api/projects/<id>/files/<file_id>` → `{ "ok": true, "project": Projeto }`
- `Projeto`: `{ "id", "name", "instructions", "notes": [caminho], "files": [{ "id", "name", "chars", "created_at" }], "chat_count", "created_at", "updated_at" }`
- Conversa no projeto: `POST /api/chat` e `/api/chat/stream` aceitam `project_id` ao criar a conversa; depois o projeto vem da própria conversa. `PATCH /api/chats/<id>` aceita `{ "project_id": "<id>" | null }` para mover a conversa. `GET /api/chats` devolve `project_id` em cada conversa.
- Limites: nome até 80 caracteres, instruções até 8.000, até 10 notas fixas (só dentro do Vault).

---

## 2. Protocolo Híbrido LLM → Vault (`pegasus_action`)

Para manter o consumo de tokens mínimo e funcionar perfeitamente em `openai/gpt-oss-120b` e `qwen/qwen3.8-27b` sem tool-calling pesado:

1. O System Prompt instrui o Pegasus a responder sempre em **PT-BR direto, prático e sem enrolação**.
2. O Pegasus **só emite** o bloco abaixo quando:
   - O usuário pedir para anotar, salvar, registrar, estruturar, avaliar ou decidir; **OU**
   - O modo selecionado for `"avaliar"` e houver ideias suficientes para gerar uma nota de avaliação ou decisão.
3. Formato exato no final da resposta do modelo:
````markdown
```pegasus_action
{
  "actions": [
    {
      "type": "create_note",
      "folder": "01-Inbox",
      "title": "Título curto da ideia",
      "tags": ["saas", "clinicas"],
      "scores": { "retorno": 8, "velocidade": 7, "esforco": 4 },
      "body": "## Resumo\n...\n\n## Próximos passos\n- ..."
    }
  ]
}
```
````
4. **Regras no backend (`brain.py`):**
   - Extrai o bloco com regex tolerante (` ```pegasus_action\s*(\{.*?\})\s*``` `).
   - Remove o bloco da string final exibida ao usuário (o usuário nunca vê JSON cru!).
   - Valida `folder` (somente uma das 4 pastas canônicas) e `type` (`create_note`, `update_note` ou `update_memory`).
   - `update_note` com `body` vira `pending_update` (diff para o usuário confirmar); `status`, `append`, `tags` e `scores` gravam direto.
   - `update_memory` acrescenta a linha de `append` em `MEMORIA.md` e atualiza `atualizado_em`.
   - Notas criadas em `02-Ideias-Avaliadas` ou `03-Decisoes` ganham `## Referências` com `[[pasta/nome-sem-extensao]]` das notas de origem (`source_notes` da ação, notas fixadas e notas que o mesmo lote atualiza).
   - O SPEC em `04-Projetos-OpenCode` recebe `Notas de origem: [[...]]` dentro de `## Contexto do Vault`, e o resumo de entrega liga ao SPEC e às notas de origem com wikilinks.
   - Para `02-Ideias-Avaliadas`: se `scores` (`retorno`, `velocidade`, `esforco`) vier preenchido, o Python recalcula `score = round(retorno * 0.45 + velocidade * 0.35 + (11 - esforco) * 0.20, 2)` e `recomendacao` deterministicamente antes de gravar o frontmatter YAML!
   - Se o JSON do modelo vier malformado, o backend **não quebra** a resposta do chat — registra aviso no log local e entrega a resposta textual normalmente (o usuário ainda tem o botão `📥 Salvar na Inbox` de 1 clique!).

---

## 3. Templates Markdown do Obsidian Vault

### 3.1 `01-Inbox/YYYY-MM-DD-<slug>.md`
```markdown
---
tipo: inbox
titulo: "<Título>"
criado_em: 2026-12-13
status: nova
origem: chat
tags: [ideia]
---

# <Título>

<Conteúdo capturado>
```

### 3.2 `02-Ideias-Avaliadas/YYYY-MM-DD-<slug>.md`
```markdown
---
tipo: ideia-avaliada
titulo: "<Título>"
criado_em: 2026-12-13
status: avaliada
retorno: 8
velocidade: 7
esforco: 4
score: 7.45
recomendacao: "Validar Antes"
tags: [ideia, avaliada]
---

# <Título>

## Resumo da Oportunidade
...

## Pontuação (Retorno × Velocidade × Esforço)
| Critério | Nota (1–10) | Peso |
|---|---|---|
| Retorno / Dinheiro | 8 | 45% |
| Velocidade | 7 | 35% |
| Esforço (invertido) | 4 | 20% |
| **Score Final** | **7.45** | **100%** |

## Riscos e Próximo Passo
...
```

### 3.3 `03-Decisoes/YYYY-MM-DD-<slug>.md`
```markdown
---
tipo: decisao
titulo: "<Título da Decisão>"
criado_em: 2026-12-13
escolhida: "<Nome da Ideia Escolhida>"
status: decidida
---

# <Título da Decisão>

## Matriz Comparativa
| Ideia | Retorno | Velocidade | Esforço | Score | Veredito |
|---|---|---|---|---|---|
| ... | ... | ... | ... | ... | ... |

## Decisão Final e Justificativa
...

## Próximo Passo Imediato
...
```

### 3.4 `04-Projetos-OpenCode/YYYY-MM-DD-<slug>-spec.md`
```markdown
---
tipo: projeto-opencode
titulo: "<Título>"
criado_em: 2026-12-13
agente: gerente
status: enviado
notas_origem:
  - "02-Ideias-Avaliadas/..."
---

# SPEC — <Título>

## Objetivo
...

## Contexto do Vault
...

## Entregáveis Esperados
- ...

## Critérios de Pronto
- ...
```

---

## 4. Sessões contínuas do OpenCode no chat (Prompt D)

### 4.1 Tabela `chats` (migração automática em `chat_store.init()`)
Colunas novas: `kind` (`'chat'` | `'opencode'`), `pinned` (0/1), `opencode_session_id`, `opencode_agent`, `opencode_run_id`.
`opencode_runs` ganhou `chat_id` e `reply_msg_id` (resposta já gravada no histórico).
`GET /api/chats` devolve esses campos, fixados primeiro, e `oc_status` (status da última run do projeto).

### 4.2 `POST /api/opencode/chat` → 202
Corpo: `{ "chat_id"?: str, "message": str, "agent"?: str (padrão "pesquisador"), "pinned_notes"?: [str], "workdir"?: str }`.
- Sem `chat_id`: cria chat `kind='opencode'` e roda `opencode-cli run --title "[Pegasus] <título>" --agent <a> [--file <nota>]... --auto <mensagem>`.
- Com `chat_id` (projeto já com sessão): `opencode-cli run --session <id> --agent <a> [--file ...] --auto <mensagem>`.
- A mensagem vai natural (sem SPEC). 400 se o projeto ainda está respondendo, se o chat não é `opencode` ou se o agente é inválido; 404 se o chat não existe.
- Resposta: `{ ok, chat, user_message, run_id, status: "working" }`.
- Ao terminar o CLI, a resposta completa (texto final da sessão raiz no `opencode.db` em `mode=ro`, ou o stdout limpo como fallback) é gravada em `messages` com `role='assistant'`, `mode='opencode'`, `model='opencode/<agente>'`.

### 4.3 `GET /api/opencode/chat/<chat_id>/live` → 200
`{ ok, chat_id, run_id, status: "working"|"done"|"error"|"idle"|"unknown", agent, active_agents, session_id, partial_text, duration_sec, tokens_in, tokens_out, alerts, reply_saved, reply_message_id }`.
O frontend faz polling a cada 2,5 s enquanto `status == "working"` e recarrega o feed quando `reply_message_id` aparece.

### 4.4 Fixar e renomear
- `PATCH /api/chats/<chat_id>` com `{ "pinned"?: bool, "title"?: str }` → `{ ok, chat }`.
- `POST /api/chats/<chat_id>/pin` com `{ "pinned"?: bool }` (sem corpo: alterna) → `{ ok, chat }`.

### 4.5 `POST /api/opencode/run` (Modal detalhado)
Continua igual, e agora também cria um chat `kind='opencode'` vinculado (devolvido em `chat`) para o projeto aparecer na sidebar e poder ser continuado.

---

## 5. Fase 1: estabilidade de fluxo e cofre

### 5.1 Compare-and-swap no cofre (`vault.py`)

O cofre fica no OneDrive e a pessoa edita no Obsidian enquanto o Pegasus grava. Toda escrita que parte de uma
leitura confere, na hora de gravar e sob o lock do processo, se o hash (SHA-256, ignorando BOM, CRLF e quebras de
linha no fim) do que está no disco é o hash do que foi lido.

| Escrita | Como | Se a nota mudou no meio |
|---|---|---|
| `update_note` do modelo: `status`, `tags`, `append`, `scores` (`brain._update`) | `vault.modificar_nota` | a alteração é refeita sobre o texto novo (até 3 vezes); depois, `NotaMudou` e nada é gravado |
| `update_note` com `body` (reescrita total) | continua virando `pending_update` | o PUT com `base` recusa com 409 |
| Acréscimo na memória (`update_memory(append=...)`) | CAS + refazer | a linha entra no texto novo |
| Editor (`PUT /api/vault/note` e `/memory` com `base`) | `_gravar_se_igual` | 409 `nota_mudou` |
| "Aplicar a biblioteca a uma ideia" (`conhecimento.salvar_aplicacao`) | `modificar_nota` | a seção entra no texto novo |
| Marca de conferência do SPEC (`verificacao._marcar_spec`) | `modificar_nota` | refeita sobre o texto novo |
| Notas geradas: conversa (`07-Conversas`), ficha, insights, capítulos e resumo do livro, conversa importada | `vault.gravar_gerada` | ver abaixo |
| Fase 2: fichas do `06-Conhecimento` (`fonte.md`, `cap-NN.md`) | `vault.gravar_gerada` | ver 6.1 |
| Fase 2: conceitos do `06-Conhecimento` (criar e trocar a definição padrão) | CAS "não existe" e `modificar_nota` | ver 6.1 |

**Notas geradas.** O Pegasus regera essas notas sozinho. Cada uma leva no frontmatter `pegasus_hash: <sha256>` do
que o Pegasus escreveu. Se o hash não bate (a pessoa mexeu no Obsidian) ou a nota muda no meio da gravação, a
versão da pessoa fica intacta e a nova vai para `<nome> (versão do Pegasus).md`, que passa a ser a nota gerada.
Nota antiga, sem a marca, é regravada como antes (e ganha a marca). `NotaMudou` é um `ValueError`: quem já tratava
`ValueError` continua tratando, e o servidor responde 409 `nota_mudou`.

Limite que fica: o Windows não tem compare-and-swap de arquivo; entre a conferência e o `os.replace` sobra uma
janela de microssegundos em que outro programa ainda pode gravar.

### 5.2 Orçamento e checkpoint do "Ler livro" (`biblioteca.py`)

- Cada rodada tem um `fluxo.Orcamento`: no máximo `LER_LIVRO_MAX_CHAMADAS` chamadas ao modelo (padrão 400, cada
  nova tentativa conta) e `LER_LIVRO_MAX_MINUTOS` de relógio (padrão 120; espera de cota que passaria do limite
  também para). `0` = sem limite.
- Cada bloco lido vai na hora para `PEGASUS_DATA_DIR/biblioteca/<id>/leitura.json` (`{"versao", "assinatura",
  "blocos": {"<cap>.<bloco>": {"ficha", "tiradas"}}}`). A assinatura muda se o livro ou o tamanho do bloco mudar.
- Parou (limite, cota do dia, Pegasus fechado): desde a Fase 2, `leitura: "pausada"` (veja 6.2). A próxima
  rodada só chama o modelo para os blocos que faltam (e os que falharam).
- Terminou sem falhas: o checkpoint sai, e "Ler de novo" começa do zero.
- Fila: `LER_LIVRO_SIMULTANEOS` livros por vez (padrão 1). Os outros ficam `lendo` com "Na fila: esperando outro
  livro terminar", sem gastar cota.

### 5.3 Contrato mínimo de etapa (`fluxo.py`)

```text
Entrada(etapa: str, dados: dict, origem: str, orcamento: Orcamento | None)
Saida(etapa, ok, dados: dict, gravados: [str], pendentes: [dict], avisos: [str], erro, codigo, checkpoint)
```

- `fluxo.executar(fn, entrada)` sempre devolve `Saida`: exceção vira `ok=False` com `codigo` (o `code` da exceção
  ou o nome dela; `"orcamento"` para `OrcamentoEsgotado`; `"contrato"` para entrada ou saída fora do formato).
- `fluxo.encadear(entrada, [(nome, fn), ...])`: os `dados` de uma etapa são a entrada da próxima; `gravados`,
  `pendentes` e `avisos` se somam; para na primeira falha.
- Só o Python grava (`gravados`); o que o modelo propôs vai em `dados`; o que espera o "ok" da pessoa vai em
  `pendentes`.

| Etapa | Entrada.dados | Saida.dados |
|---|---|---|
| `leitura.bloco` (`biblioteca.etapa_ler_bloco`) | `{paginas: [[rótulo, texto]], livro, capitulo}` | `{ficha: {ideia, conceitos, citacoes}, tiradas}` |
| `registro` (`brain.etapa_registrar`; `execute_actions` passa por ela) | `{vault_path, acoes: [dict], fixadas: [str], memoria_livre}` | `{resultados: [dict]}` + `gravados`, `pendentes`, `avisos` |
| Fase 3: `avaliacao` (`brain.etapa_avaliar`, antes do `registro`) | a mesma do `registro` | a mesma, com `scores`/`matrix` calculados, + `avaliacoes` (ver 7.2) |
| Fase 3: o chat (`brain.handle_chat`) | `preparar -> conversar -> revisar -> entregar` | ver 7.2 |

---

## 6. Fase 2: cofre fechado, retomada clara e higiene dos agentes

### 6.1 CAS no `06-Conhecimento`; escrita no Windows

(Fase 3: as linhas do Notion saíram desta tabela junto com o importador; veja 7.1.)

| Arquivo | Como grava | Se a pessoa mexeu |
|---|---|---|
| `06-Conhecimento/<fonte>/fonte.md` e `cap-NN.md` (`conhecimento._gravar_fonte`) | `vault.gravar_gerada` | a edição fica; a versão nova vai para a cópia (6.4) |
| Ficha `cap-NN.md` que saiu do mapa numa revisão | apaga só se não foi editada | editada no Obsidian: fica no lugar (log) |
| `06-Conhecimento/_conceitos/<x>.md`, criação (`garantir_conceito`) | CAS "o arquivo não pode existir" | o Obsidian criou antes: a nota dele vale |
| Definição padrão do conceito (`definir_padrao`) | `vault.modificar_nota` (só a seção `## Definição padrão` muda) | refeita sobre o texto novo (até 3 vezes) |
| `dados.json` e `mapa.json` do conhecimento | `vault.escrever_atomico` | só o Pegasus escreve |

`vault._atomic_write` (e `escrever_atomico`) tenta de novo quando o Windows devolve `PermissionError` (OneDrive
ou Obsidian segurando o arquivo): esperas de 0,05, 0,1, 0,2, 0,4 e 0,8 s (`vault.ESPERAS_ESCRITA`, ~1,5 s no total).
Depois disso o erro sobe e o temporário é apagado.

### 6.2 Estado `"pausada"` do Ler livro

`GET /api/biblioteca` devolve, em cada fonte:

| Campo | Valores |
|---|---|
| `leitura` | `"nao"`, `"lendo"`, `"pronta"`, `"falhou"`, `"pausada"` |
| `leitura_motivo` | só em `"pausada"`: `"orcamento"` (limite de chamadas/tempo), `"cota_dia"` (a cota do dia acabou), `"fechou"` (o Pegasus fechou no meio) |
| `leitura_pausa` | a frase para a tela em `"pausada"` |
| `leitura_erro` | só em `"falhou"` (sem modelo, cota esgotada, nenhum bloco lido); vazio em `"pausada"` |

`"pausada"` não é erro: o lido está no checkpoint e `POST /api/biblioteca/<id>/ler` continua de onde parou. A tela
mostra "Leitura pausada (N de M blocos lidos): ..." e o botão vira **Continuar leitura**. Antes da Fase 2 esses
casos vinham como `"falhou"`.

### 6.3 Orçamento dos insights e da pesquisa

- Insights de uma fonte da biblioteca (`biblioteca._rodar_insights`): `fluxo.Orcamento` com
  `INSIGHTS_MAX_CHAMADAS` (padrão 4, cada nova tentativa conta) e `INSIGHTS_MAX_MINUTOS` (padrão 10). A chamada
  passa por `_chamar_paciente` (espera a cota por minuto, sem passar do tempo). Estourou: `insights: "falhou"`
  com "Os insights pararam: ... Clique em Refazer insights". A cota do dia acabou: o mesmo, com o motivo.
- Pesquisa (`research/hyper.py`): além do prazo, teto de chamadas ao modelo por pesquisa: 40 na rápida e 150 na
  profunda (`MODOS[modo]["max_chamadas"]`); `PESQUISA_MAX_CHAMADAS` > 0 troca o teto dos dois. Chegou no teto: as
  etapas seguintes não chamam o modelo e o relatório sai com o aviso "Chegou no limite de N chamadas ao
  modelo...". `Relatorio.chamadas` e `meta()["chamadas"]` dizem quantas foram gastas.

### 6.4 Conflito em nota gerada: aviso explícito

Quando uma nota gerada foi editada fora do Pegasus (6.1 e 5.1):

1. a nota da pessoa fica como está;
2. a versão nova vai para `<nome> (versão do Pegasus).md` com `pegasus_aviso: "A nota <nome>.md foi editada fora
   do Pegasus ... compare as duas e junte à mão."` no frontmatter;
3. o cofre registra o conflito em `<cofre>/.pegasus/conflitos.json` (`[{original, copia, em, vezes}]`, uma linha
   por nota, no máximo 200; o Obsidian esconde pastas com ponto);
4. `GET /api/vault/conflitos` lista os conflitos cuja cópia ainda existe; `DELETE /api/vault/conflitos?original=<rel>`
   tira o aviso da lista (as duas notas ficam). O log continua com o `WARNING`.

### 6.5 Fichas dos agentes

- `roteador`: papel `"regras"`, `modelo: null`, `classe_recomendada` e `classe_atual` `"nenhum"`. É o
  `roteador.py` (regras em Python, sem chamar modelo). A ficha antiga dizia Claude Haiku.
- `resumos` (nova): papel `"resume"`, chave `CLAUDE_MODELO_RAPIDO` (Haiku): resumo de conversa importada e reserva
  dos auxiliares da pesquisa.
- OpenCode: 6 agentes. O `video` foi fundido ao `copy` (que passa a "Textos, Persuasão e Roteiros");
  `config.AGENT_ALIASES = {"video": "copy"}` vale em `/api/opencode/run`, no chat do OpenCode e em
  `OPENCODE_DEFAULT_AGENT`.
- `agentes/opencode/`: modelo (`_modelo.md`) e instruções (`README.md`) para versionar os `.md` dos agentes sem
  chaves nem caminhos do PC. Os arquivos reais continuam só no PC até a pessoa copiá-los para lá.

---

## 7. Fase 3: só Obsidian, chat como fluxo e protocolo dos agentes

### 7.1 O Notion saiu

O cofre do Obsidian é a **única fonte da verdade**. Saíram: `notion_sync.py`, `scripts/notion_para_obsidian.py`,
`docs/NOTION.md`, o índice do Notion (`indice.get_notion_index`, `search_notion`), a camada `<notion>` do contexto,
o item "Cópia do Notion" do Status e as chaves `NOTION_API_TOKEN`, `NOTION_WORKSPACE_ID` e `NOTION_VAULT_PATH`
(um `.env` antigo com elas continua funcionando: o Pegasus só as ignora). Fontes `tipo: "notion"` em mensagens
antigas aparecem só pelo nome. A pasta `PEGASUS_DATA_DIR/indice-notion` e o cofre do Notion no disco não são
apagados pelo Pegasus: apague à mão se não quiser mais.

O CAS e os avisos de conflito (6.4) continuam iguais: protegem as notas que o Pegasus gera no cofre do Obsidian.

### 7.2 O chat é um fluxo de etapas

`brain.handle_chat` = `fluxo.encadear(Entrada("chat", {cfg, payload, on_event}), ETAPAS_CHAT)`:

| Etapa | O que faz | Grava? |
|---|---|---|
| `preparar` | confere a mensagem, acha conversa e projeto, monta contexto, prompt e ferramentas, roda a pesquisa profunda pedida | não |
| `conversar` | rodadas modelo -> ferramentas -> modelo; o que o modelo propõe gravar passa por `avaliacao` e `registro` | sim (`gravados`, `pendentes`) |
| `revisar` | a avaliação da resposta: curadoria (Python) e conferente (raciocínio longo) | não (`avisos`) |
| `entregar` | cria/renomeia a conversa, salva gráficos, guarda as mensagens e a nota da conversa | sim |

- Entre as etapas viaja `dados["turno"]` (o estado da mensagem; só o Python mexe nele). A última devolve
  `dados["resposta"]`, igual ao `/api/chat` de antes.
- `Saida.excecao` (nova, fora de `para_dict`) guarda a exceção original. `handle_chat` a levanta de novo, então o
  servidor continua respondendo 400 (mensagem vazia), 404 (conversa ou projeto não encontrado) e o erro do provedor.
- **Avaliação como etapa** (`brain.etapa_avaliar`): `execute_actions` = `encadear(avaliacao -> registro)`. A
  avaliação confere o placar que o modelo propôs: notas inteiras de 1 a 10, `score` e recomendação calculados pelo
  Python; placar que não dá para calcular sai da ação com aviso (a nota é gravada sem a tabela); matriz ordenada,
  ideia sem nota fica de fora com aviso. `Saida.dados.avaliacoes = [{titulo, score, recomendacao, origem}]`.

### 7.3 Riscos do `--auto` e de `MODELOS_RESERVA=todos`

**`OPENCODE_AUTO`** (novo; `pasta` | `sempre` | `nunca`; padrão `pasta`). O `--auto` faz o OpenCode aprovar sozinho
tudo o que o `opencode.json` não nega. Com `pasta`, o Pegasus só passa `--auto` quando a pasta de trabalho é a
`OPENCODE_WORKDIR` (ou a pasta do Pegasus) ou fica dentro de uma pasta de `MAOS_PASTAS`, e nunca quando é o Vault ou
contém o Vault (`opencode_bridge.auto_permitido`). Fora disso roda sem `--auto` e valem as regras `ask` do
`opencode.json`; um `ask` pode deixar a execução esperando, e o aviso de "parado há 5 min" de sempre aparece.
`sempre` volta ao comportamento de antes.

**`MODELOS_RESERVA=todos`** continua o padrão (pedido do Lucas: "tem que funcionar com qualquer modelo"). O que
mudou: quando a resposta veio de um gratuito de fora (Groq, NVIDIA, OpenCode) porque o modelo principal (Claude,
Gemini ou local) não respondeu, a resposta leva `reserva_publica` (texto) em `/api/chat` e em `meta` da mensagem,
dizendo que a mensagem e as notas do contexto foram para esse provedor. Não aparece quando a pessoa escolheu esse
provedor em Configurações, nem quando só há gratuitos ligados. O perfil continua nunca saindo para os gratuitos.

### 7.4 Conflitos do cofre na tela nova

A tela nova lê `GET /api/vault/conflitos` ao abrir, a cada atualização do Vault e a cada 60 s, e mostra uma barra
discreta ("A nota X foi editada no Obsidian...") com **Ver**. Cada conflito tem **Abrir as duas** (a nota editada na
área principal e a cópia "(versão do Pegasus)" no painel ao lado) e **Dispensar** (`DELETE
/api/vault/conflitos?original=<caminho>`; as duas notas ficam como estão). Erro na leitura = sem barra.

### 7.5 Agentes do OpenCode

`scripts/trazer_agentes_opencode.py` copia os 6 `.md` da pasta de agentes do OpenCode para `agentes/opencode/`,
troca chaves por `<CHAVE_REMOVIDA>` e caminhos do PC por `<PASTA_DO_USUARIO>`, confere com `check_secrets` e, com
`--fundir-video`, junta o corpo do `video.md` no `copy.md` (uma vez só). Por padrão só mostra o que faria; grava
com `--gravar`. Não mexe na pasta do OpenCode e não faz commit.

### 7.6 Intenção e navegador

`proposta_agente` (resposta do chat e `meta`) e o protocolo do navegador (`navegador_protocolo.py`): contrato em
[INTENCAO_E_NAVEGADOR.md](INTENCAO_E_NAVEGADOR.md).

## 8. Fase 4: card de intenção, permissões do navegador e os 6 agentes

### 8.1 Card de intenção na tela nova

A tela nova lê `proposta_agente` (de `meta.proposta_agente` da resposta, já guardada na mensagem) e mostra um card
abaixo da última resposta: rótulo, pergunta, motivo, disponibilidade, **Confirmar e acionar** (desabilitado com
`disponivel: false`) e **Ignorar / Manter no chat**. Nada é acionado sem o clique. O formato `proposta_agente` v1 não
mudou; `ChatDone` (evento `done` do streaming) passou a declarar o campo `proposta_agente` como opcional. Regras e
rotas em [INTENCAO_E_NAVEGADOR.md](INTENCAO_E_NAVEGADOR.md), seção 1. Nenhuma rota nova.

### 8.2 Permissões do navegador em 3 níveis

`navegador_protocolo.avaliar(acao, autenticada, url_atual, politica, dominios_permitidos, bloqueio)` devolve a
decisão `{v: 2, nivel, nome_nivel, desfecho, motivo, requer_confirmacao, proximo, assinatura}`;
`confirmar(decisao, acao, resposta)` aplica o "sim"/"não" da pessoa. `desfecho` ∈ `aprovado`, `negado`,
`bloqueado_anti_bot`, `aguardando_confirmacao`. O log (`registro`, linha `v: 2`) ganhou `nivel` e `desfecho`, e
esconde campos com cara de segredo. `SENSIVEIS` ganhou `enviar_mensagem`, `comentar`, `curtir`, `seguir`,
`compartilhar`, `alterar_configuracao` e `excluir`; `login` é sempre negado. Chaves novas no `.env`:
`NAVEGADOR_NIVEL1` (`direto` | `confirmar`) e `NAVEGADOR_SITES_AUTENTICADOS` (opt-in por domínio). Matriz completa em
[INTENCAO_E_NAVEGADOR.md](INTENCAO_E_NAVEGADOR.md), seção 3. A regra de não contornar CAPTCHA, 403 e 429 não mudou.

### 8.3 Os 6 agentes do OpenCode

O passo a passo operacional (simular, revisar, gravar, conferir segredos e testes, limpeza opcional do Notion)
está em [GUIA.md](GUIA.md), seção "Trazer os 6 agentes do OpenCode para o repositório". O script não mudou.

## 9. Fase 5: executor do navegador só leitura

### 9.1 `navegador_executor.py`

`ExecutorNavegador(driver, env=None, sessao="", politica=None, autenticada=None, dominios_permitidos=(),
pasta_log=None, intervalo_s=None, max_passos=60, max_paginas_por_minuto=10, ...)`:

- `executar(acao) -> Resultado` e os atalhos `abrir(url)`, `ler()`, `rolar(pixels)`, `esperar(segundos)`,
  `extrair(seletor)`. `confirmar(assinatura, resposta, acao=None) -> Resultado` aplica o "sim"/"não" da pessoa.
- `Resultado`: `{ok, acao, desfecho, proximo, motivo, nivel, assinatura, url, titulo, dados, passo}`; `desfecho` e
  `proximo` são os do protocolo (seção 8.2). `dados`: texto (`ler`) ou lista de textos (`extrair`), sempre dado
  de fora; `None` em bloqueio, negação, pausa ou erro.
- Antes de cada ação: `navegador_protocolo.avaliar` e uma linha `registro_da_decisao` (v2) em
  `PEGASUS_DATA_DIR/navegador/<sessao>.jsonl`; depois, uma linha com o resultado. Formato do log não mudou (v2).
- Só `abrir`, `ler`, `rolar`, `esperar`, `extrair`. Nível 3 pausa (`aguardando_confirmacao`) e nunca executa;
  qualquer outra ação é `negado`. Bloqueio anti-robô encerra a tarefa.
- `NavegadorDesligado` se `NAVEGADOR` não for `ligado`; `NavegadorIndisponivel` se o Playwright não estiver
  instalado.

### 9.2 Configuração e dependência

Chaves novas no `.env`: `NAVEGADOR` (`desligado` | `ligado`, padrão `desligado`) e `NAVEGADOR_INTERVALO_S`
(mínimo 2). Extra opcional novo no `pyproject.toml`: `navegador = ["playwright>=1.66,<2"]` (`uv sync --extra
navegador` e `uv run playwright install chromium`). Nenhuma rota HTTP nova; o card `navegador` continua
`disponivel: false`. Contrato completo em [INTENCAO_E_NAVEGADOR.md](INTENCAO_E_NAVEGADOR.md), seção 4.

## 10. Fase 6: rotação do log, trava de subrecursos e leitor de reserva na pesquisa

Contrato completo em [INTENCAO_E_NAVEGADOR.md](INTENCAO_E_NAVEGADOR.md), seção 5. Nenhuma rota HTTP nova.

### 10.1 Log com rotação

- Chaves novas no `.env`: `NAVEGADOR_LOG_MAX_KB` (padrão 1024, faixa 16 a 10240), `NAVEGADOR_LOG_MAX_ARQUIVOS`
  (200, faixa 10 a 2000) e `NAVEGADOR_LOG_DIAS` (30, faixa 1 a 365).
- Por sessão: `sessao.jsonl` e até 3 antigos (`sessao.jsonl.1` a `.3`). A rotação vem antes da linha que não cabe;
  nenhuma linha se perde; `registro_da_decisao` segue antes de cada chamada ao driver. Formato v2 sem mudança.
- `ExecutorNavegador(..., log_max_bytes=None, log_max_arquivos=None, log_dias=None)` (para testes; o padrão vem
  do `.env`).

### 10.2 Subrecursos

- `PlaywrightDriver._filtrar(route)`: todo pedido (navegação e subrecurso) passa por `checar_url`; interno é
  `abort("blockedbyclient")`. `_filtrar_ws(ws)`: WebSocket interno fecha (1008). `data:` e `blob:` passam.
  POST de navegação continua abortado; downloads, service workers, cookies, stealth e proxy continuam fora.

### 10.3 Leitor de reserva

- `research/leitor.ler_varias(cfg, urls, ler_url=None, crawl=None, navegador=None)`: o navegador é a última
  reserva, só com `cfg["navegador"] == "ligado"` e só para páginas vazias ou curtas (máximo 3 por pesquisa).
  Página lida: `{url, titulo, texto, leitor: "navegador"}`, grava no cache.
- `research/leitor.ler_com_navegador(urls, criar_executor=None) -> dict`; bloqueio anti-robô para a reserva sem
  dados da página bloqueada.
- `config.load_config()["navegador"]`: `ligado` | `desligado`, de `NAVEGADOR` (ambiente por cima do `.env`). Não
  está em `DEFAULTS`: `POST /api/config` não liga o navegador.

### 10.4 Status

- `GET /api/diagnostico` ganha o item `navegador` (grupo "Extras"): `desligado`, `falta` (ligado sem Playwright
  ou sem Chromium) ou `ok`; detalhe com a quantidade e o tamanho aproximado dos logs. Sem caminho, sem conteúdo de
  log, sem abrir navegador. (A rota de Status do Pegasus é `/api/diagnostico`; não existe `/api/status`.)

