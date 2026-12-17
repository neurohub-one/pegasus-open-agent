// Diff por linhas (LCS) para revisar alterações que a IA propõe numa nota existente.

export type DiffOp = ' ' | '+' | '-';
export interface DiffLine { op: DiffOp; text: string }
export type DiffRow = DiffLine | { op: 'skip'; count: number };

const MAX_LINES = 1500;

export function diffLines(oldText: string, newText: string): DiffLine[] {
  const a = (oldText || '').replace(/\r\n/g, '\n').split('\n');
  const b = (newText || '').replace(/\r\n/g, '\n').split('\n');
  if (a.length > MAX_LINES || b.length > MAX_LINES) {
    return [...a.map((text) => ({ op: '-' as const, text })), ...b.map((text) => ({ op: '+' as const, text }))];
  }
  const n = a.length;
  const m = b.length;
  const dp = Array.from({ length: n + 1 }, () => new Uint32Array(m + 1));
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      dp[i][j] = a[i] === b[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
    }
  }
  const out: DiffLine[] = [];
  let i = 0;
  let j = 0;
  while (i < n && j < m) {
    if (a[i] === b[j]) {
      out.push({ op: ' ', text: a[i] });
      i++;
      j++;
    } else if (dp[i + 1][j] >= dp[i][j + 1]) out.push({ op: '-', text: a[i++] });
    else out.push({ op: '+', text: b[j++] });
  }
  while (i < n) out.push({ op: '-', text: a[i++] });
  while (j < m) out.push({ op: '+', text: b[j++] });
  return out;
}

/** Mantém só as linhas alteradas e `context` linhas em volta; o resto vira uma linha "skip". */
export function collapse(lines: DiffLine[], context = 2): DiffRow[] {
  const keep = lines.map((_, idx) =>
    lines.slice(Math.max(0, idx - context), idx + context + 1).some((x) => x.op !== ' '),
  );
  const rows: DiffRow[] = [];
  let skipped = 0;
  lines.forEach((l, idx) => {
    if (!keep[idx]) {
      skipped++;
      return;
    }
    if (skipped) rows.push({ op: 'skip', count: skipped });
    skipped = 0;
    rows.push(l);
  });
  if (skipped) rows.push({ op: 'skip', count: skipped });
  return rows;
}
