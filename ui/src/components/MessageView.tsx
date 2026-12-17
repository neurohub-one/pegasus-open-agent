import Markdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import type { Action, Message, Source } from '../api';

const ACTION_LABEL: Record<string, string> = {
  create_note: 'Nota criada',
  update_note: 'Nota atualizada',
  update_memory: 'Memória atualizada',
  pending_update: 'Alteração para revisar',
};

function sourceLabel(s: Source): string {
  return String(s.title || s.path || s.url || 'fonte');
}

export function MessageView({ msg, status, streaming }: { msg: Message; status?: string; streaming?: boolean }) {
  if (msg.role === 'user') {
    return (
      <div className="msg user">
        <div className="bubble">{msg.content}</div>
      </div>
    );
  }
  const actions: Action[] = msg.actions || [];
  const sources: Source[] = msg.meta?.sources || [];
  return (
    <div className="msg assistant">
      {status && streaming && <div className="status">{status}</div>}
      <div className="bubble">
        {/* Sem HTML cru: react-markdown não interpreta tags, só Markdown. */}
        <Markdown remarkPlugins={[remarkGfm]}>{msg.content}</Markdown>
      </div>
      {actions.length > 0 && (
        <div className="chips" aria-label="Gravações no Vault">
          {actions.map((a, i) => (
            <span key={i} className="chip" title={a.path || ''}>
              {ACTION_LABEL[a.type] || a.type}
              {a.title ? `: ${a.title}` : ''}
            </span>
          ))}
        </div>
      )}
      {sources.length > 0 && (
        <div className="chips" aria-label="Fontes">
          {sources.map((s, i) =>
            s.url ? (
              <a key={i} className="chip" href={String(s.url)} target="_blank" rel="noreferrer noopener">
                {sourceLabel(s)}
              </a>
            ) : (
              <span key={i} className="chip" title={String(s.path || '')}>
                {sourceLabel(s)}
              </span>
            ),
          )}
        </div>
      )}
      {!streaming && msg.meta?.provider && (
        <div className="meta">
          {msg.meta.provider}
          {msg.model ? ` · ${msg.model}` : ''}
          {msg.meta.reasoning ? ` · raciocínio ${msg.meta.reasoning}` : ''}
        </div>
      )}
    </div>
  );
}
