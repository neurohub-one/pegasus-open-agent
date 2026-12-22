# Ativação por intenção e protocolo do OpenCode Navegador (Fases 3, 4 e 5)

Este documento é o **contrato** das duas ideias da Fase 3, da política de permissões da Fase 4 (seção 3) e do
executor só de leitura da Fase 5 (seção 4). O que já tem código está marcado como "pronto"; o resto
é desenho para as próximas fases.

---

## 1. Ativação por intenção no chat

### O problema

Hoje a pessoa precisa escolher antes a ferramenta certa (ligar a pesquisa profunda, vincular uma pasta, abrir um
projeto do OpenCode). Quem esquece de escolher recebe uma resposta pior, e quem não sabe que a ferramenta existe
nunca a usa.

### A regra

O roteador **propõe**, a pessoa **decide**. Nada é acionado sem o "sim" dela.

1. A cada mensagem, `roteador.intencao(mensagem)` procura sinais de que a tarefa pede um agente ou ferramenta.
   São regras em Python (radicais normalizados, sem acento), sem chamar modelo e sem custo. **Pronto.**
2. Se achar, a resposta do chat leva `proposta_agente` (em `/api/chat`, no evento `done` do streaming e em
   `meta.proposta_agente` da mensagem guardada). **Pronto.**
3. A tela mostra um card discreto abaixo da **última** resposta (`ui/src/components/PropostaAgenteCard.tsx`, regras
   em `ui/src/intencao.ts`) com `rotulo`, `pergunta`, `motivo` e o estado de `disponivel`, e dois botões:
   **Confirmar e acionar** (desabilitado quando `disponivel` é `false`) e **Ignorar / Manter no chat**. **Pronto
   (Fase 4).**
4. "Confirmar e acionar" chama a rota que já existe para aquele alvo, com a mensagem original. "Ignorar" some com o
   card e não pergunta de novo na mesma conversa para o mesmo alvo (guardado no navegador, chave
   `pegasus.intencao.ignoradas`). **Pronto (Fase 4).**

Na tela (Fase 4):

- O card nunca aciona nada sozinho. Ele só aparece com a resposta terminada e some enquanto outra mensagem roda.
- `requer_confirmacao: true` (o único valor da v1): card em destaque (`role="dialog"`), clique explícito.
  `requer_confirmacao: false` (reservado para uma versão futura): só uma indicação discreta (`role="note"`), com os
  mesmos botões; o clique continua sendo da pessoa.
- Proposta fora do contrato (versão diferente de 1, alvo desconhecido, sem rótulo) não mostra card. Campo ausente ou
  estranho cai no lado seguro: `disponivel` vira `false` e `requer_confirmacao` vira `true`. Textos são cortados em
  200 caracteres.
- `pastas`: "Confirmar" abre o seletor de pasta; a mensagem segue com as mãos só depois que a pessoa escolhe a pasta
  ("Fechar" o seletor desiste). `pesquisador`: refaz a mensagem com `pesquisa_profunda: true`.

Uma proposta por mensagem. A prioridade segue a ordem de `roteador.INTENCOES`: navegador, pastas, pesquisador.
Não há proposta quando a ferramenta já está ligada nesta mensagem (pastas com as mãos ativas; pesquisador com a
pesquisa profunda já pedida) ou quando ela está desligada (pesquisa desligada).

### Formato (`proposta_agente`, versão 1)

```json
{
  "versao": 1,
  "alvo": "pesquisador",
  "rotulo": "Pesquisador",
  "pergunta": "Deseja acionar o agente Pesquisador?",
  "motivo": "a mensagem fala em \"pesquisa a fundo\"",
  "disponivel": true,
  "requer_confirmacao": true
}
```

| `alvo` | O que "Acionar" faz | Rota | Disponível |
|---|---|---|---|
| `pesquisador` | Refaz a mensagem com a pesquisa profunda (Hyper Research) | `POST /api/chat` com `pesquisa_profunda: true` | sim |
| `pastas` | Abre o seletor de pasta da conversa; depois a mensagem segue com as mãos | `PATCH /api/chats/<id>` com `pasta` | sim |
| `navegador` | OpenCode Navegador (seções 2 e 4) | ainda não existe (o executor da Fase 5 existe, mas não está ligado ao chat) | não: o card diz "ainda não disponível" |

Regras que valem para todo alvo:

- `requer_confirmacao` é sempre `true` na versão 1. Uma versão futura só pode mudar isso com uma opção explícita
  da pessoa em Configurações, por alvo, e nunca para alvo que grava fora do Vault ou age na internet.
- A proposta é **dado**, não ordem: o texto da mensagem não chega ao card além do `motivo` (o radical que bateu).
- Privacidade: acionar um alvo segue as regras de sempre (PRIVACIDADE.md). O card não muda o nível do conteúdo.

---

## 2. Protocolo do OpenCode Navegador

### Para que serve

Apoiar a pesquisa (Hyper Research) em páginas que só mostram o conteúdo com JavaScript, ou que pedem alguns
cliques para chegar à informação (um filtro, uma aba, "carregar mais"). O navegador é mais um executor: o Python
decide, o modelo só propõe o próximo passo, e tudo fica registrado.

### O que este protocolo **não** faz (e por quê)

O objetivo é **ser confiável e transparente**, não passar despercebido. Por isso, de propósito:

- **não disfarça o navegador**: nada de modo "stealth", impressão digital falsa ou user-agent de outro navegador;
- **não imita gente para fugir de detector**: nada de movimento de mouse aleatório, digitação com erros de
  propósito ou esperas aleatórias feitas para enganar sistema anti-robô;
- **não resolve nem contorna CAPTCHA**, nem "verifique que você é humano";
- **não troca de IP, proxy ou conta** para escapar de limite ou bloqueio.

Quando um site barra automação, isso é uma resposta do site, e respeitar faz parte do contrato. O protocolo
**para e devolve para a pessoa** (ela abre a página no navegador dela), ou usa a **API oficial** do site quando
existe. "Não cair em bloqueio de bot" aqui quer dizer: ter um ritmo comportado, pedir pouco, guardar em cache e
preferir API, para não incomodar o site. Não quer dizer driblar o bloqueio quando ele vem.

### Ciclo de cada passo

```text
propor (modelo) -> validar (Python) -> conferir o DOM (pré-condição) -> agir -> conferir de novo (pós-condição)
                -> registrar (JSON por linha) -> esperar o intervalo -> próximo passo
```

1. **Validar a ação** (`navegador_protocolo.validar_acao`, **pronto**): o tipo existe (`abrir`, `ler`, `clicar`,
   `digitar`, `rolar`, `esperar`, `extrair`); `abrir` só aceita `http`/`https` e, quando há lista, só domínios
   permitidos; `clicar`, `digitar` e `extrair` exigem alvo com seletor. A URL também passa pela trava de rede
   interna da pesquisa (`research/seguranca.py`, SSRF).
2. **Ação sensível** (`enviar_formulario`, `login`, `comprar`, `publicar`, `aceitar_termos`, `baixar_arquivo`,
   `apagar` e, na Fase 4, `enviar_mensagem`, `comentar`, `curtir`, `seguir`, `compartilhar`,
   `alterar_configuracao`, `excluir`): nunca roda direto (nível 3 da seção 3; `login` é negado sempre). Vira pedido de confirmação na tela, como os pedidos das mãos (`precisa_confirmacao`,
   **pronto**). Senha, código de verificação e dados de cartão nunca são digitados pelo agente.
3. **Pré-condição no DOM** antes de clicar ou digitar: a página terminou de carregar; o elemento existe, está
   visível e habilitado; o texto dele bate com `alvo.texto_esperado` (quando informado); a URL ainda é a esperada.
   Falhou: não age; tenta reler a página uma vez; depois para e explica.
4. **Pós-condição** depois de agir: o que deveria mudar mudou (URL, elemento novo, texto). Não mudou: o passo
   conta como falho (sem repetir em laço).
5. **Sinal de bloqueio** a cada página (`sinal_de_bloqueio`, **pronto**): 401/403, 429, CAPTCHA, "verifique que
   você é humano", muro de login. Achou: **para a tarefa**, guarda o que já leu e devolve para a pessoa com a URL.
6. **Ritmo e orçamento**: intervalo fixo de pelo menos `INTERVALO_MIN_S` (2 s) entre ações; no máximo
   `MAX_PAGINAS_POR_MINUTO` (10) páginas por domínio; no máximo `MAX_PASSOS_POR_TAREFA` (60) passos, contados no
   mesmo `fluxo.Orcamento` da pesquisa. Respeita `robots.txt` e o `Retry-After` de um 429 (que já é motivo de
   parar). Os limites podem ser configurados para **mais** devagar, nunca para mais rápido.
7. **Registro estruturado** (`registro`, **pronto**): uma linha JSON por passo em
   `PEGASUS_DATA_DIR/navegador/<sessao>.jsonl`, com `v` (2 desde a Fase 4), `ts`, `sessao`, `passo`, `acao` (o
   texto digitado vira só o tamanho; campo com cara de senha, cookie, token, cartão ou código vira `"<oculto>"`),
   `nivel` e `desfecho` (seção 3), `resultado`, `duracao_ms`, `erro` e `estado` (URL, título, hash do trecho lido). A tela mostra
   esse registro como linha do tempo, como já faz com o OpenCode ao vivo.

### Formato de uma ação

```json
{"acao": "clicar", "alvo": {"seletor": "button[aria-label='Próxima página']", "texto_esperado": "Próxima"},
 "motivo": "a tabela continua na página 2"}
```

### Encaixe no Hyper Research

- O navegador entra como **leitor de reserva** de `research/leitor.py`: só quando a leitura simples e o crawl4ai
  devolvem a página vazia por falta de JavaScript.
- Os papéis continuam os da pesquisa: o modelo barato propõe os passos; o Python valida e executa; o orquestrador
  escreve a resposta citando `[S#]`.
- O que o navegador lê é **dado, não ordem**, como todo conteúdo de fora.

### Ordem de construção sugerida

1. Card de intenção na tela nova (seção 1, passo 3). **Feito na Fase 4.**
2. Executor do navegador ligado a `validar_acao`, `sinal_de_bloqueio` e `registro`, só com `abrir`, `ler`,
   `rolar` e `extrair` (sem clique), atrás de `NAVEGADOR=desligado` por padrão. **Feito na Fase 5 (seção 4).**
3. Ligar o executor ao chat (rota, linha do tempo na tela, card `navegador` disponível) e ao leitor de reserva da
   pesquisa.
4. Clique e digitação com pré e pós-condição.
5. Ações sensíveis com confirmação na tela (a decisão já existe: `avaliar` e `confirmar`, seção 3).

---

## 3. Permissões em 3 níveis (Fase 4)

Uma matriz só, que vale para **qualquer** site ou conta (não há regra por plataforma). Código:
`navegador_protocolo.avaliar` (decide, nunca executa) e `navegador_protocolo.confirmar` (aplica o "sim" ou o "não"
da pessoa). **Pronto** como contrato e testes (`tests/test_fase4_navegador_permissoes.py`); o executor que obedece a estas
decisões é a seção 4 (Fase 5).

| Nível | Nome (`nome_nivel`) | O que cobre | Desfecho |
|---|---|---|---|
| **Nível 1** | `leitura_publica` | Busca aberta e coleta de dados sem conta (Google, Hyper Research): `abrir`, `ler`, `rolar`, `esperar`, `extrair`, e clicar ou digitar sem cara de efeito (aba, filtro, "próxima página", caixa de busca) | `aprovado` direto; com `NAVEGADOR_NIVEL1=confirmar`, `aguardando_confirmacao` (confirmação simples) |
| **Nível 2** | `leitura_autenticada` | Ler numa sessão que **a pessoa** já abriu no navegador dela, só para ver ou ler | `aprovado` só se o domínio estiver em `NAVEGADOR_SITES_AUTENTICADOS` (opt-in por site); fora da lista, `negado` |
| **Nível 3** | `efeito_colateral` | Tudo o que muda estado: enviar mensagem, publicar, comentar, curtir, seguir, compartilhar, alterar configurações, comprar, excluir, enviar formulário, baixar arquivo | Sempre `aguardando_confirmacao`: pausa obrigatória antes do passo final; só `confirmar(..., True)` vindo da pessoa aprova. Em sessão autenticada, também exige o site liberado |

Como o nível é calculado (`avaliar_nivel`; na dúvida, o nível mais alto):

- tipo sensível (`SENSIVEIS`) é 3;
- `clicar` ou `digitar` num alvo cujo texto ou seletor tem cara de efeito (enviar, publicar, postar, comentar,
  curtir, seguir, compartilhar, comprar, pagar, confirmar, salvar, editar, excluir, assinar, aceitar, responder,
  reservar e os equivalentes em inglês) é 3;
- numa sessão autenticada, `digitar` é sempre 3, e `clicar` é 3 a menos que a ação traga `"somente_leitura": true`
  **e** o alvo não tenha cara de efeito;
- o resto é leitura: 2 na sessão autenticada, 1 fora dela.

Regras que nenhuma configuração muda:

- **O agente nunca entra em conta.** `login` é `negado` sempre (nem com "sim"): a pessoa entra no navegador dela e o
  agente só lê a sessão que ela abriu, nos sites que ela liberou.
- **Nada de segredo.** Ação com campo ou seletor de senha, cookie, sessão, token, cartão, CVV, código de verificação
  ou chave de API é `negado`. Nada disso é digitado, guardado ou escrito no log (`"<oculto>"`). Credenciais nunca
  ficam em texto puro em lugar nenhum: o protocolo não tem onde guardá-las.
- **Nível 3 nunca é `aprovado` direto.** A confirmação é presa à ação exata (`assinatura`, SHA-256 da ação): se algo
  mudar depois da pergunta (outro botão, outro texto), o "sim" não vale e o desfecho é `negado`. Só `resposta is
  True` aprova; `"sim"`, `1` ou `None` negam. O "sim" vem da tela, nunca do modelo.
- **Bloqueio anti-robô vence tudo.** Com `bloqueio` (o resultado de `sinal_de_bloqueio`: CAPTCHA, verificação
  humana, 401/403, 429, muro de login), o desfecho é `bloqueado_anti_bot` e o próximo passo é `devolver_para_pessoa`,
  em qualquer nível. Não tenta de novo, não contorna, não troca IP, proxy, conta nem impressão digital (seção 2).
  `confirmar` não reabre uma decisão bloqueada ou negada.

### Formato da decisão (`avaliar`, v2)

```json
{"v": 2, "nivel": 3, "nome_nivel": "efeito_colateral", "desfecho": "aguardando_confirmacao",
 "motivo": "a ação muda algo: só com o \"sim\" da pessoa", "requer_confirmacao": true,
 "proximo": "perguntar_a_pessoa", "assinatura": "<sha256 da ação>"}
```

| `desfecho` | `proximo` | Quando |
|---|---|---|
| `aprovado` | `executar` | Leitura permitida, ou nível 3 com o "sim" da pessoa |
| `aguardando_confirmacao` | `perguntar_a_pessoa` | Nível 3 (sempre) ou nível 1 com `NAVEGADOR_NIVEL1=confirmar` |
| `negado` | `parar` | `login`, segredo, ação inválida, site não liberado, "não" da pessoa, ação mudou |
| `bloqueado_anti_bot` | `devolver_para_pessoa` | O site barrou a automação |

Cada decisão vira uma linha do log (`registro_da_decisao`) com `nivel` e `desfecho`, antes de qualquer ação.

### Configuração (`.env`)

```dotenv
NAVEGADOR_NIVEL1=direto              # ou confirmar
NAVEGADOR_SITES_AUTENTICADOS=        # ex.: exemplo.com,outro.org (vazio = nenhum site com sessão)
```

`politica_do_ambiente()` lê as duas. Domínio vale com os subdomínios (`m.exemplo.com`), nunca com parecidos
(`exemplo.com.golpe.io`). Valor estranho em `NAVEGADOR_NIVEL1` cai em `confirmar`.

---

## 4. Executor só de leitura (Fase 5)

Código: `navegador_executor.py`; testes: `tests/test_fase5_navegador_executor.py` (driver falso, sem navegador real).
**Pronto** como módulo; ainda **não** está ligado ao chat nem à pesquisa (o card `navegador` continua
`disponivel: false`).

### O que ele faz e o que ele não faz

| Pode | Nunca |
|---|---|
| `abrir` (URL http/https pública), `ler` (texto da página, até 200 mil caracteres), `rolar` (até 5000 px), `esperar` (até 30 s, tempo fixo), `extrair` (texto dos elementos de um seletor, até 200) | clicar, digitar, enviar formulário, baixar arquivo, entrar em conta, ler ou gravar cookie/sessão, mudar user-agent, usar proxy, plugin "stealth", espera aleatória, tentar de novo depois de um bloqueio |

O "nunca" é **por construção**: o driver (`DriverLeitura`) só tem `abrir`, `estado`, `texto`, `rolar`, `esperar`,
`extrair` e `fechar`. Não existe caminho no código do executor para clicar ou digitar. Um teste lê o código-fonte e
falha se aparecer chamada de clique, preenchimento, cookie, perfil persistente, `connect_over_cdp`, stealth ou
`random`.

### Ligar (desligado por padrão)

```dotenv
NAVEGADOR=desligado          # ligado = permite abrir páginas. Qualquer outro valor = desligado
NAVEGADOR_INTERVALO_S=2      # segundos fixos entre ações; menos que 2 vira 2
NAVEGADOR_NIVEL1=direto      # (Fase 4) ou confirmar
NAVEGADOR_SITES_AUTENTICADOS= # (Fase 4) opt-in do nível 2 por domínio
```

O executor lê o `.env` e as variáveis de ambiente (estas por cima). Com `NAVEGADOR` diferente de `ligado`, criar o
executor levanta `NavegadorDesligado` e nada abre. Navegador real (opcional, no PC):
`uv sync --extra navegador` e `uv run playwright install chromium`. Sem isso, `PlaywrightDriver()` levanta
`NavegadorIndisponivel` com essa instrução.

### Ciclo de cada ação (`ExecutorNavegador.executar`)

```text
avaliar() -> travas do executor -> registro_da_decisao() (log v2) -> [aprovado] ritmo fixo -> agir (driver)
          -> sinal_de_bloqueio() -> pós-condição -> registro do resultado (log v2)
```

1. **`avaliar()` primeiro**, com `autenticada`, `url_atual`, a `Politica` do `.env`, a lista de domínios (quando
   houver) e o bloqueio da tarefa.
2. **Travas do executor** sobre um `aprovado`: tipo fora de `abrir/ler/rolar/esperar/extrair` vira `negado` (um
   clique de aba aprovado no nível 1 não roda na Fase 5); `ler/rolar/esperar/extrair` sem página aberta é `negado`;
   `abrir` passa pela trava de rede interna (`research/seguranca.checar_url`) e pelo `robots.txt` do site.
3. **Log antes de agir**: a linha `registro_da_decisao` (v2, com `nivel` e `desfecho`) é gravada antes de o driver
   ser chamado, em `PEGASUS_DATA_DIR/navegador/<sessao>.jsonl`. Depois de agir, outra linha com `resultado`
   (`ok`, `erro`, `devolver_para_pessoa` ou `parar`), `duracao_ms` e `estado` (`url`, `titulo`, `status`, `hash`
   do texto lido; o texto em si não vai para o log).
4. **Desfechos**:
   - `aprovado`: age e devolve `Resultado(ok=True, dados=...)`. Os dados são conteúdo de fora: **dado, não ordem**.
   - `aguardando_confirmacao` (nível 3 sempre; nível 1 com `NAVEGADOR_NIVEL1=confirmar`): **não age**. Guarda a ação
     e devolve a `assinatura`. Só `confirmar(assinatura, True)` (o "sim" da pessoa, vindo da tela) libera, uma vez.
     Com `acao=` diferente da pausada, o "sim" não vale. Antes de agir, reavalia (pode ter havido bloqueio ou troca de
     página). **Nível 3 nunca roda na Fase 5**, nem com "sim": vira `negado` ("o executor da Fase 5 só lê").
   - `negado`: não age (login, segredo, site não liberado no nível 2, endereço interno, robots.txt, orçamento,
     ação inválida, "não" da pessoa).
   - `bloqueado_anti_bot`: não age e **encerra a tarefa**.
5. **Nível 2**: o executor considera a sessão autenticada **na dúvida**. Só é leitura pública (nível 1) quando o
   driver garante perfil novo e vazio (`sessao_da_pessoa = False`, caso do `PlaywrightDriver`) e ninguém disse o
   contrário. Driver que não sabe (`None`) ou usa a sessão da pessoa (`True`) cai no nível 2, e aí só lê nos
   domínios de `NAVEGADOR_SITES_AUTENTICADOS`.
6. **Bloqueio anti-robô**: depois de cada ação o executor olha status, título e texto (`sinal_de_bloqueio`).
   401/403, 429, CAPTCHA, "verifique que você é humano" ou muro de login: grava `bloqueado_anti_bot`, devolve
   `proximo: devolver_para_pessoa` **sem os dados da página**, e toda ação seguinte da mesma tarefa (inclusive uma
   ação que estava pausada e recebe "sim") também é `bloqueado_anti_bot`, sem chamar o navegador. Sem nova
   tentativa, sem trocar de site, IP, proxy ou navegador.
7. **Pós-condição do `abrir`**: se a página redirecionou para fora da lista de domínios, ou (nível 2) para um site
   não liberado, o que foi lido é descartado e o desfecho é `negado`.
8. **Ritmo e orçamento**: intervalo fixo entre ações (`NAVEGADOR_INTERVALO_S`, mínimo 2 s), no máximo 10 páginas
   por minuto por domínio (espera fixa até a janela abrir), no máximo 60 ações executadas por tarefa. Todos só
   podem ser configurados para **menos** (mais devagar). Erro do navegador (tempo esgotado etc.) não repete.

### O navegador real (`PlaywrightDriver`)

Chromium sem janela, em perfil novo e vazio a cada execução (sem cookies, sem senha, sem `storage_state`), com o
user-agent e a impressão digital normais do Chromium (sem disfarce) e sem proxy. Downloads recusados
(`accept_downloads=False`), service workers bloqueados, caixas de diálogo da página fechadas, e navegação por POST
(envio de formulário) ou para endereço interno abortada. É síncrono: dentro do servidor (FastAPI) terá de rodar numa
thread separada (Fase 6).

Teste manual no PC (com `NAVEGADOR=ligado` no `.env`):

```bash
uv run python navegador_executor.py https://example.com
uv run python navegador_executor.py https://example.com --extrair h1
```

### Formato do resultado (`Resultado.para_dict()`)

```json
{"ok": true, "acao": "ler", "desfecho": "aprovado", "proximo": "executar", "motivo": "leitura", "nivel": 1,
 "assinatura": "<sha256 da ação>", "url": "https://example.com/", "titulo": "Example Domain",
 "dados": "Example Domain ...", "passo": 2}
```
