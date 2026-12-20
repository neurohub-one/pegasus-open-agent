import { describe, expect, it } from 'vitest';
import type { DiagnosticoItem } from './api';
import { montarPassos, resumir } from './primeiroUso';

const item = (id: string, estado: DiagnosticoItem['estado'], como = 'faça isso'): DiagnosticoItem => ({
  id, grupo: 'g', nome: id, estado, detalhe: `detalhe ${id}`, como, configuracao: [],
});

describe('primeiro uso', () => {
  it('sem chave: diz que falta a chave e aponta para Modelos', () => {
    const passos = montarPassos([item('conversa', 'quebrado'), item('vault', 'ok'), item('pesquisa', 'ok')]);
    expect(passos[0]).toMatchObject({ id: 'conversa', estado: 'quebrado', secao: 'modelos', como: 'faça isso' });
    expect(passos.map((p) => p.id)).toEqual(['conversa', 'vault', 'pesquisa']); // só o essencial e a pesquisa
    const r = resumir(passos);
    expect(r.pronto).toBe(false);
    expect(r.titulo).toContain('chave de IA');
  });

  it('com chave e Vault: pronto para conversar, extras opcionais', () => {
    const passos = montarPassos([item('conversa', 'ok'), item('vault', 'ok'), item('pesquisa', 'falta')]);
    const r = resumir(passos);
    expect(r).toMatchObject({ pronto: true, faltam: 1 });
    expect(r.titulo).toContain('Pronto para conversar');
    expect(passos.find((p) => p.id === 'vault')?.como).toBe('');
  });

  it('tudo ok', () => {
    const r = resumir(montarPassos(['conversa', 'vault', 'pesquisa'].map((i) => item(i, 'ok'))));
    expect(r).toEqual({ pronto: true, faltam: 0, titulo: 'Tudo pronto.' });
  });
});
