# Dados locais e backup

## Onde ficam os dados (`PEGASUS_DATA_DIR`)

O Pegasus guarda o banco de conversas (`pegasus.db`), os logs e os backups numa pasta de dados
**fora do OneDrive**. O OneDrive trava o SQLite enquanto sincroniza, o que causa erros de
`database is locked` e pode corromper o banco.

| Sistema | Padrão |
|---|---|
| Windows | `%LOCALAPPDATA%\Pegasus` |
| Linux / macOS | `$XDG_DATA_HOME/pegasus` (ou `~/.local/share/pegasus`) |

A pasta é escolhida nesta ordem:

1. Variável de ambiente `PEGASUS_DATA_DIR` (usada pelos testes e por quem quiser forçar uma pasta).
2. Linha `PEGASUS_DATA_DIR=...` no `.env` (aceita `%LOCALAPPDATA%`, `~` e outras variáveis).
3. O padrão da tabela acima.

Se a pasta configurada estiver no OneDrive, Dropbox, Google Drive ou iCloud, o Pegasus registra um
aviso no log. O caminho em uso aparece em `GET /api/config` (`data_dir`) e na primeira linha do log.

### Migração da pasta antiga

Versões anteriores gravavam em `app\data\`. Na primeira vez que o servidor sobe com a nova versão,
se `app\data\pegasus.db` existir e ainda não houver banco na pasta nova, ele é **copiado** (com a
API de backup do SQLite, cópia consistente). A pasta antiga **não é apagada**: ela recebe um
`LEIA-ME-DADOS-MOVIDOS.txt` e pode ser removida à mão depois de conferir que as conversas aparecem.

A migração não roda quando `PEGASUS_DATA_DIR` vem de variável de ambiente, para os testes nunca
copiarem dados reais.

## Lixeira (conversas e notas)

- **Conversas** apagadas ficam no `pegasus.db` por 30 dias (tela Lixeira) e podem voltar.
- **Notas do Vault** apagadas vão para a pasta `.lixeira` dentro do Vault (o Obsidian não mostra pastas que
  começam com ponto) e também ficam 30 dias. Na tela Lixeira dá para restaurar (volta para o mesmo lugar; se já
  houver outra nota com o mesmo nome, volta como "(restaurada)") ou apagar de vez. Apagar de vez só funciona no PC,
  não pelo celular.
- Aplicar a alteração proposta numa nota (o diff) confere de novo, no servidor, se a nota mudou desde a proposta.
- Uma mensagem que falhou fica guardada no navegador até dar certo: recarregar a página não a perde.

## Backup e restauração

Script 100% stdlib: `scripts/backup_pegasus.py`.

```
python scripts\backup_pegasus.py backup                 # gera PEGASUS_DATA_DIR\backups\pegasus-backup-AAAAMMDD-HHMMSS.zip
python scripts\backup_pegasus.py backup --destino E:\Backups --manter 20
python scripts\backup_pegasus.py backup --sem-env       # sem o .env (sem chaves de API)
python scripts\backup_pegasus.py listar
python scripts\backup_pegasus.py restaurar E:\Backups\pegasus-backup-20261214-090000.zip
```

**O que entra:** tudo que está em `PEGASUS_DATA_DIR` (banco de conversas e, nas próximas fases, perfil,
biblioteca e outros dados locais), exceto logs e a pasta `backups\`, mais o `.env` (configurações).
Bancos SQLite são copiados de forma consistente mesmo com o Pegasus aberto.

**O que não entra:** as notas do Obsidian (Vault). Elas já ficam no OneDrive.

**Rotação:** por padrão ficam os 10 backups mais recentes da pasta de destino (`--manter 0` guarda todos).
Só são apagados arquivos `pegasus-backup-*.zip`.

**Restaurar:** exige o Pegasus fechado. Antes de sobrescrever, o script faz um backup do estado atual
em `PEGASUS_DATA_DIR\backups\`, então dá para desfazer. Ele só aceita arquivos gerados por ele
(com `manifest.json`) e recusa caminhos suspeitos dentro do zip.

### Cuidado com as chaves

O `.env` tem as chaves de API. Um backup com `.env` deve ficar só em lugar seu: disco local ou HD
externo. Se o destino estiver numa pasta sincronizada, o script avisa. Nunca coloque um backup no
repositório (o `.gitignore` já ignora `pegasus-backup-*.zip` e `backups/`).

### Sugestão de rotina

Agendar no Agendador de Tarefas do Windows, uma vez por dia:

```
pythonw.exe <pasta do app>\scripts\backup_pegasus.py backup --destino <pasta de backup> --manter 30
```

E, de vez em quando, copiar a pasta de backup para um HD externo.
