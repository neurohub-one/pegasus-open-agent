/** Fase 4: card de intenção ("Deseja acionar o agente X?"), a partir de `proposta_agente` (contrato v1 em
 * docs/INTENCAO_E_NAVEGADOR.md).
 *
 * O roteador do backend só PROPÕE. A tela mostra o card e nada é acionado sem o clique da pessoa: nem quando
 * `requer_confirmacao` vem `false` (aí o card só fica mais discreto, mas o clique continua sendo dela). */

import type { Message } from './api';

export type AlvoAgente = 'pesquisador' | 'pastas' | 'navegador';

export interface PropostaAgente {
  versao: 1;
  alvo: AlvoAgente;
  rotulo: string;
  pergunta: string;
  motivo: string;
  disponivel: boolean;
  requer_confirmacao: boolean;
}

const ALVOS: readonly AlvoAgente[] = ['pesquisador', 'pastas', 'navegador'];
const LIMITE_TEXTO = 200;

/** Aceita só o contrato v1 com alvo conhecido; qualquer outra coisa vira `null` (sem card). */
export function propostaValida(x: unknown): PropostaAgente | null {
  if (!x || typeof x !== 'object') return null;
  const p = x as Record<string, unknown>;
  if (p.versao !== 1) return null;
  if (typeof p.alvo !== 'string' || !ALVOS.includes(p.alvo as AlvoAgente)) return null;
  const texto = (v: unknown) => (typeof v === 'string' ? v.trim().slice(0, LIMITE_TEXTO) : '');
  const rotulo = texto(p.rotulo);
  if (!rotulo) return null;
  return {
    versao: 1,
    alvo: p.alvo as AlvoAgente,
    rotulo,
    pergunta: texto(p.pergunta) || `Deseja acionar o agente ${rotulo}?`,
    motivo: texto(p.motivo),
    // Na dúvida, o lado seguro: indisponível e com confirmação.
    disponivel: p.disponivel === true,
    requer_confirmacao: p.requer_confirmacao !== false,
  };
}

/** A proposta guardada na mensagem do assistente (`meta.proposta_agente`). */
export function propostaDaMensagem(m: Message | undefined): PropostaAgente | null {
  if (!m || m.role !== 'assistant') return null;
  return propostaValida(m.meta?.proposta_agente);
}

/** `true`: card com destaque e clique explícito. `false`: só uma indicação discreta (o clique continua manual). */
export function exigeClique(p: PropostaAgente): boolean {
  return p.requer_confirmacao;
}

/** O que "Confirmar e acionar" faz para cada alvo (a tela chama a rota que já existe). */
export type AcaoDoAlvo = 'refazer_com_pesquisa' | 'escolher_pasta' | 'nenhuma';

export function acaoDoAlvo(p: PropostaAgente): AcaoDoAlvo {
  if (!p.disponivel) return 'nenhuma';
  if (p.alvo === 'pesquisador') return 'refazer_com_pesquisa';
  if (p.alvo === 'pastas') return 'escolher_pasta';
  return 'nenhuma';
}

/** Texto curto do estado de disponibilidade, para o card. */
export function textoDisponivel(p: PropostaAgente): string {
  return p.disponivel ? 'Disponível' : 'Ainda não disponível';
}

/** "Ignorar" vale para a conversa inteira e aquele alvo (guardado no navegador). */
export const CHAVE_IGNORADAS = 'pegasus.intencao.ignoradas';

type Guardado = Pick<Storage, 'getItem' | 'setItem'>;

function chave(chatId: string | null | undefined, alvo: AlvoAgente): string {
  return `${chatId || 'nova'}:${alvo}`;
}

function lerIgnoradas(s: Guardado | undefined): string[] {
  try {
    const v = JSON.parse(s?.getItem(CHAVE_IGNORADAS) || '[]');
    return Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : [];
  } catch {
    return [];
  }
}

export function foiIgnorada(chatId: string | null | undefined, alvo: AlvoAgente, s?: Guardado): boolean {
  return lerIgnoradas(s).includes(chave(chatId, alvo));
}

/** Marca como ignorada. Guarda no máximo 200 entradas (as mais novas). */
export function ignorar(chatId: string | null | undefined, alvo: AlvoAgente, s?: Guardado): void {
  const k = chave(chatId, alvo);
  const lista = lerIgnoradas(s).filter((x) => x !== k);
  lista.push(k);
  try {
    s?.setItem(CHAVE_IGNORADAS, JSON.stringify(lista.slice(-200)));
  } catch {
    // sem localStorage: vale só até fechar a janela
  }
}

/** A pergunta do usuário que gerou a resposta com a proposta (a mensagem que "Acionar" refaz). */
export function perguntaOriginal(mensagens: Message[], respostaId: string): string {
  const i = mensagens.findIndex((m) => m.id === respostaId);
  if (i <= 0) return '';
  for (let j = i - 1; j >= 0; j--) if (mensagens[j].role === 'user') return mensagens[j].content;
  return '';
}

/** Qual mensagem mostra o card: só a última resposta do assistente, já terminada e não tratada. */
export function propostaVisivel(
  mensagens: Message[],
  opts: { chatId: string | null | undefined; ocupado: boolean; tratadas: ReadonlySet<string>; guardado?: Guardado },
): { msgId: string; proposta: PropostaAgente } | null {
  if (opts.ocupado || !mensagens.length) return null;
  const ultima = mensagens[mensagens.length - 1];
  const p = propostaDaMensagem(ultima);
  if (!p || opts.tratadas.has(ultima.id)) return null;
  if (foiIgnorada(opts.chatId, p.alvo, opts.guardado)) return null;
  return { msgId: ultima.id, proposta: p };
}
