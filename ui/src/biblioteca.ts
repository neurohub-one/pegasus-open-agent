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

/** Fase 2: o que a tela diz quando a leitura não está andando (pausada ou falhou); vazio nos outros casos. */
export function situacaoLeitura(f: Fonte): { texto: string; erro: boolean } | null {
  if (f.leitura === 'pausada') {
    const feito = f.leitura_total ? ` (${f.leitura_feito || 0} de ${f.leitura_total} blocos lidos)` : '';
    return { texto: `Leitura pausada${feito}: ${f.leitura_pausa || 'clique em Continuar leitura para seguir de onde parou.'}`, erro: false };
  }
  if (f.leitura === 'falhou' && f.leitura_erro) return { texto: `A leitura falhou: ${f.leitura_erro}`, erro: true };
  return null;
}

/** Rótulo do botão do "Ler livro" conforme o estado. */
export function rotuloLerLivro(f: Fonte): string {
  if (f.leitura === 'pronta') return 'Ler de novo';
  if (f.leitura === 'pausada') return 'Continuar leitura';
  return 'Ler livro';
}
