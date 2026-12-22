# Pesquisa na web (Fase 2): como ligar

A pesquisa usa duas peças que rodam no seu computador:

1. **SearXNG** (busca): junta resultados do Google, Bing, DuckDuckGo e outros. Roda no Docker.
2. **Leitor de páginas**: o Crawl4AI (opcional, abre páginas montadas por JavaScript) ou o leitor
   simples que já vem no Pegasus.

Sem o SearXNG rodando, a pesquisa continua funcionando pela **busca reserva** (`PESQUISA_RESERVA=ddgs`, o
padrão): a biblioteca `ddgs` busca direto no DuckDuckGo, Bing, Brave e outros, sem Docker e sem chave. Ela é
menos estável (os buscadores às vezes bloqueiam por alguns minutos), então o SearXNG continua sendo o
recomendado. Em **Configurações › Pesquisa na web** aparece qual fonte está valendo agora e o que falta. Com
`PESQUISA_RESERVA=desligado`, a pesquisa só usa o SearXNG, como antes. Quando nenhuma fonte responde, o chat
avisa que está sem pesquisa e não inventa fontes. Como a skill funciona por
dentro está em [HYPER_RESEARCH.md](HYPER_RESEARCH.md).

## 1. SearXNG no Docker

Precisa do [Docker Desktop](https://www.docker.com/products/docker-desktop/) instalado e aberto.
No PowerShell, na pasta do Pegasus:

```powershell
# Pasta de configuração FORA do repositório (junto dos dados do Pegasus)
$cfg = "$env:LOCALAPPDATA\Pegasus\searxng"
New-Item -ItemType Directory -Force $cfg | Out-Null
Copy-Item docs\searxng\settings.yml $cfg\settings.yml

# Sobe o SearXNG só para este computador (127.0.0.1), porta 8888.
# A chave secreta é gerada agora e não fica salva em arquivo nenhum do repositório.
docker run -d --name searxng --restart unless-stopped `
  -p 127.0.0.1:8888:8080 `
  -v "${cfg}:/etc/searxng" `
  -e SEARXNG_SECRET=$([guid]::NewGuid().ToString("N")) `
  searxng/searxng
```

Teste: abra <http://127.0.0.1:8888> no navegador e faça uma busca. Depois teste o JSON:
<http://127.0.0.1:8888/search?q=pegasus&format=json> deve mostrar texto começando com `{"query"`.

Para parar: `docker stop searxng`. Para voltar: `docker start searxng`.

> Use sempre `-p 127.0.0.1:8888:8080`. Sem o `127.0.0.1`, o SearXNG fica aberto para a rede.

## 2. Leitor de páginas (opcional: Crawl4AI)

O leitor simples já funciona sem instalar nada. Para páginas que dependem de JavaScript, instale o
Crawl4AI (versão travada no `uv.lock`):

```powershell
uv sync --extra pesquisa
uv run crawl4ai-setup      # baixa o navegador que ele usa (uma vez)
```

Com `PESQUISA_LEITOR=auto` (padrão), o Pegasus usa o Crawl4AI quando ele está instalado e cai no leitor
simples se ele falhar numa página.

Com `NAVEGADOR=ligado` (padrão `desligado`), o OpenCode Navegador só de leitura vira a última reserva: só para as
páginas que nenhum dos dois leu, no máximo 3 por pesquisa, devagar e parando em CAPTCHA, 403 ou 429
([INTENCAO_E_NAVEGADOR.md](INTENCAO_E_NAVEGADOR.md), seção 5.3).

> Depois de instalar o extra, rode sempre `uv sync --extra pesquisa` (um `uv sync` puro remove o Crawl4AI).

## 3. Configuração no `.env`

| Variável | Padrão | Para quê |
| --- | --- | --- |
| `PESQUISA` | `auto` | `auto` usa a pesquisa quando o SearXNG responde; `desligado` desliga |
| `SEARXNG_URL` | `http://127.0.0.1:8888` | Endereço do SearXNG |
| `SEARXNG_BUSCADORES` | `google,bing,duckduckgo,brave,startpage,mojeek` | Buscadores em rodízio |
| `PESQUISA_BUSCAS_POR_MINUTO` | `15` | Limite de buscas (protege contra bloqueio) |
| `PESQUISA_CACHE_HORAS` | `24` | Validade do cache de buscas e páginas (`0` desliga) |
| `PESQUISA_PAGINAS_POR_CONSULTA` | `3` | Páginas lidas por consulta no modo profundo |
| `PESQUISA_LEITOR` | `auto` | `auto`, `crawl4ai` ou `simples` |
| `PESQUISA_ANTECIPADA` | `ligado` | Pergunta sobre algo atual faz a pesquisa leve antes do modelo; `desligado` só dá a dica |

Os três números do meio são os que o plano manda calibrar no uso.

## 4. Quem trabalha na pesquisa

Os modelos gratuitos (Groq e NVIDIA) buscam, leem e resumem; o modelo forte (Claude ou Gemini) só lê o
relatório e responde. Sem chave da Groq nem da NVIDIA, o próprio modelo forte faz essas etapas no papel "rápido"
(Claude Haiku ou o Gemini), e o custo aparece no painel. Detalhes em [HYPER_RESEARCH.md](HYPER_RESEARCH.md).

Chave da NVIDIA (grátis): crie em build.nvidia.com (entre na conta, abra um modelo e clique em "Get API Key";
a chave começa com `nvapi-`). Cole em Configurações › Modelos, no campo NVIDIA, ou no `.env` como
`NVIDIA_API_KEY=nvapi-...`. Modelos: `NVIDIA_MODELO` (Nemotron 3.5 Super) e `NVIDIA_MODELO_RESERVA` (Kimi K3.1 Pro).
Detalhes e teste rápido em [NVIDIA.md](NVIDIA.md).

## 4b. Pesquisar uma pessoa pelo nome

"Quem é Maria Silva?" ou "acha o LinkedIn da Maria Silva": a pesquisa procura também perfis públicos
(LinkedIn, Instagram, X, Facebook, GitHub...) pelo buscador e lista o que ele mostrou, com o link. As páginas
das redes sociais não são abertas (pedem login); vale o trecho do buscador. Pode haver homônimos: confira.

## 5. Privacidade

Só sai do computador a pergunta de pesquisa (com o assunto pedido, sem dados pessoais do usuário) e o que as páginas públicas
mostram. Notas, memória, conversa e perfil nunca vão para buscadores nem para modelos gratuitos.
O cache fica em `PEGASUS_DATA_DIR/pesquisa_cache.db`. Veja [PRIVACIDADE.md](PRIVACIDADE.md).
