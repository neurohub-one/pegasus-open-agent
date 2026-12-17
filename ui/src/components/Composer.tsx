import { useEffect, useRef, useState } from 'react';
import type { Mode } from '../api';

interface Props {
  busy: boolean;
  onSend: (text: string, mode: Mode) => void;
}

export function Composer({ busy, onSend }: Props) {
  const [text, setText] = useState('');
  const [mode, setMode] = useState<Mode>('rapido');
  const ref = useRef<HTMLTextAreaElement>(null);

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
          placeholder="Anote, avalie ou decida uma ideia…"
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
          <div className="seg" role="group" aria-label="Modo">
            <button type="button" aria-pressed={mode === 'rapido'} onClick={() => setMode('rapido')}>
              Rápido
            </button>
            <button type="button" aria-pressed={mode === 'avaliar'} onClick={() => setMode('avaliar')}>
              Avaliar
            </button>
          </div>
          <div className="spacer" />
          <button type="button" className="send" onClick={send} disabled={busy || !text.trim()}>
            {busy ? 'Respondendo…' : 'Enviar'}
          </button>
        </div>
      </div>
    </div>
  );
}
