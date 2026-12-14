# Fluxo de branches do Pegasus

Este repositório é usado por duas pessoas, cada uma com a sua versão personalizada do Pegasus,
mais uma base compartilhada.

| Branch   | Para que serve                                         | Quem altera            |
|----------|--------------------------------------------------------|------------------------|
| `main`   | Versão estável e compartilhada, só funcionalidades gerais | Todos, **só via PR**  |
| `lucas`  | Versão personalizada do Lucas                          | Lucas                  |
| `marcos` | Versão personalizada do Marcos                         | Marcos                 |

## Regras

1. **Alteração geral** (vale para todo mundo): crie uma branch curta a partir da `main`
   (ex.: `feature/voz`, `fix/login`) e abra um PR para a `main`.
2. **Alteração personalizada** (só para um usuário): vai direto na branch do usuário
   (`lucas` ou `marcos`). Personalizações **nunca** voltam para a `main`.
3. **Trazer novidades da `main`**: faça merge da `main` na branch pessoal, mantendo as personalizações:
   ```bash
   git checkout lucas        # ou marcos
   git pull origin lucas
   git merge origin/main
   # resolva conflitos mantendo as personalizações
   git push origin lucas
   ```
4. **Nunca** faça merge de `lucas` ou `marcos` na `main`.
5. Sempre que possível, coloque personalizações em configuração (`.env`, `config.py`)
   em vez de alterar a lógica. Isso diminui os conflitos nos merges.

## Regras para o assistente (Claude)

Antes de qualquer alteração no código, o assistente deve:

1. Perguntar se a alteração é **geral** (vai para a `main` via PR) ou **personalizada**,
   a menos que isso já esteja claro no pedido.
2. Se for personalizada, perguntar **para qual usuário** (`lucas` ou `marcos`), a menos que já esteja claro.
3. Geral: criar uma branch a partir da `main` e abrir PR para a `main`.
4. Personalizada: aplicar a alteração na branch do usuário escolhido.
5. Nunca levar personalizações para a `main`.
6. Responder sempre em português.
