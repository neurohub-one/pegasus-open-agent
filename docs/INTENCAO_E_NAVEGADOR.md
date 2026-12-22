# Ativação por intenção e protocolo do OpenCode Navegador (Fase 3)

Este documento é o **contrato** das duas ideias da Fase 3. O que já tem código está marcado como "pronto"; o resto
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
3. A tela mostra um card discreto abaixo da resposta: "Deseja acionar o agente X?" com **Acionar** e **Agora não**.
   **Próxima fase** (a tela ainda não lê o campo).
4. "Acionar" chama a rota que já existe para aquele alvo, com a mensagem original. "Agora não" some com o card e
   não pergunta de novo na mesma conversa para o mesmo alvo (guardado no navegador).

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
| `navegador` | OpenCode Navegador (seção 2) | ainda não existe | não: o card diz "ainda não disponível" |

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
   `apagar`): nunca roda direto. Vira pedido de confirmação na tela, como os pedidos das mãos (`precisa_confirmacao`,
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
   `PEGASUS_DATA_DIR/navegador/<sessao>.jsonl`, com `v`, `ts`, `sessao`, `passo`, `acao` (o texto digitado vira só
   o tamanho), `resultado`, `duracao_ms`, `erro` e `estado` (URL, título, hash do trecho lido). A tela mostra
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

### Ordem de construção sugerida (Fase 4 em diante)

1. Card de intenção na tela nova (seção 1, passo 3).
2. Executor do navegador ligado a `validar_acao`, `sinal_de_bloqueio` e `registro`, só com `abrir`, `ler`,
   `rolar` e `extrair` (sem clique), atrás de `NAVEGADOR=desligado` por padrão.
3. Clique e digitação com pré e pós-condição.
4. Ações sensíveis com confirmação na tela.
