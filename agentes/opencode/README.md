# Agentes do OpenCode (modelos versionados)

Os agentes que o Pegasus manda trabalhar no OpenCode são arquivos `.md` na pasta de agentes do OpenCode
(`OPENCODE_AGENTS_DIR`, no Windows normalmente `%USERPROFILE%\.config\opencode\agents`). Até a Fase 2 eles
existiam só no PC: se o PC sumisse, as instruções, o modelo e as permissões de cada agente iam junto.

Esta pasta guarda a **versão de referência** desses arquivos no repositório, sem nada pessoal.

## Os 6 agentes fixos

| Arquivo | Papel (ficha do Pegasus) | O que faz |
|---|---|---|
| `gerente.md` | decide (modelo forte) | Orquestra a entrega do SPEC e distribui o trabalho |
| `estrategista.md` | decide (modelo forte) | Estratégia e planejamento |
| `copy.md` | executa | Textos, persuasão e roteiros de vídeo |
| `pesquisador.md` | busca (modelo barato) | Busca fatos com fonte; não decide |
| `dev.md` | executa | Desenvolvimento |
| `revisor.md` | revisa (modelo forte) | Revisão e qualidade |

**Vídeo fundido ao Copy (Fase 2).** O agente `video` só escrevia roteiro (texto) e não tinha nenhuma ferramenta
de mídia, então repetia o `copy`. Ele saiu da lista do Pegasus; um pedido antigo com `video` vai para o `copy`.
Antes de apagar o `video.md` do PC, copie para o `copy.md` as instruções de roteiro que valem a pena (formato
de roteiro, duração, chamada para ação). O Pegasus não apaga nenhum arquivo do OpenCode.

## Como trazer os arquivos do PC para cá

Os arquivos reais **ainda não estão aqui**: só o modelo (`_modelo.md`). O jeito mais rápido (Fase 3), no seu PC,
na pasta do app:

```powershell
python scripts/trazer_agentes_opencode.py --fundir-video            # só mostra o que faria
python scripts/trazer_agentes_opencode.py --fundir-video --gravar   # grava os 6 .md aqui, já limpos
```

O passo a passo completo, com a revisão manual, a conferência de segredos, os testes e a limpeza opcional do
Notion, está em [docs/GUIA.md](../../docs/GUIA.md), seção "Trazer os 6 agentes do OpenCode para o repositório".

O script lê a pasta de agentes do OpenCode (`OPENCODE_AGENTS_DIR`), troca chaves por `<CHAVE_REMOVIDA>` e caminhos
do PC por `<PASTA_DO_USUARIO>`, confere com `scripts/check_secrets.py` (arquivo com algo suspeito não é gravado) e,
com `--fundir-video`, junta as instruções do `video.md` no fim do `copy.md`, numa seção própria (uma vez só). Ele
não apaga nem muda nada na pasta do OpenCode: o `copy.md` fundido fica só aqui; copie de volta para o OpenCode e,
depois de conferir, apague o `video.md` de lá. Leia o `copy.md` fundido e corte o que repetir.

Se preferir fazer à mão:

1. Copie `gerente.md`, `estrategista.md`, `copy.md`, `pesquisador.md`, `dev.md` e `revisor.md` da pasta de
   agentes do OpenCode para esta pasta.
2. Antes do commit, tire de cada um:
   - chaves de API, tokens e senhas (qualquer coisa como `sk-...`, `gsk_...`, `nvapi-...`);
   - caminhos do seu PC (`C:\Users\<nome>\...`, `/home/<nome>/...`): troque por `<PASTA_DE_TRABALHO>` ou
     deixe o OpenCode usar a pasta em que roda;
   - nomes de clientes, e-mails e qualquer dado pessoal.
3. Faça o commit numa branch e abra PR para a `main` (o gancho `pre-commit` e o CI rodam
   `scripts/check_secrets.py` e barram chave e caminho pessoal, mas confira à mão também).
4. Ajuste pessoal (um modelo pago só seu, um tom de escrita) vai para a sua branch (`lucas` ou `marcos`), não
   para a `main` (veja `BRANCHES.md`).

Para usar uma versão daqui no PC, copie o arquivo de volta para a pasta de agentes do OpenCode. O Pegasus lê
sempre a pasta do OpenCode, nunca esta.

## O que o Pegasus lê de cada arquivo

`agentes.ler_arquivo_agente` lê o frontmatter e o corpo (veja `_modelo.md`):

- `model`: o modelo (a ficha compara com o papel e avisa quando não bate);
- `description`: a descrição curta;
- `tools:` e `permission:`: blocos com uma linha por ferramenta (`write: false`, `edit: deny`...);
- o corpo: as instruções (a ficha mostra os primeiros 1.500 caracteres, com chaves mascaradas).

Especialistas salvos que o Pegasus exporta levam `criado_pelo: pegasus` no frontmatter e não entram aqui.
