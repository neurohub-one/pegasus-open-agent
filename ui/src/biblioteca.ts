// Fase 5: funções puras da tela da Biblioteca (testadas em biblioteca.test.ts).
import type { CapituloFonte, FonteResumo, LigacaoGrafo, NoGrafo } from './api';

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

export const COR_NO: Record<NoGrafo['tipo'], string> = {
  conceito: '#7c9cff',
  fonte: '#f2b84b',
  reflexao: '#c58cf2',
  nota: '#5fc49a',
};
export const ROTULO_NO: Record<NoGrafo['tipo'], string> = {
  conceito: 'Conceito',
  fonte: 'Livro ou texto',
  reflexao: 'Reflexão própria',
  nota: 'Nota ou conversa',
};

/** Opções do ECharts (grafo de força) para o mapa de conceitos. Conflito em vermelho; divergência tracejada. */
export function opcoesGrafo(nos: NoGrafo[], ligacoes: LigacaoGrafo[], texto = '#ddd') {
  const tipos = Object.keys(COR_NO) as NoGrafo['tipo'][];
  return {
    tooltip: {},
    legend: [{ data: tipos.map((t) => ROTULO_NO[t]), textStyle: { color: texto } }],
    series: [
      {
        type: 'graph',
        layout: 'force',
        roam: true,
        draggable: true,
        force: { repulsion: 220, edgeLength: [60, 140] },
        categories: tipos.map((t) => ({ name: ROTULO_NO[t], itemStyle: { color: COR_NO[t] } })),
        label: { show: true, color: texto, fontSize: 11 },
        data: nos.map((n) => ({
          id: n.id,
          name: n.rotulo,
          category: tipos.indexOf(n.tipo),
          symbolSize: n.tipo === 'conceito' ? 18 + Math.min(4 * (n.peso || 0), 24) : n.tipo === 'nota' ? 10 : 16 + 4 * (n.peso || 0),
          itemStyle: n.conflito ? { borderColor: '#ff5a5a', borderWidth: 3 } : undefined,
        })),
        links: ligacoes.map((l) => ({
          source: l.de,
          target: l.para,
          lineStyle: {
            type: l.posicao === 'diverge' ? 'dashed' : 'solid',
            color: l.posicao === 'diverge' ? '#ff5a5a' : undefined,
            width: l.tipo === 'junto' ? Math.min(1 + (l.peso || 1), 4) : 1,
            opacity: l.tipo === 'cita' ? 0.4 : 0.7,
          },
        })),
      },
    ],
  };
}
