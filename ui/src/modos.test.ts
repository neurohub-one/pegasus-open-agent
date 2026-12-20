import { describe, expect, it } from 'vitest';
import type { ReferenciaModo } from './api';
import { nomeModo, ordenarReferencias } from './modos';

const ref = (id: string, situacao: ReferenciaModo['situacao'], criada: string): ReferenciaModo => ({
  id,
  titulo: id,
  autor: '',
  ano: '',
  tipo: 'livro',
  base: 'mista',
  motivo: '',
  url: '',
  situacao,
  origem: 'hyper',
  fonte: '',
  criada,
});

describe('modos de conversa', () => {
  it('dá nome aos modos e devolve o id dos desconhecidos', () => {
    expect(nomeModo('critico')).toBe('Crítico');
    expect(nomeModo('xyz')).toBe('xyz');
  });

  it('põe as sugeridas primeiro, depois aprovadas e recusadas', () => {
    const out = ordenarReferencias([
      ref('r', 'recusada', '2026-12-01'),
      ref('a', 'aprovada', '2026-12-01'),
      ref('s1', 'sugerida', '2026-12-01'),
      ref('s2', 'sugerida', '2026-12-10'),
    ]);
    expect(out.map((r) => r.id)).toEqual(['s2', 's1', 'a', 'r']);
  });
});

describe('Conselho', () => {
  it('só para de acompanhar quando a rodada termina', async () => {
    const { rodadaAcabou } = await import('./modos');
    expect(rodadaAcabou({ situacao: 'rodando' })).toBe(false);
    expect(rodadaAcabou({ situacao: 'esperando' })).toBe(false);
    expect(rodadaAcabou({ situacao: 'pronto' })).toBe(true);
    expect(rodadaAcabou({ situacao: 'erro' })).toBe(true);
  });
});
