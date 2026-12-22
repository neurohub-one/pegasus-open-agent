import { describe, expect, it } from 'vitest';
import type { Fonte } from './api';
import { porcentagemLeitura, rotuloLerLivro, situacaoLeitura, situacaoVetores } from './biblioteca';

const base: Fonte = {
  id: 'a1',
  titulo: 'Livro',
  arquivo: 'livro.pdf',
  tipo: 'pdf',
  tamanho: 10,
  caracteres: 100,
  ativa: true,
  criada: '2026-12-21T10:00:00',
  insights: 'pronto',
  erro: '',
  nota: '',
  nota_insights: '',
};

describe('biblioteca', () => {
  it('mostra a situação da busca pelo sentido', () => {
    expect(situacaoVetores({ ...base, vetores: 'pronto' })).toBe('Busca pelo sentido pronta');
    expect(situacaoVetores({ ...base, vetores: 'gerando', vetores_feito: 32, vetores_total: 90 })).toBe(
      'Preparando a busca pelo sentido (32 de 90)',
    );
    expect(situacaoVetores({ ...base, vetores: 'falhou' })).toContain('busca por palavra continua');
    expect(situacaoVetores({ ...base, vetores: 'desligado' })).toBe('');
    expect(situacaoVetores(base)).toBe('');
  });

  it('calcula o progresso da leitura do livro', () => {
    expect(porcentagemLeitura({ ...base, leitura: 'lendo', leitura_feito: 3, leitura_total: 12 })).toBe(25);
    expect(porcentagemLeitura({ ...base, leitura: 'lendo', leitura_total: 0 })).toBe(0);
    expect(porcentagemLeitura({ ...base, leitura: 'pronta', leitura_feito: 15, leitura_total: 12 })).toBe(100);
  });

  it('mostra a leitura pausada como pausa, não como erro', () => {
    const pausada: Fonte = {
      ...base,
      leitura: 'pausada',
      leitura_motivo: 'orcamento',
      leitura_feito: 3,
      leitura_total: 12,
      leitura_pausa: 'Parei: chegou no limite de 400 chamadas ao modelo.',
    };
    expect(situacaoLeitura(pausada)).toEqual({
      texto: 'Leitura pausada (3 de 12 blocos lidos): Parei: chegou no limite de 400 chamadas ao modelo.',
      erro: false,
    });
    expect(rotuloLerLivro(pausada)).toBe('Continuar leitura');
  });

  it('separa falha de pausa e não mostra nada lendo ou pronta', () => {
    expect(situacaoLeitura({ ...base, leitura: 'falhou', leitura_erro: 'Nenhum modelo configurado.' })).toEqual({
      texto: 'A leitura falhou: Nenhum modelo configurado.',
      erro: true,
    });
    expect(situacaoLeitura({ ...base, leitura: 'lendo' })).toBeNull();
    expect(situacaoLeitura({ ...base, leitura: 'pronta' })).toBeNull();
    expect(rotuloLerLivro({ ...base, leitura: 'pronta' })).toBe('Ler de novo');
    expect(rotuloLerLivro({ ...base, leitura: 'falhou' })).toBe('Ler livro');
  });
});
