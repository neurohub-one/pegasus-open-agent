import { useEffect, useRef, useState } from 'react';
import { api, type ModoConversa, type RodadaConselho } from '../api';
import type { NoteRef } from '../mention';
import { ETAPA_LABEL, rodadaAcabou } from '../modos';
import { Md } from './Md';

const INTERVALO_MS = 1500;

/** Fase 6: Agente Conselho. A ideia passa por vários modos em fila e o parecer vai para 08-Conselho. */
export function ConselhoView(p: { modos: ModoConversa[]; notes: NoteRef[]; nota?: string; onOpenNote: (path: string) => void }) {
  const [nota, setNota] = useState(p.nota || '');
  const [texto, setTexto] = useState('');
  const [escolhidos, setEscolhidos] = useState<string[]>([]);
  const [estimativa, setEstimativa] = useState<{ chamadas_forte: number; pesquisas_max: number } | null>(null);
  const [rodada, setRodada] = useState<RodadaConselho | null>(null);
  const [respostas, setRespostas] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const timer = useRef<number | null>(null);

  const doConselho = p.modos.filter((m) => m.grupo !== 'livre');

  useEffect(() => {
    api.conselhoEstimativa(escolhidos).then(setEstimativa).catch(() => setEstimativa(null));
  }, [escolhidos.join(',')]);

  useEffect(() => {
    if (!rodada || rodadaAcabou(rodada) || rodada.situacao === 'esperando') return;
    timer.current = window.setTimeout(() => {
      api
        .rodadaConselho(rodada.id)
        .then(setRodada)
        .catch((e: Error) => setError(e.message));
    }, INTERVALO_MS);
    return () => {
      if (timer.current) window.clearTimeout(timer.current);
    };
  }, [rodada]);

  const run = async (fn: () => Promise<RodadaConselho>) => {
    setBusy(true);
    setError('');
    try {
      setRodada(await fn());
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const alternar = (id: string) => setEscolhidos((xs) => (xs.includes(id) ? xs.filter((x) => x !== id) : [...xs, id]));

  return (
    <section className="card conselho">
      <h3>Conselho</h3>
      <p className="muted small">
        Passa a ideia por vários modos em fila (entender, ampliar, questionar), busca os fatos que faltarem e dá a opinião por último. O
        parecer é salvo em 08-Conselho, ligado à nota de origem. Gasta bem mais que uma conversa normal.
      </p>
      {(!rodada || rodadaAcabou(rodada)) && (
        <>
          <div className="field-row">
            <label htmlFor="cons-nota">Ideia</label>
            <select id="cons-nota" value={nota} onChange={(e) => setNota(e.target.value)}>
              <option value="">Descrever aqui</option>
              {p.notes
                .filter((n) => !n.path.startsWith('08-Conselho/'))
                .map((n) => (
                  <option key={n.path} value={n.path}>
                    {n.folder ? `${n.folder} · ` : ''}
                    {n.title}
                  </option>
                ))}
            </select>
          </div>
          {!nota && (
            <textarea
              aria-label="Descreva a ideia"
              rows={3}
              placeholder="Descreva a ideia ou o projeto"
              value={texto}
              onChange={(e) => setTexto(e.target.value)}
            />
          )}
          <fieldset className="cons-modos">
            <legend className="small">Modos (sem marcar nenhum, o Pegasus escolhe)</legend>
            {doConselho.map((m) => (
              <label key={m.id} className="small" title={m.resumo}>
                <input type="checkbox" checked={escolhidos.includes(m.id)} onChange={() => alternar(m.id)} /> {m.nome}
                <span className="muted"> ({ETAPA_LABEL[m.grupo]})</span>
              </label>
            ))}
          </fieldset>
          <div className="doc-actions">
            <button
              type="button"
              className="btn primary"
              disabled={busy || (!nota && texto.trim().length < 10)}
              onClick={() => void run(() => api.conselho({ nota: nota || undefined, texto: nota ? undefined : texto, modos: escolhidos.length ? escolhidos : undefined }))}
            >
              Reunir o Conselho
            </button>
            {estimativa && (
              <span className="muted small">
                Cerca de {estimativa.chamadas_forte} chamadas ao modelo forte
                {estimativa.pesquisas_max ? ` e até ${estimativa.pesquisas_max} pesquisas na web` : ''}.
              </span>
            )}
          </div>
        </>
      )}
      {error && <div className="error" role="alert">{error}</div>}
      {rodada && (
        <div className="cons-rodada" aria-live="polite">
          <p>
            <strong>{rodada.titulo}</strong>
            <span className="muted small"> · {rodada.etapa}</span>
          </p>
          {rodada.motivo && rodada.modos.length > 0 && (
            <p className="muted small">
              Modos: {rodada.modos.join(', ')} ({rodada.motivo})
            </p>
          )}
          {rodada.leituras.map((l, i) => (
            <details key={i}>
              <summary className="small">
                {l.nome} · {ETAPA_LABEL[l.etapa]}
              </summary>
              <Md>{l.texto}</Md>
            </details>
          ))}
          {rodada.situacao === 'esperando' && (
            <div className="cons-perguntas">
              <p>Antes de seguir, o Conselho precisa saber:</p>
              <ul>
                {rodada.perguntas.map((q) => (
                  <li key={q}>{q}</li>
                ))}
              </ul>
              <textarea aria-label="Suas respostas" rows={3} value={respostas} onChange={(e) => setRespostas(e.target.value)} />
              <div className="doc-actions">
                <button
                  type="button"
                  className="btn primary"
                  disabled={busy || !respostas.trim()}
                  onClick={() => void run(() => api.responderConselho(rodada.id, { respostas }))}
                >
                  Responder e seguir
                </button>
                <button type="button" className="btn ghost" disabled={busy} onClick={() => void run(() => api.responderConselho(rodada.id, { seguir: true }))}>
                  Seguir sem responder
                </button>
              </div>
            </div>
          )}
          {rodada.situacao === 'erro' && <div className="error">{rodada.erro}</div>}
          {rodada.avisos.map((a) => (
            <p key={a} className="muted small">
              {a}
            </p>
          ))}
          {rodada.situacao === 'pronto' && (
            <>
              <Md>{rodada.parecer}</Md>
              <button type="button" className="btn" onClick={() => p.onOpenNote(rodada.caminho)}>
                Abrir o parecer salvo
              </button>
            </>
          )}
        </div>
      )}
    </section>
  );
}
