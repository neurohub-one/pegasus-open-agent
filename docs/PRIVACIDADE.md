# Regra de privacidade do Pegasus

Define o que pode sair do computador e para onde. Vale para todo código novo a partir da Fase 1:
quem montar o contexto de uma chamada de IA (montador de contexto, roteador, Hyper Research)
precisa respeitar estas classes.

## Os três níveis

| Nível | Pode ir para | Exemplos |
|---|---|---|
| **Local** | Nunca sai do computador | Chaves de API, `.env`, banco de conversas como arquivo, backups, diário do termômetro, caminhos do Windows |
| **Modelo forte** | APIs pagas dos modelos fortes (Claude e Gemini), só o trecho necessário para a tarefa | Mensagem atual, histórico da conversa aberta, notas do Vault escolhidas pelo montador de contexto, `MEMORIA.md`, fichas da biblioteca, relatórios da Hyper Research |
| **Público** | Também modelos gratuitos (Groq, NVIDIA) e buscadores (SearXNG) | Perguntas de pesquisa sem dado pessoal, páginas da web, resumos de fontes públicas |

Regra de ouro: na dúvida, o dado sobe de nível (fica mais protegido), nunca desce.

## Detalhes por tipo de dado

### Nunca sai do computador
- **Chaves de API e `.env`:** cada chave só vai para o próprio provedor, como autenticação. Nunca em prompt, log, nota, commit, PR ou backup fora do computador (veja [DADOS_E_BACKUP.md](DADOS_E_BACKUP.md)).
- **Banco de conversas (`pegasus.db`) e backups:** ficam em `PEGASUS_DATA_DIR`, fora do OneDrive. Trechos de conversa podem ir ao modelo forte como contexto; o arquivo inteiro, não.
- **Perfil e diário do termômetro (Fase 7, [PERFIL.md](PERFIL.md)):** ficam só no computador, fora do OneDrive (o diário em `PEGASUS_DATA_DIR/perfil.db`, só sinais, nunca o texto das mensagens). **Única exceção:** a leitura semanal pelo modelo forte para atualizar o retrato. Nunca vão para modelos gratuitos, buscadores, notas, decisões, SPECs ou documentação, e nunca mudam o placar da matriz.
- **Caminhos pessoais** (`C:\Users\...`, pasta do Vault): não entram em prompt de modelo gratuito nem em nada que vá para o repositório.
- **Repositório público:** nada de dado pessoal, chave, caminho pessoal ou conteúdo do `.env` em commit ou PR (veja [BRANCHES.md](../BRANCHES.md)).

### Pode ir para o modelo forte (Claude, Gemini)
- Só o necessário para a tarefa: o montador de contexto escolhe as notas, não manda o Vault inteiro.
- Decisões, recomendações e o placar ficam com o modelo forte e com o Python (o placar é sempre calculado pelo Python).
- Antes de ativar um provedor pago, conferir a política de dados dele (retenção e uso para treino) e registrar aqui.

### Pode ir para modelos gratuitos e buscadores
- Só conteúdo **público**: a subpergunta de pesquisa sem dados pessoais do usuário (o nome dele, valores, caminhos, notas, conversas) e as páginas que a Hyper Research baixou. O assunto que o usuário pediu para pesquisar (o nome de uma pessoa, empresa ou produto) fica na pergunta: sem ele não há o que buscar (22/12/2026).
- O modelo forte escreve a instrução para o modelo gratuito já sem dados pessoais; o gratuito devolve fatos com fonte.
- Notas do Vault, `MEMORIA.md`, conversas e perfil **não** vão para modelos gratuitos.
- **Pesquisa antecipada (22/12/2026):** quando a mensagem pede um fato atual da web, a própria mensagem, sem
  "pesquisa pra mim..." no começo e limpa por `seguranca.limpar_pergunta` (sem e-mail, caminho, chave e números
  pessoais), vai aos buscadores antes do modelo. Só aos buscadores: na pesquisa leve nenhum modelo recebe nada.
  Mensagem sobre a própria pessoa, notas, memória ou agenda não dispara. `PESQUISA_ANTECIPADA=desligado` desliga.

## Situação atual (antes da Fase 1) e pontos em aberto

Hoje o Groq é o motor principal, então ele recebe o que hoje vai para a IA: mensagens, notas do Vault
usadas como contexto e o áudio da voz (Whisper). Isso muda na Fase 1, quando o Claude vira o motor principal.

Pontos para o Lucas decidir (não alteram o plano, só a regra):

1. **Groq como reserva do chat:** se o Claude cair, o Groq pode receber a conversa com o mesmo contexto?
   Proposta: sim, para conversa comum; nunca com perfil.
   **Fase 1:** virou a opção `GROQ_RESERVA_CONVERSA` (Configurações > "Groq como reserva da conversa"),
   **desligada por padrão** até o Lucas decidir. Desligada, se o Claude e o Gemini falharem, o erro aparece
   na tela e nada vai para o Groq.
   **Decidido em 20/12/2026** (Lucas: "tem que funcionar com qualquer modelo, ele tem que achar o caminho"):
   `MODELOS_RESERVA=todos` (padrão) deixa a conversa seguir em qualquer modelo ligado (Groq, NVIDIA,
   OpenCode) quando o anterior falha. `MODELOS_RESERVA=privados` volta à regra antiga. O perfil continua
   nunca indo para modelo gratuito, e o modelo local (Ollama, LM Studio) recebe tudo porque não sai do PC.
   **Fase 3:** quando isso acontece (o principal caiu e um gratuito de fora respondeu), a mensagem avisa que a
   conversa e as notas daquela mensagem foram para o Groq, a NVIDIA ou o OpenCode (`reserva_publica`).
2. **Voz:** o áudio vai para o Groq Whisper (plano mantém). Proposta: aceitar e deixar a opção de Whisper
   local para quem preferir, quando a voz for refeita (Fase 8).
   **Fase 8, pasta de pendentes:** os áudios gravados no celular seguem a mesma regra do ditado: vão para o
   Groq Whisper só com a chave Groq configurada. Sem a chave, ficam parados na pasta (docs/PENDENTES.md).
3. **Celular (Fase 8):** o Pegasus chega ao celular só pela rede Tailscale (`tailscale serve`), com senha e
   sem abrir porta para a internet. Configurações, mãos no computador e terminal ficam só no PC (docs/CELULAR.md).
4. **Vault no OneDrive:** as notas já ficam na nuvem da Microsoft por escolha (leitura no celular).
   O perfil e o banco ficam fora dele.

## Quem recebe a conversa (Fase 1, `providers/__init__.py`)

| Situação | Quem conversa com o Vault |
|---|---|
| Chave do Claude e/ou do Gemini configurada | Claude, depois Gemini (ou a ordem escolhida em `CHAT_PROVEDOR`) |
| Modelo forte falhou | O outro modelo forte; o Groq só com `GROQ_RESERVA_CONVERSA=true` |
| Nenhuma chave de modelo forte | Groq, como era antes da Fase 1 |
| `CHAT_PROVEDOR=groq` | Groq, por escolha explícita da pessoa |

A voz continua indo para o Groq Whisper (ponto 2 acima).

## Como está aplicado no código (Fase 1)
- O montador de contexto (`contexto.py`) marca cada pedaço com origem (memória, índice, nota) e nível.
- O cliente de IA (`providers/__init__.py`) recusa mandar um pedido de nível acima do permitido para o
  provedor: notas e conversa (nível forte) só vão ao Groq nos casos da tabela acima; perfil nunca vai ao
  Groq; nível local nunca sai. Testes em `tests/test_indice.py` (TestPrivacidade).
- O índice das notas e os vetores ficam em `PEGASUS_DATA_DIR/indice`; os embeddings são calculados no
  computador (modelo local), então as notas não são enviadas a ninguém para indexar.
- Logs nunca guardam chaves (`config.redact` cobre Groq, Claude e Gemini) nem o texto do perfil.
- **Trava de vazamento (`vazamento.py`, 22/12/2026, adaptada do Open Ultron):** antes de qualquer pedido sair
  para um modelo de fora do computador (Claude, Gemini, Groq, NVIDIA, OpenCode), `providers.chat` troca por
  `[oculto]` as chaves do `.env` (pelo valor exato) e as de formatos conhecidos (OpenAI, NVIDIA, GitHub, AWS,
  Slack, Stripe, Hugging Face, Telegram, JWT, chave privada), valores rotulados ("senha: ...", "PIN", "CVV",
  "token: ..."), códigos de verificação ("código de verificação 482913") e números de cartão que passam no
  teste de Luhn. Vale para a conversa, as notas, as saídas de ferramenta e o prompt de sistema. O modelo local
  recebe tudo (não sai do PC) e a conversa guardada no computador continua como a pessoa escreveu. É por
  padrão de texto: um formato de segredo diferente pode passar, então a regra de não colar chave continua.
  Testes em `tests/test_travas_openultron.py`.

## Pesquisa na web (Fase 2, `research/`)
- Tudo que a pesquisa manda para fora é nível **público**: a pergunta escrita pelo orquestrador e o texto
  das páginas baixadas. Os modelos auxiliares (Groq) e o SearXNG nunca recebem notas, `MEMORIA.md`,
  conversa ou perfil.
- Antes de sair, a pergunta passa por `research/seguranca.limpar_pergunta` (tira e-mails, caminhos,
  chaves, CPF, telefones e números longos). A mensagem do usuário só é lida no computador, para decidir
  se o modelo forte deve pesquisar sozinho (assunto sério ou pedido explícito).
- O leitor de páginas só abre `http`/`https` de endereços públicos: nada de `localhost`, rede local ou o
  próprio Pegasus, inclusive depois de redirecionamentos.
- O SearXNG roda só em `127.0.0.1`; a chave secreta dele é gerada no `docker run` e não fica em arquivo do
  repositório (docs/PESQUISA.md).
- O cache de buscas e páginas fica em `PEGASUS_DATA_DIR/pesquisa_cache.db` (só conteúdo público).
- Testes em `tests/test_pesquisa_base.py`, `tests/test_pesquisa_hyper.py` e `tests/test_pesquisa_pessoas.py`.

### Pesquisa de pessoas (`research/perfis.py`, 22/12/2026)
- Quando o usuário pede para pesquisar alguém pelo nome, o nome vai para o buscador como qualquer pergunta de
  pesquisa (é o assunto pedido, não dado pessoal do usuário).
- Perfis em rede social (LinkedIn, Instagram, X, Facebook, GitHub...) vêm só do que o buscador mostra: título,
  endereço e trecho. O Pegasus **não abre** a página da rede social, não faz login e não contorna bloqueio
  anti-robô.
- E-mail, telefone, CPF e números longos saem dos trechos e das páginas antes de chegar aos modelos.
- O orquestrador é orientado a responder com o que as páginas públicas mostram (trabalho, formação,
  projetos) e os perfis com link, avisando que pode haver homônimos, sem juntar endereço, telefone,
  documentos ou dados da família da pessoa.

## Mãos no computador (Fase 4, `maos/`)
- A IA só enxerga as pastas de `MAOS_PASTAS`, pelo apelido: o caminho completo (com o nome do usuário do
  Windows) nunca vai para o modelo.
- Conteúdo de arquivo e saída de comando são nível **forte**: as ferramentas só entram na conversa com Claude
  ou Gemini na frente, e a conversa com elas não cai para o Groq.
- `.env`, chaves, `.ssh`, `.aws` e o `pegasus.db` nunca são lidos pela IA, mesmo dentro de uma pasta permitida.
  Chaves que aparecerem num arquivo ou na saída de um comando saem mascaradas (`config.redact`).
- Comandos aprovados rodam sem as chaves de API no ambiente.
- O registro (`PEGASUS_DATA_DIR/maos/registro.jsonl`) é nível **local**. Regras completas em [MAOS.md](MAOS.md).
- O terminal e o editor do app são do próprio usuário (acesso completo à pasta), não passam pela IA; o
  WebSocket só aceita `Host` e `Origin` locais. A autoedição roda testes com dados e `.env` descartáveis.
