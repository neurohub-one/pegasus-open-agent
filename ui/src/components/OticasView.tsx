import { useEffect, useState } from 'react';
import { api, type SessaoOticas } from '../api';
import type { NoteRef } from '../mention';
import { rodadaAcabou } from '../modos';
import { Md } from './Md';

/** Fase 6: questionamento por óticas. O modelo forte escolhe os olhares e as perguntas essenciais; as de dados
 * vão para a pesquisa e as suas ficam aqui. No fim, o veredito de viabilidade vai para 08-Conselho. */
export function OticasView(p: { notes: NoteRef[]; nota?: string; onOpenNote: (path: string) => void }) {
  const [nota, setNota] = useState(p.nota || '');
  const [texto, setTexto] = useState('');
  const [sessao, setSessao] = useState<SessaoOticas | null>(null);
  const [respostas, setRespostas] = useState<Record<string, string>>({});
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!sessao || rodadaAcabou(sessao)) return;
    const t = window.setTimeout(() => {
      api
        .sessaoOticas(sessao.id)
        .then(setSessao)
        .catch((e: Error) => setError(e.message));
    }, 1500);
    return () => window.clearTimeout(t);
  }, [sessao]);

  const run = async (fn: () => Promise<SessaoOticas>) => {
    setBusy(true);
    setError('');
    try {
      setSessao(await fn());
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const respondidas = sessao ? sessao.oticas.flatMap((o) => o.perguntas).filter((q) => q.resposta || respostas[q.id]?.trim()).length : 0;
  const total = sessao ? sessao.oticas.flatMap((o) => o.perguntas).length : 0;

  return (
    <section className="card conselho">
      <h3>Questionamento por óticas</h3>
      <p className="muted small">
        Antes de construir uma ideia: o Pegasus escolhe os olhares que importam (econômico, cultural, científico…), faz as perguntas
        essenciais, pesquisa as de dados e dá o veredito de viabilidade.
      </p>
      {(!sessao || rodadaAcabou(sessao)) && (
        <>
          <div className="field-row">
            <label htmlFor="ot-nota">Ideia</label>
            <select id="ot-nota" value={nota} onChange={(e) => setNota(e.target.value)}>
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
          {!nota && <textarea aria-label="Descreva a ideia" rows={3} value={texto} onChange={(e) => setTexto(e.target.value)} />}
          <div className="doc-actions">
            <button
              type="button"
              className="btn primary"
              disabled={busy || (!nota && texto.trim().length < 10)}
              onClick={() => {
                setRespostas({});
                void run(() => api.oticas(nota ? { nota } : { texto }));
              }}
            >
              Questionar a ideia
            </button>
          </div>
        </>
      )}
      {error && <div className="error" role="alert">{error}</div>}
      {sessao && (
        <div className="cons-rodada" aria-live="polite">
          <p>
            <strong>{sessao.titulo}</strong>
            <span className="muted small">
              {' '}
              · {sessao.etapa}
              {total ? ` · ${respondidas} de ${total} respondidas` : ''}
            </span>
          </p>
          {sessao.oticas.map((o) => (
            <div key={o.nome} className="otica">
              <h4>
                {o.nome} {o.por_que && <span className="muted small">· {o.por_que}</span>}
              </h4>
              {o.perguntas.map((q) => (
                <div key={q.id} className="field-row">
                  <label htmlFor={q.id}>{q.pergunta}</label>
                  {q.tipo === 'dados' ? (
                    <span className="muted small">{q.fontes.length ? `pesquisada (${q.fontes.join(', ')})` : 'a pesquisa responde'}</span>
                  ) : sessao.situacao === 'esperando' ? (
                    <input id={q.id} value={respostas[q.id] ?? q.resposta} onChange={(e) => setRespostas({ ...respostas, [q.id]: e.target.value })} />
                  ) : (
                    <span className="small">{q.resposta || 'em aberto'}</span>
                  )}
                </div>
              ))}
            </div>
          ))}
          {sessao.situacao === 'esperando' && (
            <div className="doc-actions">
              <button type="button" className="btn ghost" disabled={busy} onClick={() => void run(() => api.responderOticas(sessao.id, respostas))}>
                Guardar respostas
              </button>
              <button type="button" className="btn primary" disabled={busy} onClick={() => void run(() => api.responderOticas(sessao.id, respostas, true))}>
                Concluir (o que faltar fica em aberto)
              </button>
            </div>
          )}
          {sessao.situacao === 'erro' && <div className="error">{sessao.erro}</div>}
          {sessao.avisos.map((a) => (
            <p key={a} className="muted small">
              {a}
            </p>
          ))}
          {sessao.situacao === 'pronto' && (
            <>
              <Md>{sessao.conclusao}</Md>
              <button type="button" className="btn" onClick={() => p.onOpenNote(sessao.caminho)}>
                Abrir o questionamento salvo
              </button>
            </>
          )}
        </div>
      )}
    </section>
  );
}
