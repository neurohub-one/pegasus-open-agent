# Biblioteca, chat geral, pasta da conversa e terminal

O que o Pegasus faz desde 21/12/2026, no jeito simples que o Lucas pediu.

## Obsidian como memória

Tudo fica no mesmo cofre (o Vault), em pastas que **só o Pegasus escreve**. O cofre fica no OneDrive, e duas escritas ao
mesmo tempo dão conflito; por isso o OpenCode, o Claude Code e as outras IAs só leem.

| Pasta | O que tem |
| --- | --- |
| `07-Conversas` | Uma nota por conversa: do que se trata, as últimas perguntas, a última resposta e as ligações. Atualizada a cada resposta, sem gastar IA. |
| `09-Biblioteca` | Uma ficha por arquivo enviado: resumo e começo do texto. |
| `10-Insights` | Os insights que a IA tirou de cada arquivo. |

## Chat geral

Fica fixo no menu lateral. É onde você despeja ideias soltas. Ele lê as notas de `07-Conversas`, então liga a ideia
nova ao que você já conversou. Quando uma ideia é séria, o botão **Virar conversa** abre uma conversa só para ela, e as
duas notas ficam linkadas (`Nasceu de` e `Virou a conversa`).

## Biblioteca

Menu lateral › Biblioteca. Envie PDF, ePub, DOCX, TXT ou MD (até 40 MB). O Pegasus lê o texto, guarda o arquivo só no
computador (`PEGASUS_DATA_DIR/biblioteca`) e a IA tira os insights em segundo plano (uma chamada por arquivo, com o texto
cortado para caber no limite grátis do Groq). Cada fonte tem um interruptor **Ativa**: as ativas entram em qualquer
conversa. O Python acha os trechos que combinam com a pergunta (pelas palavras, sem gastar IA) e a resposta diz de qual
fonte veio.

## Pasta da conversa e terminal

No **+** da conversa: **Pasta da conversa** e **Terminal**. A pasta precisa estar entre as pastas liberadas
(Configurações › Pastas e terminal, ou "liberar outra pasta" direto na escolha).

- A IA lê os arquivos da pasta à vontade; editar, mover e rodar comando sempre pedem sua aprovação, um por um.
- O OpenCode, quando responde a conversa, trabalha dentro da pasta.
- Cada pedido aprovado vira uma linha em `.pegasus/registro.md`, dentro da própria pasta.
- O terminal abre na pasta, em PowerShell ou Git Bash (troca no próprio terminal ou em Configurações). Os botões
  **Claude Code** e **OpenCode** abrem cada um ali dentro.

## Modos

O seletor no topo da conversa troca o jeito de falar. Cada modo (`modos/*.md`) também diz quais ferramentas usa
(`ferramentas: pesquisa, notas, pasta`) e pode preferir um modelo (`modelo: gemini`, por exemplo). Sem `modelo`, vale o
da conversa; se o modelo preferido não estiver ligado, a conversa segue a ordem normal.

## OpenCode

Ele entra de dois jeitos: sozinho, como último recurso quando os outros modelos falham, ou quando você escolhe
**OpenCode** no + da conversa, em Modelo.
