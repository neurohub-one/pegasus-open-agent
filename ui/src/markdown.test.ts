import { describe, expect, it } from 'vitest';
import { splitFrontmatter } from './markdown';

describe('splitFrontmatter', () => {
  it('separa o cabeçalho YAML do corpo', () => {
    expect(splitFrontmatter('---\ntipo: inbox\n---\n# Título\n')).toEqual({ frontmatter: 'tipo: inbox', body: '# Título\n' });
  });
  it('devolve o texto inteiro quando não há cabeçalho', () => {
    expect(splitFrontmatter('# Só corpo')).toEqual({ frontmatter: '', body: '# Só corpo' });
  });
});
