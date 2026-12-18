import { describe, expect, it } from 'vitest';
import { newVad, nextLevel, vadStep, VL } from './voicelive';

/** Simula a detecção de fala com um nível por passo de 80 ms. */
function run(levels: number[]) {
  let vad = newVad(0);
  let now = 0;
  for (const l of levels) {
    now += VL.TICK_MS;
    const r = vadStep(vad, l, now);
    vad = r.vad;
    if (r.action !== 'none') return { action: r.action, at: now };
  }
  return { action: 'none' as const, at: now };
}

const ticks = (ms: number) => Math.ceil(ms / VL.TICK_MS);

describe('conversa por voz', () => {
  it('envia depois de fala e uma pausa', () => {
    const r = run([...Array(ticks(1000)).fill(0.6), ...Array(ticks(2500)).fill(0)]);
    expect(r.action).toBe('finish');
    expect(r.at).toBeGreaterThanOrEqual(1000 + VL.SILENCE_MS);
  });

  it('ignora um ruído curto e continua ouvindo', () => {
    const r = run([...Array(2).fill(0.9), ...Array(ticks(3000)).fill(0)]);
    expect(r.action).toBe('none');
  });

  it('descarta silêncio longo para não acumular gravação', () => {
    expect(run(Array(ticks(VL.IDLE_RESTART_MS) + 2).fill(0)).action).toBe('restart');
  });

  it('corta um turno longo demais', () => {
    expect(run(Array(ticks(VL.MAX_TURN_MS) + 2).fill(0.8)).action).toBe('finish');
  });

  it('mede o nível do microfone', () => {
    expect(nextLevel(0, new Float32Array(256))).toBe(0);
    const forte = new Float32Array(256).fill(0.5);
    let l = 0;
    for (let i = 0; i < 20; i++) l = nextLevel(l, forte);
    expect(l).toBeGreaterThan(0.95);
  });
});
