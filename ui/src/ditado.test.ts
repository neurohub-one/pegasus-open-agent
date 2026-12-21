import { describe, expect, it } from 'vitest';
import { juntarDitado } from './ditado';

describe('ditado ao vivo', () => {
  it('começa com maiúscula quando o campo está vazio', () => {
    expect(juntarDitado('', 'quero abrir', 'uma padaria')).toBe('Quero abrir uma padaria');
  });
  it('continua o que já estava escrito', () => {
    expect(juntarDitado('Ideia: ', 'vender pão', '')).toBe('Ideia: vender pão');
  });
  it('sem fala, o campo fica igual', () => {
    expect(juntarDitado('oi', '', '  ')).toBe('oi');
  });
});
