import { useEffect, useState } from 'react';
import { api, type Mode } from '../api';
import { splitFrontmatter } from '../markdown';
import { Md } from './Md';

export type NoteTarget = { kind: 'note'; path: string } | { kind: 'memory' } | { kind: 'new'; folder: string };

interface Props {
  target: NoteTarget;
  folders: { name: string; label: string }[];
  onChanged: (openPath?: string) => void;
  onClosed: () => void;
  /** Presente quando o módulo OpenCode está instalado. */
  onSpec?: (path: string) => void;
  /** Presente na área principal: abre a nota no painel ao lado da conversa. */
  onSide?: () => void;
  /** Próximo passo: fixa a nota e prepara a mensagem na conversa. */
  onStart?: (path: string, title: string, mode: Mode, text: string) => void;
  /** Mostra "Exportar PDF" (só na área principal). */
  printable?: boolean;
  /** Fase 6: passar a nota pelo Conselho. */
  onConselho?: (path: string) => void;
}

/** Próximo passo sugerido por pasta, igual à tela antiga. */
export function nextSteps(path: string): { label: string; mode?: Mode; text?: string; spec?: boolean }[] {
  const folder = path.split('/')[0];
  if (folder === '01-Inbox')
    return [{ label: 'Avaliar esta ideia', mode: 'avaliar', text: 'Avalie a ideia fixada nos critérios Retorno, Velocidade e Esforço e salve em 02-Ideias-Avaliadas.' }];
  if (folder === '02-Ideias-Avaliadas')
    return [
      { label: 'Comparar e decidir', mode: 'avaliar', text: 'Compare a ideia fixada com as outras ideias avaliadas do Vault em uma matriz comparativa e registre a decisão em 03-Decisoes.' },
      { label: 'Executar no OpenCode', spec: true },
    ];
  if (folder === '03-Decisoes') return [{ label: 'Gerar SPEC OpenCode', spec: true }];
  return [];
}

function printNote(title: string) {
  const old = document.title;
  const done = () => {
    document.body.classList.remove('printing');
    document.title = old;
    window.removeEventListener('afterprint', done);
  };
  document.title = title;
  document.body.classList.add('printing');
  window.addEventListener('afterprint', done);
  window.print();
}

export function NoteView({ target, folders, onChanged, onClosed, onSpec, onSide, onStart, printable, onConselho }: Props) {
  const isNew = target.kind === 'new';
  const [title, setTitle] = useState('');
  const [text, setText] = useState('');
  const [draft, setDraft] = useState('');
  const [folder, setFolder] = useState(isNew ? target.folder : '');
  const [editing, setEditing] = useState(isNew);
  const [loading, setLoading] = useState(!isNew);
  const [saving, setSaving] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [error, setError] = useState('');
  const [info, setInfo] = useState('');

  const key = target.kind === 'note' ? target.path : target.kind === 'new' ? `new:${target.folder}` : target.kind;
  useEffect(() => {
    let alive = true;
    setError('');
    setInfo('');
    setConfirmDelete(false);
    if (target.kind === 'new') {
      setFolder(target.folder);
      setTitle('');
      setText('');
      setDraft('');
      setEditing(true);
      setLoading(false);
      return;
    }
    setLoading(true);
    setEditing(false);
    const load =
      target.kind === 'memory'
        ? api.readMemory().then((d) => ({ title: 'Memória', content: d.content }))
        : api.readNote(target.path);
    load
      .then((d) => {
        if (!alive) return;
        setTitle(d.title);
        setText(d.content);
        setDraft(d.content);
      })
      .catch((e: Error) => alive && setError(e.message))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [key]);

  const save = async () => {
    setSaving(true);
    setError('');
    try {
      if (target.kind === 'new') {
        const res = await api.createNote(folder, title.trim(), draft);
        onChanged(res.path);
        return;
      }
      if (target.kind === 'memory') await api.saveMemory(draft);
      else await api.updateNote(target.path, draft);
      setText(draft);
      setEditing(false);
      setInfo(target.kind === 'memory' ? 'Memória salva em MEMORIA.md.' : 'Nota salva.');
      onChanged();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const remove = async () => {
    if (target.kind !== 'note') return;
    setSaving(true);
    try {
      await api.deleteNote(target.path);
      onChanged();
      onClosed();
    } catch (e) {
      setError((e as Error).message);
      setSaving(false);
    }
  };

  const { frontmatter, body } = splitFrontmatter(text);
  const subtitle =
    target.kind === 'note' ? target.path : target.kind === 'memory' ? 'MEMORIA.md · lida em todas as conversas' : 'Nova nota';

  return (
    <div className="doc">
      <div className="doc-head">
        <div className="doc-titles">
          {isNew ? (
            <input
              className="doc-title-input"
              placeholder="Título da nota"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              aria-label="Título"
              autoFocus
            />
          ) : (
            <h2>{title || '…'}</h2>
          )}
          <span className="doc-path">{subtitle}</span>
        </div>
        <div className="doc-actions">
          {isNew && (
            <select value={folder} onChange={(e) => setFolder(e.target.value)} aria-label="Pasta">
              {folders.map((f) => (
                <option key={f.name} value={f.name}>
                  {f.label}
                </option>
              ))}
            </select>
          )}
          {!loading && !editing && (
            <button type="button" className="btn" onClick={() => { setDraft(text); setEditing(true); setInfo(''); }}>
              Editar
            </button>
          )}
          {editing && (
            <>
              {!isNew && (
                <button type="button" className="btn ghost" onClick={() => { setDraft(text); setEditing(false); }} disabled={saving}>
                  Cancelar
                </button>
              )}
              <button type="button" className="btn primary" onClick={() => void save()} disabled={saving || (isNew && !title.trim() && !draft.trim())}>
                {saving ? 'Salvando…' : isNew ? 'Criar nota' : 'Salvar'}
              </button>
            </>
          )}
          {printable && !isNew && !editing && !loading && (
            <button type="button" className="btn ghost" onClick={() => printNote(title || 'Nota')} title="Salvar como PDF pela janela de impressão">
              Exportar PDF
            </button>
          )}
          {onSide && !isNew && !editing && (
            <button type="button" className="btn ghost" onClick={onSide} title="Ver esta nota ao lado da conversa">
              Ao lado da conversa
            </button>
          )}
          {target.kind === 'note' && !editing && !loading && onConselho && (
            <button
              type="button"
              className="btn ghost"
              onClick={() => onConselho(target.path)}
              title="Conselho (vários modos) ou questionamento por óticas, com o resultado salvo no Obsidian"
            >
              Conselho e óticas
            </button>
          )}
          {target.kind === 'note' && !editing && !loading && onSpec && (
            <button type="button" className="btn" onClick={() => onSpec(target.path)} title="Gerar um SPEC a partir desta nota">
              Enviar ao OpenCode
            </button>
          )}
          {target.kind === 'note' && !editing && (
            confirmDelete ? (
              <button type="button" className="btn danger" onClick={() => void remove()} disabled={saving}
                title="A nota vai para a Lixeira e pode voltar em até 30 dias">
                Mandar para a lixeira
              </button>
            ) : (
              <button type="button" className="btn ghost" onClick={() => setConfirmDelete(true)}>
                Excluir
              </button>
            )
          )}
        </div>
      </div>
      {error && <div className="error" role="alert">{error}</div>}
      {info && <div className="info" role="status">{info}</div>}
      {target.kind === 'note' && !editing && !loading && onStart && (() => {
        const steps = nextSteps(target.path).filter((st) => !st.spec); // o SPEC já tem o botão "Enviar ao OpenCode"
        return steps.length ? (
          <div className="note-next" aria-label="Próximo passo">
            <span className="muted">Próximo passo:</span>
            {steps.map((st, i) => (
              <button
                key={st.label}
                type="button"
                className={'btn' + (i === 0 ? ' primary' : '')}
                onClick={() => (st.spec ? onSpec?.(target.path) : onStart(target.path, title || target.path, st.mode as Mode, st.text as string))}
              >
                {st.label}
              </button>
            ))}
          </div>
        ) : null;
      })()}
      {loading ? (
        <p className="muted">Carregando…</p>
      ) : editing ? (
        <textarea
          className="doc-editor"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          aria-label="Conteúdo em Markdown"
          spellCheck={false}
        />
      ) : (
        <div className="doc-body bubble">
          {frontmatter && <pre className="frontmatter">{frontmatter}</pre>}
          <Md>{body}</Md>
        </div>
      )}
    </div>
  );
}
