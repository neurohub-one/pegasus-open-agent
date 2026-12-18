import { describe, expect, it } from 'vitest';
import { chartOptions, isChartBlock, parseChart } from './visual';

const theme = { text: '#fff', muted: '#aaa', border: '#333', font: 'x' };

describe('parseChart', () => {
  it('aceita barras e descarta valores que não são números', () => {
    const r = parseChart('{"tipo":"barras","titulo":"T","eixo_x":["a","b"],"series":[{"nome":"S","dados":[1,"x",2]}]}');
    expect('spec' in r && r.spec.series[0].dados).toEqual([1, 2]);
  });
  it('recusa JSON quebrado, tipo desconhecido e gráfico sem números', () => {
    expect(parseChart('{quebrado')).toHaveProperty('error');
    expect(parseChart('{"tipo":"radar","series":[{"dados":[1]}]}')).toHaveProperty('error');
    expect(parseChart('{"tipo":"linha","series":[{"dados":[]}]}')).toHaveProperty('error');
  });
  it('dispersão usa pares [x, y]', () => {
    const r = parseChart('{"tipo":"dispersao","series":[{"nome":"Ideias","dados":[[7,3],[1],[5,"y"]]}]}');
    expect('spec' in r && r.spec.series[0].dados).toEqual([[7, 3]]);
  });
});

describe('chartOptions', () => {
  it('monta pizza com os rótulos do eixo', () => {
    const r = parseChart('{"tipo":"pizza","eixo_x":["A","B"],"series":[{"nome":"S","dados":[3,4]}]}');
    if (!('spec' in r)) throw new Error('esperava gráfico');
    const o = chartOptions(r.spec, theme) as { series: { data: { name: string }[] }[] };
    expect(o.series[0].data.map((d) => d.name)).toEqual(['A', 'B']);
  });
  it('linha vira série line com o eixo de categorias', () => {
    const r = parseChart('{"tipo":"linha","eixo_x":["jan","fev"],"series":[{"nome":"S","dados":[1,2]}]}');
    if (!('spec' in r)) throw new Error('esperava gráfico');
    const o = chartOptions(r.spec, theme) as { series: { type: string }[]; xAxis: { data: string[] } };
    expect(o.series[0].type).toBe('line');
    expect(o.xAxis.data).toEqual(['jan', 'fev']);
  });
});

describe('isChartBlock', () => {
  const ok = '{"tipo":"barras","eixo_x":["a"],"series":[{"nome":"S","dados":[3]}]}';
  it('aceita ```grafico sempre e ```json / sem linguagem só com gráfico válido', () => {
    expect(isChartBlock('grafico', '{quebrado')).toBe(true);
    expect(isChartBlock('json', ok)).toBe(true);
    expect(isChartBlock(undefined, ok)).toBe(true);
    expect(isChartBlock('json', '{"nome":"config","valor":1}')).toBe(false);
    expect(isChartBlock(undefined, 'texto qualquer\ncom duas linhas')).toBe(false);
    expect(isChartBlock('python', ok)).toBe(false);
  });
});
