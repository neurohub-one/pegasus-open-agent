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

describe('terminal por conversa (Fase 6)', () => {
  it('monta ?chave=chat:<id>', () => {
    expect(urlTerminal(undefined, { protocol: 'http:', host: 'h' }, 'chat:chat_1')).toBe('ws://h/api/terminal/ws?chave=chat%3Achat_1');
    expect(urlTerminal('p', { protocol: 'http:', host: 'h' }, 'projeto:x')).toBe('ws://h/api/terminal/ws?chave=projeto%3Ax');
  });
  it('guarda altura e estado do painel', async () => {
    const { lerDock, salvarDock, limitarAltura, DOCK_MIN } = await import('./terminalws');
    const mem: Record<string, string> = {};
    const st = { getItem: (k: string) => mem[k] ?? null, setItem: (k: string, v: string) => void (mem[k] = v) };
    expect(lerDock(st)).toEqual({ aberto: false, altura: 260 });
    salvarDock({ aberto: true, altura: 50 }, st);
    expect(lerDock(st)).toEqual({ aberto: true, altura: DOCK_MIN });
    expect(limitarAltura(5000, 1000)).toBe(700);
    expect(limitarAltura(10, 1000)).toBe(DOCK_MIN);
  });
  it('reconhece o atalho Ctrl+\'', async () => {
    const { eAtalhoDock } = await import('./terminalws');
    expect(eAtalhoDock({ ctrlKey: true, metaKey: false, key: "'", code: 'Quote' })).toBe(true);
    expect(eAtalhoDock({ ctrlKey: false, metaKey: false, key: "'", code: 'Quote' })).toBe(false);
  });
});

describe('sessões que sobrevivem (Fase 6)', () => {
  it('entende sessao e papel', () => {
    expect(interpretar('{"type":"sessao","nova":false,"pasta":"p","escritor":false}')).toEqual({ tipo: 'sessao', nova: false, escritor: false });
    expect(interpretar('{"type":"papel","escritor":true}')).toEqual({ tipo: 'papel', escritor: true });
  });
  it('reconecta com espera crescente', async () => {
    const { esperaReconexao } = await import('./terminalws');
    expect([0, 1, 2, 3, 4, 5].map(esperaReconexao)).toEqual([1000, 2000, 4000, 8000, 15000, 15000]);
  });
});

describe('Claude Code (Fase 6)', () => {
  it('pede claude e claude --continue ao servidor', async () => {
    const { pedirClaude } = await import('./terminalws');
    expect(JSON.parse(pedirClaude(false))).toEqual({ type: 'claude', continuar: false });
    expect(JSON.parse(pedirClaude(true))).toEqual({ type: 'claude', continuar: true });
  });
});
