import { useEffect, useState } from 'react';
import { api, type FonteResumo, type ModoConversa, type ReferenciaModo } from '../api';
import type { NoteRef } from '../mention';
import { BASE_LABEL, GRUPO_LABEL, ordenarReferencias } from '../modos';
import { ConselhoView } from './ConselhoView';
import { OticasView } from './OticasView';

const VAZIA = { titulo: '', autor: '', ano: '', url: '', tipo: 'livro' as ReferenciaModo['tipo'], base: 'mista' as ReferenciaModo['base'] };

function Referencia(p: {
  r: ReferenciaModo;
  fontes: FonteResumo[];
  busy: boolean;
  onMudar: (m: { situacao?: ReferenciaModo['situacao']; fonte?: string }) => void;
  onApagar: () => void;
}) {
  const { r } = p;
  return (
    <li className={'ref-item ref-' + r.situacao}>
      <div>
        <strong>{r.titulo}</strong>
        {r.autor && <span>, {r.autor}</span>}
        {r.ano && <span className="muted"> ({r.ano})</span>}
        <span className="muted small">
          {' '}
          · {r.tipo} · {BASE_LABEL[r.base]} · {r.origem === 'hyper' ? 'sugerida pela pesquisa' : 'adicionada por você'}
        </span>
        {r.motivo && <p className="muted small">{r.motivo}</p>}
        {r.url && (
          <a className="small" href={r.url} target="_blank" rel="noreferrer noopener">
            fonte da sugestão
          </a>
        )}
      </div>
      <div className="ref-acoes">
        {r.situacao !== 'aprovada' && (
          <button type="button" className="btn small" disabled={p.busy} onClick={() => p.onMudar({ situacao: 'aprovada' })}>
            Aprovar
          </button>
        )}
        {r.situacao !== 'recusada' && (
          <button type="button" className="btn ghost small" disabled={p.busy} onClick={() => p.onMudar({ situacao: 'recusada' })}>
            Recusar
          </button>
        )}
        {r.situacao === 'aprovada' && (
          <select
            aria-label="Fonte da biblioteca"
            value={r.fonte}
            disabled={p.busy}
            onChange={(e) => p.onMudar({ fonte: e.target.value })}
            title="As fichas desta fonte entram na conversa quando o modo está ativo"
          >
            <option value="">Sem fonte na biblioteca</option>
            {p.fontes.map((f) => (
              <option key={f.slug} value={f.slug}>
                {f.livro}
              </option>
            ))}
          </select>
        )}
        <button type="button" className="link small" disabled={p.busy} onClick={p.onApagar}>
          Apagar
        </button>
      </div>
    </li>
  );
}

function Modo(p: { m: ModoConversa; fontes: FonteResumo[]; onUsar: () => void; onMudou: () => Promise<void> }) {
  const { m } = p;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [info, setInfo] = useState('');
  const [form, setForm] = useState<typeof VAZIA | null>(null);

  const run = async (fn: () => Promise<unknown>, ok = '') => {
    setBusy(true);
    setError('');
    setInfo('');
    try {
      const r = await fn();
      setInfo(typeof r === 'string' ? r : ok);
      await p.onMudou();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const pesquisar = () =>
    run(async () => {
      const r = await api.pesquisarReferencias(m.id);
      const extra = r.descartadas ? ` ${r.descartadas} sem fonte no relatório foram descartadas.` : '';
      return r.novas.length ? `${r.novas.length} referência(s) sugerida(s). Aprove as que valem.${extra}` : `Nenhuma referência nova.${extra}`;
    });

  return (
    <section className="card modo-card">
      <header className="ficha-head">
        <strong>{m.nome}</strong>
        <span className="ficha-papel">{GRUPO_LABEL[m.grupo]}</span>
        <span className="spacer" />
        <button type="button" className="btn small" onClick={p.onUsar}>
          Usar na conversa
        </button>
      </header>
      <p>{m.resumo}</p>
      <details>
        <summary className="small">Molde do modo</summary>
        <dl className="ficha-dl">
          <dt>Propósito</dt>
          <dd>{m.proposito}</dd>
          {m.quando_usar && (
            <>
              <dt>Quando usar</dt>
              <dd>{m.quando_usar}</dd>
            </>
          )}
          <dt>Perguntas-guia</dt>
          <dd>
            <ul>
              {m.perguntas.map((q) => (
                <li key={q}>{q}</li>
              ))}
            </ul>
          </dd>
          <dt>Formato</dt>
          <dd className="pre-line">{m.formato}</dd>
          <dt>Limites</dt>
          <dd>
            <ul>
              {m.limites.map((l) => (
                <li key={l}>{l}</li>
              ))}
            </ul>
          </dd>
        </dl>
      </details>
      <h4>
        Referências oficiais <span className="muted small">({m.aprovadas} aprovada(s), {m.sugeridas} esperando você)</span>
      </h4>
      {m.referencias.length === 0 && (
        <p className="muted small">
          Nenhuma ainda. A pesquisa busca obras sobre: {m.temas_referencia.join('; ')}.
        </p>
      )}
      <ul className="ref-lista">
        {ordenarReferencias(m.referencias).map((r) => (
          <Referencia
            key={r.id}
            r={r}
            fontes={p.fontes}
            busy={busy}
            onMudar={(mud) => void run(() => api.mudarReferencia(m.id, r.id, mud))}
            onApagar={() => void run(() => api.apagarReferencia(m.id, r.id))}
          />
        ))}
      </ul>
      {error && <div className="error" role="alert">{error}</div>}
      {info && <div className="info" role="status">{info}</div>}
      {form ? (
        <div className="ref-form">
          <input aria-label="Título" placeholder="Título" value={form.titulo} onChange={(e) => setForm({ ...form, titulo: e.target.value })} />
          <input aria-label="Autor" placeholder="Autor" value={form.autor} onChange={(e) => setForm({ ...form, autor: e.target.value })} />
          <input aria-label="Ano" placeholder="Ano" value={form.ano} onChange={(e) => setForm({ ...form, ano: e.target.value })} />
          <select aria-label="Base" value={form.base} onChange={(e) => setForm({ ...form, base: e.target.value as ReferenciaModo['base'] })}>
            <option value="cientifica">Base científica</option>
            <option value="mista">Base mista</option>
            <option value="opiniao">Opinião do autor</option>
          </select>
          <button
            type="button"
            className="btn small"
            disabled={busy || !form.titulo.trim()}
            onClick={() =>
              void run(async () => {
                await api.novaReferencia(m.id, { ...form, aprovar: true });
                setForm(null);
              }, 'Referência aprovada.')
            }
          >
            Adicionar e aprovar
          </button>
          <button type="button" className="link small" onClick={() => setForm(null)}>
            Cancelar
          </button>
        </div>
      ) : (
        <div className="doc-actions">
          <button type="button" className="btn ghost small" disabled={busy} onClick={() => void pesquisar()}>
            {busy ? 'Pesquisando…' : 'Pesquisar referências (Hyper Research)'}
          </button>
          <button type="button" className="btn ghost small" disabled={busy} onClick={() => setForm({ ...VAZIA })}>
            Adicionar à mão
          </button>
        </div>
      )}
    </section>
  );
}

/** Fase 6: os 8 modos de conversa, o molde de cada um e as referências oficiais que você aprova. */
export function ModosView(p: { onUsar: (id: string) => void; nota?: string; notes: NoteRef[]; onOpenNote: (path: string) => void }) {
  const { onUsar } = p;
  const [modos, setModos] = useState<ModoConversa[] | null>(null);
  const [fontes, setFontes] = useState<FonteResumo[]>([]);
  const [error, setError] = useState('');

  const load = async () => {
    try {
      const [ms, acervo] = await Promise.all([api.modos(), api.acervo().catch(() => null)]);
      setModos(ms);
      setFontes((acervo?.fontes || []).filter((f) => f.situacao !== 'retirada'));
      setError('');
    } catch (e) {
      setError((e as Error).message);
    }
  };
  useEffect(() => {
    void load();
  }, []);

  return (
    <div className="doc modos">
      <div className="doc-head">
        <div className="doc-titles">
          <h2>Modos e Conselho</h2>
          <span className="doc-path">Cada modo muda o ângulo de olhar, não os fatos, e nunca mexe no placar.</span>
        </div>
      </div>
      {error && <div className="error" role="alert">{error}</div>}
      {!modos && !error && <p className="muted">Carregando…</p>}
      <p className="muted small">
        As referências sugeridas pela pesquisa só passam a valer depois que você aprova. Ligue cada referência aprovada a um livro da
        Biblioteca para que as fichas dele entrem na conversa quando o modo estiver ativo.
      </p>
      {modos && <ConselhoView modos={modos} notes={p.notes} nota={p.nota} onOpenNote={p.onOpenNote} />}
      {modos && <OticasView notes={p.notes} nota={p.nota} onOpenNote={p.onOpenNote} />}
      <h3>Os modos</h3>
      {modos?.map((m) => (
        <Modo key={m.id} m={m} fontes={fontes} onUsar={() => onUsar(m.id)} onMudou={load} />
      ))}
    </div>
  );
}
