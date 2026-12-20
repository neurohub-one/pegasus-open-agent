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
