import { PHASE_TEXT, type Phase } from '../voicelive';

interface Props {
  phase: Phase;
  level: number;
  onSendNow: () => void;
  onEnd: () => void;
}

/** Painel da conversa por voz, acima do campo de mensagem. */
export function VoiceLiveView({ phase, level, onSendNow, onEnd }: Props) {
  const [status, sub, action] = PHASE_TEXT[phase === 'idle' ? 'listening' : phase];
  return (
    <div className="voice-live" role="region" aria-label="Conversa por voz">
      <div className={'vl-ring ' + phase} style={{ ['--voice-level' as string]: level.toFixed(3) }} aria-hidden="true">
        <span />
      </div>
      <div className="vl-text" aria-live="polite">
        <strong>{status}</strong>
        <span className="muted">{sub}</span>
      </div>
      <button type="button" className="btn" onClick={onSendNow} disabled={!(phase === 'listening' || phase === 'speaking')}>
        {action}
      </button>
      <button type="button" className="btn ghost" onClick={onEnd}>
        Encerrar
      </button>
    </div>
  );
}
