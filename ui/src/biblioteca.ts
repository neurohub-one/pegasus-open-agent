// Fase 5: funções puras da tela da Biblioteca (testadas em biblioteca.test.ts).
import type { CapituloFonte, FonteResumo } from './api';

export const TIPOS: Record<string, string> = {
  livro: 'Livro',
  artigo: 'Artigo',
  link: 'Link',
  anotacoes: 'Anotações de leitura',
  'reflexao-propria': 'Reflexão própria',
};
export const BASES: Record<string, string> = {
  cientifica: 'Científica (pesquisa revisada)',
  mista: 'Mista',
  opiniao: 'Opinião do autor',
  propria: 'Própria (só reflexão sua)',
};
export const SITUACOES: Record<string, string> = { aprovada: 'Aprovada', rebaixada: 'Rebaixada', retirada: 'Retirada' };
export const POSICOES: Record<string, string> = { alinhada: 'Alinhada ao padrão', amplia: 'Amplia o padrão', diverge: 'Diverge do padrão' };

/** Uma linha por item (listas das fichas) <-> texto da caixa. */
export const linhas = (itens: string[]) => (itens || []).join('\n');
export const deLinhas = (texto: string) =>
  texto.split('\n').map((l) => l.trim()).filter(Boolean);

/** Lista separada por vírgula (conceitos, palavras-chave) <-> texto. */
export const virgulas = (itens: string[]) => (itens || []).join(', ');
export const deVirgulas = (texto: string) =>
  texto.split(',').map((l) => l.trim()).filter(Boolean);

export function percentual(feito: number, total: number): number {
  if (!total) return 0;
  return Math.max(0, Math.min(100, Math.round((100 * feito) / total)));
}

export function capituloVazio(numero: number): CapituloFonte {
  return {
    numero, titulo: '', descricao: '', paginas: '', conceitos: [], palavras_chave: [],
    ideias: [], sinais: [], perguntas: [], limites: [], definicoes: [],
  };
}

/** Rótulo curto de uma fonte: "Livro (2018), Autor". */
export function rotuloFonte(f: Pick<FonteResumo, 'livro' | 'autor' | 'ano'>): string {
  return f.livro + (f.ano ? ` (${f.ano})` : '') + (f.autor ? `, ${f.autor}` : '');
}

/** Lentes possíveis para um conceito: padrão, comparar e uma por fonte. */
export function lentes(fontes: { slug: string; livro: string }[]): { id: string; label: string }[] {
  return [
    { id: 'padrao', label: 'Padrão' },
    { id: 'comparar', label: 'Comparar autores' },
    ...fontes.map((f) => ({ id: `fonte:${f.slug}`, label: `Só ${f.livro}` })),
  ];
}
