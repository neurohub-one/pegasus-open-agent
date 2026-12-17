import type { Chat } from '../api';
import { THEMES, type Theme } from '../theme';

interface Props {
  chats: Chat[];
  activeId: string | null;
  loading: boolean;
  theme: Theme;
  onSelect: (id: string) => void;
  onNew: () => void;
  onTheme: (t: Theme) => void;
}

export function Sidebar({ chats, activeId, loading, theme, onSelect, onNew, onTheme }: Props) {
  const pinned = chats.filter((c) => c.pinned);
  const rest = chats.filter((c) => !c.pinned);
  const list = (items: Chat[]) => (
    <ul className="chat-list">
      {items.map((c) => (
        <li key={c.id}>
          <button
            type="button"
            className={'chat-item' + (c.id === activeId ? ' active' : '')}
            onClick={() => onSelect(c.id)}
            title={c.title}
          >
            <span>{c.title || 'Nova conversa'}</span>
          </button>
        </li>
      ))}
    </ul>
  );
  return (
    <aside className="sidebar" aria-label="Barra lateral">
      <div className="sb-brand">
        <img src="/pegasus-logo.png" alt="" />
        <strong>PEGASUS</strong>
      </div>
      <button type="button" className="new-chat" onClick={onNew}>
        + Nova conversa
      </button>
      <div className="sb-scroll">
        {pinned.length > 0 && (
          <section aria-label="Fixados">
            <h2 className="sb-title">Fixados</h2>
            {list(pinned)}
          </section>
        )}
        <section aria-label="Conversas">
          <h2 className="sb-title">Conversas</h2>
          {rest.length > 0 ? list(rest) : <p className="sb-empty">{loading ? 'Carregando…' : 'Nenhuma conversa ainda.'}</p>}
        </section>
      </div>
      <div className="sb-footer">
        <label htmlFor="tema">Tema</label>
        <select id="tema" value={theme} onChange={(e) => onTheme(e.target.value as Theme)}>
          {THEMES.map((t) => (
            <option key={t.id} value={t.id}>
              {t.label}
            </option>
          ))}
        </select>
        <a href="/" title="Abrir a tela atual do Pegasus">Tela antiga</a>
      </div>
    </aside>
  );
}
