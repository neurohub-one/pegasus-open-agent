import type { Fonte } from './api';

/** Situação da busca pelo sentido (vetores no computador); vazio quando está desligada. */
export function situacaoVetores(f: Fonte): string {
  switch (f.vetores) {
    case 'pronto':
      return 'Busca pelo sentido pronta';
    case 'gerando':
      return f.vetores_total ? `Preparando a busca pelo sentido (${f.vetores_feito || 0} de ${f.vetores_total})` : 'Preparando a busca pelo sentido…';
    case 'esperando':
      return 'Busca pelo sentido na fila';
    case 'falhou':
      return 'A busca pelo sentido falhou (a busca por palavra continua)';
    default:
      return '';
  }
}

/** Porcentagem da leitura completa ("Ler livro"). */
export function porcentagemLeitura(f: Fonte): number {
  if (!f.leitura_total) return 0;
  return Math.min(100, Math.round(((f.leitura_feito || 0) / f.leitura_total) * 100));
}
