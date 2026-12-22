# HANDOFF_CLAUDE.md — Guia e 3 Prompts Cirúrgicos (Claude Pro · Sonnet 5.5 Médio)

> **Documento histórico.** O estado atual (Fase 3, 22/12/2026): **6 agentes** no OpenCode (`gerente`, `estrategista`, `copy`, `pesquisador`, `dev`, `revisor`; o `video` foi fundido ao `copy` e um pedido com `video` vai para o `copy`); o **Notion saiu**: o cofre do Obsidian é a única fonte; o `--auto` do OpenCode só entra conforme `OPENCODE_AUTO` (padrão `pasta`). Contratos atuais em [CONTRATOS.md](CONTRATOS.md), seção 7.
>
> **Fase 6 (22/12/2026):** log do navegador com rotação e limpeza (`NAVEGADOR_LOG_MAX_KB`, `NAVEGADOR_LOG_MAX_ARQUIVOS`, `NAVEGADOR_LOG_DIAS`), trava de rede interna em todo subrecurso e WebSocket do `PlaywrightDriver`, executor como último leitor de reserva da pesquisa (só com `NAVEGADOR=ligado`) e item `navegador` no Status (`/api/diagnostico`). Ainda não ligado ao chat ([INTENCAO_E_NAVEGADOR.md](INTENCAO_E_NAVEGADOR.md), seção 5; [CONTRATOS.md](CONTRATOS.md), seção 10).
>
> **Fase 5 (22/12/2026):** executor do OpenCode Navegador só de leitura (`navegador_executor.py`: abrir, ler, rolar, esperar, extrair), desligado por padrão (`NAVEGADOR=desligado`), preso a `navegador_protocolo.avaliar` e ao log v2 antes de cada passo; nível 3 pausa e nunca executa; CAPTCHA/403/429 encerram a tarefa. Ainda não ligado ao chat ([INTENCAO_E_NAVEGADOR.md](INTENCAO_E_NAVEGADOR.md), seção 4; [CONTRATOS.md](CONTRATOS.md), seção 9).
>
> **Fase 4 (22/12/2026):** card de intenção na tela nova (`proposta_agente`), permissões do navegador em 3 níveis ([INTENCAO_E_NAVEGADOR.md](INTENCAO_E_NAVEGADOR.md), seção 3) e o passo a passo para trazer os 6 agentes do PC para `agentes/opencode/` ([GUIA.md](GUIA.md), "Trazer os 6 agentes do OpenCode para o repositório"). Contratos em [CONTRATOS.md](CONTRATOS.md), seção 8.

## 0. Preparação do Projeto "Pegasus" no Claude Pro (fazer 1 vez)

1. Crie o Projeto **Pegasus** no Claude Pro.
2. Adicione em **Project Knowledge (Conhecimento do Projeto)** apenas os 4 arquivos de `C:\Users\SEU_USUARIO\.gemini\antigravity\scratch\pegasus\docs\`:
   - `SPEC.md`
   - `ARQUITETURA.md`
   - `CONTRATOS.md`
   - `CHECKLIST_TESTES.md`
3. Cole em **Project Instructions (Instruções do Projeto)** o bloco curto abaixo (economiza tokens em todas as 3 threads):

```text
Você é o engenheiro principal do aplicativo local Windows "Pegasus".
Siga rigorosamente SPEC.md, ARQUITETURA.md e CONTRATOS.md do conhecimento do projeto.
Regras fixas:
- Backend: 100% Python 3.11 stdlib (zero pip install), UTF-8 em todo I/O, Windows-safe.
- Frontend: HTML/CSS/JS vanilla (zero CDN, zero framework/bundler), tema Gemini Dark.
- Sempre entregue código completo e pronto para salvar, sem omissões ("..."), sem explicações longas.
- Nunca exponha GROQ_API_KEY em logs, respostas HTTP ou arquivos do Vault.
```

> **Dica de Vault:** mantivemos o Vault em `C:\Users\SEU_USUARIO\Documents\Pegasus-Vault` para evitar travamentos de arquivo (*file lock*) do OneDrive durante escritas atômicas do Python/Obsidian. Se quiser backup em nuvem depois, basta alterar `OBSIDIAN_VAULT_PATH` no `.env`.

---

## Thread 1 — Prompt 1: Backend Core + Vault Obsidian + Groq/Whisper

```text
Implemente a Camada 1 (Backend Core) do Pegasus seguindo exatamente SPEC.md, ARQUITETURA.md e CONTRATOS.md.

Crie estes 6 arquivos completos na raiz do projeto (100% Python 3.11 stdlib, zero pip install):
1. `config.py`
2. `chat_store.py`
3. `vault.py`
4. `groq_client.py`
5. `brain.py`
6. `server.py`

Interfaces internas obrigatórias (para encaixe limpo com a Camada 3 sem reescrever `server.py`):
- `config.py`:
  - `load_config() -> dict` com chaves em minúsculas: `groq_api_key`, `groq_chat_model`, `groq_fallback_model`, `groq_whisper_model`, `pegasus_host`, `pegasus_port`, `obsidian_vault_path`, `opencode_cli_path`, `opencode_db_path`, `opencode_agents_dir`, `opencode_default_agent`, `opencode_workdir`, `auto_send_voice`.
  - `save_config(updates: dict) -> dict` (escrita atômica `.env.tmp` -> `os.replace`, ignora chave mascarada).
  - `is_startup_enabled() -> bool` e `set_startup_enabled(enabled: bool) -> bool` (gerencia `Pegasus.lnk` em `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup` via PowerShell oculto).
- `chat_store.py` (SQLite em `data/pegasus.db`):
  - Tabelas `chats`, `messages`, `opencode_runs` conforme ARQUITETURA.md.
  - Métodos de runs: `create_opencode_run(run_data: dict) -> str`, `update_opencode_run(run_id: str, **fields) -> None`, `list_opencode_runs(limit: int = 20) -> list[dict]`, `get_opencode_run(run_id: str) -> dict | None`.
- `vault.py`:
  - `resolve_note_path(vault_path: str, rel_path: str) -> Path` (bloqueia path traversal com `ValueError`).
  - `read_note(vault_path: str, rel_path: str) -> dict` (`{"path","title","frontmatter","content"}`).
  - `create_note(vault_path: str, folder: str, title: str, content: str, slug_suffix: str = "") -> str` (retorna `rel_path`, nunca sobrescreve nota existente).
  - `update_note`, `delete_note`, `get_tree`, `quick_save_inbox`, `build_context_index`.
- `groq_client.py`:
  - `chat_completion(cfg: dict, messages: list[dict], temperature: float = 0.3) -> dict` (`{"text","model","latency_ms"}`, com fallback automático para `groq_fallback_model` e header `User-Agent: Pegasus/1.0`).
  - `transcribe_audio(cfg: dict, audio_bytes: bytes, content_type: str, filename: str = "gravacao.webm") -> dict` (multipart manual stdlib -> `whisper-large-v3-turbo`, `language=pt`).
  - `test_connection(api_key: str) -> dict`.
- `brain.py`:
  - Injeta índice compacto do Vault + notas fixadas + notas relevantes (teto ~16k chars), remove blocos `<think>...</think>`, faz parse seguro de ```` ```pegasus_action ... ``` ```` sem vazar JSON para o usuário e recalcula `score = round(retorno*0.45 + velocidade*0.35 + (11-esforco)*0.20, 2)` deterministicamente em Python.
- `server.py`:
  - `ThreadingMixIn` + `TCPServer` em `127.0.0.1:4790`, serve `static/` (`index.html`, `styles.css`, `app.js`) e todos os endpoints de `CONTRATOS.md`.
  - Para `/api/opencode/*`, faça import opcional `try: import opencode_bridge` delegando exatamente para: `list_agents(cfg)`, `prepare_spec(cfg, payload)`, `start_run(cfg, payload)`, `get_status(cfg, run_id)`, `save_summary(cfg, run_id)` (se o módulo ainda não existir, retorne HTTP 501 `{"ok": false, "error": "Módulo OpenCode ainda não instalado"}`).

Entregue apenas os 6 arquivos completos, sem comentários prolixos.
```

---

## Thread 2 — Prompt 2: Frontend Estilo Gemini Dark + Microfone

```text
Implemente a Camada 2 (Frontend Completo) do Pegasus seguindo exatamente SPEC.md e CONTRATOS.md.

Crie estes 3 arquivos completos em `static/` (HTML/CSS/JS vanilla, zero CDN, zero framework):
1. `static/index.html`
2. `static/styles.css`
3. `static/app.js`

Requisitos essenciais:
- Visual minimalista **Gemini Dark** exato da paleta em `SPEC.md`: chat centralizado (`max-width: 780px`), barra lateral esquerda recolhível (`268px`) com Conversas Recentes, árvore expansível das 4 pastas do Vault (com busca rápida e contadores), mini-card OpenCode Ao Vivo e rodapé com status da chave Groq + `⚙️ Configurações`.
- Estado vazio com saudação e 4 chips rápidos (`💡 Capturar nova ideia`, `⚖️ Avaliar ideias da Inbox`, `🎯 Comparar e decidir melhor opção`, `🚀 Enviar projeto ao OpenCode`).
- Renderizador Markdown seguro em JS vanilla (escapa HTML contra XSS; suporta títulos, negrito, itálico, listas, blocos de código e tabelas estilizadas para a Matriz de Decisão).
- Fluxo híbrido no feed: chips verdes clicáveis para notas salvas automaticamente (`actions`) + barra de ações em toda mensagem (`📥 Salvar na Inbox` via `/api/vault/quick-save`, `📋 Copiar`, e `🚀 Enviar ao OpenCode`).
- Composer estilo pílula Gemini: chips de notas fixadas (`pinned_notes`), seletor `⚡ Rápido` / `⚖️ Avaliar & Decidir`, `Enter` envia / `Shift+Enter` quebra linha, e botão Microfone `🎙️` com `MediaRecorder` (`audio/webm`), timer pulsante, envio binário para `POST /api/transcribe` (respeitando `auto_send_voice`) e tratamento limpo de erros/permissão.
- 3 painéis sob demanda sem poluir o chat:
  1. Drawer de Nota Markdown (visualizar, editar e salvar via `PUT /api/vault/note`, fixar no chat, excluir com confirmação, enviar ao OpenCode).
  2. Modal de Prévia de SPEC (`POST /api/opencode/prepare-spec` -> edição livre + seletor dos 6 agentes, padrão `gerente` -> confirmação via `POST /api/opencode/run`).
  3. Drawer OpenCode Ao Vivo (polling `2.5s` em `GET /api/opencode/status` apenas quando aberto ou houver run ativa; mostra os 6 agentes, timeline, alertas, tokens e botão `📝 Salvar Resumo no Vault` via `POST /api/opencode/save-summary`).
- Modal `⚙️ Configurações` conectado a `GET/POST /api/config`, `POST /api/config/test-groq` e `POST /api/system/open-vault-folder`.

Entregue apenas os 3 arquivos completos.
```

---

## Thread 3 — Prompt 3: Ponte OpenCode + Launcher/Atalho Windows

```text
Implemente a Camada 3 (Ponte OpenCode + Launcher Silencioso Windows) do Pegasus seguindo exatamente ARQUITETURA.md, CONTRATOS.md e CHECKLIST_TESTES.md.

Crie estes 4 arquivos completos (100% Python 3.11 stdlib + VBS/PowerShell Windows, zero janela preta de terminal):
1. `opencode_bridge.py` (na raiz do projeto)
2. `scripts/launch_pegasus.pyw`
3. `scripts/launch_pegasus.vbs`
4. `scripts/install_shortcuts.ps1`

Contratos obrigatórios de `opencode_bridge.py` (usados diretamente por `server.py`):
- Importa e usa `vault.read_note`, `vault.create_note`, `vault.resolve_note_path`, `groq_client.chat_completion`, `chat_store.create_opencode_run`, `chat_store.update_opencode_run`, `chat_store.list_opencode_runs`, `chat_store.get_opencode_run`.
- Exporta exatamente estas 5 funções:
  1. `list_agents(cfg: dict) -> dict` — os 6 agentes na ordem `gerente`, `estrategista`, `copy`, `pesquisador`, `dev`, `revisor` (o `video` foi fundido ao `copy`), lendo modelo configurado de `cfg["opencode_agents_dir"]/*.md`.
  2. `prepare_spec(cfg: dict, payload: dict) -> dict` — lê `note_paths` do Vault, chama `groq_client.chat_completion` e devolve `suggested_title`, `suggested_agent` (`gerente`) e `spec_markdown` estruturado.
  3. `start_run(cfg: dict, payload: dict) -> dict` — salva o SPEC em `04-Projetos-OpenCode/` (sufixo `-spec`), registra em `chat_store`, e dispara `opencode-cli.exe run --agent <agent> --title "[Pegasus] <title>" --file <spec_abs_path> [--auto] <msg>` (`--auto` conforme `OPENCODE_AUTO`) em thread daemon com `creationflags=subprocess.CREATE_NO_WINDOW`, `cwd=workdir`, atualizando status/exit_code/output_tail ao finalizar.
  4. `get_status(cfg: dict, run_id: str | None = None) -> dict` — lê `opencode.db` estritamente em `file:<posix>?mode=ro` (`timeout=2.0`, `try/finally: conn.close()`), correlaciona a run com `session_v2` (`parent_id IS NULL`, título `[Pegasus] ...`, timestamps em ms), lê subagentes, `session_part` (`text`, `reasoning`, `tool`), erros de provedor em `session_message.data.error` (`type='assistant'`) e gera alertas (>5 min working, erro, >=8 subagentes).
  5. `save_summary(cfg: dict, run_id: str) -> dict` — consolida o último texto/entrega da sessão e grava `04-Projetos-OpenCode/YYYY-MM-DD-<slug>-entrega.md`, atualizando `summary_path` na run.

Contratos dos scripts Windows:
- `scripts/launch_pegasus.pyw`: checa `GET http://127.0.0.1:4790/api/health` (timeout 0.8s); só inicia `pythonw.exe server.py` com `CREATE_NO_WINDOW` se não estiver rodando; aguarda até 6s ficar saudável; se não tiver `--daemon-only`, abre Edge `--app=http://127.0.0.1:4790` (fallback Chrome `--app=...`, fallback `webbrowser.open`).
- `scripts/launch_pegasus.vbs`: executa `pythonw.exe scripts/launch_pegasus.pyw` invisível (window style `0`, sem piscar console) resolvendo o caminho relativo ao próprio `.vbs`.
- `scripts/install_shortcuts.ps1`: cria `Pegasus.lnk` na Área de Trabalho apontando para `wscript.exe //nologo "<raiz>\scripts\launch_pegasus.vbs"` (ícone nativo limpo do Windows ou `.ico` opcional) e suporta parâmetros `-EnableStartup` e `-DisableStartup` para `shell:startup`.

Entregue os 4 arquivos completos + um comando curto de PowerShell para validar a subida e o `/api/health`.
```
