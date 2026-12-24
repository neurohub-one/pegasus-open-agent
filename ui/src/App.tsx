import { useCallback, useEffect, useRef, useState } from 'react';
import {
  api,
  ApiError,
  OC_ACTIVE,
  OC_DEFAULT_AGENT,
  PROVIDER_NAMES,
  type Health,
  streamChat,
  type Chat,
  type Message,
  type Mode,
  type ModoConversa,
  type OcAgent,
  type OcLive,
  type Project,
  type VaultFolder,
} from './api';
import { Composer, type Draft } from './components/Composer';
import type { NoteRef } from './mention';
import { MessageView } from './components/MessageView';
import { NoteView, type NoteTarget } from './components/NoteView';
import { OcLiveView } from './components/OcLiveView';
import { OcPanelView } from './components/OcPanelView';
import { TerminalDock } from './components/TerminalDock';
import { BibliotecaView } from './components/BibliotecaView';
import { StatusView } from './components/StatusView';
import { ErroChat, type ChatErro } from './components/ErroChat';
import { ConflitosAviso } from './components/ConflitosAviso';
import type { ConflitoCofre } from './conflitos';
import { LixeiraView } from './components/LixeiraView';
import { ProjectView } from './components/ProjectView';
import { SettingsView } from './components/SettingsView';
import { SidePanel } from './components/SidePanel';
import { PanelLeft, SquareTerminal } from 'lucide-react';
import { ModoMenu } from './components/ModoMenu';
import { PastaPicker } from './components/PastaPicker';
import { PropostaAgenteCard } from './components/PropostaAgenteCard';
import { acaoDoAlvo, ignorar, perguntaOriginal, propostaVisivel } from './intencao';
import { Sidebar } from './components/Sidebar';
import { SpecView, type SpecSource } from './components/SpecView';
import { PrimeiroUso } from './components/PrimeiroUso';
import type { SecaoConfig } from './primeiroUso';
import { chaveConversa, guardarErro, lerErro, limparErro } from './rascunho';
import { clampSide, savedSideWidth } from './side';
import { applyTheme, savedTheme, type Theme } from './theme';

const DRAFT_ID = '__rascunho__';
const OC_AGENT_KEY = 'pegasus.ocAgent'; // mesma chave da tela antiga
const OC_POLL_MS = 2500;

/** localStorage quando existe (o card de intenção guarda ali o que a pessoa ignorou). */
function armazenamento(): Storage | undefined {
  try {
    return window.localStorage;
  } catch {
    return undefined;
  }
}

function savedOcAgent(): string {
  try {
    return JSON.parse(localStorage.getItem(OC_AGENT_KEY) || 'null') || OC_DEFAULT_AGENT;
  } catch {
    return OC_DEFAULT_AGENT;
  }
}

type View =
  | { kind: 'chat' }
  | { kind: 'settings'; secao?: SecaoConfig }
  | NoteTarget
  | ({ kind: 'spec' } & SpecSource)
  | { kind: 'oc-panel'; runId: string | null }
  | { kind: 'biblioteca' }
  | { kind: 'lixeira' }
  | { kind: 'status' }
  | { kind: 'project'; id: string | null };

export function App() {
  const [chats, setChats] = useState<Chat[]>([]);
  const [loadingChats, setLoadingChats] = useState(true);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [busy, setBusy] = useState(false);
  const [steps, setSteps] = useState<string[]>([]);
  const [autoSendVoice, setAutoSendVoice] = useState(false);
  const [error, setError] = useState('');
  const [chatErro, setChatErro] = useState<ChatErro | null>(null);
  // Mensagem que falhou volta depois de recarregar a página (guardada neste navegador até dar certo).
  useEffect(() => {
    setChatErro(lerErro(chaveConversa(activeId)));
  }, [activeId]);
  const [theme, setTheme] = useState<Theme>(savedTheme());
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [view, setView] = useState<View>({ kind: 'chat' });
  const [modoConversa, setModoConversa] = useState('');
  const [modosConversa, setModosConversa] = useState<ModoConversa[]>([]);
  const [terminalShell, setTerminalShell] = useState('powershell');
  const [terminalSinal, setTerminalSinal] = useState(0);
  const [pastaSinal, setPastaSinal] = useState(0);
  useEffect(() => {
    api.modos().then(setModosConversa).catch(() => setModosConversa([]));
    api.getConfig().then((c) => setTerminalShell(c.terminal_shell || 'powershell')).catch(() => undefined);
  }, []);
  const [pastaVersao, setPastaVersao] = useState(0);
  // Fase 4: card de intenção. `tratadas` = respostas cujo card já foi acionado nesta janela; `pastaPendente` = a
  // mensagem que segue com as mãos depois que a pessoa escolher a pasta pelo card.
  const [tratadas, setTratadas] = useState<ReadonlySet<string>>(() => new Set());
  const [, setIgnoradasVersao] = useState(0);
  const [pastaPendente, setPastaPendente] = useState<{ chatId: string; texto: string; modo: Mode } | null>(null);
  const [folders, setFolders] = useState<VaultFolder[]>([]);
  const [search, setSearch] = useState('');
  const [projects, setProjects] = useState<Project[]>([]);
  const [draftProjectId, setDraftProjectId] = useState<string | null>(null);
  // Paridade com a tela antiga: @nota, pensar mais, atalhos e servidor fora do ar
  const [pinned, setPinned] = useState<NoteRef[]>([]);
  const [thinkMore, setThinkMore] = useState(false);
  const [pesquisaProfunda, setPesquisaProfunda] = useState(false);
  const [provedor, setProvedor] = useState(''); // menu "+": modelo das próximas mensagens ('' = automático)
  const [draft, setDraft] = useState<Draft | null>(null);
  const [health, setHealth] = useState<Health | null>(null);
  const [offline, setOffline] = useState(false);
  // Conversa por voz mãos-livres
  const sendRef = useRef<(text: string, mode: Mode) => Promise<string | null>>(async () => null);
  // Painel lateral: nota aberta ao lado da conversa
  const [side, setSide] = useState<{ kind: 'note'; path: string } | { kind: 'memory' } | null>(null);
  const [sideWidth, setSideWidth] = useState(() => clampSide(savedSideWidth(), window.innerWidth - 264));
  const scroller = useRef<HTMLDivElement>(null);
  const parar = useRef<AbortController | null>(null);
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

  const [conflitos, setConflitos] = useState<ConflitoCofre[]>([]);
  // "Abrir as duas": a nota original fica na área principal e a cópia ao lado (só para essa nota).
  const [ladoALado, setLadoALado] = useState<string | null>(null);
  // Fase 3: notas geradas que a pessoa editou no Obsidian. Falha (servidor antigo, Vault fora) = sem aviso.
  const refreshConflitos = useCallback(async () => {
    try {
      setConflitos(await api.conflitosCofre());
    } catch {
      setConflitos([]);
    }
  }, []);
  const refreshVault = useCallback(async (q?: string) => {
    void refreshConflitos();
    try {
      setFolders(await api.vaultTree(q));
    } catch {
      // Vault indisponível: a seção fica vazia e a conversa segue funcionando
    }
  }, [refreshConflitos]);
  useEffect(() => {
    const t = setInterval(() => void refreshConflitos(), 60_000);
    return () => clearInterval(t);
  }, [refreshConflitos]);

  useEffect(() => {
    const t = setTimeout(() => void refreshVault(search.trim() || undefined), search ? 250 : 0);
    return () => clearTimeout(t);
  }, [search, refreshVault]);

  useEffect(() => {
    let alive = true;
    const beat = async () => {
      try {
        const h = await api.health();
        if (!alive) return;
        setHealth(h);
        setOffline(false);
      } catch (e) {
        if (alive && e instanceof ApiError && e.code === 'offline') setOffline(true);
      }
    };
    void beat();
    const t = setInterval(beat, 30000);
    const back = () => void beat();
    window.addEventListener('focus', back);
    return () => {
      alive = false;
      clearInterval(t);
      window.removeEventListener('focus', back);
    };
  }, []);

  const refreshProjects = useCallback(async () => {
    try {
      setProjects(await api.listProjects());
    } catch {
      // sem projetos: a seção fica vazia e o resto segue funcionando
    }
  }, []);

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
    void refreshProjects();
    api.getConfig().then((c) => setAutoSendVoice(c.auto_send_voice)).catch(() => undefined);
    api
      .ocAgents()
      .then((d) => setOcAgents(d.agents?.length ? d.agents : null))
      .catch(() => setOcAgents(null));
  }, [refreshChats, refreshProjects]);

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
        if (live.status === 'error' && !live.reply_message_id) setError('O OpenCode terminou com erro. Veja os detalhes no painel dos agentes.');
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
    const fit = () => setSideWidth((w) => clampSide(w, window.innerWidth - 264));
    window.addEventListener('resize', fit);
    return () => window.removeEventListener('resize', fit);
  }, []);

  useEffect(() => {
    if (!side) return;
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      if (e.key === 'Escape' && !(t && /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName))) setSide(null);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [side]);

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
    setDraftProjectId(null);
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

  const newChat = (opencode = false, projectId: string | null = null) => {
    if (busy) return;
    setView({ kind: 'chat' });
    setDraftProjectId(projectId);
    setPinned([]);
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
      const res = await api.ocChat({ chat_id: activeId, message: text, agent: ocAgent, pinned_notes: pinned.map((n) => n.path) });
      setPinned([]);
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

  const send = async (text: string, mode: Mode, extra: { pesquisaProfunda?: boolean } = {}): Promise<string | null> => {
    if (ocMode) {
      await sendOc(text);
      return null;
    }
    setBusy(true);
    setError('');
    setChatErro(null);
    limparErro(chaveConversa(activeId));
    setSteps([]);
    const addStep = (t: string) => setSteps((s) => (t && s[s.length - 1] !== t ? [...s, t] : s));
    const userMsg: Message = { id: `${DRAFT_ID}u`, role: 'user', content: text, mode };
    const draft: Message = { id: DRAFT_ID, role: 'assistant', content: '', mode };
    setMessages((m) => [...m, userMsg, draft]);
    const patchDraft = (fn: (d: Message) => Message) =>
      setMessages((m) => m.map((x) => (x.id === DRAFT_ID ? fn(x) : x)));
    const controle = new AbortController();
    parar.current = controle;
    const conhecidas = new Set(chats.map((c) => c.id));
    // Sem resposta, os ids provisórios mudam para não se confundir com o próximo envio.
    const soltarIds = () => {
      const n = Date.now();
      setMessages((m) =>
        m.map((x) => (x.id === DRAFT_ID ? { ...x, id: `parado-${n}` } : x.id === `${DRAFT_ID}u` ? { ...x, id: `parado-${n}u` } : x)),
      );
    };
    try {
      const done = await streamChat(
        {
          message: text,
          chat_id: activeId,
          mode,
          visual: true,
          project_id: activeId ? undefined : draftProjectId,
          pinned_notes: pinned.map((n) => n.path),
          ...(thinkMore ? { raciocinio: 'longo' as const } : {}),
          ...(pesquisaProfunda || extra.pesquisaProfunda ? { pesquisa_profunda: true } : {}),
          ...(modoConversa ? { modo_conversa: modoConversa } : {}),
          ...(provedor ? { provedor } : {}),
        },
        {
          signal: controle.signal,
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
      setPinned([]);
      setThinkMore(false);
      void refreshChats();
      if (!activeId && draftProjectId) void refreshProjects();
      void refreshVault(search.trim() || undefined); // a nota da conversa (07-Conversas) muda a cada resposta
      return done.assistant_message.content;
    } catch (e) {
      const parou = (e as Error).name === 'AbortError';
      setMessages((m) => m.filter((x) => x.id !== DRAFT_ID || x.content || parou));
      if (parou) {
        patchDraft((d) => ({ ...d, content: `${d.content}\n\n_Resposta interrompida._`.trim() }));
        soltarIds();
        // O servidor guarda a sua mensagem; numa conversa nova, ela aparece logo depois.
        setTimeout(() => {
          void api.listChats().then((lista) => {
            setChats(lista);
            const nova = activeId ? null : lista.find((c) => !conhecidas.has(c.id));
            if (nova) setActiveId((atual) => atual ?? nova.id);
          });
        }, 1500);
        return null;
      }
      soltarIds();
      const chatDoErro = e instanceof ApiError ? e.chatId : undefined;
      const erro: ChatErro =
        e instanceof ApiError
          ? { message: e.message, code: e.code, status: e.status, texto: text, modo: mode }
          : { message: 'Falha inesperada na resposta.', status: 0, code: 'inesperado', texto: text, modo: mode };
      guardarErro(chaveConversa(chatDoErro ?? activeId), erro);
      setChatErro(erro);
      if (chatDoErro && chatDoErro !== activeId) {
        setActiveId(chatDoErro);
        void refreshChats();
      }
      return null;
    } finally {
      setBusy(false);
      setSteps([]);
    }
  };

  const openSpec = ocAgents ? (notePaths: string[], excerpt = '') => setView({ kind: 'spec', notePaths, excerpt }) : undefined;
  const openNote = (path: string) => setView({ kind: 'note', path });
  const allNotes: NoteRef[] = folders.flatMap((f) => f.notes.map((n) => ({ path: n.path, title: n.title, folder: f.label })));
  const pin = (n: NoteRef) => setPinned((ps) => (ps.some((x) => x.path === n.path) ? ps : [...ps, n]));
  const putDraft = (d: Omit<Draft, 'nonce'>) => setDraft({ ...d, nonce: Date.now() });
  /** "Próximo passo" de uma nota: fixa a nota e prepara a mensagem na conversa. */
  const startFromNote = (path: string, title: string, mode: Mode, text: string) => {
    newChat(false);
    pin({ path, title });
    putDraft({ text, mode });
  };
  /** Na conversa, a nota abre ao lado; nas outras telas, na área principal. */
  const openNoteBeside = (path: string) => setSide({ kind: 'note', path });

  const activeChat = chats.find((c) => c.id === activeId);
  const abrirChatGeral = async () => {
    if (busy) return;
    try {
      const g = await api.chatGeral();
      if (!chats.some((c) => c.id === g.id)) await refreshChats();
      await openChat(g.id);
    } catch (e) {
      setError((e as Error).message);
    }
  };
  const virarConversa = async (texto: string) => {
    if (!activeId || busy) return;
    try {
      const nova = await api.virarConversa(activeId, texto);
      await refreshChats();
      setView({ kind: 'chat' });
      setActiveId(nova.id);
      setMessages((await api.getChat(nova.id)).messages);
      void refreshVault(search.trim() || undefined);
    } catch (e) {
      setError((e as Error).message);
    }
  };
  const vincularPasta = async (pasta: string) => {
    if (!activeId) return;
    await api.vincularPasta(activeId, pasta);
    await refreshChats();
    setPastaVersao((n) => n + 1);
    // Fase 4: a pessoa confirmou "Pastas e Terminal" no card e escolheu a pasta: a mensagem segue com as mãos.
    const pend = pastaPendente;
    setPastaPendente(null);
    if (pasta && pend && pend.chatId === activeId) void send(pend.texto, pend.modo);
  };
  const cardIntencao = view.kind === 'chat' && !ocMode
    ? propostaVisivel(messages, { chatId: activeId, ocupado: busy, tratadas, guardado: armazenamento() })
    : null;
  const confirmarIntencao = () => {
    if (!cardIntencao) return;
    const { msgId, proposta } = cardIntencao;
    const resposta = messages.find((m) => m.id === msgId);
    const texto = perguntaOriginal(messages, msgId);
    const modo: Mode = resposta?.mode === 'avaliar' ? 'avaliar' : 'rapido';
    const acao = acaoDoAlvo(proposta);
    if (acao === 'nenhuma' || !texto) return;
    setTratadas((t) => new Set(t).add(msgId));
    if (acao === 'refazer_com_pesquisa') void send(texto, modo, { pesquisaProfunda: true });
    else if (acao === 'escolher_pasta' && activeId) {
      setPastaPendente({ chatId: activeId, texto, modo });
      setPastaSinal((n) => n + 1);
    }
  };
  const ignorarIntencao = () => {
    if (!cardIntencao) return;
    ignorar(activeId, cardIntencao.proposta.alvo, armazenamento());
    setTratadas((t) => new Set(t).add(cardIntencao.msgId));
    setIgnoradasVersao((n) => n + 1);
  };
  const chatProject = projects.find((x) => x.id === (activeId ? activeChat?.project_id : draftProjectId)) || null;
  const viewProject = view.kind === 'project' && view.id ? projects.find((x) => x.id === view.id) || null : null;
  sendRef.current = send;

  const title =
    view.kind === 'chat'
      ? activeChat?.title || (ocMode ? 'Novo projeto OpenCode' : 'Nova conversa')
      : view.kind === 'settings'
        ? 'Configurações'
        : view.kind === 'memory'
          ? 'Memória'
          : view.kind === 'spec'
            ? 'Novo SPEC'
            : view.kind === 'oc-panel'
              ? 'Painel dos agentes'
              : view.kind === 'biblioteca'
                ? 'Biblioteca'
                : view.kind === 'lixeira'
                  ? 'Lixeira'
                      : view.kind === 'status'
                        ? 'Status do Pegasus'
              : view.kind === 'project'
                ? viewProject?.name || 'Novo projeto'
                : 'Vault';

  const mostraLado = view.kind === 'chat' || (view.kind === 'note' && view.path === ladoALado);

  return (
    <div className={'app' + (sidebarOpen ? '' : ' sb-closed') + (side && mostraLado ? ' has-side' : '')}>
      <Sidebar
        chats={chats}
        onChatGeral={() => void abrirChatGeral()}
        geralActive={view.kind === 'chat' && activeChat?.kind === 'geral'}
        onBiblioteca={() => setView({ kind: 'biblioteca' })}
        bibliotecaActive={view.kind === 'biblioteca'}
        folders={folders}
        activeChatId={view.kind === 'chat' ? activeId : null}
        activeNote={view.kind === 'note' ? view.path : null}
        loading={loadingChats}
        theme={theme}
        search={search}
        onSearch={setSearch}
        onSelect={(id) => void openChat(id)}
        onNew={() => newChat(false)}
        onPin={(id, pinned) => void chatAction(() => api.pinChat(id, pinned))}
        onRename={(id, t) => void chatAction(() => api.renameChat(id, t))}
        onDelete={(id) =>
          void chatAction(async () => {
            await api.deleteChat(id);
            if (id === activeId) newChat(false);
          })
        }
        onGuardar={(id, ideiasNaInbox) =>
          void chatAction(async () => {
            const r = await api.guardarChat(id, { ideias_na_inbox: ideiasNaInbox });
            if (id === activeId) newChat(false);
            setView({ kind: 'note', path: r.nota });
            if (r.avisos.length) throw new Error(r.avisos.join(' '));
          })
        }
        onStatus={() => setView({ kind: 'status' })}
        statusActive={view.kind === 'status'}
        onOpenNote={(path) => setView({ kind: 'note', path })}
        onNewNote={(folder) => setView({ kind: 'new', folder })}
        onMemory={() => setView({ kind: 'memory' })}
        onOpenVaultFolder={() => void api.openVaultFolder().catch((e: Error) => setError(e.message))}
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
            <PanelLeft size={18} aria-hidden />
          </button>
          <h1>
            {title}
            {view.kind === 'chat' && chatProject && (
              <button type="button" className="project-tag" onClick={() => setView({ kind: 'project', id: chatProject.id })} title="Abrir o projeto">
                {chatProject.name}
              </button>
            )}
          </h1>
          {view.kind === 'chat' && !ocMode && (
            <div className="topbar-tools">
              {modosConversa.length > 0 && <ModoMenu modos={modosConversa} atual={modoConversa} onEscolher={setModoConversa} />}
              {activeId && (
                <PastaPicker
                    atual={activeChat?.pasta || ''}
                    herdada={chatProject?.pasta || ''}
                    onEscolher={vincularPasta}
                    abrirSinal={pastaSinal}
                    onFechar={() => setPastaPendente(null)}
                  />
              )}
              {activeId && (
                <button type="button" className="icon-btn" aria-label="Abrir o terminal" title="Terminal na pasta da conversa (Ctrl+')"
                  onClick={() => setTerminalSinal((n) => n + 1)}>
                  <SquareTerminal size={17} aria-hidden />
                </button>
              )}
            </div>
          )}
          {health && (
            <button
              type="button"
              className={'ai-status' + (health.ai?.chain?.length ? '' : ' warn')}
              onClick={() => setView({ kind: 'settings', secao: 'modelos' })}
              title={
                health.ai?.chain?.length
                  ? `Conversa com ${health.ai.chain.map((x) => PROVIDER_NAMES[x] || x).join(', depois ')}`
                  : 'Ligue um modelo de IA em Configurações'
              }
            >
              <span className={'status-dot ' + (health.ai?.chain?.length ? 'done' : 'error')} />
              {health.ai?.chain?.length ? PROVIDER_NAMES[health.ai.chain[0]] || health.ai.chain[0] : 'Configurar IA'}
            </button>
          )}
        </header>
        {offline && (
          <div className="offline-bar" role="alert">
            O servidor do Pegasus está fora do ar. Tentando de novo a cada 30 segundos.
          </div>
        )}
        <ConflitosAviso
          conflitos={conflitos}
          onAbrirAsDuas={(c) => {
            setView({ kind: 'note', path: c.original });
            setSide({ kind: 'note', path: c.copia });
            setLadoALado(c.original);
          }}
          onDispensar={async (c) => {
            try {
              await api.dispensarConflito(c.original);
            } catch (e) {
              setError((e as Error).message);
            }
            await refreshConflitos();
          }}
        />
        {view.kind === 'chat' ? (
          <>
            <div className="messages" ref={scroller}>
              <div className="messages-inner">
                {messages.length === 0 && !error && (
                  <div className="empty">
                    <img src="/pegasus-logo.png" alt="" />
                    <h2>{ocMode ? 'Projeto OpenCode' : chatProject ? chatProject.name : activeChat?.kind === 'geral' ? 'Chat geral' : 'Pegasus'}</h2>
                    <p>
                      {activeChat?.kind === 'geral'
                        ? 'Despeje as ideias aqui. Eu ligo cada uma ao que você já conversou, e a ideia séria vira conversa própria.'
                        : ocMode
                        ? 'Descreva a tarefa. O agente escolhido trabalha numa sessão própria do OpenCode e responde aqui.'
                        : chatProject
                          ? 'Conversa dentro do projeto: as instruções, os arquivos e as notas fixas dele já entram no contexto.'
                          : 'Converse, pesquise na web, anote ideias ou pergunte sobre as suas notas.'}
                    </p>
                    {!ocMode && (
                      <div className="quick">
                        <button type="button" className="btn" onClick={() => putDraft({ text: 'Anota essa ideia: ', mode: 'rapido' })}>
                          Capturar ideia
                        </button>
                        <button
                          type="button"
                          className="btn"
                          disabled={busy}
                          onClick={() =>
                            putDraft({
                              mode: 'avaliar',
                              send: true,
                              text: 'Avalie as ideias da minha Inbox com Retorno, Velocidade e Esforço, compare as opções e grave as avaliações e a decisão no Vault.',
                            })
                          }
                        >
                          Avaliar a Inbox
                        </button>
                        <button type="button" className="btn" onClick={() => putDraft({ text: 'Pesquise na web: ', mode: 'rapido' })}>
                          Pesquisar na web
                        </button>
                      </div>
                    )}
                    {!ocMode && !chatProject && activeChat?.kind !== 'geral' && (!health?.ai?.chain?.length || health?.vault_ok === false) && (
                      <PrimeiroUso
                        onConfigurar={(secao) => setView({ kind: 'settings', secao })}
                        onStatus={() => setView({ kind: 'status' })}
                        onMudou={() => void api.health().then(setHealth).catch(() => undefined)}
                      />
                    )}
                  </div>
                )}
                {messages.map((m) => (
                  <MessageView
                key={m.id}
                msg={m}
                streaming={busy && m.id === DRAFT_ID}
                steps={busy && m.id === DRAFT_ID ? steps : undefined}
                onOpenNote={openNoteBeside}
                onVaultChanged={() => void refreshVault(search.trim() || undefined)}
                onContinue={busy ? undefined : (t) => void send(t, (m.mode as Mode) === 'avaliar' ? 'avaliar' : 'rapido')}
                onVirarConversa={
                  activeChat?.kind === 'geral' && m.role === 'assistant' && !busy
                    ? () => {
                        const i = messages.indexOf(m);
                        const pergunta = [...messages.slice(0, i)].reverse().find((x) => x.role === 'user');
                        void virarConversa(pergunta?.content || m.content);
                      }
                    : undefined
                }
              />
                ))}
                {cardIntencao && (
                  <PropostaAgenteCard
                    key={cardIntencao.msgId}
                    proposta={cardIntencao.proposta}
                    onConfirmar={confirmarIntencao}
                    onIgnorar={ignorarIntencao}
                  />
                )}
                {ocWaiting && <OcLiveView live={ocLive} />}
                {chatErro && !busy && (
                  <ErroChat
                    erro={chatErro}
                    onTentar={() => {
                      const t = chatErro.texto;
                      setChatErro(null);
                      setMessages((m) => m.filter((x) => !(x.id === `${DRAFT_ID}u` && x.content === t)));
                      void send(t, chatErro.modo === 'avaliar' ? 'avaliar' : 'rapido');
                    }}
                    onConfiguracoes={() => setView({ kind: 'settings', secao: 'modelos' })}
                    onStatus={() => setView({ kind: 'status' })}
                  />
                )}
                {error && <div className="error" role="alert">{error}</div>}
              </div>
            </div>
            <Composer
              busy={busy || ocWaiting}
                onStop={busy && !ocMode ? () => parar.current?.abort() : undefined}
              autoSendVoice={autoSendVoice}
              agents={ocMode ? ocAgents || [] : undefined}
              agent={ocAgent}
              onAgent={setOcAgent}
              onSend={(t, m) => void send(t, m)}
              onError={setError}
              notes={allNotes}
              pinned={pinned}
              onPin={pin}
              onUnpin={(path) => setPinned((ps) => ps.filter((x) => x.path !== path))}
              thinkMore={thinkMore}
              onThinkMore={setThinkMore}
              pesquisaProfunda={pesquisaProfunda}
              onPesquisaProfunda={setPesquisaProfunda}
              draft={draft}
              onDraftUsed={() => setDraft(null)}
              provedores={health?.ai?.configured}
              provedor={provedor}
              onProvedor={setProvedor}
              onPasta={!ocMode && activeId ? () => setPastaSinal((n) => n + 1) : undefined}
              onTerminal={!ocMode && activeId ? () => setTerminalSinal((n) => n + 1) : undefined}
            />
            {!ocMode && activeId && (
              <TerminalDock
                chave={`chat:${activeId}`}
                versao={pastaVersao}
                abrirSinal={terminalSinal}
                onEscolherPasta={() => setPastaSinal((n) => n + 1)}
                shell={terminalShell}
                onShell={async (sh) => {
                  await api.salvarTerminal(sh);
                  setTerminalShell(sh);
                }}
                onEnviarConversa={(texto) => putDraft({ text: '```\n' + texto.trimEnd() + '\n```\n' })}
              />
            )}
          </>
        ) : (
          <div className="messages">
            {view.kind === 'settings' ? (
              <SettingsView secao={view.secao} onLixeira={() => setView({ kind: 'lixeira' })} />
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
            ) : view.kind === 'project' ? (
              <ProjectView
                project={viewProject}
                chats={chats.filter((c) => view.id && c.project_id === view.id)}
                folders={folders}
                onSaved={(p) => {
                  setPastaVersao((n) => n + 1);
                  setProjects((ps) => [p, ...ps.filter((x) => x.id !== p.id)]);
                  setView({ kind: 'project', id: p.id });
                }}
                onDeleted={() => {
                  void refreshProjects();
                  void refreshChats();
                  setView({ kind: 'chat' });
                }}
                onOpenChat={(id) => void openChat(id)}
                onNewChat={(id) => newChat(false, id)}
                onOpenNote={openNote}
              />
            ) : view.kind === 'lixeira' ? (
              <LixeiraView onRestaurada={() => void refreshChats()} />
            ) : view.kind === 'status' ? (
              <StatusView onConfiguracoes={() => setView({ kind: 'settings' })} />
            ) : view.kind === 'biblioteca' ? (
              <BibliotecaView
                onOpenNote={openNote}
                onMudou={() => void refreshVault(search.trim() || undefined)}
                onConversar={(text) => {
                  newChat(false);
                  putDraft({ text, mode: 'rapido' });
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
                onStart={(path, title, mode, text) => startFromNote(path, title, mode, text)}
                printable
                onSide={
                  view.kind === 'note' || view.kind === 'memory'
                    ? () => {
                        setSide(view.kind === 'note' ? { kind: 'note', path: view.path } : { kind: 'memory' });
                        setView({ kind: 'chat' });
                      }
                    : undefined
                }
              />
            )}
          </div>
        )}
        {view.kind === 'project' && view.id && <TerminalDock chave={`projeto:${view.id}`} versao={pastaVersao} />}
      </main>
      {side && mostraLado && (
        <SidePanel
          key={side.kind === 'note' ? side.path : 'memory'}
          target={side}
          width={sideWidth}
          folders={folders}
          onWidth={setSideWidth}
          onClose={() => setSide(null)}
          onFull={() => {
            setView(side);
            setSide(null);
          }}
          onChanged={() => void refreshVault(search.trim() || undefined)}
          onSpec={openSpec && ((path) => openSpec([path]))}
        />
      )}
    </div>
  );
}
