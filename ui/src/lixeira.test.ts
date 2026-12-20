import { describe, expect, it } from 'vitest';
import { resumoGuardada, someEm } from './lixeira';

const DIA = 24 * 3600 * 1000;

describe('lixeira', () => {
  it('conta os dias até sumir', () => {
    expect(someEm(1000, 2000)).toBe('some hoje');
    expect(someEm(DIA, 0)).toBe('some amanhã');
    expect(someEm(30 * DIA, 0)).toBe('some em 30 dias');
    expect(someEm(29 * DIA + 1, 0)).toBe('some em 30 dias');
  });
  it('resume o que foi guardado', () => {
    expect(resumoGuardada({ nota: '07-Conversas/pegasus/a.md', ideias_na_inbox: 0, pedidos_recusados: 0 })).toBe(
      'Conversa guardada em 07-Conversas/pegasus/a.md e movida para a lixeira (volta em até 30 dias).',
    );
    const t = resumoGuardada({ nota: 'x.md', ideias_na_inbox: 2, pedidos_recusados: 1 });
    expect(t).toContain('2 ideia(s) foram para a Inbox.');
    expect(t).toContain('1 pedido(s) de aprovação pendente(s) foram recusados.');
  });
});
