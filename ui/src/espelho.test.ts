import { describe, expect, it } from 'vitest';
import { barras, espelhoDaMensagem, leituraFrente, passos, quando, valorFrente } from './espelho';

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

  it('termômetro em palavras', () => {
    const base = { id: 'estado_emocional', nome: 'Estado emocional', medida: '', unidade: '%' };
    expect(valorFrente(null, '%')).toBe('—');
    expect(leituraFrente({ ...base, semana: 60, normal: 20, fora_do_padrao: true, direcao: 'acima' }))
      .toBe('acima do seu normal (60% contra 20%)');
    expect(leituraFrente({ ...base, semana: 20, normal: 25, fora_do_padrao: false, direcao: null })).toBe('no seu normal');
    expect(leituraFrente({ ...base, semana: 20, normal: null, fora_do_padrao: false, direcao: null })).toBe('sem normal ainda');
    expect(leituraFrente({ ...base, id: 'temas', semana: 2, normal: null, fora_do_padrao: true, direcao: null }))
      .toBe('temas novos nesta semana');
  });

  it('comentário do espelho só quando bem formado', () => {
    expect(espelhoDaMensagem({ espelho: { rotulo: 'Pelo seu padrão', texto: 'Você fala disso à noite.' } }))
      .toEqual({ rotulo: 'Pelo seu padrão', texto: 'Você fala disso à noite.' });
    expect(espelhoDaMensagem({ espelho: { texto: 'x' } })?.rotulo).toBe('Pelo seu padrão');
    expect(espelhoDaMensagem({ espelho: { texto: '  ' } })).toBeNull();
    expect(espelhoDaMensagem({})).toBeNull();
    expect(espelhoDaMensagem(undefined)).toBeNull();
  });
});
