import { describe, expect, it } from 'vitest';
import { capituloVazio, deLinhas, deVirgulas, lentes, linhas, percentual, rotuloFonte, virgulas } from './biblioteca';

describe('biblioteca', () => {
  it('converte listas', () => {
    expect(deLinhas('a\n\n b \n')).toEqual(['a', 'b']);
    expect(linhas(['a', 'b'])).toBe('a\nb');
    expect(deVirgulas('habito, rotina ,,')).toEqual(['habito', 'rotina']);
    expect(virgulas(['a', 'b'])).toBe('a, b');
  });
  it('calcula o progresso', () => {
    expect(percentual(0, 0)).toBe(0);
    expect(percentual(1, 3)).toBe(33);
    expect(percentual(5, 3)).toBe(100);
  });
  it('monta rótulos e lentes', () => {
    expect(rotuloFonte({ livro: 'L', autor: 'A', ano: '2018' })).toBe('L (2018), A');
    expect(rotuloFonte({ livro: 'L', autor: '', ano: '' })).toBe('L');
    expect(lentes([{ slug: 'x', livro: 'X' }]).map((l) => l.id)).toEqual(['padrao', 'comparar', 'fonte:x']);
    expect(capituloVazio(3).numero).toBe(3);
  });
});
