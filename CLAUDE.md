# Instruções para o Claude

Siga o fluxo de branches descrito em [BRANCHES.md](BRANCHES.md). Resumo:

- `main` = funcionalidades gerais, só entra por PR. `lucas` e `marcos` = versões personalizadas de cada usuário.
- Antes de qualquer alteração, se não estiver claro, pergunte se ela é **geral** ou **personalizada**.
  Se for personalizada, pergunte **para qual usuário** (`lucas` ou `marcos`).
- Personalizações ficam só na branch do usuário e nunca voltam para a `main`.
- A `main` é sempre a base: antes de personalizar, traga a `main` para a branch pessoal.
- Ao juntar a `main` numa branch pessoal, mostre os conflitos e **sugira** como adaptar a personalização ao
  código novo da `main`, mantendo a funcionalidade da pessoa. Aplique só depois do ok do dono da branch.
- Nunca mexa na branch pessoal de outra pessoa (cada um faz o merge da `main` na própria branch).
- Prefira colocar personalizações em configuração (`.env`, `config.py`).
- Responda sempre em português.
