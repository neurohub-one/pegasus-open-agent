import type { MidiaPlaca } from './api';

export type MidiaTipo = 'imagem' | 'video';
export type MidiaModo = 'pago' | 'local';

/** O que falta para gerar, em uma frase; vazio quando dá para gerar. */
export function faltaParaGerar(
  tipo: MidiaTipo,
  modo: MidiaModo,
  s: { pago: { chave: boolean; modelo_imagem: string; modelo_video: string }; local: { fluxo_imagem: boolean; fluxo_video: boolean } },
): string {
  if (modo === 'pago') {
    if (!s.pago.chave) return 'O modo pago usa a chave do Gemini. Cole a chave em Configurações.';
    if (tipo === 'imagem' && !s.pago.modelo_imagem) return 'Escolha o modelo de imagem do Gemini abaixo.';
    if (tipo === 'video' && !s.pago.modelo_video) return 'Vídeo pago está desligado: escolha abaixo um modelo de vídeo que a sua chave libera.';
    return '';
  }
  if (tipo === 'imagem' && !s.local.fluxo_imagem) return 'Escolha abaixo o fluxo do ComfyUI para imagem.';
  if (tipo === 'video' && !s.local.fluxo_video) return 'Escolha abaixo o fluxo do ComfyUI para vídeo.';
  return '';
}

/** O aviso de placa de vídeo para o modo local. */
export function avisoPlaca(p: MidiaPlaca, tipo: MidiaTipo): { texto: string; serio: boolean } {
  const texto = tipo === 'imagem' ? p.imagem : p.video;
  const titulo = p.encontrada ? `${p.nome} (${String(p.vram_gb).replace('.', ',')} GB): ` : '';
  const serio = !p.encontrada || p.nivel === 'fraca' || (tipo === 'video' && p.nivel === 'media');
  return { texto: titulo + texto, serio };
}
