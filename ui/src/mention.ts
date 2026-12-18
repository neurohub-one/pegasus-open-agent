// @nota no campo de mensagem: fixa uma nota do Vault no contexto da próxima mensagem (pinned_notes).

export interface NoteRef {
  path: string;
  title: string;
  folder?: string;
}

const MENTION_RE = /(^|\s)@([^\s@]{0,60})$/;

export const normalize = (t: string) =>
  String(t || '')
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase();

/** Menção aberta logo antes do cursor: onde começa o @ e o que já foi digitado. */
export function findMention(text: string, caret: number): { start: number; query: string } | null {
  const m = text.slice(0, caret).match(MENTION_RE);
  if (!m) return null;
  return { start: caret - m[2].length - 1, query: m[2] };
}

export function mentionCandidates(notes: NoteRef[], query: string, exclude: string[] = [], limit = 8): NoteRef[] {
  const q = normalize(query);
  const pool = notes.filter((n) => !exclude.includes(n.path));
  return (q ? pool.filter((n) => normalize(`${n.title} ${n.path}`).includes(q)) : pool).slice(0, limit);
}

/** Tira o "@consulta" do texto; devolve o texto novo e a posição do cursor. */
export function removeMention(text: string, start: number, end: number): { text: string; caret: number } {
  const before = text.slice(0, start);
  let after = text.slice(end);
  if (before.endsWith(' ') && after.startsWith(' ')) after = after.slice(1);
  return { text: before + after, caret: before.length };
}
