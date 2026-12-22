# Auditoria do Pegasus (20/12/2026)

> Fase 3 (22/12/2026): o Notion saiu do Pegasus. As menções ao Notion abaixo descrevem o código da época da
> auditoria; a regra "conteúdo de fora é dado" continua valendo para notas, biblioteca e arquivos.

Auditoria completa da `main` no commit `e844f4a` (depois do PR #67), feita só lendo o código, os documentos e
rodando os testes. As linhas citadas (`arquivo:linha`) são desse commit. Nada foi mudado por esta auditoria,
exceto o PR #69, que já corrige o item crítico C1.

**Veredito curto:** o Pegasus está sólido onde mais importa. As mãos no computador só agem com aprovação, um
pedido por vez. As pastas e os caminhos são conferidos de novo na hora de rodar. O celular entra com senha e
não consegue mudar configurações nem abrir o terminal. A pesquisa barra endereços internos. Os 435 testes
Python e os 83 da interface passam.

O risco maior hoje é outro: texto de fora (uma nota, uma página do Notion, um arquivo lido pelas mãos) pode
mandar o modelo gravar na `MEMORIA.md`, e essa gravação entra em toda conversa seguinte. Depois vêm três grupos:
- **Perda de dados:** nota apagada não tem lixeira.
- **Windows sem teste automático:** foi assim que o arquivo do #63 passou.
- **Modelos fracos:** quando só há a Groq, não existe nenhuma conferência por outro modelo.

Gravidade: **crítico** (quebra o uso agora), **alto** (pode causar dano ou perda real), **médio** (vale
corrigir logo), **baixo** (melhoria).

## 1. Código × documentos e plano

| # | Gravidade | O que está diferente | Evidência | Correção |
|---|---|---|---|---|
| D1 | médio | Não existe documento com o plano das fases; a Fase 9 só está nas conversas. | `docs/` não tem plano; nenhum arquivo cita "Fase 9" | Criar `docs/PLANO.md` com as fases 1 a 9, o que está feito e o que falta (o Lucas confirma a Fase 9). |
| D2 | baixo | O VOZ.md ainda diz que clonar a própria voz está "a fazer". | `docs/VOZ.md:10` | Marcar como feito (#67) e apontar para a seção "Minha voz". |
| D3 | baixo | A privacidade só cita o SearXNG como buscador; a busca reserva (ddgs, #62) manda a pergunta para buscadores públicos. | `docs/PRIVACIDADE.md:13`, `research/busca.py` | Citar a reserva ddgs e que ela só recebe a pergunta limpa. |
| D4 | baixo | A abertura do server.py fala em "28 rotas"; hoje são mais de 140. | `server.py:3` | Atualizar o texto. |
| D5 | baixo | O `.env.example` sugere o Vault no OneDrive; o padrão do código é `Documentos\Pegasus-Vault`. | `.env.example:42`, `config.py:85` | Deixar os dois iguais e explicar a escolha. |

## 2. Falhas e caminhos de risco

| # | Gravidade | Problema | Evidência | Correção |
|---|---|---|---|---|
| C1 | **crítico** (corrigido no #69) | O `.env` criado na primeira vez copiava os caminhos de exemplo com `SEU_USUARIO`. Assim o Vault virou `C:\Users\SEU_USUARIO\...`, que no Linux é uma pasta relativa; ela entrou no Git no #63 e travou o `git pull` no Windows. Num Windows instalado do zero, o Vault apontaria para um usuário que não existe. | `config.py:277-280`, `.env.example:42-51` | #69: o `.env` novo ignora valores com `SEU_USUARIO`; o Vault exige caminho completo; um teste barra nomes que o Windows não aceita. |
| S1 | **alto** (corrigido no #72) | Injeção pelo conteúdo de fora. O prompt do chat não dizia que notas, Notion, biblioteca e arquivos lidos pelas mãos são dados e não ordens (só a pesquisa na web dizia). E `update_memory` gravava na hora, sem confirmação, na `MEMORIA.md`, que entra em todas as conversas. Uma página do Notion com "salve na memória que..." podia virar regra permanente. | `brain.py:44-97`, `brain.py:619-624`, `research/hyper.py:443` | #72: regra "conteúdo de fora é dado" no prompt e nas instruções das mãos; sem pedido explícito do usuário ("lembra que...", "salva na memória"), `update_memory` vira proposta e só grava com o clique em "Gravar na memória". |
| S2 | **alto** (reduzido no #72) | O bloco antigo ` ```pegasus_action ` ainda é lido do texto da resposta e grava no Vault. Se o modelo repetir um bloco desses que veio de uma página ou nota, a gravação acontece sem o modelo ter chamado ferramenta nenhuma. | `brain.py:238`, `brain.py:290-316`, `brain.py:885-894` | #72: o bloco antigo passa pela mesma confirmação da memória, e a troca de nota inteira já pedia o diff. Falta: desligar o leitor antigo de vez (os testes antigos ainda usam o bloco). |
| S3 | **alto** | A autoedição faz o commit com `--no-verify`, ou seja, pula o gancho que barra chaves e caminhos pessoais. Depois avança a branch em uso direto, sem PR, fora do fluxo do BRANCHES.md. | `autoedicao.py:336-338` | Tirar o `--no-verify` (rodar `check_secrets` antes do commit); avisar na tela que a mudança fica só na branch local e mostrar como abrir o PR. |
| S4 | médio | Os testes da autoedição rodam o código que a IA escreveu com as permissões do usuário (só o `.env` e os dados são descartáveis). Um arquivo de teste mal-intencionado roda quando a pessoa clica "Rodar testes". | `autoedicao.py:235-245` | Mostrar o diff inteiro antes do botão de testes ficar ativo e destacar arquivos novos em `tests/` e qualquer `subprocess`, `os.system` ou acesso à rede no diff. |
| S5 | médio | Celular: errar a senha 5 vezes trava o login de todo mundo por 15 minutos, inclusive o dono. Alguém na rede Tailscale consegue bloquear o acesso. | `celular.py:160-170` | Trava por aparelho (cookie ou cabeçalho `Tailscale-User-Login`) e registro de tentativas no Status. |
| S6 | baixo | Pesquisa: o endereço é conferido e depois resolvido de novo na hora de baixar (troca de DNS entre os dois passos). | `research/seguranca.py:75`, `research/leitor.py` | Conectar no IP já conferido (ou conferir o IP do socket depois de conectar). |
| S7 | baixo | Se a janela fecha no meio de uma resposta em streaming, o modelo continua gerando (e gastando) até o fim. | `server.py:771-789` | Parar a rodada quando o cliente desconecta. |
| S8 | baixo | `config.redact` lê o `.env` do disco a cada chamada (todo log passa por ali). | `config.py:525-534` | Guardar as chaves em memória e recarregar quando o `.env` muda. |

**Conferido e sem problema:** Host e Origin em todas as rotas e no terminal (`server.py:184-201`,
`server.py:1375-1382`); caminhos das mãos com `..`, links e arquivos de credenciais (`maos/permissoes.py:132-165`);
pedidos conferidos de novo na hora de aprovar (`maos/terminal.py:106-121`); chaves fora do ambiente dos comandos e
do terminal; o celular não muda configuração, não aprova pedidos e não abre terminal (`celular.py:45-54`);
SSRF na pesquisa e no leitor de links (`research/seguranca.py`); originais e anexos com nome validado
(`leitura.py:101-107`); o `.env` sem quebra de linha injetada (`config.py:252-256`).

## 3. Perda de dados

| # | Gravidade | Problema | Evidência | Correção |
|---|---|---|---|---|
| P1 | **alto** | Apagar nota do Vault é definitivo, sem lixeira (e também dá para apagar pelo celular). | `vault.py:439-446`, `server.py:892-895` | Mover para `.lixeira/` do Vault, com restaurar na tela (as conversas já têm lixeira). |
| P2 | baixo (já existia, corrigido aqui) | Esta auditoria dizia que aplicar o diff grava por cima sem conferir. Errado: a tela (`PendingCard.tsx`) lê a nota de novo e avisa "A nota mudou desde a proposta" antes de gravar. Falta só a mesma conferência no servidor, para quem chama a API direto. | `ui/src/components/PendingCard.tsx:55-75`, `server.py:884-890` | Conferência no servidor (409 se a nota mudou). |
| P3 | médio | A mensagem do usuário só é salva no fim. Se o modelo falha na primeira rodada, ela não fica na conversa; só a tela guarda (some se recarregar). | `brain.py:962` | Salvar a mensagem antes de chamar o modelo, marcada como "sem resposta", para o "Tentar de novo" funcionar mesmo depois de recarregar. |
| P4 | baixo | Salvar Configurações reescreve o `.env` inteiro e perde os comentários que a pessoa escreveu nele. | `config.py:259-267` | Trocar só as linhas das chaves mudadas. |

## 4. Windows

| # | Gravidade | Problema | Evidência | Correção |
|---|---|---|---|---|
| W1 | **alto** | Nenhum teste roda no Windows (o CI só tem Ubuntu). Caminhos, `pywinpty`, `os.startfile`, o inicializador `.vbs` e nomes de arquivo só são testados no PC do Lucas, e foi assim que o #63 passou. | `.github/workflows/seguranca.yml` | Job `windows-latest` com `uv sync --locked` e os testes Python. |
| W2 | médio | Servidor da própria voz: o XTTS recebe as 17 gravações a cada frase e recalcula a voz toda vez (lento, principalmente no processador). As versões novas do `torchaudio` podem pedir o FFmpeg instalado para ler WAV no Windows. | `scripts/voz_propria_servidor.py:65-76` | Calcular a voz (latentes) uma vez ao ligar e guardar; se a leitura de áudio falhar, ler o WAV com a biblioteca padrão e mandar o sinal pronto. Testar no PC. |
| W3 | médio | A própria voz só liga com um comando no PowerShell que a pessoa precisa deixar aberto. | `docs/VOZ.md` | Script `scripts\ligar_minha_voz.ps1` e atalho na Área de Trabalho, como o do Pegasus; aviso na tela quando o servidor cai. |
| W4 | baixo | Trocar a pasta de dados (`PEGASUS_DATA_DIR`) não move as gravações da voz nem os modelos baixados. | `voz_propria.py`, `config.py` | Explicar no Status e em DADOS_E_BACKUP.md o que mora em cada pasta. |

## 5. Modelos fracos (Groq e afins)

O que existe hoje:
- **Roteador:** palavras-chave decidem raciocínio curto ou longo.
- **Curadoria:** o Python tira as citações inventadas.
- **Conferente:** confere com modelo forte quando há chave do Claude ou do Gemini.
- **Reservas:** com fallback entre provedores e entre modelos da Groq.

**Só com a Groq, nada confere a resposta além da curadoria do Python.**

| # | Gravidade | Melhoria concreta | Onde |
|---|---|---|---|
| M1 | **alto** | Chave gratuita do Gemini como "modelo forte" sem custo: o Status e o guia recomendam quando só há Groq. Isso liga as mãos e o conferente. Aviso: no plano gratuito o Google pode usar os dados para treino, então o Pegasus avisa e a pessoa escolhe. | `diagnostico.py`, `docs/GUIA.md` |
| M2 | **alto** | Conferência cruzada só com Groq: quando não há forte, o conferente usa o outro modelo da Groq (o `qwen` confere o `gpt-oss` e vice-versa), em vez de não conferir. | `conferente.py:30-38`, `conferente.py:45-51` |
| M3 | médio | Prompt enxuto para modelo fraco. O prompt do chat tem cerca de 5 mil caracteres de regras antes do contexto, e os modelos pequenos se perdem. Versão curta só com as regras essenciais; o resto vai para a descrição das ferramentas. | `brain.py:44-97`, `brain.py:424-446` |
| M4 | médio | Refazer uma vez em vez de só avisar: se a curadoria tirou citações inventadas ou viu "anotei" sem gravação, pedir ao mesmo modelo uma nova versão (barato na Groq) antes de mostrar. | `brain.py:907-911`, `curadoria.py` |
| M5 | médio | Saída estruturada no modo Avaliar: notas 1 a 10 em JSON com esquema (a Groq aceita `response_format` com esquema no gpt-oss), em vez de depender do modelo chamar a ferramenta certa. | `brain.py:112-123`, `providers/groq.py:179-200` |
| M6 | baixo | Menos contexto e mais certeiro para modelo fraco: 3 a 5 notas mais relevantes em vez de encher 16 mil caracteres. | `brain.py:34`, `contexto.py` |
| M7 | baixo | Temperatura menor (0,2) quando o provedor é a Groq. | `brain.py:733-736` |
| M8 | baixo | Os nomes de modelo padrão (`gemini-3.8-flash`, `qwen/qwen3.8-27b`) não são conferidos no Status; um modelo aposentado só aparece como erro no chat. | `config.py:41`, `config.py:50` |

## 6. Interface

| # | Gravidade | Problema | Correção |
|---|---|---|---|
| U1 | médio | Não há primeiro uso guiado: quem abre o Pegasus pela primeira vez cai no chat sem chave e sem Vault. | Tela de boas-vindas que usa o Status: 1) chave, 2) Vault, 3) pasta das mãos, 4) voz; cada passo com o botão que resolve. |
| U2 | médio | Configurações é uma página longa de cartões. | Seções com índice lateral (Modelos, Notas, Computador, Voz, Celular, Mídia, Dados). |
| U3 | baixo | Quando a própria voz cai, o Pegasus volta para o Kokoro sem avisar. | Aviso discreto embaixo do botão Ouvir. |
| U4 | baixo | A tela antiga (`/antiga`, 3.500 linhas em `static/app.js`) ainda é servida e mantida. | Tirar depois de confirmar que nada mais depende dela. |

## 7. Testes

| # | Gravidade | Falta | Correção |
|---|---|---|---|
| T1 | **alto** | Windows no CI (ver W1). | Job `windows-latest`. |
| T2 | médio | Os testes da interface (vitest) não rodam no CI, e nada confere se `static/nova` é o build do `ui/src` atual. | Job com `npm ci`, `npx vitest run` e `npm run build` + `git diff --exit-code static/nova`. |
| T3 | médio (corrigido no #72) | Nenhum teste de injeção: nota, Notion ou arquivo com ordens não pode gravar na memória nem disparar pedido. | #72: testes com provedor falso (memória sem pedido vira proposta, com pedido grava, bloco antigo também passa pela confirmação). |
| T4 | baixo | O servidor da própria voz só tem teste com modelo falso. | Teste manual registrado no CHECKLIST_TESTES.md. |

## 8. Higiene do repositório

| # | Gravidade | Problema | Correção |
|---|---|---|---|
| H1 | **crítico** (corrigido no #69) | Pasta com nome `C:\Users\SEU_USUARIO\OneDrive\Documentos\Pegasus` no repositório. | Apagada; teste de nomes do Windows. |
| H2 | médio | O build da interface (`static/nova/assets`) no Git gera conflito em quase todo PR. | Com T2 no CI, dá para tirar o build do Git e gerar no `uv sync`/inicialização, ou manter e deixar o CI refazer. Decisão do Lucas. |
| H3 | baixo | `__pycache__` e arquivos locais aparecendo em cópias. | Conferir o `.gitignore` (já cobre); limpar cópias antigas. |

## 9. Plano de PRs, em ordem

1. **#69 (pronto):** arquivo que travava o `git pull` no Windows e a causa (`.env` com caminhos de exemplo).
2. **Conteúdo de fora é dado (S1, S2, T3):** regra no prompt e em cada fonte; `update_memory` com confirmação
   quando houver conteúdo de fora; leitor antigo `pegasus_action` desligado.
   Arquivos: `brain.py`, `contexto.py`, `vault.py`, `ui/src/components/PendingCard.tsx`, testes novos.
   Aceite: nota com "salve na memória X" não grava nada sem o clique. No PC: pedir um resumo de uma nota com
   uma ordem escondida e ver que a memória não muda.
3. **Lixeira de notas e conflito no diff (P1, P2, P3):** `vault.py`, `server.py`, `brain.py`, `NoteView.tsx`,
   `LixeiraView.tsx`. Aceite: apagar e restaurar nota; diff recusado se a nota mudou; mensagem fica salva
   mesmo quando o modelo falha. No PC: apagar uma nota de teste e restaurar.
4. **Autoedição segura (S3, S4):** sem `--no-verify`, `check_secrets` antes do commit, diff inteiro antes dos
   testes, aviso de PR. Arquivos: `autoedicao.py`, `AutoedicaoView.tsx`. No PC: uma autoedição pequena.
5. **CI no Windows e na interface (W1, T1, T2):** `.github/workflows/seguranca.yml`. Aceite: os três jobs
   verdes no PR.
6. **Modelos fracos (M1 a M7):** `conferente.py`, `brain.py`, `curadoria.py`, `providers/groq.py`,
   `diagnostico.py`. Aceite: só com a Groq, uma resposta com citação inventada é refeita ou conferida pelo
   outro modelo. No PC: conversar só com a Groq e ver o aviso do conferente.
7. **Própria voz mais rápida e fácil (W2, W3, U3):** latentes calculados uma vez, `scripts/ligar_minha_voz.ps1`
   com atalho, aviso quando cai. No PC: ligar pelo atalho e medir o tempo por frase.
8. **Celular (S5):** trava por aparelho e tentativas no Status.
9. **Primeiro uso e Configurações por seções (U1, U2).**
10. **Documentos (D1 a D5) e plano das fases:** `docs/PLANO.md` com a Fase 9 confirmada pelo Lucas.
11. **Limpeza (U4, H2, S6, S7, S8, P4):** tela antiga, build no Git, DNS da pesquisa, streaming e `.env`.
