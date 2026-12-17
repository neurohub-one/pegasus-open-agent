import { useCallback, useEffect, useRef, useState } from 'react';
import { api, ApiError, streamChat, type Chat, type Message, type Mode, type VaultFolder } from './api';
import { Composer } from './components/Composer';
import { MessageView } from './components/MessageView';
import { NoteView, type NoteTarget } from './components/NoteView';
import { SettingsView } from './components/SettingsView';
import { Sidebar } from './components/Sidebar';
import { applyTheme, savedTheme, type Theme } from './theme';

const DRAFT_ID = '__rascunho__';

type View = { kind: 'chat' } | { kind: 'settings' } | NoteTarget;

export function App() {
  const [chats, setChats] = useState<Chat[]>([]);
  const [loadingChats, setLoadingChats] = useState(true);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [busy, setBusy] = useState(false);
  const [steps, setSteps] = useState<string[]>([]);
  const [autoSendVoice, setAutoSendVoice] = useState(false);
  const [error, setError] = useState('');
  const [theme, setTheme] = useState<Theme>(savedTheme());
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [view, setView] = useState<View>({ kind: 'chat' });
  const [folders, setFolders] = useState<VaultFolder[]>([]);
  const [search, setSearch] = useState('');
  const scroller = useRef<HTMLDivElement>(null);

  const refreshVault = useCallback(async (q?: string) => {
    try {
      setFolders(await api.vaultTree(q));
    } catch {
      // Vault indisponível: a seção fica vazia e a conversa segue funcionando
    }
  }, []);

  useEffect(() => {
    const t = setTimeout(() => void refreshVault(search.trim() || undefined), search ? 250 : 0);
    return () => clearTimeout(t);
  }, [search, refreshVault]);

  const refreshChats = useCallback(async () => {
    try {
      setChats(await api.listChats());
      setError('');
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoadingChats(false);
    }
  }, []);

  useEffect(() => {
    void refreshChats();
    api.getConfig().then((c) => setAutoSendVoice(c.auto_send_voice)).catch(() => undefined);
  }, [refreshChats]);

  useEffect(() => {
    const el = scroller.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages, steps]);

  const openChat = async (id: string) => {
    if (busy) return;
    setView({ kind: 'chat' });
    setActiveId(id);
    setError('');
    try {
      const data = await api.getChat(id);
      setMessages(data.messages);
    } catch (e) {
      setMessages([]);
      setError((e as Error).message);
    }
  };

  const newChat = () => {
    if (busy) return;
    setView({ kind: 'chat' });
    setActiveId(null);
    setMessages([]);
    setError('');
  };

  const chatAction = async (fn: () => Promise<unknown>) => {
    try {
      await fn();
      setError('');
    } catch (e) {
      setError((e as Error).message);
    }
    void refreshChats();
  };

  const changeTheme = async (t: Theme) => {
    await applyTheme(t);
    setTheme(t);
  };

  const send = async (text: string, mode: Mode) => {
    setBusy(true);
    setError('');
    setSteps([]);
    const addStep = (t: string) => setSteps((s) => (t && s[s.length - 1] !== t ? [...s, t] : s));
    const userMsg: Message = { id: `${DRAFT_ID}u`, role: 'user', content: text, mode };
    const draft: Message = { id: DRAFT_ID, role: 'assistant', content: '', mode };
    setMessages((m) => [...m, userMsg, draft]);
    const patchDraft = (fn: (d: Message) => Message) =>
      setMessages((m) => m.map((x) => (x.id === DRAFT_ID ? fn(x) : x)));
    try {
      const done = await streamChat(
        { message: text, chat_id: activeId, mode, visual: true },
        {
          onDelta: (t) => patchDraft((d) => ({ ...d, content: d.content + t })),
          onStatus: addStep,
          onActions: (a) => {
            patchDraft((d) => ({ ...d, actions: [...(d.actions || []), ...a] }));
            a.forEach((x) =>
              addStep(
                x.type === 'pending_update'
                  ? `Preparou alteração em ${x.title || x.path}`
                  : x.type === 'create_asset'
                    ? `Salvou em Assets: ${x.title || x.path}`
                    : `Gravou no Vault: ${x.title || x.path || x.type}`,
              ),
            );
          },
        },
      );
      setMessages((m) =>
        m.map((x) =>
          x.id === DRAFT_ID ? done.assistant_message : x.id === `${DRAFT_ID}u` ? { ...x, id: done.user_message_id } : x,
        ),
      );
      setActiveId(done.chat_id);
      void refreshChats();
      if (done.assistant_message.actions?.length) void refreshVault(search.trim() || undefined);
    } catch (e) {
      setMessages((m) => m.filter((x) => x.id !== DRAFT_ID || x.content));
      setError(e instanceof ApiError ? e.message : 'Falha inesperada na resposta.');
    } finally {
      setBusy(false);
      setSteps([]);
    }
  };

  const title =
    view.kind === 'chat'
      ? chats.find((c) => c.id === activeId)?.title || 'Nova conversa'
      : view.kind === 'settings'
        ? 'Configurações'
        : view.kind === 'memory'
          ? 'Memória'
          : 'Vault';

  return (
    <div className={'app' + (sidebarOpen ? '' : ' sb-closed')}>
      <Sidebar
        chats={chats}
        folders={folders}
        activeChatId={view.kind === 'chat' ? activeId : null}
        activeNote={view.kind === 'note' ? view.path : null}
        loading={loadingChats}
        theme={theme}
        search={search}
        onSearch={setSearch}
        onSelect={(id) => void openChat(id)}
        onNew={newChat}
        onPin={(id, pinned) => void chatAction(() => api.pinChat(id, pinned))}
        onRename={(id, t) => void chatAction(() => api.renameChat(id, t))}
        onDelete={(id) =>
          void chatAction(async () => {
            await api.deleteChat(id);
            if (id === activeId) newChat();
          })
        }
        onOpenNote={(path) => setView({ kind: 'note', path })}
        onNewNote={(folder) => setView({ kind: 'new', folder })}
        onMemory={() => setView({ kind: 'memory' })}
        onSettings={() => setView({ kind: 'settings' })}
        onTheme={(t) => void changeTheme(t)}
      />
      <main className="main">
        <header className="topbar">
          <button
            type="button"
            className="icon-btn"
            aria-label={sidebarOpen ? 'Recolher barra lateral' : 'Abrir barra lateral'}
            onClick={() => setSidebarOpen((o) => !o)}
          >
            ☰
          </button>
          <h1>{title}</h1>
        </header>
        {view.kind === 'chat' ? (
          <>
            <div className="messages" ref={scroller}>
              <div className="messages-inner">
                {messages.length === 0 && !error && (
                  <div className="empty">
                    <img src="/pegasus-logo.png" alt="" />
                    <h2>Pegasus</h2>
                    <p>Anote uma ideia, peça uma avaliação ou pergunte sobre o seu Vault.</p>
                  </div>
                )}
                {messages.map((m) => (
                  <MessageView
                key={m.id}
                msg={m}
                streaming={busy && m.id === DRAFT_ID}
                steps={busy && m.id === DRAFT_ID ? steps : undefined}
                onOpenNote={(path) => setView({ kind: 'note', path })}
                onVaultChanged={() => void refreshVault(search.trim() || undefined)}
              />
                ))}
                {error && <div className="error" role="alert">{error}</div>}
              </div>
            </div>
            <Composer busy={busy} autoSendVoice={autoSendVoice} onSend={(t, m) => void send(t, m)} onError={setError} />
          </>
        ) : (
          <div className="messages">
            {view.kind === 'settings' ? (
              <SettingsView />
            ) : (
              <NoteView
                target={view}
                folders={folders}
                onChanged={(path) => {
                  void refreshVault(search.trim() || undefined);
                  if (path) setView({ kind: 'note', path });
                }}
                onClosed={() => setView({ kind: 'chat' })}
              />
            )}
          </div>
        )}
      </main>
    </div>
  );
}
