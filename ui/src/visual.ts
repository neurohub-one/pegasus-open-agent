// Formato dos gráficos que o modelo escreve em blocos ```grafico (ver VISUAL_INSTRUCTIONS no brain.py).
// O JSON vira opções do ECharts aqui, por código nosso: o modelo nunca passa opções cruas (nem HTML) ao ECharts.

export type ChartKind = 'barras' | 'linha' | 'pizza' | 'dispersao';

export interface ChartSpec {
  tipo: ChartKind;
  titulo: string;
  eixo_x: string[];
  series: { nome: string; dados: (number | [number, number])[] }[];
}

const KINDS: ChartKind[] = ['barras', 'linha', 'pizza', 'dispersao'];
const MAX_SERIES = 12;
const MAX_POINTS = 500;

const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);

/** Valida o JSON do bloco. Devolve o gráfico ou uma mensagem de erro curta. */
export function parseChart(raw: string): { spec: ChartSpec } | { error: string } {
  let data: unknown;
  try {
    data = JSON.parse(raw);
  } catch {
    return { error: 'O gráfico veio com JSON inválido.' };
  }
  if (!data || typeof data !== 'object') return { error: 'O gráfico veio vazio.' };
  const d = data as Record<string, unknown>;
  const tipo = KINDS.includes(d.tipo as ChartKind) ? (d.tipo as ChartKind) : null;
  if (!tipo) return { error: 'Tipo de gráfico desconhecido.' };
  const eixo_x = Array.isArray(d.eixo_x) ? d.eixo_x.slice(0, MAX_POINTS).map((x) => String(x)) : [];
  const series: ChartSpec['series'] = [];
  for (const s of Array.isArray(d.series) ? d.series.slice(0, MAX_SERIES) : []) {
    if (!s || typeof s !== 'object') continue;
    const so = s as Record<string, unknown>;
    const dados: ChartSpec['series'][number]['dados'] = [];
    for (const v of Array.isArray(so.dados) ? so.dados.slice(0, MAX_POINTS) : []) {
      if (tipo === 'dispersao') {
        const x = Array.isArray(v) ? num(v[0]) : null;
        const y = Array.isArray(v) ? num(v[1]) : null;
        if (x !== null && y !== null) dados.push([x, y]);
      } else {
        const n = num(v);
        if (n !== null) dados.push(n);
      }
    }
    if (dados.length) series.push({ nome: String(so.nome ?? `Série ${series.length + 1}`), dados });
  }
  if (!series.length) return { error: 'O gráfico veio sem números.' };
  return { spec: { tipo, titulo: String(d.titulo ?? ''), eixo_x, series } };
}

export const PALETTE = ['#ffffff', '#7aa2f7', '#e0af68', '#9ece6a', '#f7768e', '#bb9af7', '#7dcfff', '#a9b1d6'];

/** Opções do ECharts para o gráfico (cores e fontes vindas do tema). */
export function chartOptions(spec: ChartSpec, theme: { text: string; muted: string; border: string; font: string }) {
  const axisStyle = { axisLine: { lineStyle: { color: theme.border } }, axisLabel: { color: theme.muted }, splitLine: { lineStyle: { color: theme.border } } };
  const base = {
    color: PALETTE,
    backgroundColor: 'transparent',
    textStyle: { color: theme.text, fontFamily: theme.font },
    title: spec.titulo ? { text: spec.titulo, left: 0, textStyle: { color: theme.text, fontSize: 14, fontWeight: 600 } } : undefined,
    tooltip: { trigger: spec.tipo === 'pizza' || spec.tipo === 'dispersao' ? 'item' : 'axis' },
    legend: spec.series.length > 1 || spec.tipo === 'pizza' ? { bottom: 0, textStyle: { color: theme.muted } } : undefined,
    toolbox: { right: 0, feature: { saveAsImage: { title: 'Salvar imagem', backgroundColor: '#0e0f12' } }, iconStyle: { borderColor: theme.muted } },
  };
  if (spec.tipo === 'pizza') {
    const s = spec.series[0];
    return {
      ...base,
      series: [
        {
          type: 'pie',
          name: s.nome,
          radius: ['35%', '65%'],
          label: { color: theme.muted },
          data: s.dados.map((v, i) => ({ name: spec.eixo_x[i] ?? `Item ${i + 1}`, value: v })),
        },
      ],
    };
  }
  const grid = { left: 8, right: 16, top: spec.titulo ? 44 : 24, bottom: base.legend ? 36 : 8, containLabel: true };
  if (spec.tipo === 'dispersao') {
    return {
      ...base,
      grid,
      xAxis: { type: 'value', ...axisStyle },
      yAxis: { type: 'value', ...axisStyle },
      series: spec.series.map((s) => ({ type: 'scatter', name: s.nome, data: s.dados, symbolSize: 12 })),
    };
  }
  return {
    ...base,
    grid,
    xAxis: { type: 'category', data: spec.eixo_x, ...axisStyle, splitLine: { show: false } },
    yAxis: { type: 'value', ...axisStyle },
    series: spec.series.map((s) => ({ type: spec.tipo === 'linha' ? 'line' : 'bar', name: s.nome, data: s.dados, smooth: spec.tipo === 'linha' })),
  };
}

/** Bloco de código que deve virar gráfico: ```grafico sempre; ```json ou sem linguagem só se o JSON
 *  passar em parseChart (tipo válido + séries com números). O modelo às vezes esquece o "grafico". */
export function isChartBlock(lang: string | undefined, src: string): boolean {
  if (lang === 'grafico') return true;
  if (lang && lang !== 'json') return false;
  return 'spec' in parseChart(src);
}
