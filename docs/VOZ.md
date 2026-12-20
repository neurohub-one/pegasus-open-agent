# Voz (Fase 8)

O plano ("Voz: modelo open source e a própria voz") troca a voz robótica do navegador por uma voz natural,
gratuita e rodando no computador, e depois pela voz do próprio dono do projeto.

| Etapa | Situação |
|---|---|
| Kokoro (82M, CPU), voz PT-BR natural | **feita** (`voz.py`, Configurações > Voz) |
| Interromper a voz | feita: "Parar leitura" corta o áudio do Kokoro e a voz do navegador |
| Clonar a própria voz (XTTS v2 ou Chatterbox) | a fazer, por último: pede gravação e placa de vídeo |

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

Num terminal, na pasta do Pegasus (o comando exato, com a pasta das suas gravações, aparece na tela):

```powershell
uv run --with "coqui-tts>=0.24,<1" python scripts/voz_propria_servidor.py --amostras "$env:LOCALAPPDATA\Pegasus\voz\minha"
```

Isso usa o processador (alguns segundos por frase). Com placa **NVIDIA**, para usar a placa, acrescente o torch
da NVIDIA (troque `cu124` pela versão do CUDA da sua placa, se for outra):

```powershell
uv run --with "coqui-tts>=0.24,<1" --with torch --with torchaudio --index https://download.pytorch.org/whl/cu124 --index-strategy unsafe-best-match python scripts/voz_propria_servidor.py --amostras "$env:LOCALAPPDATA\Pegasus\voz\minha"
```

Deixe a janela aberta. Quando aparecer "Pronto em http://127.0.0.1:8020", escolha **Minha voz** em "Voz para ler
as respostas". Se o servidor não estiver rodando, o Pegasus volta para o Kokoro ou para a voz do navegador.

Configuração: `VOZ_MOTOR=propria` e `VOZ_PROPRIA_URL` (padrão `http://127.0.0.1:8020`, só aceita este PC).
Rotas: `GET /api/voz/minha`, `POST /api/voz/minha` (arquivo com o cabeçalho `X-Filename`),
`DELETE /api/voz/minha/{nome}`.
