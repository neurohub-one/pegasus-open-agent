// Fase 8: voz local (Kokoro). Regras puras (testadas em vozlocal.test.ts).

/** "45%" do download do modelo; "0%" sem total conhecido. */
export function progressoDownload(d: { baixados: number; total: number }): string {
  if (!d.total) return '0%';
  return `${Math.min(100, Math.floor((d.baixados / d.total) * 100))}%`;
}
