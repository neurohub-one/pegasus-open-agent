import { describe, expect, it } from 'vitest';
import { barras, passos, quando } from './espelho';

describe('diário do espelho (Fase 7)', () => {
  it('barras relativas ao maior valor', () => {
    expect(barras({ manhã: 2, tarde: 4, noite: 0 })).toEqual([
      { nome: 'manhã', vezes: 2, pct: 50 },
      { nome: 'tarde', vezes: 4, pct: 100 },
      { nome: 'noite', vezes: 0, pct: 0 },
    ]);
    expect(barras({ a: 0 })).toEqual([{ nome: 'a', vezes: 0, pct: 0 }]);
  });

  it('quando foi anotado, sem minutos', () => {
    expect(quando({ data: '2026-12-20', hora: 15, dia_semana: 6 })).toBe('dom, 20/12 às 15h');
  });

  it('passos em palavras', () => {
    expect(passos({ comecou: 1, avancou: 0 })).toBe('começou 1 ideia');
    expect(passos({ comecou: 2, avancou: 1 })).toBe('começou 2 ideias · fez 1 ideia andar');
    expect(passos({ comecou: 0, avancou: 0 })).toBe('');
  });
});
