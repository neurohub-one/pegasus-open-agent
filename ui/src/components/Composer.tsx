import { useEffect, useRef, useState } from 'react';
import type { Mode, OcAgent } from '../api';
import { micErrorMessage, startRecording, transcribe, type Recording } from '../voice';

interface Props {
  busy: boolean;
  autoSendVoice: boolean;
  /** Projeto OpenCode: escolhe o agente no lugar do modo. */
  agents?: OcAgent[];
  agent?: string;
  onAgent?: (id: string) => void;
  onSend: (text: string, mode: Mode) => void;
  onError: (message: string) => void;
}

export function Composer({ busy, autoSendVoice, agents, agent, onAgent, onSend, onError }: Props) {
  const [text, setText] = useState('');
  const [mode, setMode] = useState<Mode>('rapido');
  const ref = useRef<HTMLTextAreaElement>(null);
  const rec = useRef<Recording | null>(null);
  const [voice, setVoice] = useState<'idle' | 'recording' | 'transcribing'>('idle');
  const [seconds, setSeconds] = useState(0);

  useEffect(() => {
    if (voice !== 'recording') return;
    setSeconds(0);
    const t = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(t);
  }, [voice]);

  useEffect(() => () => rec.current?.cancel(), []);

  const toggleMic = async () => {
    if (voice === 'recording') {
      rec.current?.stop();
      return;
    }
    if (voice !== 'idle') return;
    try {
      rec.current = await startRecording(async (blob, mime) => {
        rec.current = null;
        if (!blob) {
          setVoice('idle');
          return;
        }
        setVoice('transcribing');
        try {
          const heard = await transcribe(blob, mime);
          if (!heard) {
            onError('Não entendi nada na gravação. Tente falar mais perto do microfone.');
            return;
          }
          const full = text.trimEnd() ? `${text.trimEnd()} ${heard}` : heard;
          if (autoSendVoice && !busy) {
            onSend(full, mode);
            setText('');
          } else {
            setText(full);
            ref.current?.focus();
          }
        } catch (e) {
          onError((e as Error).message);
        } finally {
          setVoice('idle');
        }
      });
      setVoice('recording');
    } catch (e) {
      onError(e instanceof DOMException ? micErrorMessage(e) : (e as Error).message);
      setVoice('idle');
    }
  };

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${el.scrollHeight}px`;
  }, [text]);

  const send = () => {
    const t = text.trim();
    if (!t || busy) return;
    onSend(t, mode);
    setText('');
  };

  return (
    <div className="composer">
      <div className="composer-box">
        <textarea
          ref={ref}
          rows={1}
          value={text}
          placeholder={
            voice === 'transcribing'
              ? 'Transcrevendo sua voz…'
              : agents
                ? 'Descreva a tarefa para o OpenCode…'
                : 'Anote, avalie ou decida uma ideia…'
          }
          aria-label="Mensagem"
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              send();
            }
          }}
        />
        <div className="composer-row">
          {agents ? (
            <select className="agent-select" aria-label="Agente do OpenCode" value={agent} onChange={(e) => onAgent?.(e.target.value)}>
              {agents.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.label}
                  {a.role ? ` · ${a.role}` : ''}
                </option>
              ))}
            </select>
          ) : (
            <div className="seg" role="group" aria-label="Modo">
              <button type="button" aria-pressed={mode === 'rapido'} onClick={() => setMode('rapido')}>
                Rápido
              </button>
              <button type="button" aria-pressed={mode === 'avaliar'} onClick={() => setMode('avaliar')}>
                Avaliar
              </button>
            </div>
          )}
          <div className="spacer" />
          {voice === 'recording' && (
            <span className="rec-time" aria-live="polite">
              ● {Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, '0')}
            </span>
          )}
          <button
            type="button"
            className={'mic' + (voice === 'recording' ? ' on' : '')}
            onClick={() => void toggleMic()}
            disabled={voice === 'transcribing'}
            aria-pressed={voice === 'recording'}
            aria-label={voice === 'recording' ? 'Parar e transcrever' : 'Falar'}
            title={voice === 'recording' ? 'Parar e transcrever' : voice === 'transcribing' ? 'Transcrevendo…' : 'Falar (Groq Whisper)'}
          >
            {voice === 'transcribing' ? '…' : '🎙'}
          </button>
          <button type="button" className="send" onClick={send} disabled={busy || !text.trim()}>
            {busy ? 'Respondendo…' : 'Enviar'}
          </button>
        </div>
      </div>
    </div>
  );
}
