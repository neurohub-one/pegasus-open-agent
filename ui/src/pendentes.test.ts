import { describe, expect, it } from 'vitest';
import { resumoPendentes } from './pendentes';

const base = { ok: true, ativo: true, processados: [], esperando: [], erros: [] };

describe('resumoPendentes', () => {
  it('diz quando está desligado ou ocupado', () => {
    expect(resumoPendentes({ ...base, ativo: false })).toMatch(/desligada/);
    expect(resumoPendentes({ ...base, ocupado: true })).toMatch(/instantes/);
  });
  it('conta notas, esperas e erros', () => {
    expect(resumoPendentes(base)).toBe('Nenhum arquivo novo virou nota.');
    const r = {
      ...base,
      processados: [{ arquivo: 'a.md', tipo: 'texto', nota: '01-Inbox/a.md', movido_para: 'processados/2026-12/a.md' }],
      esperando: [{ arquivo: 'b.m4a', motivo: 'falta a chave Groq para transcrever' }],
      erros: [{ arquivo: 'c.md', tipo: 'texto', erro: 'Arquivo vazio.', tentativas: 1 }],
    };
    expect(resumoPendentes(r)).toBe('1 arquivo virou nota no 01-Inbox. 1 ficou(aram) para a próxima rodada. 1 deu(ram) erro.');
  });
});
