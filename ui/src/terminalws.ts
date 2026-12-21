// Endereço e mensagens do terminal (WebSocket em /api/terminal/ws).

/** `alvo`: apelido da pasta (terminal avulso) ou, com `chave`, o terminal da conversa (`chat:<id>`) ou do
 * projeto (`projeto:<id>`), que o servidor abre na pasta vinculada. */
export function urlTerminal(pasta?: string, loc: Pick<Location, 'protocol' | 'host'> = window.location, chave?: string): string {
  const proto = loc.protocol === 'https:' ? 'wss:' : 'ws:';
  const q = chave ? `?chave=${encodeURIComponent(chave)}` : pasta ? `?pasta=${encodeURIComponent(pasta)}` : '';
  return `${proto}//${loc.host}/api/terminal/ws` + q;
}

export const entrada = (data: string) => JSON.stringify({ type: 'input', data });
export const assumir = () => JSON.stringify({ type: 'assumir' });
/** Botão Claude Code: quem escreve o comando é o servidor (só `claude` ou `claude --continue`). */
export const pedirClaude = (continuar: boolean) => JSON.stringify({ type: 'claude', continuar });
export const pedirOpencode = () => JSON.stringify({ type: 'opencode' });
export const redimensionar = (cols: number, rows: number) => JSON.stringify({ type: 'resize', cols, rows });

export type MensagemTerminal =
  | { tipo: 'saida'; texto: string }
  | { tipo: 'erro'; mensagem: string }
  | { tipo: 'fim' }
  | { tipo: 'sessao'; nova: boolean; escritor: boolean }
  | { tipo: 'papel'; escritor: boolean };

/** Mensagens de controle do servidor vêm em JSON; o resto é saída do terminal (texto puro). */
export function interpretar(texto: string): MensagemTerminal {
  if (texto.startsWith('{"type"')) {
    try {
      const m = JSON.parse(texto) as { type?: string; mensagem?: string; nova?: boolean; escritor?: boolean };
      if (m.type === 'erro') return { tipo: 'erro', mensagem: m.mensagem || 'Não foi possível abrir o terminal.' };
      if (m.type === 'fim') return { tipo: 'fim' };
      if (m.type === 'sessao') return { tipo: 'sessao', nova: !!m.nova, escritor: m.escritor !== false };
      if (m.type === 'papel') return { tipo: 'papel', escritor: !!m.escritor };
    } catch {
      // era saída que só parecia JSON
    }
  }
  return { tipo: 'saida', texto };
}

// ---- Fase 6: painel encaixado embaixo da conversa (estado salvo por navegador)

export const DOCK_KEY = 'pegasus.terminalDock';
export const DOCK_MIN = 120;
export const DOCK_MAX_FRACAO = 0.7;

export interface DockEstado {
  aberto: boolean;
  altura: number;
}

export function lerDock(storage: Pick<Storage, 'getItem'> = localStorage): DockEstado {
  try {
    const d = JSON.parse(storage.getItem(DOCK_KEY) || '{}') as Partial<DockEstado>;
    return { aberto: d.aberto === true, altura: typeof d.altura === 'number' ? Math.max(DOCK_MIN, d.altura) : 260 };
  } catch {
    return { aberto: false, altura: 260 };
  }
}

export function salvarDock(d: DockEstado, storage: Pick<Storage, 'setItem'> = localStorage): void {
  try {
    storage.setItem(DOCK_KEY, JSON.stringify(d));
  } catch {
    // navegador sem armazenamento: só não lembra
  }
}

/** Altura dentro dos limites (mínimo fixo, máximo uma fração da janela). */
export function limitarAltura(h: number, janela: number): number {
  return Math.round(Math.min(Math.max(h, DOCK_MIN), Math.max(DOCK_MIN, janela * DOCK_MAX_FRACAO)));
}

/** Atalho Ctrl+' (como no VS Code). */
export function eAtalhoDock(e: Pick<KeyboardEvent, 'ctrlKey' | 'metaKey' | 'key' | 'code'>): boolean {
  return (e.ctrlKey || e.metaKey) && (e.key === "'" || e.code === 'Quote' || e.code === 'Backquote');
}

/** Espera antes de tentar reconectar: 1 s, 2 s, 4 s… até 15 s. */
export function esperaReconexao(tentativa: number): number {
  return Math.min(15000, 1000 * 2 ** Math.max(0, tentativa));
}
