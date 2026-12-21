# Voz (Fase 8)

> **21/12/2026:** a "Minha voz" (XTTS) saiu do Pegasus, a pedido do Lucas (simplificar). O ditado agora é ao vivo pelo navegador, com o Whisper do Groq de reserva. O resto deste documento é histórico.

O plano ("Voz: modelo open source e a própria voz") troca a voz robótica do navegador por uma voz natural,
gratuita e rodando no computador, e depois pela voz do próprio dono do projeto.

| Etapa | Situação |
|---|---|
| Kokoro (82M, CPU), voz PT-BR natural | **feita** (`voz.py`, Configurações > Voz) |
| Interromper a voz | feita: "Parar leitura" corta o áudio do Kokoro e a voz do navegador |
| Clonar a própria voz (XTTS v2) | **feita** (#67): seção "Minha voz" abaixo; no Docker quando o Windows bloqueia o torch |

## Kokoro

- **Pacote:** `kokoro-onnx` vem no `uv sync` (leve: usa o `onnxruntime` que o índice das notas já usa e traz o
  `espeak-ng` para a pronúncia em português).
- **Modelo:** ~354 MB, baixado só quando você aperta "Baixar a voz Kokoro" em Configurações > Voz, para
  `PEGASUS_DATA_DIR/modelos/kokoro`. Os dois arquivos vêm da página oficial do projeto e são conferidos pelo
  SHA-256; arquivo diferente é descartado.
- **Vozes:** `pf_dora` (feminina, padrão), `pm_alex` e `pm_santa` (masculinas). Velocidade de 0,5 a 2.
- **Privacidade:** o texto vira áudio no próprio computador; nada sai dele.
- **Velocidade:** numa CPU comum, cerca de 1 segundo para cada 3 a 4 segundos de fala (medido na nuvem com
  o modelo real). Textos muito longos são cortados em 4.000 caracteres.
- **Sem o modelo**, ou se der erro, a leitura usa a voz do navegador, como antes.

Configuração (`.env`): `VOZ_MOTOR` (auto, kokoro ou navegador), `VOZ_KOKORO` e `VOZ_VELOCIDADE`.

## Testar no Windows

1. `git pull` e `uv sync` na pasta do Pegasus; reiniciar o Pegasus.
2. Configurações > Voz > "Baixar a voz Kokoro" e esperar chegar a 100%.
3. Numa resposta, apertar "Ouvir". A primeira leitura demora um pouco mais, porque o modelo carrega.

## Minha voz (XTTS v2)

A própria voz usa o **XTTS v2**, que fala português e copia uma voz a partir de poucos minutos de gravação.
Ele roda num **servidor à parte** (`scripts/voz_propria_servidor.py`), num ambiente separado criado pelo `uv`,
para o torch e o modelo (~5 GB no total) não pesarem no Pegasus. Tudo fica em 127.0.0.1: a sua voz não sai do PC.

**Licença:** o modelo XTTS v2 é da Coqui Public Model License, que permite só uso **não comercial**. Na primeira
vez, a biblioteca pergunta no terminal se você aceita; quem responde é você.

### 1. Gravar

- De 8 a 12 trechos de 10 a 20 segundos (2 a 3 minutos no total; com 30 segundos já funciona).
- Lugar quieto, sem eco, sempre o mesmo microfone, a 15 a 20 cm da boca, no seu tom normal.
- WAV mono, 44.100 ou 48.000 Hz, 16 bits. m4a, mp3 e ogg também servem se o **ffmpeg** estiver instalado.
- Leia frases variadas: perguntas, números e datas, algo animado e algo calmo.

### 2. Colocar no Pegasus

Em **Configurações › Voz › Minha voz**, envie os arquivos (ou copie para `PEGASUS_DATA_DIR\voz\minha`). O
Pegasus confere cada gravação (duração, volume, estouro e ruído de fundo) e diz se já dá para usar.

### 3. Ligar o servidor da voz

Há dois jeitos. **No Windows com o Controle Inteligente de Aplicativos ligado** (Segurança do Windows ›
Controle de aplicativo e navegador), o torch é bloqueado com a mensagem "Uma política de Controle de Aplicativo
bloqueou este arquivo". Nesse caso use o **Docker** (3b), que roda o servidor em Linux e não esbarra no bloqueio.

#### 3a. Direto no Windows (sem o bloqueio)

Num terminal, na pasta do Pegasus (o comando exato, com a pasta das suas gravações, aparece na tela):

```powershell
uv run --with "coqui-tts[cpu]>=0.24,<1" python scripts/voz_propria_servidor.py --amostras "$env:LOCALAPPDATA\Pegasus\voz\minha"
```

Isso usa o processador (alguns segundos por frase). Deixe a janela aberta. Quando aparecer "Pronto em
http://127.0.0.1:8020", escolha **Minha voz** em "Voz para ler as respostas".

#### 3b. No Docker (Docker Desktop)

O servidor roda num contêiner, lê as gravações da pasta da voz do Pegasus (só leitura) e responde só em
127.0.0.1:8020, como o de cima: o Pegasus não precisa de nenhuma mudança. O modelo fica num volume do Docker
(`pegasus-voz_voz-modelo`) e só é baixado uma vez.

Com o Docker Desktop aberto, num PowerShell na pasta do Pegasus:

1. Primeira vez: monta a imagem (alguns minutos), baixa o modelo (~1,8 GB) e **pergunta se você aceita a
   licença** do XTTS (Coqui Public Model License, só uso não comercial). Quem responde é você, digitando `y`.

   ```powershell
   docker compose -f docker/voz/compose.yml run --rm --service-ports voz
   ```

   Quando aparecer "Pronto em http://127.0.0.1:8020", aperte `Ctrl+C`.
2. A partir daí, para deixar ligado em segundo plano (volta sozinho quando o Docker Desktop abre):

   ```powershell
   docker compose -f docker/voz/compose.yml up -d voz
   ```
3. Para ver se está pronto: `docker compose -f docker/voz/compose.yml logs -f voz` (sai com `Ctrl+C`).
   Para desligar: `docker compose -f docker/voz/compose.yml stop voz`.

Com placa **NVIDIA** (precisa do driver da NVIDIA e do Docker Desktop com o WSL 2), troque `voz` por
`voz-nvidia` nos comandos. É bem mais rápido que o processador.

Se a sua pasta de dados não é a padrão (`PEGASUS_DATA_DIR`), antes dos comandos rode
`$env:PEGASUS_VOZ_PASTA = "<pasta de dados>\voz\minha"`.

Gravações novas valem na hora: o servidor recalcula a voz quando a lista de gravações muda. Na mesma lista,
a voz é calculada uma vez e as frases seguintes saem mais rápido.

### 4. A voz Kokoro e o mesmo bloqueio

A Kokoro usa o `onnxruntime` (o mesmo da busca por significado nas notas). Para saber se o Windows bloqueia,
na pasta do Pegasus:

```powershell
uv run python -c "import onnxruntime, kokoro_onnx; print('Kokoro ok')"
```

Se aparecer "Kokoro ok", ela funciona. Se aparecer a mensagem da política de Controle de Aplicativo, a busca
por significado também está bloqueada: o Status do Pegasus mostra os dois, e o próximo passo é levar a Kokoro
para o Docker do mesmo jeito.

Configuração: `VOZ_MOTOR=propria` e `VOZ_PROPRIA_URL` (padrão `http://127.0.0.1:8020`, só aceita este PC).
Rotas: `GET /api/voz/minha`, `POST /api/voz/minha` (arquivo com o cabeçalho `X-Filename`),
`DELETE /api/voz/minha/{nome}`.
