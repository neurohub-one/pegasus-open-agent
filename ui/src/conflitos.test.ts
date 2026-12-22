import { describe, expect, it } from 'vitest';
import { conflitosValidos, detalheConflito, nomeNota, resumoConflitos } from './conflitos';

const UM = { original: '07-Conversas/pegasus/padaria.md', copia: '07-Conversas/pegasus/padaria (versão do Pegasus).md' };

describe('conflitos do cofre', () => {
  it('aceita só caminhos de nota do Vault', () => {
    expect(conflitosValidos([UM])).toHaveLength(1);
    expect(conflitosValidos([{ original: 'x.md' }])).toEqual([]);
    expect(conflitosValidos([{ original: '../fora.md', copia: 'a.md' }])).toEqual([]);
    expect(conflitosValidos([{ original: 'https://a/b.md', copia: 'a.md' }])).toEqual([]);
    expect(conflitosValidos(null)).toEqual([]);
  });
  it('resume para a barra', () => {
    expect(resumoConflitos([])).toBe('');
    expect(resumoConflitos([UM])).toContain('"padaria" foi editada no Obsidian');
    expect(resumoConflitos([UM, { ...UM, original: 'b.md' }])).toBe(
      '2 notas geradas pelo Pegasus foram editadas no Obsidian. As versões novas ficaram em cópias.',
    );
  });
  it('mostra nome e detalhe', () => {
    expect(nomeNota(UM.copia)).toBe('padaria (versão do Pegasus)');
    expect(detalheConflito({ ...UM, em: '2026-12-21T14:03:00', vezes: 2 })).toBe('em 21/12/2026 14:03 · 2 vezes');
    expect(detalheConflito({ ...UM, em: 'lixo' })).toBe('');
  });
});
