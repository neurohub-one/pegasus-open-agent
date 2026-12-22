# 🪽 Pegasus

Secretária pessoal local (Windows) de brainstorm, memória no Obsidian e decisões.
Python 3.11 + FastAPI/Uvicorn (versões travadas no `uv.lock`) + HTML/CSS/JS vanilla.

**Como usar no dia a dia:** [docs/GUIA.md](docs/GUIA.md) (caminho de um pedido, modos, qual modelo entra
quando, e o que é diferencial do Pegasus em relação ao Claude).

**Auditoria de 20/12/2026:** [docs/AUDITORIA.md](docs/AUDITORIA.md) (riscos por gravidade e a ordem dos próximos PRs).

## Instalação (1 vez)
1. Extraia esta pasta em `C:\Users\SEU_USUARIO\OneDrive\Documentos\Pegasus\app\`.
   Instale o [uv](https://docs.astral.sh/uv/) e rode `uv sync` dentro dela (cria a `.venv` com as dependências; repita depois de cada atualização).
2. Ative os hooks de segurança: `git config core.hooksPath .githooks` (bloqueiam commit com chave ou `.env`).
3. Copie `.env.example` para `.env` (ou apenas abra o app: ele cria o `.env` sozinho) e confira os caminhos.
4. Crie o atalho da Área de Trabalho:
   `powershell -ExecutionPolicy Bypass -File scripts\install_shortcuts.ps1`
5. Abra o **Pegasus** pelo atalho e cole suas chaves em ⚙️ Configurações: Claude e/ou Gemini (modelos fortes,
   que conversam com o Vault) e Groq (voz e reserva). Todas opcionais; sem modelo forte, o Groq conversa.

## Uso diário
- Atalho `Pegasus.lnk` → sobe o backend invisível (se ainda não estiver rodando) e abre a janela do app.
- "Iniciar com o Windows" em ⚙️ Configurações cria/remove o atalho em `shell:startup` (sobe só o backend).
- Diagnóstico: `pegasus.log` e `launcher.log` na pasta de dados (sem segredos).
- Backup: `python scripts\backup_pegasus.py backup` (detalhes em [docs/DADOS_E_BACKUP.md](docs/DADOS_E_BACKUP.md)).

## Busca nas notas
O Pegasus mantém um índice das notas para achar as relevantes pelo significado, não só pela palavra.
Na primeira vez ele baixa o modelo de embeddings (~220 MB) para a pasta de dados; depois tudo roda offline.
Enquanto o modelo baixa ou o índice está sendo montado, o chat responde normalmente usando a busca por palavra-chave.
Sem o modelo, ele usa a busca por palavra-chave. Para desligar: `BUSCA_SEMANTICA=false` no `.env`.
As respostas citam as notas usadas com etiquetas como [N1], e a mensagem mostra a lista de fontes.

## Custos da IA
O Pegasus soma o gasto de cada resposta (tokens × preço, conta feita pelo Python) e mostra o total do mês
em Configurações. Ao chegar no limite (`LIMITE_MENSAL_USD`, padrão US$ 10), ele para de usar os provedores
pagos até o mês virar. O Gemini só entra nessa conta se você preencher `GEMINI_PRECO_ENTRADA_USD` e
`GEMINI_PRECO_SAIDA_USD`; com preço 0 (padrão, cota gratuita) ele não é somado nem bloqueado. O botão "Pensar mais" pede raciocínio longo para uma mensagem; perguntas de decisão e o
modo Avaliar já usam raciocínio longo sozinhos.

## Mãos no computador
Em ⚙️ Configurações > Mãos no computador, liste as pastas que a IA pode ver. Dentro delas ela lê e busca
livremente; criar, editar, mover arquivos e rodar comandos sempre aparecem num card para você aprovar, um por um.
Comandos perigosos são bloqueados. SPECs do OpenCode passam por conferência automática dos critérios de aceite.
Detalhes em [docs/MAOS.md](docs/MAOS.md).

## Onde ficam os dados
O banco de conversas e os logs ficam em `PEGASUS_DATA_DIR`, por padrão `%LOCALAPPDATA%\Pegasus`,
fora do OneDrive (o OneDrive trava o SQLite ao sincronizar). Na primeira vez, o Pegasus copia o banco
antigo de `app\data\` para lá, sem apagar o original. Veja [docs/DADOS_E_BACKUP.md](docs/DADOS_E_BACKUP.md).
- Rodar manualmente com console: `uv run python server.py` → http://127.0.0.1:4790 (o atalho já usa a `.venv`).

## Testes
`uv run python -m unittest discover -s tests -v` (Groq simulada; não precisa de chave).
Ou `uv run pytest` (o pytest vem no grupo de desenvolvimento, instalado pelo `uv sync`).
Varredura de segredos: `python scripts/check_secrets.py --all`.
Os testes não enxergam o OpenCode instalado no PC (`PEGASUS_OPENCODE_PROCURAR=0`, posto por cada teste): passam
igual com ou sem ele. O Pegasus em uso continua achando o OpenCode sozinho.

Especificação completa em `docs/`. O que pode ir para as APIs de IA e o que nunca sai do computador: [docs/PRIVACIDADE.md](docs/PRIVACIDADE.md).

## Branches
`main` é a versão compartilhada; `lucas` e `marcos` são as versões personalizadas. Veja [BRANCHES.md](BRANCHES.md).
Credenciais ficam só no `.env` local de cada pessoa, nunca em branch nenhuma.
