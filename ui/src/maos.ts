// Fase 4: textos e regras da tela para os pedidos da IA (mãos no computador).
import type { Action, Aprovacao, AprovacaoStatus, AprovacaoTipo } from './api';

export const TIPO_LABEL: Record<AprovacaoTipo, string> = {
  escrever_arquivo: 'Pedido para gravar um arquivo',
  editar_arquivo: 'Pedido para editar um arquivo',
  mover_arquivo: 'Pedido para mover um arquivo',
  rodar_comando: 'Pedido para rodar um comando',
};

export const STATUS_LABEL: Record<AprovacaoStatus, string> = {
  pendente: 'Esperando sua aprovação',
  executando: 'Rodando…',
  executado: 'Feito',
  falhou: 'Falhou',
  recusado: 'Recusado',
  expirado: 'Expirou sem resposta',
};

export const ESTADO_FINAL: AprovacaoStatus[] = ['executado', 'falhou', 'recusado', 'expirado'];

export type AcaoAprovacao = Action & { type: 'aprovacao'; id: string; tipo: AprovacaoTipo; resumo: string };

export const isAprovacao = (a: Action): a is AcaoAprovacao =>
  a.type === 'aprovacao' && typeof a.id === 'string' && /^apr_[a-f0-9]{12}$/.test(a.id);

/** Ação de leitura (listou, leu, buscou): vira chip simples, como as gravações no Vault. */
export const isLeitura = (a: Action) => a.type === 'maos_leitura';

/** Frase curta para o rodapé do card depois da decisão. */
export function resumoResultado(a: Aprovacao): string {
  const r = a.resultado;
  if (a.status === 'pendente' || a.status === 'executando') return STATUS_LABEL[a.status];
  if (!r) return STATUS_LABEL[a.status];
  if (a.tipo === 'rodar_comando' && a.status !== 'recusado') {
    if (r.estourou_tempo) return r.mensagem || 'Passou do tempo e foi interrompido.';
    const seg = r.duracao_ms != null ? ` em ${(r.duracao_ms / 1000).toFixed(1)} s` : '';
    return `Código de saída ${r.codigo_saida ?? '?'}${seg}.`;
  }
  return r.mensagem || STATUS_LABEL[a.status];
}

/** Mensagem que o botão "Continuar" manda, para a IA ler o resultado e seguir. */
export function textoContinuar(itens: Aprovacao[]): string {
  const feitos = itens.filter((a) => a.status === 'executado').length;
  const outros = itens.length - feitos;
  if (!itens.length) return 'Pode continuar.';
  if (!outros) return feitos === 1 ? 'Aprovei o pedido. Veja o resultado e continue.' : 'Aprovei os pedidos. Veja os resultados e continue.';
  return 'Decidi os pedidos (veja quais rodaram e quais não). Continue a partir dos resultados.';
}
