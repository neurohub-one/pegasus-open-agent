import { describe, expect, it } from 'vitest';
import { limparEndereco, problemaSenha } from './celular';

describe('senha do celular', () => {
  it('pede tamanho mínimo e as duas iguais', () => {
    expect(problemaSenha('curta', 'curta')).toMatch(/pelo menos 8/);
    expect(problemaSenha('cavalo-alado', 'cavalo-alad0')).toMatch(/não são iguais/);
    expect(problemaSenha('cavalo-alado', 'cavalo-alado')).toBe('');
  });
  it('limpa o endereço', () => {
    expect(limparEndereco(' https://Meu-PC.tail1234.ts.net/ ')).toBe('meu-pc.tail1234.ts.net');
  });
});
