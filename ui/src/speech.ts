// Leitura em voz alta das respostas. Fase 8: com o modelo do Kokoro baixado, a voz é gerada no próprio
// computador (POST /api/voz/falar); sem ele, ou se falhar, usa o speechSynthesis do navegador, como antes.
import { api, falarKokoro } from './api';

export function cleanForSpeech(markdown: string): string {
  let t = String(markdown || '')
    .replace(/^---\n[\s\S]*?\n---\n?/, '')
    .replace(/\r\n/g, '\n');
  t = t.replace(/```[\s\S]*?```/g, '\nTrecho de código omitido.\n');
  t = t.replace(/(?:^[ \t]*\|.*\|[ \t]*(?:\n|$))+/gm, (blk) => {
    const rows = blk.trim().split('\n').filter((r) => !/^[\s:|-]+$/.test(r)).length;
    const data = Math.max(0, rows - 1);
    return `\nTabela com ${data} linha${data === 1 ? '' : 's'} omitida.\n`;
  });
  t = t.replace(/!\[([^\]]*)\]\([^)]*\)/g, '$1');
  t = t.replace(/\[\[([^\]|]+\|)?([^\]]+)\]\]/g, (_, __, name: string) => String(name).split('/').pop() || '');
  t = t.replace(/\[([^\]]+)\]\([^)]*\)/g, '$1');
  t = t.replace(/\[N\d{1,3}\]/g, '');
  t = t.replace(/https?:\/\/\S+/g, 'link');
  t = t.replace(/<[^>]+>/g, ' ');
  const lines = t.split('\n').map((line) => {
    let l = line
      .replace(/^\s{0,3}#{1,6}\s*/, '')
      .replace(/^\s*>\s?/, '')
      .replace(/^\s*[-*+]\s+/, '')
      .replace(/^\s*\d+[.)]\s+/, '');
    if (/^\s*([-*_])\1{2,}\s*$/.test(l)) return '';
    l = l.replace(/`([^`]*)`/g, '$1').replace(/(\*\*|__|~~|\*)/g, '').trim();
    if (l && !/[.!?:;…]$/.test(l)) l += '.';
    return l;
  });
  return lines.filter(Boolean).join('\n').replace(/[ \t]+/g, ' ').trim();
}

/** Pedaços de até ~200 caracteres, cortados no fim das frases (o Chromium corta falas longas). */
export function chunkForSpeech(text: string): string[] {
  const parts = text
    .split(/(?<=[.!?…])\s+|\n+/)
    .map((p) => p.trim())
    .filter(Boolean);
  const chunks: string[] = [];
  let cur = '';
  for (const part of parts) {
    if (cur && cur.length + part.length + 1 > 200) {
      chunks.push(cur);
      cur = part;
    } else cur = cur ? `${cur} ${part}` : part;
  }
  if (cur) chunks.push(cur);
  return chunks;
}

/** Melhor voz em português: pt-BR, depois vozes naturais/neurais, depois Microsoft. */
export function pickVoice<V extends { lang: string; name: string }>(voices: V[]): V | null {
  const pt = voices.filter((v) => /^pt([-_]|$)/i.test(v.lang || ''));
  if (!pt.length) return null;
  const rank = (v: V) =>
    (/^pt[-_]br$/i.test(v.lang) ? 100 : 0) + (/natural|neural|online/i.test(v.name) ? 50 : 0) + (/microsoft/i.test(v.name) ? 10 : 0);
  return pt.slice().sort((a, b) => rank(b) - rank(a))[0];
}

export const ttsSupported = () => typeof window !== 'undefined' && 'speechSynthesis' in window && 'SpeechSynthesisUtterance' in window;

let token = 0;
let onStopCurrent: (() => void) | null = null;
let audio: HTMLAudioElement | null = null;
let pedido: AbortController | null = null;
let vozLocal: boolean | null = null; // null = ainda não conferido

/** Avisa que a voz local mudou (Configurações); a próxima leitura confere de novo. */
export function esquecerVozLocal(): void {
  vozLocal = null;
}

async function vozLocalPronta(): Promise<boolean> {
  if (vozLocal === null) {
    try {
      vozLocal = (await api.voz()).motor !== 'navegador';
    } catch {
      vozLocal = false;
    }
  }
  return vozLocal;
}

export function stopSpeaking(): void {
  token++;
  if (ttsSupported()) window.speechSynthesis.cancel();
  pedido?.abort();
  pedido = null;
  if (audio) {
    audio.pause();
    audio = null;
  }
  const cb = onStopCurrent;
  onStopCurrent = null;
  cb?.();
}

type Handlers = { onEnd?: () => void; onError?: () => void; onStop?: () => void };

/** Lê o texto em voz alta; uma leitura nova interrompe a anterior (que recebe onStop). */
export function speak(markdown: string, h: Handlers = {}): boolean {
  stopSpeaking();
  const my = ++token;
  onStopCurrent = h.onStop || null;
  const finish = (fn?: () => void) => {
    if (token !== my) return;
    onStopCurrent = null;
    fn?.();
  };
  void (async () => {
    if (await vozLocalPronta()) {
      if (token !== my) return;
      try {
        pedido = new AbortController();
        const blob = await falarKokoro(cleanForSpeech(markdown), pedido.signal);
        if (token !== my) return;
        const url = URL.createObjectURL(blob);
        const a = new Audio(url);
        audio = a;
        a.onended = () => {
          URL.revokeObjectURL(url);
          finish(h.onEnd);
        };
        a.onerror = () => {
          URL.revokeObjectURL(url);
          finish(h.onError);
        };
        await a.play();
        return;
      } catch {
        if (token !== my) return;
        vozLocal = null; // confere de novo na próxima; agora vai pela voz do navegador
      }
    }
    if (token !== my) return;
    if (!ttsSupported()) return finish(h.onError);
    falarNoNavegador(markdown, my, finish, h);
  })();
  return true;
}

function falarNoNavegador(markdown: string, my: number, finish: (fn?: () => void) => void, h: Handlers): void {
  const chunks = chunkForSpeech(cleanForSpeech(markdown));
  const voice = pickVoice(window.speechSynthesis.getVoices() || []);
  const next = (i: number) => {
    if (token !== my) return;
    if (i >= chunks.length) return finish(h.onEnd);
    const u = new SpeechSynthesisUtterance(chunks[i]);
    u.lang = voice?.lang || 'pt-BR';
    if (voice) u.voice = voice;
    u.onend = () => next(i + 1);
    u.onerror = (ev) => {
      if (token !== my) return;
      if (ev.error === 'interrupted' || ev.error === 'canceled') return;
      finish(h.onError);
    };
    window.speechSynthesis.speak(u);
  };
  next(0);
}
