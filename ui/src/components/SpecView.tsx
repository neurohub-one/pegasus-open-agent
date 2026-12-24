import { useEffect, useRef, useState } from 'react';
import { api, ApiError, type OcAgent, type VaultFolder } from '../api';
import { sameFolder } from '../ocpanel';

export interface SpecSource {
  notePaths: string[];
  excerpt: string;
}

interface Props {
  source: SpecSource;
  agents: OcAgent[];
  folders: VaultFolder[];
  onStarted: (runId: string) => void;
  onCancel: () => void;
}

/** Monta o SPEC (prévia pela Groq), deixa revisar título, agente, pasta e texto, e dispara o OpenCode. */
export function SpecView({ source, agents, folders, onStarted, onCancel }: Props) {
  const [notes, setNotes] = useState<string[]>(source.notePaths);
  const [extra, setExtra] = useState('');
  const [title, setTitle] = useState('');
  const [agent, setAgent] = useState('gerente');
  const [workdir, setWorkdir] = useState('');
  const [vaultPath, setVaultPath] = useState('');
  const [spec, setSpec] = useState('');
  const [status, setStatus] = useState('');
  const [error, setError] = useState('');
  const [working, setWorking] = useState<'' | 'gerar' | 'disparar'>('');
  const started = useRef(false);

  // Mesmo formato que o servidor lê (verificacao.py): só as linhas [comando] dos Critérios de Aceite.
  const secao = spec.split(/^##[ \t]+crit[ée]rios[ \t]+de[ \t]+aceite[ \t]*$/im)[1]?.split(/^##?[ \t]+/m)[0] ?? '';
  const comandos = [...secao.matchAll(/^[ \t]*[-*][ \t]*\[comando\][ \t]*(.+?)[ \t]*$/gim)].map((m) => m[1].replace(/^`(.*)`$/, '$1'));

  const generate = async (paths = notes) => {
    if (!paths.length && !source.excerpt) {
      setError('Escolha ao menos uma nota (ou abra a partir de uma resposta do chat).');
      return;
    }
    setError('');
    setWorking('gerar');
    setStatus('Gerando a prévia do SPEC…');
    try {
      const d = await api.ocPrepareSpec({ note_paths: paths, extra_instructions: extra.trim(), chat_excerpt: source.excerpt });
      setTitle((t) => t.trim() || d.suggested_title);
      setSpec(d.spec_markdown || '');
      if (agents.some((a) => a.id === d.suggested_agent)) setAgent(d.suggested_agent);
      setStatus('Prévia pronta. Revise antes de disparar.');
    } catch (e) {
      setError((e as Error).message);
      setStatus('');
    } finally {
      setWorking('');
    }
  };

  useEffect(() => {
    api
      .getConfig()
      .then((c) => {
        setWorkdir(c.opencode_workdir || '');
        setVaultPath(c.vault_path || '');
        if (c.opencode_default_agent) setAgent(c.opencode_default_agent);
      })
      .catch(() => undefined);
    if (!started.current && (source.notePaths.length || source.excerpt)) {
      started.current = true;
      void generate(source.notePaths);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const run = async () => {
    if (!title.trim()) return setError('Informe o título do projeto.');
    if (!spec.trim()) return setError('O SPEC está vazio. Gere a prévia ou escreva o conteúdo.');
    setError('');
    setWorking('disparar');
    setStatus('Salvando o SPEC e disparando o OpenCode…');
    try {
      const d = await api.ocRun({ title: title.trim(), agent, spec_markdown: spec.trim(), workdir: workdir.trim(), source_notes: notes });
      onStarted(d.run_id);
    } catch (e) {
      setError(e instanceof ApiError && e.status === 501 ? 'O módulo OpenCode não está instalado.' : (e as Error).message);
      setStatus('');
      setWorking('');
    }
  };

  const allNotes = folders.flatMap((f) => f.notes.map((n) => ({ ...n, folder: f.label })));
  const available = allNotes.filter((n) => !notes.includes(n.path));
  const titleOf = (p: string) => allNotes.find((n) => n.path === p)?.title || p;

  return (
    <div className="doc spec">
      <div className="doc-head">
        <div className="doc-titles">
          <h2>Enviar ao OpenCode</h2>
          <span className="doc-path">O SPEC é salvo em Projetos OpenCode e vira um projeto na barra lateral.</span>
        </div>
      </div>

      <section className="spec-block" aria-label="Material de origem">
        <h3>Material de origem</h3>
        {source.excerpt && <p className="muted">Inclui o trecho da resposta do chat.</p>}
        <div className="chips">
          {notes.map((p) => (
            <span key={p} className="chip" title={p}>
              {titleOf(p)}
              <button type="button" className="chip-x" aria-label={`Tirar ${titleOf(p)}`} onClick={() => setNotes((n) => n.filter((x) => x !== p))}>
                ×
              </button>
            </span>
          ))}
          {!notes.length && !source.excerpt && <span className="muted">Nenhuma nota escolhida.</span>}
        </div>
        <div className="field-row">
          <label htmlFor="spec-add">Adicionar nota</label>
          <select
            id="spec-add"
            value=""
            onChange={(e) => e.target.value && setNotes((n) => (n.length < 12 ? [...n, e.target.value] : n))}
          >
            <option value="">Escolha uma nota do Vault…</option>
            {available.map((n) => (
              <option key={n.path} value={n.path}>
                {n.folder} · {n.title}
              </option>
            ))}
          </select>
        </div>
        <div className="field-row">
          <label htmlFor="spec-extra">Instruções extras</label>
          <input id="spec-extra" value={extra} onChange={(e) => setExtra(e.target.value)} placeholder="Opcional: foco, limites, formato da entrega" />
        </div>
        <div>
          <button type="button" className="btn" onClick={() => void generate()} disabled={!!working}>
            {working === 'gerar' ? 'Gerando…' : spec ? 'Gerar de novo' : 'Gerar prévia'}
          </button>
        </div>
      </section>

      <section className="spec-block" aria-label="Execução">
        <h3>Execução</h3>
        <div className="field-row">
          <label htmlFor="spec-title">Título do projeto</label>
          <input id="spec-title" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={120} />
        </div>
        <div className="field-row">
          <label htmlFor="spec-agent">Agente inicial</label>
          <select id="spec-agent" value={agent} onChange={(e) => setAgent(e.target.value)}>
            {agents.map((a) => (
              <option key={a.id} value={a.id}>
                {a.label}
                {a.role ? ` · ${a.role}` : ''}
              </option>
            ))}
          </select>
        </div>
        <div className="field-row">
          <label htmlFor="spec-workdir">Pasta de trabalho</label>
          <input id="spec-workdir" value={workdir} onChange={(e) => setWorkdir(e.target.value)} />
        </div>
        <p className={sameFolder(workdir, vaultPath) ? 'err-text' : 'muted'}>
          {sameFolder(workdir, vaultPath)
            ? 'Atenção: esta pasta é o próprio Vault. Arquivos de código criados pelo OpenCode vão parar nas suas notas.'
            : 'Pasta onde o OpenCode cria e edita arquivos. Para projetos de código, use uma pasta fora do Vault.'}
        </p>
      </section>

      <section className="spec-block" aria-label="SPEC">
        <h3>SPEC</h3>
        <textarea
          className="doc-editor"
          value={spec}
          onChange={(e) => setSpec(e.target.value)}
          placeholder="Gere a prévia ou escreva o SPEC em Markdown."
          aria-label="Texto do SPEC"
        />
        <p className="muted small">
          {/crit[ée]rios de aceite/i.test(spec)
            ? 'Quando o OpenCode terminar, o Pegasus confere os Critérios de Aceite sozinho e devolve com o erro exato até 3 vezes. As linhas [comando] rodam na pasta de trabalho: confira-as antes de executar.'
            : 'Sem a seção "## Critérios de Aceite", a entrega não passa pela conferência automática.'}
        </p>
      </section>

      {comandos.length ? (
        <section className="spec-block" aria-label="Comandos que vão rodar">
          <h3>Comandos que vão rodar no seu computador</h3>
          <pre className="spec-comandos">{comandos.join('\n')}</pre>
        </section>
      ) : null}

      {status && <p className="muted" aria-live="polite">{status}</p>}
      {error && <div className="error" role="alert">{error}</div>}
      <div className="doc-actions">
        <button type="button" className="btn ghost" onClick={onCancel} disabled={working === 'disparar'}>
          Cancelar
        </button>
        <button type="button" className="btn primary" onClick={() => void run()} disabled={!!working}>
          {working === 'disparar' ? 'Disparando…' : 'Disparar no OpenCode'}
        </button>
      </div>
    </div>
  );
}
