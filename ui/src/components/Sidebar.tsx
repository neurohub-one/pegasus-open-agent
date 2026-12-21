import { useState } from 'react';
import * as Dropdown from '@radix-ui/react-dropdown-menu';
import {
  ChevronDown, ChevronRight, Check, Ellipsis, MessageSquarePlus,
  Pencil, Pin, PinOff, Plus, Settings, Trash2, Search, Activity, Lightbulb, Library, Moon, Sun,
} from 'lucide-react';
import { OC_ACTIVE, type Chat, type VaultFolder } from '../api';
import type { Theme } from '../theme';

/** Menu lateral enxuto (pedido do Lucas, 20/12/2026): conversas, notas, Status e Configurações. */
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
  onPin: (id: string, pinned: boolean) => void;
  onRename: (id: string, title: string) => void;
  onDelete: (id: string) => void;
  onGuardar: (id: string, ideiasNaInbox: boolean) => void;
  onStatus?: () => void;
  statusActive?: boolean;
  /** Conversa fixa para despejar ideias, ligada às outras pelas notas do Obsidian. */
  onChatGeral: () => void;
  geralActive?: boolean;
  onBiblioteca: () => void;
  bibliotecaActive?: boolean;
  onNew: () => void;
  onOpenNote: (path: string) => void;
  onNewNote: (folder: string) => void;
  onMemory: () => void;
  onOpenVaultFolder: () => void;
  onSettings: () => void;
  onTheme: (t: Theme) => void;
}

/** Pastas onde a pessoa cria nota; Conversas, Biblioteca e Insights são escritas só pelo Pegasus. */
const PASTAS_DE_NOTAS = ['01-Inbox', '02-Ideias-Avaliadas', '03-Decisoes', '04-Projetos-OpenCode'];

export function Sidebar(p: Props) {
  const [open, setOpen] = useState<Record<string, boolean>>({ '01-Inbox': true });
  const [renaming, setRenaming] = useState<{ id: string; title: string } | null>(null);
  const [ideiasNaInbox, setIdeiasNaInbox] = useState(false);
  const term = p.search.trim().toLowerCase();
  const semGeral = p.chats.filter((c) => c.kind !== 'geral'); // o chat geral tem lugar próprio, no topo
  const chats = term ? semGeral.filter((c) => (c.title || '').toLowerCase().includes(term)) : semGeral;
  const pinned = chats.filter((c) => c.pinned);
  // Menu simples: todas as conversas numa lista só (as de projeto e as antigas do OpenCode também).
  const rest = chats.filter((c) => !c.pinned);
  const list = (items: Chat[]) => (
    <ul className="chat-list">
      {items.map((c) => (
        <li key={c.id} className="chat-li">
          {renaming?.id === c.id ? (
            <form
              className="rename"
              onSubmit={(e) => {
                e.preventDefault();
                if (renaming.title.trim()) p.onRename(c.id, renaming.title.trim());
                setRenaming(null);
              }}
            >
              <input
                autoFocus
                aria-label="Novo título"
                value={renaming.title}
                onChange={(e) => setRenaming({ id: c.id, title: e.target.value })}
                onBlur={() => setRenaming(null)}
                onKeyDown={(e) => e.key === 'Escape' && setRenaming(null)}
              />
            </form>
          ) : (
            <div className="chat-row">
              <button
                type="button"
                className={'chat-item' + (c.id === p.activeChatId ? ' active' : '')}
                onClick={() => p.onSelect(c.id)}
                title={c.title}
              >
                {c.kind === 'opencode' && (
                  <span className={'status-dot ' + (OC_ACTIVE.includes(c.oc_status || '') ? 'working' : c.oc_status || 'idle')} />
                )}
                <span>{c.title || 'Nova conversa'}</span>
              </button>
              <Dropdown.Root>
                <Dropdown.Trigger className="icon-btn xs row-menu" aria-label={`Opções da conversa ${c.title}`}>
                  <Ellipsis size={16} aria-hidden />
                </Dropdown.Trigger>
                <Dropdown.Portal>
                  <Dropdown.Content className="menu" align="end" sideOffset={4} onCloseAutoFocus={(e) => e.preventDefault()}>
                    <Dropdown.Item className="menu-item" onSelect={() => p.onPin(c.id, !c.pinned)}>
                      {c.pinned ? <PinOff size={15} aria-hidden /> : <Pin size={15} aria-hidden />}
                      {c.pinned ? 'Desafixar' : 'Fixar'}
                    </Dropdown.Item>
                    <Dropdown.Item className="menu-item" onSelect={() => setRenaming({ id: c.id, title: c.title })}>
                      <Pencil size={15} aria-hidden /> Renomear
                    </Dropdown.Item>
                    <Dropdown.Separator className="menu-sep" />
                    <Dropdown.Sub>
                      <Dropdown.SubTrigger className="menu-item danger">
                        <Trash2 size={15} aria-hidden /> Apagar
                        <ChevronRight size={14} className="menu-chevron" aria-hidden />
                      </Dropdown.SubTrigger>
                      <Dropdown.Portal>
                        <Dropdown.SubContent className="menu" sideOffset={6}>
                          <Dropdown.Item
                            className="menu-item"
                            title="Grava resumo, ideias, decisões e a conversa numa nota em 07-Conversas/pegasus e manda para a lixeira"
                            onSelect={() => p.onGuardar(c.id, ideiasNaInbox)}
                          >
                            Guardar no Vault e apagar
                          </Dropdown.Item>
                          <Dropdown.CheckboxItem
                            className="menu-item"
                            checked={ideiasNaInbox}
                            onCheckedChange={setIdeiasNaInbox}
                            onSelect={(e) => e.preventDefault()}
                          >
                            <Dropdown.ItemIndicator className="menu-check"><Check size={14} aria-hidden /></Dropdown.ItemIndicator>
                            Ideias para a Inbox
                          </Dropdown.CheckboxItem>
                          <Dropdown.Separator className="menu-sep" />
                          <Dropdown.Item
                            className="menu-item danger"
                            title="Vai para a lixeira e volta em até 30 dias"
                            onSelect={() => p.onDelete(c.id)}
                          >
                            Só apagar
                          </Dropdown.Item>
                        </Dropdown.SubContent>
                      </Dropdown.Portal>
                    </Dropdown.Sub>
                  </Dropdown.Content>
                </Dropdown.Portal>
              </Dropdown.Root>
            </div>
          )}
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
      <div className="sb-search-wrap">
      <Search size={14} aria-hidden />
      <input
        type="search"
        className="sb-search"
        placeholder="Buscar conversas e notas"
        aria-label="Buscar conversas e notas"
        value={p.search}
        onChange={(e) => p.onSearch(e.target.value)}
        spellCheck={false}
      />
      </div>
      <button type="button" className="new-chat" onClick={p.onNew}>
        <MessageSquarePlus size={16} aria-hidden /> Nova conversa
      </button>
      <nav className="sb-nav" aria-label="Atalhos">
        <button type="button" className={'nav-item' + (p.geralActive ? ' active' : '')} onClick={p.onChatGeral}
          title="Conversa fixa para despejar ideias; ela enxerga as outras conversas pelas notas do Obsidian">
          <Lightbulb size={16} aria-hidden /> Chat geral
        </button>
        <button type="button" className={'nav-item' + (p.bibliotecaActive ? ' active' : '')} onClick={p.onBiblioteca}
          title="Arquivos que você enviou: as fontes ativas valem em qualquer conversa">
          <Library size={16} aria-hidden /> Biblioteca
        </button>
      </nav>
      <div className="sb-scroll">
        <div className="sb-group" role="group" aria-label="Conversas">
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
        </div>
        <div className="sb-group" role="group" aria-label="Vault">
          <section aria-label="Vault">
            <div className="sb-title-row">
              <h2 className="sb-title">Notas</h2>
              <span className="sb-row-btns">
                <button type="button" className="mini-btn" onClick={p.onOpenVaultFolder} title="Abrir a pasta do Vault no Explorador">
                  Pasta
                </button>
                <button type="button" className="mini-btn" onClick={p.onMemory} title="Abrir MEMORIA.md (memória persistente)">
                  Memória
                </button>
              </span>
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
                      {isOpen ? <ChevronDown size={14} aria-hidden /> : <ChevronRight size={14} aria-hidden />}
                      <span>{f.label}</span>
                      <small>{f.count}</small>
                    </button>
                    {PASTAS_DE_NOTAS.includes(f.name) && (
                      <button type="button" className="icon-btn xs" title={`Nova nota em ${f.label}`} aria-label={`Nova nota em ${f.label}`} onClick={() => p.onNewNote(f.name)}>
                        <Plus size={14} aria-hidden />
                      </button>
                    )}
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
      </div>
      <div className="sb-footer">
        <div className="sb-footer-row">
          {p.onStatus && (
            <button type="button" className={'mini-btn' + (p.statusActive ? ' on' : '')} onClick={p.onStatus}
              title="O que funciona, o que falta configurar e como resolver">
              <Activity size={13} aria-hidden /> Status
            </button>
          )}
          <button type="button" className="mini-btn" onClick={p.onSettings}>
            <Settings size={13} aria-hidden /> Configurações
          </button>
          <button
            type="button"
            className="icon-btn tema-btn"
            onClick={() => p.onTheme(p.theme === 'branco' ? 'padrao' : 'branco')}
            aria-label={p.theme === 'branco' ? 'Usar o tema preto' : 'Usar o tema branco'}
            title={p.theme === 'branco' ? 'Tema preto' : 'Tema branco'}
          >
            {p.theme === 'branco' ? <Moon size={16} aria-hidden /> : <Sun size={16} aria-hidden />}
          </button>
        </div>
      </div>
    </aside>
  );
}
