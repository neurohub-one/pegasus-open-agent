import { useEffect, useState } from 'react';
import { api, type Especialista, type FichaAgente, type Fichas } from '../api';
import { CLASSE_LABEL, PAPEL_LABEL, funcionaBem, textoDesempenho } from '../agentes';

function Ficha({ f, onSalvar }: { f: FichaAgente; onSalvar?: (f: FichaAgente) => void }) {
  const desempenho = textoDesempenho(f.desempenho);
  const extras = [
    ...Object.entries(f.ferramentas_arquivo || {}).map(([k, v]) => `tools.${k}: ${v}`),
    ...Object.entries(f.permissoes_arquivo || {}).map(([k, v]) => `permission.${k}: ${v}`),
  ];
  return (
    <article className={'ficha' + (f.alertas.length ? ' com-alerta' : '')}>
      <header className="ficha-head">
        <strong>{f.nome}</strong>
        <span className="ficha-papel">{PAPEL_LABEL[f.papel]}</span>
      </header>
      {f.descricao && <p className="muted small">{f.descricao}</p>}
      <dl className="ficha-dl">
        <dt>Modelo</dt>
        <dd>
          <code>{f.modelo || 'padrão do OpenCode'}</code>
          <span className="muted small"> · recomendado: {CLASSE_LABEL[f.classe_recomendada]}</span>
        </dd>
        <dt>Ferramentas</dt>
        <dd>{f.ferramentas.join(', ')}</dd>
        <dt>Permissões</dt>
        <dd>{f.permissoes.join(', ')}</dd>
        {extras.length > 0 && (
          <>
            <dt>No arquivo</dt>
            <dd className="small">
              <code>{extras.join(' · ')}</code>
            </dd>
          </>
        )}
        {desempenho && (
          <>
            <dt>Entregas</dt>
            <dd>{desempenho}</dd>
          </>
        )}
      </dl>
      {f.instrucoes && (
        <details>
          <summary className="small">Instruções</summary>
          <pre className="ficha-instr">{f.instrucoes}</pre>
        </details>
      )}
      {f.alertas.map((a, i) => (
        <p key={i} className="err-text small">
          {a}
        </p>
      ))}
      {onSalvar && f.onde === 'opencode' && funcionaBem(f.desempenho) && (
        <button type="button" className="btn ghost small" onClick={() => onSalvar(f)}>
          Funciona bem: salvar como especialista
        </button>
      )}
    </article>
  );
}

const VAZIO = { nome: '', base: 'dev', modelo: '', descricao: '', instrucoes: '' };

/** Curadoria: ficha de cada agente e subagente, alertas de modelo e especialistas salvos. */
export function AgentesView() {
  const [dados, setDados] = useState<Fichas | null>(null);
  const [error, setError] = useState('');
  const [info, setInfo] = useState('');
  const [form, setForm] = useState<typeof VAZIO | null>(null);
  const [busy, setBusy] = useState(false);

  const load = () =>
    api
      .agentes()
      .then((d) => {
        setDados(d);
        setError('');
      })
      .catch((e: Error) => setError(e.message));
  useEffect(() => {
    void load();
  }, []);

  const run = async (fn: () => Promise<unknown>, ok: string) => {
    setBusy(true);
    setError('');
    setInfo('');
    try {
      await fn();
      setInfo(ok);
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const salvarDe = (f: FichaAgente) =>
    setForm({ nome: `${f.nome} (salvo)`, base: f.id, modelo: f.modelo || '', descricao: f.descricao || '', instrucoes: f.instrucoes || '' });

  return (
    <div className="doc agentes">
      <div className="doc-head">
        <div className="doc-titles">
          <h2>Agentes</h2>
          <span className="doc-path">Modelo forte para quem decide e revisa; barato para quem busca e resume.</span>
        </div>
        <div className="doc-actions">
          <button type="button" className="btn" onClick={() => setForm({ ...VAZIO })}>
            Novo especialista
          </button>
        </div>
      </div>
      {error && <div className="error" role="alert">{error}</div>}
      {info && <div className="info" role="status">{info}</div>}
      {!dados && !error && <p className="muted">Carregando…</p>}

      {form && (
        <section className="card">
          <h3>Salvar especialista</h3>
          <div className="field-row">
            <label htmlFor="esp-nome">Nome</label>
            <input id="esp-nome" value={form.nome} onChange={(e) => setForm({ ...form, nome: e.target.value })} />
          </div>
          <div className="field-row">
            <label htmlFor="esp-base">Baseado em</label>
            <select id="esp-base" value={form.base} onChange={(e) => setForm({ ...form, base: e.target.value })}>
              {(dados?.opencode || []).map((f) => (
                <option key={f.id} value={f.id}>
                  {f.nome}
                </option>
              ))}
            </select>
          </div>
          <div className="field-row">
            <label htmlFor="esp-modelo">Modelo</label>
            <input id="esp-modelo" placeholder="ex.: anthropic/claude-sonnet-5-5" value={form.modelo} onChange={(e) => setForm({ ...form, modelo: e.target.value })} />
          </div>
          <div className="field-row">
            <label htmlFor="esp-desc">Para que serve</label>
            <input id="esp-desc" value={form.descricao} onChange={(e) => setForm({ ...form, descricao: e.target.value })} />
          </div>
          <textarea
            className="doc-editor short"
            aria-label="Instruções do especialista"
            placeholder="Instruções do especialista"
            value={form.instrucoes}
            onChange={(e) => setForm({ ...form, instrucoes: e.target.value })}
          />
          <div className="doc-actions">
            <button type="button" className="btn ghost" onClick={() => setForm(null)} disabled={busy}>
              Cancelar
            </button>
            <button
              type="button"
              className="btn primary"
              disabled={busy || !form.nome.trim()}
              onClick={() => void run(() => api.salvarEspecialista(form).then(() => setForm(null)), 'Especialista salvo.')}
            >
              Salvar
            </button>
          </div>
        </section>
      )}

      {dados && (
        <>
          <section className="card">
            <h3>Agentes do Pegasus</h3>
            <div className="fichas">
              {dados.pegasus.map((f) => (
                <Ficha key={f.id} f={f} />
              ))}
            </div>
          </section>
          <section className="card">
            <h3>Agentes do OpenCode</h3>
            <p className="muted small">Lidos da pasta de agentes do OpenCode. Para trocar o modelo, edite o arquivo do agente lá.</p>
            <div className="fichas">
              {dados.opencode.map((f) => (
                <Ficha key={f.id} f={f} onSalvar={salvarDe} />
              ))}
            </div>
          </section>
          <section className="card">
            <h3>Especialistas salvos</h3>
            {dados.especialistas.length === 0 && (
              <p className="muted small">
                Nenhum ainda. Quando um agente entregar bem na conferência automática, salve-o aqui para reaproveitar.
              </p>
            )}
            <div className="fichas">
              {dados.especialistas.map((e: Especialista) => (
                <article key={e.id} className={'ficha' + (e.alertas.length ? ' com-alerta' : '')}>
                  <header className="ficha-head">
                    <strong>{e.nome}</strong>
                    <span className="ficha-papel">{PAPEL_LABEL[e.papel]}</span>
                  </header>
                  {e.descricao && <p className="muted small">{e.descricao}</p>}
                  <p className="small">
                    Base: {e.base} · Modelo: <code>{e.modelo || 'padrão do OpenCode'}</code>
                  </p>
                  {textoDesempenho(e.desempenho) && <p className="small">{textoDesempenho(e.desempenho)}</p>}
                  {e.alertas.map((a, i) => (
                    <p key={i} className="err-text small">
                      {a}
                    </p>
                  ))}
                  <div className="pending-actions">
                    <span className="muted small">{e.exportado ? 'Disponível no OpenCode' : 'Ainda não está no OpenCode'}</span>
                    <div className="spacer" />
                    <button type="button" className="btn ghost small" disabled={busy} onClick={() => void run(() => api.apagarEspecialista(e.id), 'Especialista apagado.')}>
                      Apagar
                    </button>
                    <button type="button" className="btn small" disabled={busy} onClick={() => void run(() => api.exportarEspecialista(e.id), 'Exportado para o OpenCode.')}>
                      {e.exportado ? 'Atualizar no OpenCode' : 'Exportar para o OpenCode'}
                    </button>
                  </div>
                </article>
              ))}
            </div>
          </section>
        </>
      )}
    </div>
  );
}
