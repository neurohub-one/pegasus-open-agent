# NVIDIA no Pegasus

A NVIDIA (build.nvidia.com) entra no Pegasus como modelo gratuito de fora, no nível **público** da regra de
privacidade (docs/PRIVACIDADE.md), igual à Groq: ajuda na pesquisa na web (plano, filtro e resumo) e é reserva
da conversa quando `MODELOS_RESERVA=todos`. Código em `providers/compat.py` (classe `Nvidia`).

## Chave e modelos

1. Em build.nvidia.com, entre na sua conta, abra um dos modelos e clique em "Get API Key". A chave começa
   com `nvapi-`.
2. Cole em Configurações › Modelos, no campo NVIDIA, ou no `.env` da pasta do Pegasus:

```
NVIDIA_API_KEY=nvapi-...
NVIDIA_MODELO=nvidia/nemotron-3.5-super-vl-120b-a12b
NVIDIA_MODELO_RESERVA=moonshotai/kimi-k3.1-pro
```

Nunca faça commit do `.env`. O hook `pre-commit` (`scripts/check_secrets.py`) barra chave `nvapi-`.

- **Nemotron 3.5 Super** (`NVIDIA_MODELO`) responde primeiro. O "pensar" dele é ligado pelo template do chat
  (`chat_template_kwargs.enable_thinking`): o Pegasus liga só no raciocínio longo, porque deixa a resposta mais lenta.
- **Kimi K3.1 Pro** (`NVIDIA_MODELO_RESERVA`) entra quando o primeiro falha antes de escrever qualquer coisa
  (modelo fora do ar, nome errado, demora, resposta vazia). Usa `reasoning_effort` (`low` ou `high`).
- Chave errada e limite de uso não trocam de modelo: valem para a conta inteira, e aí a conversa passa ao
  próximo provedor da cadeia.
- Quem tinha o padrão antigo (`meta/llama-3.3-70b-instruct`) no `.env` passa sozinho para o Nemotron.
- `NVIDIA_MODELO_RESERVA=desligado` deixa só um modelo.

## Teste rápido

```
uv run python scripts/testar_nvidia.py
uv run python scripts/testar_nvidia.py --modelo moonshotai/kimi-k3.1-pro
```

Para cada modelo, diz "ok" ou "FALHOU" em: resposta simples, resposta ao vivo (streaming), chamada de
ferramenta e o modo "pensar". A chave nunca aparece na saída.

## OpenCode

O OpenCode tem a chave da NVIDIA dele, separada do `.env` do Pegasus. Se a chave antiga foi apagada no
build.nvidia.com, o OpenCode para de responder pela NVIDIA até receber a nova na configuração dele.

## Skills da NVIDIA (github.com/NVIDIA/skills), avaliadas em 22/12/2026

São instruções para agentes de programação (Claude Code, Codex, Cursor), não código que o Pegasus roda.
Instala-se no PC, para o Claude Code usar ao mexer no Pegasus.

Escolhida:
- `nim-smoke-check`: testa, sem mudar nada, o que um modelo da NVIDIA faz de verdade (conversa, streaming,
  ferramentas, pensar ligado e desligado, JSON, imagem), inclusive na API hospedada
  `integrate.api.nvidia.com` com `--api-key-env NVIDIA_API_KEY`. Foi a base do `scripts/testar_nvidia.py` e
  dos ajustes de "pensar" por modelo. Instalar:
  `npx skills add NVIDIA/skills --skill nim-smoke-check --agent claude-code`

Para depois (não agora):
- `nemo-retriever`, `nemotron-retrieval-recipes`, `rag-blueprint`, `rag-eval`: busca por significado e
  avaliação de RAG. O Pegasus já tem índice próprio das notas, e as notas não podem ir para modelos gratuitos
  de fora; as receitas de treino e implantação pedem placa de vídeo e Docker. Vale rever se a busca nas notas
  ficar fraca.

Não serve para o chat:
- `accelerated-computing-cudf`: pandas na placa de vídeo para tabelas grandes. Os dados do Pegasus são
  pequenos (SQLite e notas em Markdown); a própria skill avisa que, em dado pequeno, a placa não compensa.
