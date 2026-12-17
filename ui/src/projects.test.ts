import { describe, expect, it } from 'vitest';
import type { Chat } from './api';
import { chatsByProject, fmtChars, projectFileError } from './projects';

const chat = (id: string, extra: Partial<Chat> = {}): Chat => ({ id, title: id, updated_at: '', kind: 'chat', pinned: false, ...extra });

describe('projetos', () => {
  it('aceita só arquivos de texto dentro do limite', () => {
    expect(projectFileError('a.md', '# oi')).toBeNull();
    expect(projectFileError('a.md', '  ')).toMatch(/vazio/);
    expect(projectFileError('a.bin', 'a\u0000b')).toMatch(/texto/);
    expect(projectFileError('a.txt', 'x'.repeat(200_001))).toMatch(/grande/);
  });

  it('agrupa as conversas comuns por projeto', () => {
    const g = chatsByProject([
      chat('a', { project_id: 'p1' }),
      chat('b', { project_id: 'p1', pinned: true }),
      chat('c', { project_id: 'p1', kind: 'opencode' }),
      chat('d'),
      chat('e', { project_id: 'p2' }),
    ]);
    expect(g.get('p1')?.map((c) => c.id)).toEqual(['a']);
    expect(g.get('p2')?.map((c) => c.id)).toEqual(['e']);
    expect(g.has('')).toBe(false);
  });

  it('formata o tamanho', () => {
    expect(fmtChars(950)).toBe('950 caracteres');
    expect(fmtChars(12345)).toBe('12,3 mil caracteres');
  });
});
