import { describe, expect, it } from 'vitest';
import { configDiff, parseSse, type PublicConfig } from './api';

describe('parseSse', () => {
  it('separa eventos completos e guarda o resto', () => {
    const buf = 'data: {"type":"delta","text":"Olá"}\n\ndata: {"type":"status","text":"Pesquisando"}\n\ndata: {"type":"del';
    const { events, rest } = parseSse(buf);
    expect(events).toEqual([
      { type: 'delta', text: 'Olá' },
      { type: 'status', text: 'Pesquisando' },
    ]);
    expect(rest).toBe('data: {"type":"del');
  });

  it('aceita CRLF e ignora pedaços malformados ou sem tipo', () => {
    const { events } = parseSse('data: {quebrado}\r\n\r\ndata: {"x":1}\n\ndata: {"type":"done","ok":true}\n\n');
    expect(events).toHaveLength(1);
    expect(events[0].type).toBe('done');
  });

  it('junta várias linhas data: do mesmo evento', () => {
    const { events } = parseSse('data: {"type":"delta",\ndata: "text":"a"}\n\n');
    expect(events).toEqual([{ type: 'delta', text: 'a' }]);
  });
});

describe('configDiff', () => {
  const cfg = {
    chat_provedor: 'auto', groq_chat_model: 'm1', conferente: 'auto', limite_mensal_usd: 10,
    auto_send_voice: false, startup_enabled: false, perfil_ativo: false,
  } as PublicConfig;
  const base = {
    anthropic_api_key: '', gemini_api_key: '', groq_api_key: '', nvidia_api_key: '', modelos_reserva: 'todos',
    chat_provedor: 'auto', groq_chat_model: 'm1',
    conferente: 'auto', limite_mensal_usd: '10', auto_send_voice: false, perfil_ativo: false, startup_enabled: false,
    maos_pastas: '', maos_tempo_limite: '',
  };
  it('não manda nada quando nada mudou', () => {
    expect(configDiff(cfg, base)).toEqual({});
  });
  it('manda só o que mudou e ignora chave em branco ou mascarada', () => {
    expect(
      configDiff(cfg, { ...base, gemini_api_key: ' nova-chave-123 ', groq_api_key: 'gsk_••••abcd', chat_provedor: 'claude', limite_mensal_usd: '25' }),
    ).toEqual({ gemini_api_key: 'nova-chave-123', chat_provedor: 'claude', limite_mensal_usd: '25' });
  });
  it('manda o diário do espelho só quando muda', () => {
    expect(configDiff(cfg, { ...base, perfil_ativo: true })).toEqual({ perfil_ativo: true });
    expect(configDiff({ ...cfg, perfil_ativo: undefined }, base)).toEqual({});
  });
});
