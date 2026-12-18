// Regras puras dos projetos na tela nova (testadas em projects.test.ts).
import { PROJECT_FILE_MAX_CHARS, type Chat } from './api';

/** Extensões aceitas no envio de arquivos do projeto: só texto. */
export const PROJECT_FILE_ACCEPT = '.md,.txt,.csv,.json,.yaml,.yml,.xml,.html,.css,.js,.ts,.tsx,.jsx,.py,.sql,.sh,.toml,.ini,.log';

/** Erro para mostrar ao usuário, ou null se o arquivo pode ir para o projeto. */
export function projectFileError(name: string, content: string): string | null {
  if (!content.trim()) return `${name} está vazio.`;
  if (content.includes('\u0000')) return `${name} não é um arquivo de texto.`;
  if (content.length > PROJECT_FILE_MAX_CHARS) return `${name} é grande demais (máx. 200.000 caracteres).`;
  return null;
}

/** Conversas comuns de cada projeto; as fixadas e as do OpenCode ficam nas seções delas. */
export function chatsByProject(chats: Chat[]): Map<string, Chat[]> {
  const out = new Map<string, Chat[]>();
  for (const c of chats) {
    if (!c.project_id || c.pinned || c.kind === 'opencode') continue;
    out.set(c.project_id, [...(out.get(c.project_id) || []), c]);
  }
  return out;
}

export const fmtChars = (n: number) => (n < 1000 ? `${n} caracteres` : `${(n / 1000).toLocaleString('pt-BR', { maximumFractionDigits: 1 })} mil caracteres`);
