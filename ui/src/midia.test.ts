import { describe, expect, it } from 'vitest';
import { avisoPlaca, faltaParaGerar } from './midia';

const s = { pago: { chave: true, modelo_imagem: 'gemini-2.5-flash-image', modelo_video: '' }, local: { fluxo_imagem: true, fluxo_video: false } };

describe('faltaParaGerar', () => {
  it('pago precisa de chave e modelo', () => {
    expect(faltaParaGerar('imagem', 'pago', s)).toBe('');
    expect(faltaParaGerar('video', 'pago', s)).toMatch(/desligado/);
    expect(faltaParaGerar('imagem', 'pago', { ...s, pago: { ...s.pago, chave: false } })).toMatch(/chave do Gemini/);
  });
  it('local precisa do fluxo', () => {
    expect(faltaParaGerar('imagem', 'local', s)).toBe('');
    expect(faltaParaGerar('video', 'local', s)).toMatch(/fluxo do ComfyUI para vídeo/);
  });
});

describe('avisoPlaca', () => {
  const base = { encontrada: true, nome: 'RTX 3060', vram_gb: 6, nivel: 'media', imagem: 'SDXL roda bem.', video: 'Só curtos.' };
  it('mostra a placa e marca o caso sério', () => {
    expect(avisoPlaca(base, 'imagem')).toEqual({ texto: 'RTX 3060 (6 GB): SDXL roda bem.', serio: false });
    expect(avisoPlaca(base, 'video').serio).toBe(true);
    expect(avisoPlaca({ ...base, encontrada: false, nivel: 'sem_placa', imagem: 'Sem placa.' }, 'imagem')).toEqual({ texto: 'Sem placa.', serio: true });
  });
});
