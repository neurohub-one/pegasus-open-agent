# 🪽 Pegasus

Secretária pessoal local (Windows) de brainstorm, memória no Obsidian e decisões.
Python 3.11 stdlib + HTML/CSS/JS vanilla. Zero `pip install`.

## Instalação (1 vez)
1. Extraia esta pasta em `C:\Users\SEU_USUARIO\OneDrive\Documentos\Pegasus\app\`.
2. Ative os hooks de segurança: `git config core.hooksPath .githooks` (bloqueiam commit com chave ou `.env`).
3. Copie `.env.example` para `.env` (ou apenas abra o app: ele cria o `.env` sozinho) e confira os caminhos.
4. Crie o atalho da Área de Trabalho:
   `powershell -ExecutionPolicy Bypass -File scripts\install_shortcuts.ps1`
5. Abra o **Pegasus** pelo atalho e cole sua chave Groq em ⚙️ Configurações.

## Uso diário
- Atalho `Pegasus.lnk` → sobe o backend invisível (se ainda não estiver rodando) e abre a janela do app.
- "Iniciar com o Windows" em ⚙️ Configurações cria/remove o atalho em `shell:startup` (sobe só o backend).
- Diagnóstico: `pegasus.log` e `launcher.log` na pasta de dados (sem segredos).
- Backup: `python scripts\backup_pegasus.py backup` (detalhes em [docs/DADOS_E_BACKUP.md](docs/DADOS_E_BACKUP.md)).

## Onde ficam os dados
O banco de conversas e os logs ficam em `PEGASUS_DATA_DIR`, por padrão `%LOCALAPPDATA%\Pegasus`,
fora do OneDrive (o OneDrive trava o SQLite ao sincronizar). Na primeira vez, o Pegasus copia o banco
antigo de `app\data\` para lá, sem apagar o original. Veja [docs/DADOS_E_BACKUP.md](docs/DADOS_E_BACKUP.md).
- Rodar manualmente com console: `python server.py` → http://127.0.0.1:4790

## Testes
`python -m unittest discover -s tests -v` (Groq simulada; não precisa de chave).
Com [uv](https://docs.astral.sh/uv/), opcional: `uv run --group dev pytest` (instala o pytest só no ambiente de desenvolvimento; o app continua sem dependências).
Varredura de segredos: `python scripts/check_secrets.py --all`.

Especificação completa em `docs/`. O que pode ir para as APIs de IA e o que nunca sai do computador: [docs/PRIVACIDADE.md](docs/PRIVACIDADE.md).

## Branches
`main` é a versão compartilhada; `lucas` e `marcos` são as versões personalizadas. Veja [BRANCHES.md](BRANCHES.md).
Credenciais ficam só no `.env` local de cada pessoa, nunca em branch nenhuma.
