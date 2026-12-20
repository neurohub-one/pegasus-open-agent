import { useEffect, useRef, useState } from 'react';
import { api, type Chat, type Project, type VaultFolder } from '../api';
import { fmtChars, PROJECT_FILE_ACCEPT, projectFileError } from '../projects';
import { PastaPicker } from './PastaPicker';

interface Props {
  /** null = criar um projeto novo */
  project: Project | null;
  chats: Chat[];
  folders: VaultFolder[];
  onSaved: (p: Project) => void;
  onDeleted: () => void;
  onOpenChat: (id: string) => void;
  onNewChat: (projectId: string) => void;
  onOpenNote: (path: string) => void;
}

/** Tela do projeto: instruções, notas fixas, arquivos e conversas. */
export function ProjectView({ project, chats, folders, onSaved, onDeleted, onOpenChat, onNewChat, onOpenNote }: Props) {
  const [name, setName] = useState(project?.name || '');
  const [instructions, setInstructions] = useState(project?.instructions || '');
  const [notes, setNotes] = useState<string[]>(project?.notes || []);
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [error, setError] = useState('');
  const [info, setInfo] = useState('');
  const fileInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    setName(project?.name || '');
    setInstructions(project?.instructions || '');
    setNotes(project?.notes || []);
    setConfirmDelete(false);
    setError('');
    setInfo('');
  }, [project?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const dirty = !project || name !== project.name || instructions !== project.instructions || notes.join('|') !== project.notes.join('|');

  const save = async () => {
    if (!name.trim()) return setError('Dê um nome ao projeto.');
    setSaving(true);
    setError('');
    try {
      const body = { name: name.trim(), instructions, notes };
      const saved = project ? await api.updateProject(project.id, body) : await api.createProject(body);
      setInfo(project ? 'Projeto salvo.' : '');
      onSaved(saved);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const upload = async (files: FileList | null) => {
    if (!project || !files?.length) return;
    setUploading(true);
    setError('');
    let last: Project | null = null;
    const errors: string[] = [];
    for (const f of Array.from(files)) {
      try {
        const text = await f.text();
        const problem = projectFileError(f.name, text);
        if (problem) {
          errors.push(problem);
          continue;
        }
        last = await api.addProjectFile(project.id, f.name, text);
      } catch (e) {
        errors.push(`${f.name}: ${(e as Error).message}`);
      }
    }
    if (last) onSaved(last);
    setError(errors.join(' '));
    setUploading(false);
    if (fileInput.current) fileInput.current.value = '';
  };

  const removeFile = async (fileId: string) => {
    if (!project) return;
    try {
      onSaved(await api.deleteProjectFile(project.id, fileId));
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const remove = async () => {
    if (!project) return;
    setSaving(true);
    try {
      await api.deleteProject(project.id);
      onDeleted();
    } catch (e) {
      setError((e as Error).message);
      setSaving(false);
    }
  };

  const allNotes = folders.flatMap((f) => f.notes.map((n) => ({ ...n, folder: f.label })));
  const titleOf = (p: string) => allNotes.find((n) => n.path === p)?.title || p;
  const available = allNotes.filter((n) => !notes.includes(n.path));

  return (
    <div className="doc project">
      <div className="doc-head">
        <div className="doc-titles">
          <input
            className="doc-title-input"
            placeholder="Nome do projeto"
            value={name}
            onChange={(e) => setName(e.target.value)}
            aria-label="Nome do projeto"
            maxLength={80}
            autoFocus={!project}
          />
          <span className="doc-path">
            {project ? 'Instruções, notas fixas e arquivos entram em toda conversa deste projeto.' : 'Novo projeto'}
          </span>
        </div>
        <div className="doc-actions">
          {project && (
            <button type="button" className="btn" onClick={() => onNewChat(project.id)}>
              Nova conversa
            </button>
          )}
          <button type="button" className="btn primary" onClick={() => void save()} disabled={saving || !dirty}>
            {saving ? 'Salvando…' : project ? 'Salvar' : 'Criar projeto'}
          </button>
        </div>
      </div>
      {error && <div className="error" role="alert">{error}</div>}
      {info && !dirty && <div className="info" role="status">{info}</div>}

      {project && (
        <section className="spec-block" aria-label="Pasta do projeto">
          <h3>Pasta do projeto</h3>
          <p className="muted small">O terminal do projeto e das conversas dele abre aqui (cada conversa pode ter a própria).</p>
          <PastaPicker
            atual={project.pasta || ''}
            rotulo="Pasta do projeto"
            onEscolher={async (pasta) => onSaved(await api.updateProject(project.id, { pasta }))}
          />
        </section>
      )}

      <section className="spec-block" aria-label="Instruções">
        <h3>Instruções</h3>
        <textarea
          className="doc-editor short"
          value={instructions}
          onChange={(e) => setInstructions(e.target.value)}
          maxLength={8000}
          placeholder="Como o Pegasus deve agir neste projeto: objetivo, tom, público, o que evitar."
          aria-label="Instruções do projeto"
        />
      </section>

      <section className="spec-block" aria-label="Notas fixas">
        <h3>Notas fixas do Vault</h3>
        <div className="chips">
          {notes.map((p) => (
            <span key={p} className="chip" title={p}>
              <button type="button" className="link" onClick={() => onOpenNote(p)}>
                {titleOf(p)}
              </button>
              <button type="button" className="chip-x" aria-label={`Tirar ${titleOf(p)}`} onClick={() => setNotes((n) => n.filter((x) => x !== p))}>
                ×
              </button>
            </span>
          ))}
          {!notes.length && <span className="muted">Nenhuma nota fixa.</span>}
        </div>
        {notes.length < 10 && (
          <div className="field-row">
            <label htmlFor="proj-note">Adicionar nota</label>
            <select id="proj-note" value="" onChange={(e) => e.target.value && setNotes((n) => [...n, e.target.value])}>
              <option value="">Escolha uma nota do Vault…</option>
              {available.map((n) => (
                <option key={n.path} value={n.path}>
                  {n.folder} · {n.title}
                </option>
              ))}
            </select>
          </div>
        )}
        {dirty && project && <p className="muted">Clique em Salvar para aplicar as mudanças.</p>}
      </section>

      {project && (
        <section className="spec-block" aria-label="Arquivos">
          <h3>Arquivos</h3>
          {project.files.length ? (
            <ul className="project-files">
              {project.files.map((f) => (
                <li key={f.id}>
                  <span title={f.name}>{f.name}</span>
                  <small className="muted">{fmtChars(f.chars)}</small>
                  <button type="button" className="chip-x" aria-label={`Remover ${f.name}`} onClick={() => void removeFile(f.id)}>
                    ×
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">Nenhum arquivo. Use textos de referência: briefing, roteiro, tabela, trecho de código.</p>
          )}
          <div>
            <input
              ref={fileInput}
              type="file"
              multiple
              accept={PROJECT_FILE_ACCEPT}
              hidden
              onChange={(e) => void upload(e.target.files)}
              aria-label="Escolher arquivos"
            />
            <button type="button" className="btn" onClick={() => fileInput.current?.click()} disabled={uploading || project.files.length >= 20}>
              {uploading ? 'Enviando…' : 'Adicionar arquivos'}
            </button>
          </div>
        </section>
      )}

      {project && (
        <section className="spec-block" aria-label="Conversas do projeto">
          <h3>Conversas</h3>
          {chats.length ? (
            <ul className="chat-list">
              {chats.map((c) => (
                <li key={c.id}>
                  <button type="button" className="chat-item" onClick={() => onOpenChat(c.id)}>
                    <span>{c.title || 'Nova conversa'}</span>
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">Nenhuma conversa ainda.</p>
          )}
        </section>
      )}

      {project && (
        <div className="doc-actions">
          {confirmDelete ? (
            <button type="button" className="btn danger" onClick={() => void remove()} disabled={saving}>
              Confirmar exclusão (as conversas ficam)
            </button>
          ) : (
            <button type="button" className="btn ghost" onClick={() => setConfirmDelete(true)}>
              Excluir projeto
            </button>
          )}
        </div>
      )}
    </div>
  );
}
