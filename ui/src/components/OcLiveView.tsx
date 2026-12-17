import type { OcLive } from '../api';

const n = (v?: number) => (v ?? 0).toLocaleString('pt-BR');

function alertText(a: unknown): string {
  if (typeof a === 'string') return a;
  if (a && typeof a === 'object') {
    const o = a as Record<string, unknown>;
    return String(o.message || o.text || o.error || JSON.stringify(o));
  }
  return String(a);
}

/** Bloco "OpenCode trabalhando" enquanto a sessão responde (atualizado a cada 2,5 s). */
export function OcLiveView({ live }: { live: OcLive | null }) {
  const agents = live?.active_agents?.length ? live.active_agents.join(', ') : live?.agent || 'OpenCode';
  return (
    <div className="msg assistant">
      <div className="oc-live" aria-live="polite">
        <div className="oc-live-head">
          <span className="status-dot working" />
          <strong>{live ? `${agents} trabalhando` : 'Enviando ao OpenCode'}</strong>
          {live && (
            <span className="meta">
              {Math.round(live.duration_sec ?? 0)} s · {n(live.tokens_in)} / {n(live.tokens_out)} tokens
            </span>
          )}
        </div>
        {live?.partial_text && <pre className="oc-partial">{live.partial_text}</pre>}
        {(live?.alerts || []).map((a, i) => (
          <div key={i} className="err-text">
            {alertText(a)}
          </div>
        ))}
      </div>
    </div>
  );
}
