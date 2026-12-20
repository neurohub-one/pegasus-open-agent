import { describe, expect, it } from 'vitest';
import { configDiff, normalizarPastas, type Aprovacao, type PublicConfig } from './api';
import { isAprovacao, resumoResultado, textoContinuar } from './maos';

const base = (over: Partial<Aprovacao>): Aprovacao => ({
  id: 'apr_0123456789ab', chat_id: 'c', tipo: 'rodar_comando', resumo: 'Rodar', motivo: '', status: 'pendente',
  criado_em: 0, decidido_em: null, payload: {}, resultado: null, ...over,
});

describe('pedidos de aprovação', () => {
  it('reconhece só ações de aprovação com id válido', () => {
    expect(isAprovacao({ type: 'aprovacao', id: 'apr_0123456789ab', tipo: 'rodar_comando', resumo: 'x' })).toBe(true);
    expect(isAprovacao({ type: 'aprovacao', id: '../x' })).toBe(false);
    expect(isAprovacao({ type: 'create_note', id: 'apr_0123456789ab' })).toBe(false);
  });
  it('resume o resultado do comando e da escrita', () => {
    expect(resumoResultado(base({ status: 'executado', resultado: { codigo_saida: 0, duracao_ms: 1500 } }))).toBe('Código de saída 0 em 1.5 s.');
    expect(resumoResultado(base({ status: 'falhou', resultado: { estourou_tempo: true, mensagem: 'Passou de 5 s.' } }))).toBe('Passou de 5 s.');
    expect(resumoResultado(base({ tipo: 'escrever_arquivo', status: 'falhou', resultado: { mensagem: 'O arquivo mudou' } }))).toBe('O arquivo mudou');
    expect(resumoResultado(base({ status: 'pendente' }))).toBe('Esperando sua aprovação');
  });
  it('monta o texto do botão Continuar', () => {
    expect(textoContinuar([base({ status: 'executado' })])).toMatch(/^Aprovei o pedido/);
    expect(textoContinuar([base({ status: 'executado' }), base({ status: 'recusado' })])).toMatch(/^Decidi/);
  });
});

describe('pastas permitidas nas Configurações', () => {
  it('uma por linha na tela, ; no .env', () => {
    expect(normalizarPastas(' C:\\a \n\n C:\\b;C:\\c ')).toBe('C:\\a;C:\\b;C:\\c');
  });
  it('configDiff manda pastas e tempo só quando mudam', () => {
    const cfg = { chat_provedor: 'auto', groq_chat_model: 'm', conferente: 'auto', limite_mensal_usd: 10, auto_send_voice: false,
      startup_enabled: false, maos_pastas: 'C:\\a', maos_tempo_limite: 120 } as PublicConfig;
    const form = { anthropic_api_key: '', gemini_api_key: '', groq_api_key: '', chat_provedor: 'auto', groq_chat_model: 'm',
      conferente: 'auto', limite_mensal_usd: '10', auto_send_voice: false, perfil_ativo: false, startup_enabled: false, maos_pastas: 'C:\\a\n', maos_tempo_limite: '120' };
    expect(configDiff(cfg, form)).toEqual({});
    expect(configDiff(cfg, { ...form, maos_pastas: 'C:\\a\nC:\\b', maos_tempo_limite: '300' })).toEqual({ maos_pastas: 'C:\\a;C:\\b', maos_tempo_limite: '300' });
    expect(configDiff(cfg, { ...form, maos_pastas: '' })).toEqual({ maos_pastas: '' });
  });
});
