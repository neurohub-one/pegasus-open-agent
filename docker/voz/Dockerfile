# Servidor da própria voz do Pegasus (XTTS v2) em Linux, para quando o Windows bloqueia o torch
# (Controle Inteligente de Aplicativos). Uso e comandos: docs/VOZ.md, seção "Minha voz no Docker".
#
# PIP_EXTRA escolhe o torch: o padrão usa o torch só de processador (bem menor). A versão NVIDIA deixa vazio,
# porque o torch do PyPI para Linux já vem com suporte à placa.
FROM python:3.11-slim

ARG PIP_EXTRA="--extra-index-url https://download.pytorch.org/whl/cpu"
ARG EXTRA=cpu

# torch abaixo de 2.9: a partir dela o coqui-tts exige o torchcodec e o FFmpeg instalado para ler áudio.
RUN pip install --no-cache-dir ${PIP_EXTRA} "coqui-tts[${EXTRA}]>=0.24,<1" "torch>=2.2,<2.9" "torchaudio>=2.2,<2.9"

WORKDIR /app
COPY scripts/voz_propria_servidor.py /app/voz_propria_servidor.py

# A licença do modelo (Coqui Public Model License, só uso não comercial) NÃO vem aceita: na primeira vez,
# quem responde no terminal é a pessoa (docker compose run). O aceite fica guardado no volume do modelo.
ENV PYTHONUNBUFFERED=1
EXPOSE 8020
ENTRYPOINT ["python", "/app/voz_propria_servidor.py", "--amostras", "/amostras", "--host", "0.0.0.0"]
