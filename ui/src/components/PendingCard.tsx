import { useMemo, useState } from 'react';
import { api, ApiError, type Action } from '../api';
import { collapse, diffLines } from '../diff';

// Mesma chave da tela antiga: o que foi aplicado ou descartado lá aparece igual aqui.
const LS_KEY = 'pegasus.pendingUpdates';
type Settled = 'applied' | 'discarded';

function readStatus(key: string): Settled | null {
  try {
    const map = JSON.parse(localStorage.getItem(LS_KEY) || '{}');
    return map && typeof map === 'object' ? map[key] || null : null;
  } catch {
    return null;
  }
}

function writeStatus(key: string, status: Settled) {
  try {
    const map = JSON.parse(localStorage.getItem(LS_KEY) || '{}') || {};
    map[key] = status;
    const keys = Object.keys(map);
    if (keys.length > 300) for (const k of keys.slice(0, keys.length - 300)) delete map[k];
    localStorage.setItem(LS_KEY, JSON.stringify(map));
  } catch {
    // sem localStorage: o estado vale só nesta janela
  }
}

interface Props {
  messageId: string;
  pending: Action & { path: string; old_content: string; new_content: string; memoria?: boolean };
  onOpenNote: (path: string) => void;
  onApplied: () => void;
}

export function PendingCard({ messageId, pending, onOpenNote, onApplied }: Props) {
  const key = `${messageId || 'novo'}|${pending.path}`;
  const [settled, setSettled] = useState<Settled | null>(() => readStatus(key));
  const [busy, setBusy] = useState(false);
  const [conflict, setConflict] = useState(false);
  const [error, setError] = useState('');
  const lines = useMemo(() => diffLines(pending.old_content, pending.new_content), [pending]);
  const rows = useMemo(() => collapse(lines), [lines]);
  const added = lines.filter((l) => l.op === '+').length;
  const removed = lines.filter((l) => l.op === '-').length;

  const settle = (s: Settled) => {
    writeStatus(key, s);
    setSettled(s);
  };

  const apply = async (force = false) => {
    setBusy(true);
    setError('');
    try {
      let current: string | null = null;
      try {
        current = pending.memoria ? (await api.readMemory()).content : (await api.readNote(pending.path)).content;
      } catch (e) {
        if (!(e instanceof ApiError) || e.status !== 404) throw e;
      }
      if (current === null) {
        setError('A nota não existe mais no Vault. Nada foi aplicado.');
        return;
      }
      if (current !== pending.old_content && !force) {
        setConflict(true);
        return;
      }
      try {
        // O servidor confere de novo: se a nota (ou a memória) mudou entre a leitura acima e agora, recusa.
        const base = force ? undefined : pending.old_content;
        if (pending.memoria) await api.saveMemory(pending.new_content, base);
        else await api.updateNote(pending.path, pending.new_content, base);
      } catch (e) {
        if (e instanceof ApiError && e.status === 409 && !force) {
          setConflict(true);
          return;
        }
        throw e;
      }
      settle('applied');
      onApplied();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className={'pending' + (settled ? ` settled ${settled}` : '')}>
      <div className="pending-head">
        <div className="pending-title">
          <span className="pending-kicker">
            {pending.memoria ? 'Linha proposta para a sua memória (você não pediu para lembrar disso)' : 'Alteração proposta numa nota existente'}
          </span>
          {pending.memoria ? (
            <span>{pending.path}</span>
          ) : (
            <button type="button" className="link" onClick={() => onOpenNote(pending.path)} title="Abrir a nota atual">
              {pending.path}
            </button>
          )}
        </div>
        <span className="pending-count">+{added} / −{removed}</span>
      </div>
      {settled !== 'discarded' && (
        <div className="diff" role="region" aria-label="Diferenças">
          {rows.map((r, i) =>
            r.op === 'skip' ? (
              <div key={i} className="diff-line skip">
                … {r.count} linha{r.count > 1 ? 's' : ''} sem alteração
              </div>
            ) : (
              <div key={i} className={'diff-line ' + (r.op === '+' ? 'add' : r.op === '-' ? 'del' : 'ctx')}>
                <span className="diff-op">{r.op}</span>
                <span>{r.text || ' '}</span>
              </div>
            ),
          )}
        </div>
      )}
      {error && <div className="err-text">{error}</div>}
      <div className="pending-actions">
        {settled ? (
          <span className="muted">
            {settled === 'applied'
              ? pending.memoria ? 'Gravado na memória.' : 'Alteração aplicada no Vault.'
              : 'Alteração descartada.'}
          </span>
        ) : conflict ? (
          <>
            <span className="err-text">A nota mudou desde a proposta. Aplicar vai substituir a versão atual inteira.</span>
            <div className="spacer" />
            <button type="button" className="btn ghost" onClick={() => setConflict(false)} disabled={busy}>
              Cancelar
            </button>
            <button type="button" className="btn danger" onClick={() => void apply(true)} disabled={busy}>
              Aplicar mesmo assim
            </button>
          </>
        ) : (
          <>
            <div className="spacer" />
            <button type="button" className="btn ghost" onClick={() => settle('discarded')} disabled={busy}>
              Descartar
            </button>
            <button type="button" className="btn primary" onClick={() => void apply()} disabled={busy}>
              {busy ? 'Aplicando…' : pending.memoria ? 'Gravar na memória' : 'Aplicar alteração'}
            </button>
          </>
        )}
      </div>
    </div>
  );
}
