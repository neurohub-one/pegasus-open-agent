import { describe, expect, it } from 'vitest';
import { funcionaBem, textoDesempenho } from './agentes';

describe('curadoria dos agentes', () => {
  it('resume o desempenho no ciclo de verificação', () => {
    expect(textoDesempenho(null)).toBe('');
    expect(textoDesempenho({ entregas: 3, de_primeira: 1, depois_de_devolver: 1, paradas: 1 })).toBe(
      '3 entregas conferidas: 1 de primeira, 1 depois de devolver, 1 parada',
    );
    expect(textoDesempenho({ entregas: 1, de_primeira: 1, depois_de_devolver: 0, paradas: 0 })).toBe('1 entrega conferida: 1 de primeira');
  });
  it('sugere salvar só quem entrega bem', () => {
    expect(funcionaBem({ entregas: 2, de_primeira: 2, depois_de_devolver: 0, paradas: 0 })).toBe(true);
    expect(funcionaBem({ entregas: 1, de_primeira: 1, depois_de_devolver: 0, paradas: 0 })).toBe(false);
    expect(funcionaBem({ entregas: 4, de_primeira: 3, depois_de_devolver: 0, paradas: 1 })).toBe(false);
  });
});
