// Ditado em tempo real (como no app do Claude): as palavras aparecem no campo enquanto a pessoa fala.
// Usa o reconhecimento de voz do próprio Chrome/Edge (Web Speech API). Onde ele não existe ou falha
// (sem internet, permissão negada, outro navegador), o Composer volta para a gravação + Whisper do Groq.

interface Alternativa {
  transcript: string;
}
interface Resultado {
  isFinal: boolean;
  0: Alternativa;
  length: number;
}
interface EventoResultado {
  resultIndex: number;
  results: { length: number; [i: number]: Resultado };
}
interface Reconhecedor {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((e: EventoResultado) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
}
type Construtor = new () => Reconhecedor;

function construtor(): Construtor | null {
  const w = window as unknown as { SpeechRecognition?: Construtor; webkitSpeechRecognition?: Construtor };
  return w.SpeechRecognition || w.webkitSpeechRecognition || null;
}

export function ditadoAoVivoDisponivel(): boolean {
  return typeof window !== 'undefined' && !!construtor();
}

/** Junta o que já estava no campo com o que foi falado (finais + o pedaço ainda em reconhecimento). */
export function juntarDitado(base: string, finais: string, parcial: string): string {
  const falado = `${finais} ${parcial}`.replace(/\s+/g, ' ').trim();
  if (!falado) return base;
  const b = base.replace(/\s+$/, '');
  return b ? `${b} ${falado}` : falado.charAt(0).toUpperCase() + falado.slice(1);
}

export const ERROS_DITADO: Record<string, string> = {
  'not-allowed': 'O navegador bloqueou o microfone. Libere o microfone para este site e tente de novo.',
  'service-not-allowed': 'O navegador bloqueou o ditado. Libere o microfone para este site e tente de novo.',
  'audio-capture': 'Não achei um microfone neste computador.',
};

export interface Ditado {
  parar: () => void;
}

/**
 * Começa a ouvir. `onTexto(finais, parcial)` chega a cada pedaço reconhecido. `onFim(erro?)` chega uma vez,
 * quando a escuta termina (pela pessoa ou pelo navegador). Erros que pedem a gravação de reserva vêm com
 * `reserva = true` (sem internet, serviço indisponível).
 */
export function iniciarDitado(opts: {
  onTexto: (finais: string, parcial: string) => void;
  onFim: (erro?: { codigo: string; reserva: boolean }) => void;
  lang?: string;
}): Ditado | null {
  const C = construtor();
  if (!C) return null;
  const r = new C();
  r.lang = opts.lang || 'pt-BR';
  r.continuous = true;
  r.interimResults = true;
  let finais = '';
  let erro: { codigo: string; reserva: boolean } | undefined;
  let parando = false;
  r.onresult = (e) => {
    let parcial = '';
    for (let i = e.resultIndex; i < e.results.length; i++) {
      const res = e.results[i];
      if (res.isFinal) finais = `${finais} ${res[0].transcript}`.trim();
      else parcial += res[0].transcript;
    }
    opts.onTexto(finais, parcial);
  };
  r.onerror = (e) => {
    if (e.error === 'no-speech' || e.error === 'aborted') return;
    erro = { codigo: e.error, reserva: !(e.error in ERROS_DITADO) };
  };
  r.onend = () => {
    // O Chrome encerra sozinho depois de um silêncio: se a pessoa não parou, continua ouvindo.
    if (!parando && !erro) {
      try {
        r.start();
        return;
      } catch {
        // não deu para reabrir: termina aqui
      }
    }
    opts.onFim(erro);
  };
  try {
    r.start();
  } catch {
    return null;
  }
  return {
    parar: () => {
      parando = true;
      r.stop();
    },
  };
}
