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

## Credenciais: só no `.env` local, nunca em branch nenhuma

As chaves de API (Groq, Claude, NVIDIA etc.), os caminhos do seu computador e do seu Vault
ficam **só no arquivo `.env` da sua máquina**. Isso vale para `main`, `lucas`, `marcos` e qualquer
outra branch: o repositório é público e o que entra num commit fica público para sempre.

- O repositório só tem o `.env.example`, com valores de exemplo (`gsk_coloque_sua_chave_aqui`,
  `C:\Users\SEU_USUARIO\...`). Copie para `.env` e preencha na sua máquina.
- Personalização por usuário que precise de valor secreto vai no `.env`, nunca no código.
  Assim o merge da `main` na sua branch nunca mexe nas suas credenciais, e nada da sua branch
  carrega credencial para a `main`.
- O `.gitignore` bloqueia `.env`, `.env.*`, bancos (`*.db`), `data/`, `logs/`, Vault e arquivos de chave.
- **Ative os hooks uma vez em cada clone** (eles barram commit com chave, `.env` ou caminho pessoal,
  e barram push direto para a `main`):
  ```bash
  git config core.hooksPath .githooks
  ```
- No GitHub, o workflow **Segurança (credenciais)** roda em todo push e PR e falha se achar chave,
  `.env` ou caminho pessoal, ou se alguém abrir PR de `lucas`/`marcos` para a `main`.
- Para checar na mão: `python scripts/check_secrets.py --all`.
- **Se uma chave vazar** (mesmo que por um minuto): revogue e gere outra no painel do provedor
  imediatamente. Apagar o commit não basta, porque a chave já pode ter sido copiada.

## Regras para o assistente (Claude)

Antes de qualquer alteração no código, o assistente deve:

1. Perguntar se a alteração é **geral** (vai para a `main` via PR) ou **personalizada**,
   a menos que isso já esteja claro no pedido.
2. Se for personalizada, perguntar **para qual usuário** (`lucas` ou `marcos`), a menos que já esteja claro.
3. Geral: criar uma branch a partir da `main` e abrir PR para a `main`.
4. Personalizada: aplicar a alteração na branch do usuário escolhido.
5. Nunca levar personalizações para a `main`.
6. Responder sempre em português.
7. Nunca colocar chaves, conteúdo do `.env`, caminhos pessoais ou dados de perfil em código, commit ou PR.
