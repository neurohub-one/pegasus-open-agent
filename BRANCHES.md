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

## A `main` é sempre a base

A `main` é a referência do projeto. Toda branch pessoal parte dela e se ajusta a ela, nunca o contrário.

1. **Antes de começar** qualquer personalização, traga a `main` para a sua branch (`git merge origin/main`).
   Assim você personaliza em cima da versão mais nova, e não de uma versão velha.
2. **A personalização se adapta à `main`.** Se a `main` mudou um arquivo que você personalizou, o certo é
   reescrever a sua mudança em cima do código novo, mantendo a funcionalidade que você queria. Não desfaça
   o que veio da `main` para manter o seu código antigo.
3. **Na hora de juntar** (merge da `main` na sua branch), o assistente ou a ferramenta que estiver ajudando
   deve: mostrar quais arquivos conflitam, explicar o que a `main` mudou e o que a sua personalização fazia,
   e **sugerir** como reescrever a personalização para que as duas coisas funcionem. Só aplica depois do seu ok.
4. **Ninguém mexe na branch do outro.** Cada pessoa faz o merge da `main` na própria branch, no próprio chat.
5. Se uma personalização servir para os dois, ela vira PR novo a partir da `main` (só aquela parte), nunca
   merge da branch pessoal.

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
8. Ao juntar a `main` numa branch pessoal, seguir "A `main` é sempre a base": mostrar os conflitos,
   sugerir como adaptar a personalização ao código novo da `main` e só aplicar depois do ok do dono da branch.
9. Nunca alterar, fazer merge ou push na branch pessoal de outra pessoa.
