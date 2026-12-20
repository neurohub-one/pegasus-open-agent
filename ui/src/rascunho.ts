/** Mensagem que falhou fica guardada neste navegador até dar certo, para não sumir se a página recarregar. */
import type { ChatErro } from './components/ErroChat';

const LS_KEY = 'pegasus.chatErro';
const MAX = 30;

type Mapa = Record<string, ChatErro & { em: number }>;

function ler(store: Storage | undefined): Mapa {
  try {
    const m = JSON.parse(store?.getItem(LS_KEY) || '{}');
    return m && typeof m === 'object' ? (m as Mapa) : {};
  } catch {
    return {};
  }
}

function gravar(store: Storage | undefined, m: Mapa) {
  try {
    const chaves = Object.keys(m).sort((a, b) => (m[a].em || 0) - (m[b].em || 0));
    for (const k of chaves.slice(0, Math.max(0, chaves.length - MAX))) delete m[k];
    store?.setItem(LS_KEY, JSON.stringify(m));
  } catch {
    // sem localStorage: vale só nesta janela
  }
}

const loja = (): Storage | undefined => (typeof localStorage === 'undefined' ? undefined : localStorage);

/** Chave da conversa: o id, ou "nova" para a conversa que ainda não existe. */
export const chaveConversa = (id: string | null | undefined) => id || 'nova';

export function guardarErro(chave: string, erro: ChatErro, store: Storage | undefined = loja()) {
  const m = ler(store);
  m[chave] = { ...erro, em: Date.now() };
  gravar(store, m);
}

/** Erro guardado desta conversa, marcado como restaurado (a mensagem não está mais na tela). */
export function lerErro(chave: string, store: Storage | undefined = loja()): ChatErro | null {
  const e = ler(store)[chave];
  if (!e || typeof e.texto !== 'string' || !e.texto) return null;
  const { em: _em, ...erro } = e;
  return { ...erro, restaurado: true };
}

export function limparErro(chave: string, store: Storage | undefined = loja()) {
  const m = ler(store);
  if (chave in m) {
    delete m[chave];
    gravar(store, m);
  }
}
