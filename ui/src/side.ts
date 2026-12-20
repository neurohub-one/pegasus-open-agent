// Painel lateral: nota aberta ao lado da conversa. Regras puras (testadas em side.test.ts).

export const SIDE_KEY = 'pegasus.sideWidth';
export const SIDE_MIN = 320;
export const SIDE_DEFAULT = 440;

/** Largura do painel: pelo menos 320 px, e a conversa fica com pelo menos 420 px. */
export function clampSide(width: number, available: number): number {
  const max = Math.max(SIDE_MIN, available - 420);
  if (!Number.isFinite(width)) return Math.min(SIDE_DEFAULT, max);
  return Math.round(Math.min(Math.max(width, SIDE_MIN), max));
}

export function savedSideWidth(): number {
  try {
    const v = Number(localStorage.getItem(SIDE_KEY));
    return v > 0 ? v : SIDE_DEFAULT;
  } catch {
    return SIDE_DEFAULT;
  }
}

export function saveSideWidth(w: number): void {
  try {
    localStorage.setItem(SIDE_KEY, String(Math.round(w)));
  } catch {
    // sem localStorage: vale só nesta janela
  }
}

/** Só notas do Vault (.md) abrem no painel; URLs e caminhos com prefixo (como `notion:`, do cofre do
 * Notion, que é só de leitura e fica fora do Vault) não. */
export const isNotePath = (p?: unknown): p is string =>
  typeof p === 'string' && p.toLowerCase().endsWith('.md') && !/^[a-z]{2,}:/i.test(p);
