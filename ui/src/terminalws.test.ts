import { describe, expect, it } from 'vitest';
import { entrada, interpretar, redimensionar, urlTerminal } from './terminalws';

describe('terminal', () => {
  it('monta o endereço do WebSocket', () => {
    expect(urlTerminal('meu projeto', { protocol: 'http:', host: '127.0.0.1:4790' })).toBe('ws://127.0.0.1:4790/api/terminal/ws?pasta=meu%20projeto');
    expect(urlTerminal(undefined, { protocol: 'https:', host: 'x' })).toBe('wss://x/api/terminal/ws');
  });
  it('separa saída de mensagens de controle', () => {
    expect(interpretar('{"type":"erro","mensagem":"sem pasta"}')).toEqual({ tipo: 'erro', mensagem: 'sem pasta' });
    expect(interpretar('{"type":"fim"}')).toEqual({ tipo: 'fim' });
    expect(interpretar('PS C:\\> ')).toEqual({ tipo: 'saida', texto: 'PS C:\\> ' });
    expect(interpretar('{"type": "x"')).toEqual({ tipo: 'saida', texto: '{"type": "x"' });
  });
  it('serializa entrada e tamanho', () => {
    expect(JSON.parse(entrada('ls\r'))).toEqual({ type: 'input', data: 'ls\r' });
    expect(JSON.parse(redimensionar(100, 30))).toEqual({ type: 'resize', cols: 100, rows: 30 });
  });
});
