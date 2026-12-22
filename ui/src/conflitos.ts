/** Fase 3: avisos de conflito do cofre (GET/DELETE /api/vault/conflitos), calculados na tela.
 *
 * Um conflito existe quando uma nota que o Pegasus gera e regera (conversa, ficha de livro, capítulo, insights) foi
 * editada à mão no Obsidian. A edição ficou na nota original; a versão nova do Pegasus foi para a cópia
 * "<nome> (versão do Pegasus).md". O aviso some quando a pessoa dispensa ou apaga a cópia. */

export interface ConflitoCofre {
  original: string;
  copia: string;
  em?: string;
  vezes?: number;
}

/** Só entradas com os dois caminhos de nota do Vault (.md, sem prefixo nem `..`). */
export function conflitosValidos(lista: unknown): ConflitoCofre[] {
  if (!Array.isArray(lista)) return [];
  const ok = (p: unknown): p is string =>
    typeof p === 'string' && p.toLowerCase().endsWith('.md') && !/^[a-z]{2,}:/i.test(p) && !p.split('/').includes('..');
  return lista.filter((c): c is ConflitoCofre => !!c && typeof c === 'object' && ok((c as ConflitoCofre).original) && ok((c as ConflitoCofre).copia));
}

/** Nome da nota para a tela: o arquivo sem a pasta e sem o ".md". */
export function nomeNota(path: string): string {
  const arq = path.split('/').pop() || path;
  return arq.replace(/\.md$/i, '');
}

/** Frase curta da barra: quantas notas geradas foram editadas no Obsidian. */
export function resumoConflitos(lista: ConflitoCofre[]): string {
  const n = lista.length;
  if (n === 0) return '';
  if (n === 1) return `A nota "${nomeNota(lista[0].original)}" foi editada no Obsidian. A versão nova do Pegasus ficou numa cópia.`;
  return `${n} notas geradas pelo Pegasus foram editadas no Obsidian. As versões novas ficaram em cópias.`;
}

/** Linha de detalhe de um conflito ("editada 2 vezes", "em 21/12/2026 14:03"). */
export function detalheConflito(c: ConflitoCofre): string {
  const partes: string[] = [];
  if (c.em) {
    const d = new Date(c.em);
    if (!Number.isNaN(d.getTime())) {
      const dd = String(d.getDate()).padStart(2, '0');
      const mm = String(d.getMonth() + 1).padStart(2, '0');
      const hh = String(d.getHours()).padStart(2, '0');
      const mi = String(d.getMinutes()).padStart(2, '0');
      partes.push(`em ${dd}/${mm}/${d.getFullYear()} ${hh}:${mi}`);
    }
  }
  if ((c.vezes || 0) > 1) partes.push(`${c.vezes} vezes`);
  return partes.join(' · ');
}
