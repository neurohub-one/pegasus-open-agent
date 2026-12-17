import { useState } from 'react';
import type { Chat, VaultFolder } from '../api';
import { THEMES, type Theme } from '../theme';

interface Props {
  chats: Chat[];
  folders: VaultFolder[];
  activeChatId: string | null;
  activeNote: string | null;
  loading: boolean;
  theme: Theme;
  search: string;
  onSearch: (q: string) => void;
  onSelect: (id: string) => void;
  onNew: () => void;
  onOpenNote: (path: string) => void;
  onNewNote: (folder: string) => void;
  onMemory: () => void;
  onSettings: () => void;
  onTheme: (t: Theme) => void;
}

export function Sidebar(p: Props) {
  const [open, setOpen] = useState<Record<string, boolean>>({ '01-Inbox': true });
  const term = p.search.trim().toLowerCase();
  const chats = term ? p.chats.filter((c) => (c.title || '').toLowerCase().includes(term)) : p.chats;
  const pinned = chats.filter((c) => c.pinned);
  const rest = chats.filter((c) => !c.pinned);
  const list = (items: Chat[]) => (
    <ul className="chat-list">
      {items.map((c) => (
        <li key={c.id}>
          <button
            type="button"
            className={'chat-item' + (c.id === p.activeChatId ? ' active' : '')}
            onClick={() => p.onSelect(c.id)}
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
      <input
        type="search"
        className="sb-search"
        placeholder="Buscar conversas e notas"
        aria-label="Buscar conversas e notas"
        value={p.search}
        onChange={(e) => p.onSearch(e.target.value)}
        spellCheck={false}
      />
      <button type="button" className="new-chat" onClick={p.onNew}>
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
          {rest.length > 0 ? (
            list(rest)
          ) : (
            <p className="sb-empty">{p.loading ? 'Carregando…' : term ? 'Nenhuma conversa encontrada.' : 'Nenhuma conversa ainda.'}</p>
          )}
        </section>
        <section aria-label="Vault">
          <div className="sb-title-row">
            <h2 className="sb-title">Vault</h2>
            <button type="button" className="mini-btn" onClick={p.onMemory} title="Abrir MEMORIA.md (memória persistente)">
              Memória
            </button>
          </div>
          {p.folders.map((f) => {
            const isOpen = open[f.name] || (!!term && f.count > 0);
            return (
              <div key={f.name} className="folder">
                <div className="folder-row">
                  <button
                    type="button"
                    className="chat-item folder-btn"
                    aria-expanded={isOpen}
                    onClick={() => setOpen((o) => ({ ...o, [f.name]: !isOpen }))}
                  >
                    <span>{isOpen ? '▾' : '▸'} {f.label}</span>
                    <small>{f.count}</small>
                  </button>
                  <button type="button" className="icon-btn xs" title={`Nova nota em ${f.label}`} aria-label={`Nova nota em ${f.label}`} onClick={() => p.onNewNote(f.name)}>
                    +
                  </button>
                </div>
                {isOpen && (
                  <ul className="chat-list nested">
                    {f.notes.map((n) => (
                      <li key={n.path}>
                        <button
                          type="button"
                          className={'chat-item' + (n.path === p.activeNote ? ' active' : '')}
                          onClick={() => p.onOpenNote(n.path)}
                          title={n.path}
                        >
                          <span>{n.title}</span>
                          {typeof n.score === 'number' && <small>{n.score.toFixed(1)}</small>}
                        </button>
                      </li>
                    ))}
                    {f.notes.length === 0 && <li className="sb-empty">Vazia.</li>}
                  </ul>
                )}
              </div>
            );
          })}
        </section>
      </div>
      <div className="sb-footer">
        <button type="button" className="mini-btn" onClick={p.onSettings}>
          Configurações
        </button>
        <select aria-label="Tema" title="Tema" value={p.theme} onChange={(e) => p.onTheme(e.target.value as Theme)}>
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
