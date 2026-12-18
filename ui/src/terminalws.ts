// Endereço e mensagens do terminal (WebSocket em /api/terminal/ws).

export function urlTerminal(pasta?: string, loc: Pick<Location, 'protocol' | 'host'> = window.location): string {
  const proto = loc.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${proto}//${loc.host}/api/terminal/ws` + (pasta ? `?pasta=${encodeURIComponent(pasta)}` : '');
}

export const entrada = (data: string) => JSON.stringify({ type: 'input', data });
export const redimensionar = (cols: number, rows: number) => JSON.stringify({ type: 'resize', cols, rows });

/** Mensagens de controle do servidor vêm em JSON; o resto é saída do terminal (texto puro). */
export function interpretar(texto: string): { tipo: 'saida'; texto: string } | { tipo: 'erro'; mensagem: string } | { tipo: 'fim' } {
  if (texto.startsWith('{"type"')) {
    try {
      const m = JSON.parse(texto) as { type?: string; mensagem?: string };
      if (m.type === 'erro') return { tipo: 'erro', mensagem: m.mensagem || 'Não foi possível abrir o terminal.' };
      if (m.type === 'fim') return { tipo: 'fim' };
    } catch {
      // era saída que só parecia JSON
    }
  }
  return { tipo: 'saida', texto };
}
