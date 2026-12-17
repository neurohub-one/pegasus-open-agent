// Funções puras do painel dos agentes do OpenCode (testadas em ocpanel.test.ts).
import type { OcAgent, OcPanelAgent, OcRun, OcSession } from './api';

export const STATUS_LABEL: Record<string, string> = {
  starting: 'iniciando',
  running: 'rodando',
  working: 'trabalhando',
  done: 'concluído',
  error: 'erro',
  idle: 'parado',
  unknown: 'desconhecido',
};

export type PanelAgent = OcPanelAgent & { label: string; role?: string; live: boolean };

/** Os 7 agentes na ordem fixa, com os dados ao vivo por cima; agentes ao vivo fora da lista vão para o fim. */
export function mergeAgents(base: OcAgent[], live: OcPanelAgent[] = []): PanelAgent[] {
  const byId = new Map(live.map((a) => [a.id, a]));
  const out: PanelAgent[] = base.map((a) => {
    const l = byId.get(a.id);
    return l ? { ...a, ...l, label: l.label || a.label, live: true } : { ...a, status: 'idle', live: false };
  });
  for (const l of live) if (!base.some((a) => a.id === l.id)) out.push({ ...l, label: l.label || l.id, live: true });
  return out;
}

/** "45 s", "3 min 05 s", "1 h 02 min"; vazio quando não há valor. */
export function fmtDuration(sec?: number | null): string {
  if (sec == null || !Number.isFinite(sec) || sec < 0) return '—';
  const s = Math.round(sec);
  if (s < 60) return `${s} s`;
  if (s < 3600) return `${Math.floor(s / 60)} min ${String(s % 60).padStart(2, '0')} s`;
  return `${Math.floor(s / 3600)} h ${String(Math.floor((s % 3600) / 60)).padStart(2, '0')} min`;
}

/** Duração da execução pelo relógio do run; sem run, o agente que trabalhou mais tempo. */
export function runDuration(run: OcRun | null, live: OcSession | null, now = Date.now()): number | null {
  if (run?.started_at) return ((run.finished_at || now) - run.started_at) / 1000;
  const ds = (live?.agents || []).map((a) => Number(a.duration_sec) || 0);
  return ds.length ? Math.max(...ds) || null : null;
}

export function overallStatus(run: OcRun | null, live: OcSession | null): string {
  return live?.status || run?.status || 'idle';
}

export const isActive = (status: string) => ['starting', 'running', 'working'].includes(status);

/** Botão do resumo: abrir o que já existe, salvar quando concluído, ou nada. */
export function summaryAction(run: OcRun | null, status: string): 'open' | 'save' | null {
  if (!run) return null;
  if (run.summary_path) return 'open';
  return run.status === 'done' || status === 'done' ? 'save' : null;
}

/** Notas que uma resposta gravou e que servem de fonte para o SPEC (igual à tela antiga). */
export function specSourcePaths(actions: { type: string; path?: string }[] = []): string[] {
  return actions
    .filter((a) => a.path && a.path !== 'MEMORIA.md' && a.type !== 'pending_update' && a.type !== 'error')
    .map((a) => a.path as string);
}

/** O workdir aponta para o próprio Vault? (comparação sem diferenciar barra e caixa) */
export function sameFolder(a?: string, b?: string): boolean {
  const norm = (v?: string) => String(v || '').trim().replace(/[\\/]+$/, '').replace(/\\/g, '/').toLowerCase();
  return !!norm(a) && norm(a) === norm(b);
}

export const fmtTime = (ts?: number | null) =>
  ts ? new Date(ts < 1e12 ? ts * 1000 : ts).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit', second: '2-digit' }) : '';
