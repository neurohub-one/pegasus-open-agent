import { useCallback, useEffect, useState } from 'react';
import { api, ApiError, type OcAgent, type OcRun, type OcSession } from '../api';
import { fmtDuration, fmtTime, isActive, mergeAgents, overallStatus, runDuration, STATUS_LABEL, summaryAction } from '../ocpanel';

const FAST_MS = 2500;
const SLOW_MS = 20000;
const n = (v?: number) => (v ?? 0).toLocaleString('pt-BR');

function alertInfo(a: unknown): { text: string; error: boolean } {
  if (typeof a === 'string') return { text: a, error: false };
  const o = (a || {}) as Record<string, unknown>;
  return { text: String(o.message || o.text || o.error || JSON.stringify(o)), error: /err/i.test(String(o.level || o.type || '')) };
}

interface Props {
  agents: OcAgent[];
  runId: string | null;
  onOpenNote: (path: string) => void;
  onVaultChanged: () => void;
  onNewSpec: () => void;
}

/** Painel ao vivo das execuções de SPEC: os 7 agentes, linha do tempo, envios e resumo da entrega. */
export function OcPanelView({ agents, runId, onOpenNote, onVaultChanged, onNewSpec }: Props) {
  const [selected, setSelected] = useState<string | null>(runId);
  const [runs, setRuns] = useState<OcRun[]>([]);
  const [live, setLive] = useState<OcSession | null>(null);
  const [updated, setUpdated] = useState<number | null>(null);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const [tick, setTick] = useState(0);

  useEffect(() => setSelected(runId), [runId]);

  const run = (selected ? runs.find((r) => r.run_id === selected) : runs[0]) || null;
  const status = overallStatus(run, live);

  const load = useCallback(async () => {
    try {
      const d = await api.ocStatus(selected);
      setRuns(d.runs || []);
      setLive(d.live || null);
      setUpdated(Date.now());
      setError('');
      return overallStatus((selected ? d.runs.find((r) => r.run_id === selected) : d.runs[0]) || null, d.live);
    } catch (e) {
      if (e instanceof ApiError && e.status === 404 && selected) setSelected(null);
      else setError(e instanceof ApiError && e.status === 501 ? 'O módulo OpenCode não está instalado.' : (e as Error).message);
      return 'error';
    }
  }, [selected]);

  useEffect(() => {
    let alive = true;
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      const st = await load();
      if (alive) timer = setTimeout(poll, isActive(st) ? FAST_MS : SLOW_MS);
    };
    void poll();
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [load, tick]);

  const summary = async () => {
    if (!run) return;
    if (run.summary_path) return onOpenNote(run.summary_path);
    setSaving(true);
    try {
      const d = await api.ocSaveSummary(run.run_id);
      onVaultChanged();
      setRuns((rs) => rs.map((r) => (r.run_id === run.run_id ? { ...r, summary_path: d.summary_path } : r)));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const action = summaryAction(run, status);
  const totals = live?.totals || {};
  const timeline = (live?.timeline || []).slice(-40).reverse();
  const labelOf = (id?: string) => agents.find((a) => a.id === id)?.label || id || '';

  return (
    <div className="doc oc-panel">
      <div className="doc-head">
        <div className="doc-titles">
          <h2>{live?.title || (run ? `[Pegasus] ${run.title}` : 'Nenhuma execução ainda')}</h2>
          <span className="doc-path">{updated ? `Atualizado às ${fmtTime(updated)}` : 'Carregando…'}</span>
        </div>
        <div className="doc-actions">
          {action && (
            <button type="button" className="btn primary" onClick={() => void summary()} disabled={saving}>
              {action === 'open' ? 'Abrir resumo' : saving ? 'Salvando…' : 'Salvar resumo no Vault'}
            </button>
          )}
          <button type="button" className="btn" onClick={onNewSpec}>
            Novo SPEC
          </button>
          <button type="button" className="btn ghost" onClick={() => setTick((t) => t + 1)}>
            Atualizar
          </button>
        </div>
      </div>

      {error && <div className="error" role="alert">{error}</div>}

      <div className="oc-stats">
        <div className="oc-stat">
          <span>Status</span>
          <strong>
            <span className={'status-dot ' + (isActive(status) ? 'working' : status)} /> {STATUS_LABEL[status] || status}
          </strong>
        </div>
        <div className="oc-stat">
          <span>Duração</span>
          <strong>{fmtDuration(runDuration(run, live))}</strong>
        </div>
        <div className="oc-stat">
          <span>Tokens</span>
          <strong>
            {n(totals.tokens_in)} / {n(totals.tokens_out)}
          </strong>
        </div>
        <div className="oc-stat">
          <span>Ativos</span>
          <strong>{totals.working_count ?? 0}</strong>
        </div>
      </div>

      {(live?.alerts || []).map((a, i) => {
        const { text, error: isErr } = alertInfo(a);
        return (
          <div key={i} className={isErr ? 'error' : 'oc-alert'} role={isErr ? 'alert' : undefined}>
            {text}
          </div>
        );
      })}
      {run?.status === 'error' && run.exit_code != null && !live?.alerts?.length && (
        <div className="error">O OpenCode terminou com código {run.exit_code}.</div>
      )}

      <section aria-label="Agentes">
        <h3>Agentes</h3>
        <div className="agent-grid">
          {mergeAgents(agents, live?.agents).map((a) => {
            const st = a.live ? a.status || 'idle' : 'idle';
            return (
              <div key={a.id} className={'agent-card ' + st}>
                <div className="agent-head">
                  <span className={'status-dot ' + (isActive(st) ? 'working' : st)} />
                  <strong>{a.label}</strong>
                  <span className="muted">{STATUS_LABEL[st] || st}</span>
                </div>
                <div className="muted small">
                  {[a.model, a.live && a.duration_sec != null ? fmtDuration(a.duration_sec) : null].filter(Boolean).join(' · ') || a.role}
                </div>
                {a.latest_text && <p className="agent-text">{a.latest_text}</p>}
                {!!a.tools?.length && (
                  <div className="chips">
                    {a.tools.slice(-4).map((t, i) => (
                      <span key={i} className="chip small">
                        {t.name}
                        {t.status ? ` · ${t.status}` : ''}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </section>

      <section aria-label="Linha do tempo">
        <h3>Linha do tempo</h3>
        {timeline.length ? (
          <ol className="timeline">
            {timeline.map((t, i) => (
              <li key={i}>
                <span className="t-time">{fmtTime(t.ts)}</span>
                <span>
                  {t.agent && <b>{labelOf(t.agent)}: </b>}
                  {t.type === 'delegation' ? '↪ ' : ''}
                  {t.label}
                </span>
              </li>
            ))}
          </ol>
        ) : (
          <p className="muted">Sem eventos ainda.</p>
        )}
      </section>

      <section aria-label="Envios">
        <h3>Envios do Pegasus</h3>
        {runs.length ? (
          <ul className="chat-list">
            {runs.map((r) => (
              <li key={r.run_id}>
                <button
                  type="button"
                  className={'chat-item' + (run?.run_id === r.run_id ? ' active' : '')}
                  title={r.spec_path || ''}
                  onClick={() => setSelected(r.run_id)}
                >
                  <span className={'status-dot ' + (isActive(r.status || '') ? 'working' : r.status || 'idle')} />
                  <span>{r.title || r.run_id}</span>
                  <small className="muted">
                    {r.agent} · {r.started_at ? new Date(r.started_at).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' }) : ''}
                  </small>
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted">Nenhum envio feito pelo Pegasus ainda.</p>
        )}
      </section>
    </div>
  );
}
