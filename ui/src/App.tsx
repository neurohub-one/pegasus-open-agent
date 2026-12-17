import { useCallback, useEffect, useRef, useState } from 'react';
import { api, ApiError, streamChat, type Chat, type Message, type Mode } from './api';
import { Composer } from './components/Composer';
import { MessageView } from './components/MessageView';
import { Sidebar } from './components/Sidebar';
import { applyTheme, savedTheme, type Theme } from './theme';

const DRAFT_ID = '__rascunho__';

export function App() {
  const [chats, setChats] = useState<Chat[]>([]);
  const [loadingChats, setLoadingChats] = useState(true);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState('');
  const [error, setError] = useState('');
  const [theme, setTheme] = useState<Theme>(savedTheme());
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const scroller = useRef<HTMLDivElement>(null);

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
  }, [refreshChats]);

  useEffect(() => {
    const el = scroller.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages, status]);

  const openChat = async (id: string) => {
    if (busy) return;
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
    setActiveId(null);
    setMessages([]);
    setError('');
  };

  const changeTheme = async (t: Theme) => {
    await applyTheme(t);
    setTheme(t);
  };

  const send = async (text: string, mode: Mode) => {
    setBusy(true);
    setError('');
    setStatus('');
    const userMsg: Message = { id: `${DRAFT_ID}u`, role: 'user', content: text, mode };
    const draft: Message = { id: DRAFT_ID, role: 'assistant', content: '', mode };
    setMessages((m) => [...m, userMsg, draft]);
    const patchDraft = (fn: (d: Message) => Message) =>
      setMessages((m) => m.map((x) => (x.id === DRAFT_ID ? fn(x) : x)));
    try {
      const done = await streamChat(
        { message: text, chat_id: activeId, mode },
        {
          onDelta: (t) => patchDraft((d) => ({ ...d, content: d.content + t })),
          onStatus: (t) => setStatus(t),
          onActions: (a) => patchDraft((d) => ({ ...d, actions: [...(d.actions || []), ...a] })),
        },
      );
      setMessages((m) =>
        m.map((x) =>
          x.id === DRAFT_ID ? done.assistant_message : x.id === `${DRAFT_ID}u` ? { ...x, id: done.user_message_id } : x,
        ),
      );
      setActiveId(done.chat_id);
      void refreshChats();
    } catch (e) {
      setMessages((m) => m.filter((x) => x.id !== DRAFT_ID || x.content));
      setError(e instanceof ApiError ? e.message : 'Falha inesperada na resposta.');
    } finally {
      setBusy(false);
      setStatus('');
    }
  };

  const title = chats.find((c) => c.id === activeId)?.title || 'Nova conversa';

  return (
    <div className={'app' + (sidebarOpen ? '' : ' sb-closed')}>
      <Sidebar
        chats={chats}
        activeId={activeId}
        loading={loadingChats}
        theme={theme}
        onSelect={(id) => void openChat(id)}
        onNew={newChat}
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
              <MessageView key={m.id} msg={m} streaming={busy && m.id === DRAFT_ID} status={status} />
            ))}
            {error && <div className="error" role="alert">{error}</div>}
          </div>
        </div>
        <Composer busy={busy} onSend={(t, m) => void send(t, m)} />
      </main>
    </div>
  );
}
