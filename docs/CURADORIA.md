# Como o Pegasus controla os modelos fracos

Os modelos gratuitos (Groq: `gpt-oss-120b`, `qwen3`) são rápidos, mas erram mais: inventam fontes, dizem que
fizeram o que não fizeram e se perdem em tarefas longas. O Pegasus não confia neles sozinhos. A regra geral
é: **o modelo propõe, o Python confere**.

## O que já controla a entrega

| Etapa | Onde | O que o Python faz |
| --- | --- | --- |
| Antes de chamar | `roteador.py` | Decide curto ou longo por regra fixa, sem gastar chamada. |
| Contexto | `contexto.py` | Manda só os pedaços que importam, com etiqueta `N#`, e corta o que o modelo não pode receber. |
| Privacidade | `providers/` | O Groq nunca recebe o perfil; com as mãos ligadas, ele nem entra na conversa. |
| Ferramentas | `brain.validar_entrada` | Confere cada chamada contra o esquema; entrada errada volta para o modelo corrigir. |
| Placar | `brain.compute_score` | A nota da ideia é calculada no Python, nunca pelo modelo. |
| Pesquisa | `research/hyper.py` | O auxiliar só planeja, filtra e resume; o Python confere se cada trecho citado existe na página, limita rodadas e monta o relatório. Quem decide é o modelo forte. |
| Assunto sério | `research/papeis.py` | Dinheiro, saúde ou contrato: o modelo forte faz a pesquisa inteira. |
| Conferente | `conferente.py` | Um segundo modelo checa se as afirmações batem com as notas. |
| Curadoria | `curadoria.py` | Checagens finais, abaixo. |

## Novo nesta revisão

1. **Citação sem fonte sai do texto.** `[N9]` ou `[S4]` que não existem nesta mensagem são removidos, para
   ninguém confiar numa fonte inventada (`meta.curadoria.citacoes_removidas` conta quantas).
2. **"Anotei" sem ter anotado vira aviso.** Se a resposta diz que salvou, registrou ou criou nota e nada foi
   gravado, entra um aviso no fim pedindo para repetir o pedido.
3. **"Pesquisei" sem pesquisa vira aviso.** Se a resposta fala de pesquisa na web e nenhuma foi feita, o
   aviso diz que aquilo é memória do modelo e pode estar desatualizado. Junto com o prompt "Sem pesquisa na
   web nesta conversa" (do #62), o modelo também é instruído a não fingir.
4. **Resposta de modelo fraco é conferida por um forte.** Quando quem respondeu foi o Groq e há chave do
   Claude ou do Gemini, o conferente roda mesmo em raciocínio curto (se a resposta usou notas) e usa o
   modelo forte, em vez de o fraco conferir a si mesmo. `CONFERENTE=desligado` continua desligando tudo.
5. **Só com a Groq, um modelo confere o outro.** Sem chave do Claude nem do Gemini, o conferente usa o outro
   modelo da Groq (`GROQ_FALLBACK_MODEL` confere o `GROQ_CHAT_MODEL` e vice-versa), que erra em lugares
   diferentes. Com um modelo só, não confere (o mesmo modelo conferindo a si mesmo não pega quase nada).
6. **Temperatura menor na Groq.** Na Groq, a resposta usa temperatura até 0,3 (0,6 nos modos de ampliar ideias),
   para variar e inventar menos.
7. **O Status sugere a chave grátis do Gemini** quando só a Groq conversa: ela libera as mãos no computador e a
   conferência por modelo forte. No plano grátis o Google pode usar o que é enviado para melhorar os modelos,
   e o Status avisa isso.

## Próximas ideias (não feitas ainda)

- **Prompt enxuto para modelo fraco:** versão curta das regras quando a Groq responde (o prompt tem cerca de
  5 mil caracteres antes do contexto).
- **Refazer uma vez:** quando a curadoria corta citação inventada, pedir nova versão ao mesmo modelo antes de
  mostrar (hoje a resposta já apareceu em streaming, por isso ficou de fora).
- **Avaliar em JSON com esquema:** notas 1 a 10 por saída estruturada no modo Avaliar.

- **Idioma:** detectar resposta em inglês quando a pergunta foi em português e pedir de novo, uma vez.
- **Tamanho:** limitar o tamanho da resposta do modelo fraco no modo Rápido e pedir resumo quando passar.
- **Plano antes de agir com as mãos:** pedir ao modelo uma lista de passos antes de propor comandos, e o
  Python conferir se cada comando cabe na pasta e no passo.
- **Placar de confiança por provedor:** contar quantas vezes a curadoria corrigiu cada modelo e mostrar no
  Status do Pegasus, para saber quando vale trocar de modelo.
