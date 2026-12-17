import { useCallback, useEffect, useRef, useState } from 'react';
import {
  api,
  ApiError,
  OC_ACTIVE,
  OC_DEFAULT_AGENT,
  streamChat,
  type Chat,
  type Message,
  type Mode,
  type OcAgent,
  type OcLive,
  type VaultFolder,
} from './api';
import { Composer } from './components/Composer';
import { MessageView } from './components/MessageView';
import { NoteView, type NoteTarget } from './components/NoteView';
import { OcLiveView } from './components/OcLiveView';
import { OcPanelView } from './components/OcPanelView';
import { SettingsView } from './components/SettingsView';
import { Sidebar } from './components/Sidebar';
import { SpecView, type SpecSource } from './components/SpecView';
import { applyTheme, savedTheme, type Theme } from './theme';

const DRAFT_ID = '__rascunho__';
const OC_AGENT_KEY = 'pegasus.ocAgent'; // mesma chave da tela antiga
const OC_POLL_MS = 2500;

function savedOcAgent(): string {
  try {
    return JSON.parse(localStorage.getItem(OC_AGENT_KEY) || 'null') || OC_DEFAULT_AGENT;
  } catch {
    return OC_DEFAULT_AGENT;
  }
}

type View =
  | { kind: 'chat' }
  | { kind: 'settings' }
  | NoteTarget
  | ({ kind: 'spec' } & SpecSource)
  | { kind: 'oc-panel'; runId: string | null };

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
  // OpenCode: null = módulo não instalado (501) ou ainda carregando
  const [ocAgents, setOcAgents] = useState<OcAgent[] | null>(null);
  const [ocAgent, setOcAgentState] = useState(savedOcAgent());
  const [ocMode, setOcMode] = useState(false);
  const [ocWaiting, setOcWaiting] = useState(false);
  const [ocLive, setOcLive] = useState<OcLive | null>(null);

  const setOcAgent = (id: string) => {
    setOcAgentState(id);
    try {
      localStorage.setItem(OC_AGENT_KEY, JSON.stringify(id));
    } catch {
      // sem localStorage: vale só nesta janela
    }
  };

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
    api
      .ocAgents()
      .then((d) => setOcAgents(d.agents?.length ? d.agents : null))
      .catch(() => setOcAgents(null));
  }, [refreshChats]);

  // Enquanto o OpenCode responde, consulta o estado ao vivo; ao terminar, recarrega a conversa.
  useEffect(() => {
    if (!ocWaiting || !activeId) return;
    let alive = true;
    let timer: ReturnType<typeof setTimeout>;
    const tick = async () => {
      try {
        const live = await api.ocLive(activeId);
        if (!alive) return;
        if (live.status === 'working') {
          setOcLive(live);
          timer = setTimeout(tick, OC_POLL_MS);
          return;
        }
        const data = await api.getChat(activeId);
        if (!alive) return;
        setMessages(data.messages);
        if (live.status === 'error' && !live.reply_message_id) setError('O OpenCode terminou com erro. Veja os detalhes no painel da tela antiga.');
      } catch (e) {
        if (!alive) return;
        const st = e instanceof ApiError ? e.status : 0;
        if (st !== 404 && st !== 501) {
          timer = setTimeout(tick, OC_POLL_MS);
          return;
        }
      }
      setOcWaiting(false);
      setOcLive(null);
      void refreshChats();
    };
    void tick();
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [ocWaiting, activeId, refreshChats]);

  useEffect(() => {
    const el = scroller.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages, steps, ocLive]);

  const openChat = async (id: string) => {
    if (busy) return;
    setView({ kind: 'chat' });
    setActiveId(id);
    setError('');
    const chat = chats.find((c) => c.id === id);
    setOcMode(chat?.kind === 'opencode');
    setOcLive(null);
    setOcWaiting(chat?.kind === 'opencode' && OC_ACTIVE.includes(chat.oc_status || ''));
    try {
      const data = await api.getChat(id);
      setMessages(data.messages);
    } catch (e) {
      setMessages([]);
      setError((e as Error).message);
    }
  };

  const newChat = (opencode = false) => {
    if (busy) return;
    setView({ kind: 'chat' });
    setActiveId(null);
    setMessages([]);
    setError('');
    setOcMode(opencode);
    setOcWaiting(false);
    setOcLive(null);
  };

  const sendOc = async (text: string) => {
    setBusy(true);
    setError('');
    const tempId = `${DRAFT_ID}u`;
    setMessages((m) => [...m, { id: tempId, role: 'user', content: text, mode: 'opencode' }]);
    try {
      const res = await api.ocChat({ chat_id: activeId, message: text, agent: ocAgent });
      setActiveId(res.chat.id);
      setMessages((m) => m.map((x) => (x.id === tempId ? res.user_message : x)));
      setOcLive(null);
      setOcWaiting(true);
      void refreshChats();
    } catch (e) {
      setMessages((m) => m.filter((x) => x.id !== tempId));
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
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
    if (ocMode) return sendOc(text);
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

  const openSpec = ocAgents ? (notePaths: string[], excerpt = '') => setView({ kind: 'spec', notePaths, excerpt }) : undefined;
  const openNote = (path: string) => setView({ kind: 'note', path });

  const title =
    view.kind === 'chat'
      ? chats.find((c) => c.id === activeId)?.title || (ocMode ? 'Novo projeto OpenCode' : 'Nova conversa')
      : view.kind === 'settings'
        ? 'Configurações'
        : view.kind === 'memory'
          ? 'Memória'
          : view.kind === 'spec'
            ? 'Novo SPEC'
            : view.kind === 'oc-panel'
              ? 'Painel dos agentes'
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
        onNew={() => newChat(false)}
        ocAvailable={!!ocAgents}
        onNewOc={() => newChat(true)}
        onOcPanel={() => setView({ kind: 'oc-panel', runId: null })}
        ocPanelActive={view.kind === 'oc-panel'}
        onPin={(id, pinned) => void chatAction(() => api.pinChat(id, pinned))}
        onRename={(id, t) => void chatAction(() => api.renameChat(id, t))}
        onDelete={(id) =>
          void chatAction(async () => {
            await api.deleteChat(id);
            if (id === activeId) newChat(false);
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
                    <h2>{ocMode ? 'Projeto OpenCode' : 'Pegasus'}</h2>
                    <p>
                      {ocMode
                        ? 'Descreva a tarefa. O agente escolhido trabalha numa sessão própria do OpenCode e responde aqui.'
                        : 'Anote uma ideia, peça uma avaliação ou pergunte sobre o seu Vault.'}
                    </p>
                  </div>
                )}
                {messages.map((m) => (
                  <MessageView
                key={m.id}
                msg={m}
                streaming={busy && m.id === DRAFT_ID}
                steps={busy && m.id === DRAFT_ID ? steps : undefined}
                onOpenNote={openNote}
                onVaultChanged={() => void refreshVault(search.trim() || undefined)}
                onSpec={openSpec}
              />
                ))}
                {ocWaiting && <OcLiveView live={ocLive} />}
                {error && <div className="error" role="alert">{error}</div>}
              </div>
            </div>
            <Composer
              busy={busy || ocWaiting}
              autoSendVoice={autoSendVoice}
              agents={ocMode ? ocAgents || [] : undefined}
              agent={ocAgent}
              onAgent={setOcAgent}
              onSend={(t, m) => void send(t, m)}
              onError={setError}
            />
          </>
        ) : (
          <div className="messages">
            {view.kind === 'settings' ? (
              <SettingsView />
            ) : view.kind === 'spec' ? (
              <SpecView
                key={view.notePaths.join('|') + view.excerpt.length}
                source={view}
                agents={ocAgents || []}
                folders={folders}
                onCancel={() => setView({ kind: 'chat' })}
                onStarted={(runId) => {
                  void refreshChats();
                  void refreshVault(search.trim() || undefined);
                  setView({ kind: 'oc-panel', runId });
                }}
              />
            ) : view.kind === 'oc-panel' ? (
              <OcPanelView
                agents={ocAgents || []}
                runId={view.runId}
                onOpenNote={openNote}
                onVaultChanged={() => void refreshVault(search.trim() || undefined)}
                onNewSpec={() => openSpec?.([])}
              />
            ) : (
              <NoteView
                target={view}
                folders={folders}
                onChanged={(path) => {
                  void refreshVault(search.trim() || undefined);
                  if (path) setView({ kind: 'note', path });
                }}
                onClosed={() => setView({ kind: 'chat' })}
                onSpec={openSpec && ((path) => openSpec([path]))}
              />
            )}
          </div>
        )}
      </main>
    </div>
  );
}
