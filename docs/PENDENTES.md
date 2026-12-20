# Pasta de pendentes (Fase 8)

Com o PC desligado, o celular guarda ideias numa pasta do OneDrive. Quando o Pegasus abre, ele lê essa
pasta e transforma cada arquivo numa nota do `01-Inbox`.

## Como ligar

1. Crie uma pasta no OneDrive, por exemplo `OneDrive\Pegasus-Pendentes`. Ela **não** pode ficar dentro do
   cofre do Obsidian.
2. No Pegasus, abra **Configurações › Pasta de pendentes**, cole o caminho completo e clique em
   **Salvar pasta** (ou preencha `PENDENTES_PASTA` no `.env`).
3. No celular, salve ali:
   - **texto**: um `.md` ou `.txt` (pelo app do OneDrive, ou "Compartilhar › OneDrive" a partir de um app de notas);
   - **áudio**: `.m4a`, `.mp3`, `.ogg`, `.opus`, `.webm`, `.wav` ou `.mp4` (gravador do celular, até 20 MB).

## O que acontece

- O Pegasus lê a pasta logo que abre e depois a cada 10 minutos. **Processar agora** força uma leitura.
- Texto vira nota como está. O título sai da primeira linha.
- Áudio é transcrito pelo Whisper da Groq, o mesmo do botão de ditado. Sem chave Groq, o áudio fica na fila
  até a chave existir. O arquivo de áudio sai do PC para a Groq, como no ditado.
- A nota leva `origem: celular`, a data do arquivo (`criado_em`, `capturado_em`) e o nome do original.
- O original vai para `processados/AAAA-MM/`. Nada é apagado; limpe essa subpasta quando quiser.
- Arquivo mexido há menos de 1 minuto espera a próxima rodada, porque o OneDrive pode estar terminando de baixar.
- Arquivo que dá o mesmo erro 3 vezes (vazio, grande demais, formato ruim) vai para `com-erro/AAAA-MM/`.
  Falha de rede ou da Groq não conta: o arquivo só tenta de novo depois.
- Só os arquivos na raiz da pasta entram. Subpastas e outros tipos (fotos, PDFs) são ignorados.

## O que fica guardado

`PEGASUS_DATA_DIR/pendentes.json` guarda a hora da última leitura e os últimos resultados (nome do arquivo,
nota criada ou erro). Nunca o conteúdo.

## Rotas

- `GET /api/pendentes`: pasta, fila, última leitura, últimos resultados.
- `POST /api/pendentes/processar`: lê a pasta agora.
