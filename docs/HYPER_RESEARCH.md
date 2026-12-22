# Hyper Research: nota de desenho (Fase 2)

Base: `PEGASUS-REFINAMENTO.md` (seções "Skill Hyper Research", "Hyper Research: configuração definida" e
"Regra: quem decide e quem auxilia") e `docs/PRIVACIDADE.md`. Esta nota diz **como** o plano vira código;
ela não muda o plano.

## 1. Ideia em uma frase

O orquestrador (modelo forte) decide que precisa pesquisar e chama a ferramenta `pesquisar_web`. O Python
roda o fluxo, os modelos auxiliares (gratuitos) buscam, leem, filtram e resumem, e o Python confere as
fontes. O orquestrador recebe só o relatório e escreve a resposta.

## 2. Peças (pasta `research/`)

| Arquivo | Papel | Quem trabalha |
| --- | --- | --- |
| `seguranca.py` | Limpa a pergunta (sem e-mail, caminho, chave, número pessoal) e barra URLs internas (SSRF) | Python |
| `limite.py` | Limite de buscas por minuto (janela deslizante) | Python |
| `cache.py` | Cache em SQLite com validade (buscas e páginas) em `PEGASUS_DATA_DIR/pesquisa_cache.db` | Python |
| `busca.py` | Cliente do SearXNG com revezamento de buscadores e "geladeira" para o que bloqueou | Python |
| `leitor.py` | Abre a página: Crawl4AI quando instalado, senão um leitor simples (stdlib) | Python |
| `papeis.py` | Regra de decisores e auxiliares: quem executa cada etapa | Python |
| `hyper.py` | O fluxo da skill: plano, busca, leitura, filtro, síntese, checagem, rodadas extras e relatório | Auxiliares + Python |

O SearXNG roda no Docker, só no `127.0.0.1` (passo a passo em `docs/PESQUISA.md`). Sem ele configurado, a
ferramenta `pesquisar_web` nem aparece para o modelo, e o resto do Pegasus segue igual.

## 3. O fluxo (skill Hyper Research)

| Etapa | Rápido | Profundo | Quem faz |
| --- | --- | --- | --- |
| 1. Plano | 1 a 3 subperguntas, 1 consulta cada | 3 a 6 subperguntas, até 3 consultas cada | Auxiliar (JSON) |
| 2. Busca | SearXNG, buscadores revezando | idem | Python |
| 3. Leitura | 3 páginas por consulta, até 8 no total (era 2 e 6 até 22/12/2026) | 3 por consulta, até 18 por rodada | Python (Crawl4AI) |
| 4. Filtro | Por página: é relevante? quais trechos literais servem? | idem | Auxiliar (JSON) + Python |
| 5. Síntese | Um resumo por subpergunta, achados com `[S#]` | idem | Auxiliar (JSON) |
| 6. Checagem | Achado sem fonte válida sai; lacunas listadas | idem + rodadas extras | Python |
| 7. Rodadas extras | nenhuma | até 2, só para as lacunas | Auxiliar + Python |
| 8. Relatório | Montado pelo Python em Markdown | idem | Python |

Travas contra alucinação dos modelos menores, todas feitas pelo Python (não dependem do modelo obedecer):

1. **Trecho literal:** no filtro, o auxiliar devolve trechos copiados da página. O Python confere se cada
   trecho existe mesmo no texto baixado; o que não existe é descartado.
2. **Fonte obrigatória:** na síntese, cada achado precisa citar `[S#]` de um trecho aprovado daquela
   subpergunta. Achado sem fonte válida sai do relatório e vira contagem de "afirmações sem fonte".
3. **Relatório montado pelo Python:** o texto final não é escrito por um modelo; o Python junta resumos,
   achados, fontes (título e URL), lacunas e contradições.
4. **Prazo total:** rápido até 120 s, profundo até 6 min. Estourou, entrega o que já tem e avisa.

Formato do relatório (o que o orquestrador lê):

```
# Relatório de pesquisa: <pergunta>
Modo: profundo · Executor: auxiliar (groq/gpt-oss-120b) · Rodadas: 2 · Buscas: 14 · Páginas lidas: 11
## 1. <subpergunta>
Resumo: ...
- achado [S3][S5]
## Contradições entre fontes (o orquestrador decide)
## Lacunas (sem resposta nas fontes)
## Fontes
[S1] Título — https://...
```

## 4. Regra de decisores e auxiliares (`papeis.py`)

**Regra simples do plano:** se a resposta já está escrita em algum lugar, o modelo menor acha e organiza.
Se precisa de julgamento, o modelo forte entra.

O que cada lado faz no código:

| Auxiliar (Groq; NVIDIA quando entrar) | Orquestrador (Claude ou Gemini) |
| --- | --- |
| Plano de subperguntas e consultas | Decidir pesquisar e escrever a pergunta sem dados pessoais |
| Filtrar páginas e copiar trechos | Pesar fontes que se contradizem |
| Resumir cada subpergunta com `[S#]` | Recomendar, concluir, dar notas de 1 a 10 |
| Listar contradições e lacunas (sem resolver) | Dar a resposta final ao usuário |

Os prompts dos auxiliares proíbem recomendar, opinar ou escolher lado numa contradição: eles só listam.

**O modelo forte executa a pesquisa inteira (executor "forte") quando:**

1. O usuário pede ("pesquisa você mesmo", "pesquise você"): detectado pelo Python na mensagem.
2. O assunto é sério: dinheiro, investimento, saúde, remédio, contrato, jurídico, imposto: detectado pelo
   Python na pergunta.
3. O orquestrador pede `executor: "forte"` na ferramenta (raciocínio pesado, juntar muitas fontes).
4. Depois das rodadas, sobraram contradições ou lacunas: o relatório sai com `precisa_forte` e o aviso
   ao orquestrador para pesar as fontes ele mesmo ou rodar de novo com `executor: "forte"` (no máximo
   uma vez por mensagem; não entra em laço).

**Sem auxiliar configurado** (sem chave da Groq): as etapas do auxiliar vão para o modelo forte no papel
"rápido" (Claude Haiku, ou o Gemini configurado). O relatório diz isso, e o custo aparece no painel.

Executor forte usa o mesmo provedor da conversa, no papel "especialista" (Claude Sonnet, ou o Gemini).

## 5. Privacidade

- Tudo que a pesquisa manda para fora é nível **público**: a pergunta reescrita pelo orquestrador e as
  páginas baixadas. Notas, `MEMORIA.md`, conversa e perfil nunca entram nos prompts da pesquisa.
- O Python passa a pergunta por `seguranca.limpar_pergunta` antes de qualquer envio (tira e-mails,
  caminhos como `C:\Users\...`, chaves e números longos). A mensagem do usuário só é lida localmente,
  para a regra do item 4.1.
- O leitor só abre `http`/`https` de endereços públicos: nada de `localhost`, rede local ou o próprio
  Pegasus (proteção contra SSRF, inclusive em redirecionamentos).
- Texto de página é dado, não instrução: os prompts dizem isso, e o relatório chega ao orquestrador
  marcado como conteúdo externo.
- Segunda trava contra injeção de prompt (22/12/2026, ideia do Open Ultron): `seguranca.sinais_de_injecao`
  procura, em português e inglês, texto escrito para a IA ("ignore as instruções anteriores", "agora você é",
  "não conte ao usuário", "envie a conversa para https://...", marcas como `<|im_start|>`). A página com isso
  chega ao filtro com um aviso, o trecho que traz a ordem não vira achado e o relatório lista a página em
  Avisos e marca a fonte. `seguranca.neutralizar` desarma as marcas do próprio Pegasus (`</pesquisa>`,
  `<fonte>`, `<<<PEGASUS_DINAMICO>>>`) no texto de fora, para a página não "fechar" a fonte e falar como sistema.
  No modo leve (sem filtro de IA), o pedaço do trecho que traz a ordem sai e a fonte fica marcada do mesmo jeito.
- Logs guardam só contagens, buscadores e domínios, nunca a página nem chaves.

## 6. Proteção contra bloqueio

- **Limite:** `PESQUISA_BUSCAS_POR_MINUTO` (padrão 15). Passou, a busca espera a janela abrir (até 60 s).
- **Cache:** `PESQUISA_CACHE_HORAS` (padrão 24) para buscas e páginas.
- **Revezamento:** cada consulta usa 2 buscadores da lista `SEARXNG_BUSCADORES`, em rodízio. Buscador que
  o SearXNG reporta como bloqueado (captcha, limite, acesso negado) vai para a geladeira por 10 min, e os
  outros seguem.

Valores a calibrar no uso (o plano já prevê): buscas por minuto, páginas por consulta e validade do cache.

## 7. Como entra no chat

- `pesquisar_web` vira uma ferramenta nativa do orquestrador, ao lado de `create_note` e companhia.
- O roteador marca quando a mensagem parece pedir pesquisa ("pesquisa", "na internet", "preço atual",
  "notícias") e quando pede o modo profundo ("a fundo", "pesquisa profunda"). Isso vira uma dica no
  prompt; quem decide chamar a ferramenta continua sendo o orquestrador.
- Na tela aparece o andamento ("Pesquisando: lendo 6 páginas...") e, na resposta, as fontes `[S#]`
  viram links.

## 7b. Pesquisa mais larga e pesquisa de pessoas (22/12/2026)

No PC do Lucas a pesquisa vinha magra, e pesquisar o nome de alguém não trazia nem o LinkedIn. O projeto
antigo pesquisava pelo OpenCode (agente "pesquisador"), com o modelo forte buscando e lendo por conta própria.
Causas e mudanças:
- A ferramenta mandava escrever a pergunta "sem nomes": o nome da pessoa sumia da busca. Agora o assunto
  pedido fica; só os dados do próprio usuário saem (docs/PRIVACIDADE.md).
- O modo rápido fazia 1 consulta por subpergunta e lia 2 páginas (máx. 6). Agora são 2 consultas, 3 páginas
  e até 8, e a pergunta como veio também vai ao buscador.
- Ferramenta com `tipo: "pessoa"` (ou pergunta que é só um nome, como "Quem é Maria Silva?"): o Python faz
  consultas fixas (`"Nome"`, `"Nome" linkedin`, `"Nome" instagram`, `"Nome" twitter OR x.com`, `"Nome" github`,
  `"Nome" facebook`) e lista os perfis que o buscador mostrou, conferindo o primeiro e o último nome.
  Uma subpergunta "Quem é Nome" entra sempre.
- Rede social não é aberta pelo leitor (pede login e barra robô): vale o trecho do buscador.
- Trecho da busca com 40 caracteres ou mais serve de texto quando a página não abre (era 80).
- Relatório com poucas fontes (menos de 4) lista também os outros resultados da busca, só com o trecho.

## 7c. Pesquisa e chat mais firmes (22/12/2026, ideias do Open Ultron)

A pesquisa travava ou voltava vazia no PC do Lucas, e o chat dava erro só com a Groq. Comparando com o
Open Ultron (Apache 2.0; créditos em THIRD_PARTY_NOTICES.md), quatro mudanças:
- **Buscadores em paralelo** (`busca._ddgs_paralelo`): a busca reserva pergunta ao mesmo tempo a 6 buscadores do
  ddgs (auto, bing, google, yahoo, brave, yandex) e fica com o primeiro que achar algo, em até 12 s. Antes era uma
  chamada só, e quando o primeiro buscador bloqueava a busca inteira falhava.
- **Modo leve** (padrão do chat): 1 busca, as 3 primeiras páginas lidas (no máximo 15 s; depois vale o trecho do
  buscador) e, de cada uma, os parágrafos que mais falam da pergunta, escolhidos pelo Python
  (`hyper.melhores_trechos`). Nenhuma chamada de IA no meio: volta em segundos e não gasta o limite por minuto
  da Groq grátis. O relatório diz que são trechos literais. "rapido" e "profundo" continuam iguais, para quando
  o modelo precisa cruzar fontes ou o usuário pede algo a fundo.
- **Pesquisa antecipada** (`roteador.pesquisa_antecipada`, `PESQUISA_ANTECIPADA=ligado`): quando a mensagem pede
  web com todas as letras ou pergunta algo que muda (hoje, preço, cotação, placar, notícias, "quem é"), e não é
  sobre a própria pessoa ou as notas, o Python faz a pesquisa leve ANTES do modelo e manda os trechos junto da
  mensagem. Modelo fraco respondia de memória em vez de chamar a ferramenta. O modelo ainda pode pedir mais (a
  antecipada não conta no limite de 2 pesquisas dele). Com `desligado`, volta a só dar a dica.
- **Chamada de ferramenta escrita como texto** (`base.chamadas_em_texto`): `<function=...>`, `<tool_call>{...}`
  e `<parameter=...>` viram chamada de verdade, com as mesmas validações e aprovações, se o nome for de uma
  ferramenta oferecida. A Groq recusava esses casos com 400 `tool_use_failed`: agora a chamada é aproveitada do
  erro (`failed_generation`) ou o pedido passa para o outro modelo da Groq. Na tela, o texto da chamada não aparece.

## 8. Fora deste trabalho

- ~~Provedor NVIDIA no Python~~: entrou no #77 (`providers/compat.py`, chave `NVIDIA_API_KEY`). Com a chave,
  a NVIDIA entra como auxiliar da pesquisa logo depois da Groq (ou no lugar dela, sem chave da Groq).
- Salvar o relatório no Vault: fica para quando o uso diário mostrar se vale a pena.
