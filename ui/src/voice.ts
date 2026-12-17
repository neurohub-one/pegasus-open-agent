// Gravação do microfone (MediaRecorder) e transcrição pelo Pegasus (/api/transcribe, Groq Whisper).
import { ApiError } from './api';

const TYPES = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus', 'audio/mp4'];
export const MAX_REC_MS = 10 * 60 * 1000;

export function pickMime(isSupported: (t: string) => boolean): string {
  return TYPES.find((t) => isSupported(t)) || '';
}

export function extFor(mime: string): string {
  return mime.includes('ogg') ? 'ogg' : mime.includes('mp4') ? 'm4a' : mime.includes('wav') ? 'wav' : 'webm';
}

export function micErrorMessage(err: unknown): string {
  switch ((err as { name?: string } | null)?.name) {
    case 'NotAllowedError':
    case 'SecurityError':
      return 'Permissão do microfone negada. Libere o acesso no cadeado da janela ou em Configurações do Windows > Privacidade > Microfone.';
    case 'NotFoundError':
    case 'OverconstrainedError':
      return 'Nenhum microfone encontrado.';
    case 'NotReadableError':
      return 'O microfone está em uso por outro programa.';
    default:
      return 'Não foi possível acessar o microfone.';
  }
}

export async function transcribe(blob: Blob, mime: string): Promise<string> {
  let res: Response;
  try {
    res = await fetch('/api/transcribe', {
      method: 'POST',
      cache: 'no-store',
      headers: { 'Content-Type': mime, 'X-Filename': `gravacao.${extFor(mime)}` },
      body: blob,
    });
  } catch {
    throw new ApiError('Servidor do Pegasus indisponível. Ele está rodando?', 0, 'offline');
  }
  const data = (await res.json().catch(() => null)) as { text?: string; error?: string; code?: string } | null;
  if (!res.ok) throw new ApiError(data?.error || `Erro HTTP ${res.status}`, res.status, data?.code);
  return String(data?.text || '').trim();
}

export interface Recording {
  stop: () => void;
  cancel: () => void;
}

/** Começa a gravar; `onDone` recebe o áudio ao parar (ou null se cancelado ou curto demais). */
export async function startRecording(onDone: (blob: Blob | null, mime: string) => void): Promise<Recording> {
  if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
    throw new Error('Este navegador não grava áudio.');
  }
  const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
  const mime = pickMime((t) => MediaRecorder.isTypeSupported?.(t) ?? false);
  const rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
  const chunks: Blob[] = [];
  const started = Date.now();
  let cancelled = false;
  const limit = setTimeout(() => rec.state !== 'inactive' && rec.stop(), MAX_REC_MS);
  rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
  rec.onstop = () => {
    clearTimeout(limit);
    stream.getTracks().forEach((t) => t.stop());
    const type = ((rec.mimeType || mime || 'audio/webm').split(';')[0] || 'audio/webm').trim();
    const blob = new Blob(chunks, { type });
    const short = Date.now() - started < 700 || blob.size < 500;
    onDone(cancelled || short ? null : blob, type);
  };
  rec.start(250);
  return {
    stop: () => rec.state !== 'inactive' && rec.stop(),
    cancel: () => {
      cancelled = true;
      if (rec.state !== 'inactive') rec.stop();
    },
  };
}
