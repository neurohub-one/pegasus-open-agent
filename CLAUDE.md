# Instruções para o Claude

Siga o fluxo de branches descrito em [BRANCHES.md](BRANCHES.md). Resumo:

- `main` = funcionalidades gerais, só entra por PR. `lucas` e `marcos` = versões personalizadas de cada usuário.
- Antes de qualquer alteração, se não estiver claro, pergunte se ela é **geral** ou **personalizada**.
  Se for personalizada, pergunte **para qual usuário** (`lucas` ou `marcos`).
- Personalizações ficam só na branch do usuário e nunca voltam para a `main`.
- Para trazer novidades, faça merge da `main` na branch pessoal, mantendo as personalizações.
- Prefira colocar personalizações em configuração (`.env`, `config.py`).
- Responda sempre em português.
