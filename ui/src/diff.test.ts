import { describe, expect, it } from 'vitest';
import { collapse, diffLines } from './diff';

describe('diffLines', () => {
  it('marca linhas removidas e adicionadas', () => {
    expect(diffLines('a\nb\nc', 'a\nB\nc')).toEqual([
      { op: ' ', text: 'a' },
      { op: '-', text: 'b' },
      { op: '+', text: 'B' },
      { op: ' ', text: 'c' },
    ]);
  });
  it('trata CRLF igual a LF', () => {
    expect(diffLines('x\r\ny', 'x\ny').every((l) => l.op === ' ')).toBe(true);
  });
});

describe('collapse', () => {
  it('esconde linhas iguais longe da mudança', () => {
    const old = ['1', '2', '3', '4', '5', '6', '7'].join('\n');
    const rows = collapse(diffLines(old, old.replace('6', 'seis')), 1);
    expect(rows[0]).toEqual({ op: 'skip', count: 4 });
    expect(rows.filter((r) => r.op !== 'skip').map((r) => ('text' in r ? r.text : ''))).toEqual(['5', '6', 'seis', '7']);
  });
});
