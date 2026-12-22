import { describe, expect, it } from 'vitest';
import { clampSide, isNotePath, SIDE_DEFAULT, SIDE_MIN } from './side';

describe('painel lateral', () => {
  it('mantém a largura entre o mínimo e o espaço da conversa', () => {
    expect(clampSide(100, 1400)).toBe(SIDE_MIN);
    expect(clampSide(500.4, 1400)).toBe(500);
    expect(clampSide(1200, 1400)).toBe(980);
    expect(clampSide(500, 600)).toBe(SIDE_MIN); // tela estreita: o painel vira sobreposição
    expect(clampSide(NaN, 1400)).toBe(SIDE_DEFAULT);
  });

  it('só abre notas do Vault', () => {
    expect(isNotePath('01-Inbox/a.md')).toBe(true);
    expect(isNotePath('MEMORIA.md')).toBe(true);
    expect(isNotePath('https://site.com/a.md')).toBe(false);
    expect(isNotePath('Podcast/roteiro.txt')).toBe(false);
    expect(isNotePath(undefined)).toBe(false);
    expect(isNotePath('fonte:Projetos/Roteiro.md')).toBe(false); // caminho com prefixo: fora do Vault
  });
});
