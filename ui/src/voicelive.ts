// Conversa por voz mãos-livres: ouvir -> transcrever -> responder -> falar -> ouvir de novo.
// Mesmo comportamento da tela antiga: o envio é automático depois de uma pausa na fala.
import { ApiError } from './api';
import { speak, stopSpeaking } from './speech';
import { micErrorMessage, pickMime, transcribe } from './voice';

export const VL = {
  THRESHOLD: 0.3, // nível normalizado (~ -42 dBFS)
  MIN_SPEECH_MS: 400,
  SILENCE_MS: 1800,
  IDLE_RESTART_MS: 45000,
  MAX_TURN_MS: 120000,
  TICK_MS: 80,
};

export type Phase = 'idle' | 'listening' | 'transcribing' | 'thinking' | 'speaking';

export const PHASE_TEXT: Record<Exclude<Phase, 'idle'>, [string, string, string]> = {
  listening: ['Ouvindo…', 'Fale normalmente. O envio é automático depois de uma pausa.', 'Enviar agora'],
  transcribing: ['Transcrevendo…', 'Convertendo sua voz em texto.', 'Enviar agora'],
  thinking: ['Pensando…', 'Aguardando a resposta do Pegasus.', 'Enviar agora'],
  speaking: ['Falando…', 'Escutando a resposta. Pule para falar.', 'Pular fala'],
};

/** Nível 0..1 a partir das amostras: -55 dBFS (silêncio) vira 0, -12 dBFS (voz forte) vira 1, com suavização. */
export function nextLevel(prev: number, samples: Float32Array): number {
  let sum = 0;
  for (let i = 0; i < samples.length; i++) sum += samples[i] * samples[i];
  const rms = Math.sqrt(sum / (samples.length || 1));
  const db = 20 * Math.log10(rms || 1e-8);
  const target = Math.min(1, Math.max(0, (db + 55) / 43));
  return prev + (target - prev) * (target > prev ? 0.35 : 0.12);
}

export interface Vad {
  startedAt: number;
  lastTick: number;
  lastVoiceAt: number;
  speechMs: number;
}

export const newVad = (now: number): Vad => ({ startedAt: now, lastTick: now, lastVoiceAt: 0, speechMs: 0 });

/** Um passo da detecção de fala: 'finish' envia o turno, 'restart' descarta silêncio longo. */
export function vadStep(v: Vad, level: number, now: number): { vad: Vad; action: 'none' | 'finish' | 'restart' } {
  const dt = now - v.lastTick;
  const vad = { ...v, lastTick: now };
  if (level >= VL.THRESHOLD) {
    vad.speechMs += dt;
    vad.lastVoiceAt = now;
  }
  const silent = now - vad.lastVoiceAt;
  if (vad.speechMs >= VL.MIN_SPEECH_MS && (silent >= VL.SILENCE_MS || now - vad.startedAt >= VL.MAX_TURN_MS)) {
    return { vad, action: 'finish' };
  }
  if (vad.speechMs > 0 && vad.speechMs < VL.MIN_SPEECH_MS && silent >= VL.SILENCE_MS) {
    vad.speechMs = 0; // ruído curto, não é fala
    return { vad, action: 'none' };
  }
  if (vad.speechMs < VL.MIN_SPEECH_MS && now - vad.startedAt >= VL.IDLE_RESTART_MS) return { vad, action: 'restart' };
  return { vad, action: 'none' };
}

export interface VoiceLiveHandlers {
  onPhase: (p: Phase) => void;
  onLevel: (level: number) => void;
  /** Envia a fala transcrita e devolve o texto da resposta (ou null se falhou). */
  send: (text: string) => Promise<string | null>;
  onError: (message: string, fatal: boolean, code?: string) => void;
}

/** Controla uma sessão de conversa por voz. Use `start()`, `sendNow()` e `end()`. */
export class VoiceLive {
  private stream: MediaStream | null = null;
  private recorder: MediaRecorder | null = null;
  private chunks: Blob[] = [];
  private mime = '';
  private ctx: AudioContext | null = null;
  private analyser: AnalyserNode | null = null;
  private buf: Float32Array<ArrayBuffer> | null = null;
  private raf = 0;
  private timer: ReturnType<typeof setInterval> | null = null;
  private level = 0;
  private vad: Vad = newVad(0);
  private token = 0;
  private errors = 0;
  private discard = false;
  private manual = false;
  phase: Phase = 'idle';
  active = false;

  constructor(private h: VoiceLiveHandlers) {}

  async start(): Promise<boolean> {
    if (this.active) return true;
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      this.h.onError('Este navegador não grava áudio.', true);
      return false;
    }
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    } catch (e) {
      this.h.onError(micErrorMessage(e), true);
      return false;
    }
    this.active = true;
    this.errors = 0;
    this.mime = pickMime((t) => MediaRecorder.isTypeSupported?.(t) ?? false);
    this.startMeter();
    this.timer = setInterval(() => this.tick(), VL.TICK_MS);
    this.listen();
    return true;
  }

  end(): void {
    if (!this.active) return;
    this.active = false;
    this.token++;
    if (this.timer) clearInterval(this.timer);
    this.timer = null;
    stopSpeaking();
    const r = this.recorder;
    this.recorder = null;
    this.chunks = [];
    if (r && r.state !== 'inactive') {
      this.discard = true;
      r.stop();
    }
    this.stopMeter();
    this.stream?.getTracks().forEach((t) => t.stop());
    this.stream = null;
    this.setPhase('idle');
  }

  /** Botão principal: envia o que já foi dito, ou pula a fala do Pegasus. */
  sendNow(): void {
    if (!this.active) return;
    if (this.phase === 'listening') this.finish(false, true);
    else if (this.phase === 'speaking') {
      stopSpeaking();
      this.listen();
    }
  }

  private setPhase(p: Phase) {
    this.phase = p;
    this.h.onPhase(p);
  }

  private startMeter() {
    try {
      this.ctx = new AudioContext();
      const src = this.ctx.createMediaStreamSource(this.stream as MediaStream);
      this.analyser = this.ctx.createAnalyser();
      this.analyser.fftSize = 256;
      this.analyser.smoothingTimeConstant = 0.78;
      src.connect(this.analyser);
      this.buf = new Float32Array(this.analyser.fftSize);
      if (this.ctx.state === 'suspended') void this.ctx.resume().catch(() => undefined);
    } catch {
      this.stopMeter();
      return;
    }
    const loop = () => {
      if (!this.analyser || !this.buf) return;
      this.analyser.getFloatTimeDomainData(this.buf);
      this.level = nextLevel(this.level, this.buf);
      this.h.onLevel(this.level);
      this.raf = requestAnimationFrame(loop);
    };
    this.raf = requestAnimationFrame(loop);
  }

  private stopMeter() {
    cancelAnimationFrame(this.raf);
    this.raf = 0;
    if (this.ctx && this.ctx.state !== 'closed') void this.ctx.close().catch(() => undefined);
    this.ctx = null;
    this.analyser = null;
    this.buf = null;
    this.level = 0;
    this.h.onLevel(0);
  }

  private listen() {
    if (!this.active || !this.stream) return;
    const t = ++this.token;
    this.chunks = [];
    this.discard = false;
    this.manual = false;
    this.vad = newVad(Date.now());
    let r: MediaRecorder;
    try {
      r = new MediaRecorder(this.stream, this.mime ? { mimeType: this.mime } : undefined);
    } catch {
      this.h.onError('Não foi possível iniciar a gravação.', true);
      this.end();
      return;
    }
    this.recorder = r;
    r.ondataavailable = (e) => e.data.size && this.chunks.push(e.data);
    r.onstop = () => void this.onStop(r, t);
    r.start(250);
    this.setPhase('listening');
  }

  private tick() {
    if (!this.active || this.phase !== 'listening' || this.recorder?.state !== 'recording') return;
    const { vad, action } = vadStep(this.vad, this.level, Date.now());
    this.vad = vad;
    if (action === 'finish') this.finish(false, false);
    else if (action === 'restart') this.finish(true, false);
  }

  private finish(discard: boolean, manual: boolean) {
    const r = this.recorder;
    if (!this.active || !r || r.state !== 'recording') return;
    this.discard = discard;
    this.manual = manual;
    this.phase = 'transcribing';
    r.stop();
  }

  private async onStop(r: MediaRecorder, t: number) {
    if (!this.active || t !== this.token || this.recorder !== r) return;
    this.recorder = null;
    if (this.discard) return this.listen();
    const mime = (r.mimeType || this.mime || 'audio/webm').split(';')[0].trim() || 'audio/webm';
    const blob = new Blob(this.chunks, { type: mime });
    this.chunks = [];
    const duration = Date.now() - this.vad.startedAt;
    const heard = this.vad.speechMs >= VL.MIN_SPEECH_MS || (this.manual && duration >= 700);
    if (!heard || blob.size < 500) return this.listen(); // silêncio: volta a ouvir sem alarde
    this.setPhase('transcribing');
    let text = '';
    try {
      text = await transcribe(blob, mime);
    } catch (e) {
      if (!this.active || t !== this.token) return;
      const code = e instanceof ApiError ? e.code : undefined;
      if (code === 'groq_key_missing' || code === 'groq_unauthorized') {
        this.h.onError((e as Error).message, true, code);
        return this.end();
      }
      this.h.onError((e as Error).message, false, code);
      return this.retryLater(t);
    }
    if (!this.active || t !== this.token) return;
    if (!text) return this.listen();
    this.setPhase('thinking');
    const reply = await this.h.send(text);
    if (!this.active || t !== this.token) return;
    if (!reply) return this.retryLater(t);
    this.errors = 0;
    this.setPhase('speaking');
    const resume = () => this.active && t === this.token && this.listen();
    speak(reply, { onEnd: resume, onError: resume });
  }

  private retryLater(t: number) {
    this.errors++;
    if (this.errors >= 3) {
      this.h.onError('Conversa por voz encerrada depois de falhas seguidas.', true);
      return this.end();
    }
    setTimeout(() => this.active && t === this.token && this.listen(), 1200);
  }
}
