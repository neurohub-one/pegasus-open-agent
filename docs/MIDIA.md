# Imagem e vídeo (Fase 8)

Na barra lateral, **Imagem e vídeo**. Há dois modos para cada coisa.

## Modo pago (Gemini)

Usa a `GEMINI_API_KEY` que já está em Configurações. **É cobrado na sua conta do Google**, por isso a tela pede
confirmação a cada pedido. Respeita o limite mensal do Pegasus (`LIMITE_MENSAL_USD`): passou do limite, o modo pago
para até o mês virar. O custo não entra no painel de custos do Pegasus (ele conta tokens de conversa); veja o
gasto no painel do Google.

- **Imagem:** modelo em `MIDIA_MODELO_IMAGEM` (padrão `gemini-2.5-flash-image`).
- **Vídeo:** modelo em `MIDIA_MODELO_VIDEO`, **vazio por padrão**. O Google troca os modelos de vídeo com
  frequência (os Veo em pré-visualização foram desligados), então escolha um que a sua chave libera, olhando a
  página de vídeo da documentação do Gemini. Vídeo custa bem mais que imagem.

## Modo local (ComfyUI)

De graça, roda na placa de vídeo do PC e nada sai dele. O Pegasus não instala modelos: ele conversa com um
**ComfyUI** aberto neste PC (`MIDIA_COMFY_URL`, padrão `http://127.0.0.1:8188`; só aceita 127.0.0.1).

1. Instale o ComfyUI (o "ComfyUI Desktop" para Windows é o caminho mais simples) e baixe os modelos:
   - imagem: **FLUX.1 schnell** (ou dev) ou **SDXL**;
   - vídeo: **LTX-Video** ou **Wan 2.1/2.2** (1.3B para placas menores, 14B para 24 GB ou mais).
2. Monte um fluxo que funcione no próprio ComfyUI.
3. No campo do texto do prompt, escreva `{{PROMPT}}`. Se quiser semente nova a cada vez, troque o número da
   semente por `{{SEED}}`.
4. Exporte com **Save (API Format)** (ative "Dev mode" nas configurações do ComfyUI se a opção não aparecer).
5. Em **Imagem e vídeo › Configurar**, cole o caminho completo do `.json` (um para imagem, outro para vídeo).

O Pegasus envia o fluxo, acompanha a fila do ComfyUI e baixa o primeiro arquivo de saída (imagem, gif ou vídeo).

## Aviso de placa de vídeo

No modo local, a tela mostra a placa NVIDIA encontrada (`nvidia-smi`) e o que dá para rodar:

| Memória da placa | Imagem | Vídeo |
|---|---|---|
| sem NVIDIA | lento demais, use o pago | não viável, use o pago |
| menos de 6 GB | só SD 1.5, devagar | use o pago |
| 6 a 11 GB | SDXL bem; FLUX reduzido, devagar | só curtos e baixos (LTX, Wan 1.3B) |
| 12 a 23 GB | SDXL e FLUX bem | LTX e Wan 1.3B; Wan 14B não cabe |
| 24 GB ou mais | tudo | Wan 14B e LTX, alguns minutos |

## Onde ficam os arquivos

Em `PEGASUS_DATA_DIR/midia/`, com um índice em `indice.json` (descrição, modo, modelo, data). Apagar na tela apaga
o arquivo de verdade.

## Rotas

`GET /api/midia`, `POST /api/midia/gerar` (`tipo`, `modo`, `prompt`, `proporcao`, `confirmar`), `GET
/api/midia/tarefas/{id}`, `GET /api/midia/{id}/arquivo`, `DELETE /api/midia/{id}`.
