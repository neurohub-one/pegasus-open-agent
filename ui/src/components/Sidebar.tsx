import { useState } from 'react';
import * as Dropdown from '@radix-ui/react-dropdown-menu';
import {
  BookOpen, Brain, ChevronDown, ChevronRight, Check, Ellipsis, FolderInput, MessageSquarePlus,
  Pencil, Pin, PinOff, Plus, RefreshCw, Settings, SquareTerminal, Trash2, Users, Layers, Sparkles, Search,
  Image as ImageIcon, Activity, type LucideIcon,
} from 'lucide-react';
import { OC_ACTIVE, type Chat, type Project, type VaultFolder } from '../api';
import { chatsByProject } from '../projects';
import { THEMES, type Theme } from '../theme';

interface Props {
  chats: Chat[];
  projects: Project[];
  activeProjectId: string | null;
  onOpenProject: (id: string) => void;
  onNewProject: () => void;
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
  onLixeira: () => void;
  lixeiraActive: boolean;
  onEspelho: () => void;
  espelhoActive: boolean;
  onMidia?: () => void;
  midiaActive?: boolean;
  onStatus?: () => void;
  statusActive?: boolean;
  onMove: (id: string, projectId: string | null) => void;
  onNew: () => void;
  ocAvailable: boolean;
  onNewOc: () => void;
  onOcPanel: () => void;
  ocPanelActive: boolean;
  onAgentes: () => void;
  agentesActive: boolean;
  onModos: () => void;
  modosActive: boolean;
  onBiblioteca: () => void;
  bibliotecaActive: boolean;
  onComputador: () => void;
  computadorActive: boolean;
  onAutoedicao: () => void;
  autoedicaoActive: boolean;
  onOpenNote: (path: string) => void;
  onNewNote: (folder: string) => void;
  onMemory: () => void;
  onOpenVaultFolder: () => void;
  onSettings: () => void;
  onTheme: (t: Theme) => void;
}

export function Sidebar(p: Props) {
  const [open, setOpen] = useState<Record<string, boolean>>({ '01-Inbox': true });
  const [renaming, setRenaming] = useState<{ id: string; title: string } | null>(null);
  const [ideiasNaInbox, setIdeiasNaInbox] = useState(false);
  const term = p.search.trim().toLowerCase();
  const chats = term ? p.chats.filter((c) => (c.title || '').toLowerCase().includes(term)) : p.chats;
  const pinned = chats.filter((c) => c.pinned);
  const ocProjects = chats.filter((c) => !c.pinned && c.kind === 'opencode');
  const knownProjects = new Set(p.projects.map((x) => x.id));
  const rest = chats.filter((c) => !c.pinned && c.kind !== 'opencode' && !(c.project_id && knownProjects.has(c.project_id)));
  const byProject = chatsByProject(chats);
  const shownProjects = term
    ? p.projects.filter((x) => x.name.toLowerCase().includes(term) || byProject.has(x.id))
    : p.projects;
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
                    {c.kind !== 'opencode' && p.projects.length > 0 && (
                      <Dropdown.Sub>
                        <Dropdown.SubTrigger className="menu-item">
                          <FolderInput size={15} aria-hidden /> Mover para projeto
                          <ChevronRight size={14} className="menu-chevron" aria-hidden />
                        </Dropdown.SubTrigger>
                        <Dropdown.Portal>
                          <Dropdown.SubContent className="menu" sideOffset={6}>
                            <Dropdown.RadioGroup
                              value={c.project_id && knownProjects.has(c.project_id) ? c.project_id : ''}
                              onValueChange={(v) => p.onMove(c.id, v || null)}
                            >
                              <Dropdown.RadioItem className="menu-item" value="">
                                <Dropdown.ItemIndicator className="menu-check"><Check size={14} aria-hidden /></Dropdown.ItemIndicator>
                                Sem projeto
                              </Dropdown.RadioItem>
                              {p.projects.map((x) => (
                                <Dropdown.RadioItem key={x.id} className="menu-item" value={x.id}>
                                  <Dropdown.ItemIndicator className="menu-check"><Check size={14} aria-hidden /></Dropdown.ItemIndicator>
                                  {x.name}
                                </Dropdown.RadioItem>
                              ))}
                            </Dropdown.RadioGroup>
                          </Dropdown.SubContent>
                        </Dropdown.Portal>
                      </Dropdown.Sub>
                    )}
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
        <div className="sb-group" role="group" aria-label="Projetos">
          <section aria-label="Projetos">
            <div className="sb-title-row">
              <h2 className="sb-title">Projetos</h2>
              <button type="button" className="mini-btn" onClick={p.onNewProject} title="Projeto com instruções, arquivos e notas fixas">
                <Plus size={12} aria-hidden /> Novo
              </button>
            </div>
            {shownProjects.map((x) => {
              const its = byProject.get(x.id) || [];
              const isOpen = open[`proj:${x.id}`] || (!!term && its.length > 0) || its.some((c) => c.id === p.activeChatId);
              return (
                <div key={x.id} className="folder">
                  <div className="folder-row">
                    <button
                      type="button"
                      className="icon-btn xs"
                      aria-expanded={isOpen}
                      aria-label={(isOpen ? 'Recolher ' : 'Abrir ') + x.name}
                      onClick={() => setOpen((o) => ({ ...o, [`proj:${x.id}`]: !isOpen }))}
                    >
                      {isOpen ? <ChevronDown size={14} aria-hidden /> : <ChevronRight size={14} aria-hidden />}
                    </button>
                    <button
                      type="button"
                      className={'chat-item folder-btn' + (x.id === p.activeProjectId ? ' active' : '')}
                      onClick={() => p.onOpenProject(x.id)}
                      title={x.name}
                    >
                      <span>{x.name}</span>
                      <small>{its.length}</small>
                    </button>
                  </div>
                  {isOpen && (its.length ? <div className="nested">{list(its)}</div> : <p className="sb-empty nested">Sem conversas ainda.</p>)}
                </div>
              );
            })}
            {shownProjects.length === 0 && <p className="sb-empty">{term ? 'Nenhum projeto encontrado.' : 'Nenhum projeto ainda.'}</p>}
          </section>
          {(ocProjects.length > 0 || p.ocAvailable) && (
            <section aria-label="Projetos OpenCode">
              <div className="sb-title-row">
                <h2 className="sb-title">Projetos OpenCode</h2>
                {p.ocAvailable && (
                  <button type="button" className="mini-btn" onClick={p.onNewOc} title="Nova sessão do OpenCode">
                    <Plus size={12} aria-hidden /> Projeto
                  </button>
                )}
              </div>
              {p.ocAvailable && (
                <NavItem icon={Users} active={p.ocPanelActive} onClick={p.onOcPanel} title="Agentes, linha do tempo e envios de SPEC">Painel dos agentes</NavItem>
              )}
              {p.ocAvailable && (
                <NavItem icon={Layers} active={p.agentesActive} onClick={p.onAgentes} title="Ficha de cada agente: modelo, ferramentas, permissões e entregas">Fichas dos agentes</NavItem>
              )}
              {ocProjects.length > 0 ? list(ocProjects) : <p className="sb-empty">Nenhum projeto ainda.</p>}
            </section>
          )}
        </div>
        <div className="sb-group" role="group" aria-label="Ferramentas">
          <section aria-label="Ferramentas">
            <h2 className="sb-title">Ferramentas</h2>
            <NavItem icon={Sparkles} active={p.modosActive} onClick={p.onModos} title="Modos de conversa: o molde de cada um e as referências oficiais">Modos e Conselho</NavItem>
            <NavItem icon={BookOpen} active={p.bibliotecaActive} onClick={p.onBiblioteca} title="Livros e textos curados: fichas, conceitos e regras do acervo">Biblioteca</NavItem>
            <NavItem icon={SquareTerminal} active={p.computadorActive} onClick={p.onComputador} title="PowerShell e editor de código nas pastas permitidas">Terminal e editor</NavItem>
            <NavItem icon={RefreshCw} active={p.autoedicaoActive} onClick={p.onAutoedicao} title="Mudar o código do próprio Pegasus numa cópia, testar e aplicar">Autoedição</NavItem>
            <NavItem icon={Trash2} active={p.lixeiraActive} onClick={p.onLixeira} title="Conversas apagadas: voltam em até 30 dias">Lixeira</NavItem>
            <NavItem icon={Brain} active={p.espelhoActive} onClick={p.onEspelho} title="Diário de sinais: horário, tema e energia, só neste computador">Espelho</NavItem>
            {p.onStatus && (
              <NavItem icon={Activity} active={!!p.statusActive} onClick={p.onStatus} title="O que funciona, o que falta configurar e como resolver">Status do Pegasus</NavItem>
            )}
            {p.onMidia && (
              <NavItem icon={ImageIcon} active={!!p.midiaActive} onClick={p.onMidia} title="Gerar imagem e vídeo: pago (Gemini) ou local (ComfyUI)">Imagem e vídeo</NavItem>
            )}
          </section>
        </div>
        <div className="sb-group" role="group" aria-label="Vault">
          <section aria-label="Vault">
            <div className="sb-title-row">
              <h2 className="sb-title">Vault</h2>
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
                    <button type="button" className="icon-btn xs" title={`Nova nota em ${f.label}`} aria-label={`Nova nota em ${f.label}`} onClick={() => p.onNewNote(f.name)}>
                      <Plus size={14} aria-hidden />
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
      </div>
      <div className="sb-footer">
        <div className="sb-footer-row">
          <button type="button" className="mini-btn" onClick={p.onSettings}>
            <Settings size={13} aria-hidden /> Configurações
          </button>
          <select aria-label="Tema" title="Tema" value={p.theme} onChange={(e) => p.onTheme(e.target.value as Theme)}>
            {THEMES.map((t) => (
              <option key={t.id} value={t.id}>
                {t.label}
              </option>
            ))}
          </select>
        </div>
        <a href="/antiga" title="Abrir a tela antiga do Pegasus">Tela antiga</a>
      </div>
    </aside>
  );
}

function NavItem(p: { icon: LucideIcon; active: boolean; onClick: () => void; title: string; children: string }) {
  const Icon = p.icon;
  return (
    <button type="button" className={'chat-item panel-link' + (p.active ? ' active' : '')} onClick={p.onClick} title={p.title}>
      <Icon size={16} aria-hidden />
      <span>{p.children}</span>
    </button>
  );
}
