// Cliente da API do Pegasus (FastAPI em 127.0.0.1). Os contratos estão em docs/CONTRATOS.md.

export type Mode = 'rapido' | 'avaliar';

export interface Chat {
  id: string;
  title: string;
  updated_at: string;
  kind: string;
  pinned: boolean;
}

export interface Action {
  type: string;
  title?: string;
  path?: string;
  [key: string]: unknown;
}

export interface Source {
  path?: string;
  title?: string;
  url?: string;
  [key: string]: unknown;
}

export interface Message {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  mode?: string;
  actions?: Action[];
  created_at?: string;
  model?: string;
  meta?: { provider?: string; reasoning?: string; sources?: Source[]; [key: string]: unknown };
}

export interface ChatDone {
  type: 'done';
  ok: boolean;
  chat_id: string;
  chat_title: string;
  user_message_id: string;
  assistant_message: Message;
  provider?: string;
  reasoning?: string;
  sources?: Source[];
}

export type StreamEvent =
  | { type: 'delta'; text: string }
  | { type: 'status'; text: string }
  | { type: 'actions'; actions: Action[] }
  | ChatDone
  | { type: 'error'; status?: number; error?: string; code?: string };

export class ApiError extends Error {
  constructor(message: string, public status = 0, public code?: string) {
    super(message);
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, {
      method,
      cache: 'no-store',
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError('Servidor do Pegasus indisponível. Ele está rodando?', 0, 'offline');
  }
  let data: unknown = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  if (!res.ok) {
    const d = data as { error?: string; code?: string } | null;
    throw new ApiError(d?.error || `Erro HTTP ${res.status}`, res.status, d?.code);
  }
  return data as T;
}

export const api = {
  listChats: () => request<{ chats: Chat[] }>('GET', '/api/chats').then((d) => d.chats),
  getChat: (id: string) =>
    request<{ chat: Chat; messages: Message[] }>('GET', `/api/chats/${encodeURIComponent(id)}`),
  deleteChat: (id: string) => request<{ ok: boolean }>('DELETE', `/api/chats/${encodeURIComponent(id)}`),
  pinChat: (id: string, pinned: boolean) =>
    request<{ chat: Chat }>('POST', `/api/chats/${encodeURIComponent(id)}/pin`, { pinned }),
};

/** Separa um buffer de Server-Sent Events em eventos completos e devolve o resto ainda incompleto. */
export function parseSse(buffer: string): { events: StreamEvent[]; rest: string } {
  const events: StreamEvent[] = [];
  let rest = buffer.replace(/\r\n/g, '\n');
  let idx: number;
  while ((idx = rest.indexOf('\n\n')) >= 0) {
    const chunk = rest.slice(0, idx);
    rest = rest.slice(idx + 2);
    const data = chunk
      .split('\n')
      .filter((l) => l.startsWith('data:'))
      .map((l) => l.slice(5).replace(/^ /, ''))
      .join('\n');
    if (!data) continue;
    try {
      const ev = JSON.parse(data);
      if (ev && typeof ev.type === 'string') events.push(ev as StreamEvent);
    } catch {
      // pedaço malformado: ignora, como a tela antiga
    }
  }
  return { events, rest };
}

export interface StreamHandlers {
  onDelta?: (text: string) => void;
  onStatus?: (text: string) => void;
  onActions?: (actions: Action[]) => void;
  signal?: AbortSignal;
}

/** POST /api/chat/stream: chama os handlers a cada evento e devolve o evento final `done`. */
export async function streamChat(
  body: { message: string; chat_id?: string | null; mode?: Mode },
  h: StreamHandlers = {},
): Promise<ChatDone> {
  let res: Response;
  try {
    res = await fetch('/api/chat/stream', {
      method: 'POST',
      cache: 'no-store',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal: h.signal,
    });
  } catch (e) {
    if ((e as Error).name === 'AbortError') throw e;
    throw new ApiError('Servidor do Pegasus indisponível. Ele está rodando?', 0, 'offline');
  }
  if (!res.ok || !res.body) {
    let d: { error?: string; code?: string } | null = null;
    try {
      d = await res.json();
    } catch {
      d = null;
    }
    throw new ApiError(d?.error || `Erro HTTP ${res.status}`, res.status, d?.code);
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = '';
  let done: ChatDone | null = null;
  for (;;) {
    const { value, done: end } = await reader.read();
    if (value) buf += decoder.decode(value, { stream: true });
    const parsed = parseSse(end ? buf + '\n\n' : buf);
    buf = parsed.rest;
    for (const ev of parsed.events) {
      if (ev.type === 'delta') h.onDelta?.(ev.text || '');
      else if (ev.type === 'status') h.onStatus?.(ev.text || '');
      else if (ev.type === 'actions') h.onActions?.(ev.actions || []);
      else if (ev.type === 'done') done = ev;
      else if (ev.type === 'error') throw new ApiError(ev.error || 'Falha na resposta.', ev.status || 500, ev.code);
    }
    if (end) break;
  }
  if (!done) throw new ApiError('A resposta foi interrompida. Tente de novo.', 0, 'stream_cut');
  return done;
}
