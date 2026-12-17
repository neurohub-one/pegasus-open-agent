import { describe, expect, it } from 'vitest';
import { fmtDuration, mergeAgents, overallStatus, runDuration, sameFolder, specSourcePaths, summaryAction } from './ocpanel';

const base = [
  { id: 'gerente', label: 'Gerente', role: 'Orquestrador' },
  { id: 'dev', label: 'Dev', role: 'Desenvolvimento' },
];

describe('painel dos agentes', () => {
  it('mantém a ordem fixa e põe os dados ao vivo por cima', () => {
    const out = mergeAgents(base, [
      { id: 'dev', status: 'working', model: 'm1' },
      { id: 'extra', status: 'done' },
    ]);
    expect(out.map((a) => a.id)).toEqual(['gerente', 'dev', 'extra']);
    expect(out[0]).toMatchObject({ status: 'idle', live: false });
    expect(out[1]).toMatchObject({ status: 'working', label: 'Dev', model: 'm1', live: true });
    expect(out[2]).toMatchObject({ label: 'extra', live: true });
  });

  it('formata durações', () => {
    expect(fmtDuration(null)).toBe('—');
    expect(fmtDuration(44.6)).toBe('45 s');
    expect(fmtDuration(185)).toBe('3 min 05 s');
    expect(fmtDuration(3720)).toBe('1 h 02 min');
  });

  it('calcula a duração pelo run ou pelos agentes', () => {
    expect(runDuration({ run_id: 'r', started_at: 1000, finished_at: 61000 }, null)).toBe(60);
    expect(runDuration({ run_id: 'r', started_at: 1000 }, null, 11000)).toBe(10);
    expect(runDuration(null, { agents: [{ id: 'a', duration_sec: 3 }, { id: 'b', duration_sec: 9 }] })).toBe(9);
    expect(runDuration(null, null)).toBeNull();
  });

  it('decide o status e o botão do resumo', () => {
    const run = { run_id: 'r', status: 'running' };
    expect(overallStatus(run, { status: 'working' })).toBe('working');
    expect(overallStatus(run, null)).toBe('running');
    expect(overallStatus(null, null)).toBe('idle');
    expect(summaryAction(null, 'done')).toBeNull();
    expect(summaryAction(run, 'working')).toBeNull();
    expect(summaryAction(run, 'done')).toBe('save');
    expect(summaryAction({ ...run, summary_path: '04/x.md' }, 'working')).toBe('open');
  });

  it('escolhe as notas de origem do SPEC e compara pastas', () => {
    expect(
      specSourcePaths([
        { type: 'create_note', path: '01-Inbox/a.md' },
        { type: 'update_memory', path: 'MEMORIA.md' },
        { type: 'pending_update', path: '02/b.md' },
        { type: 'error' },
      ]),
    ).toEqual(['01-Inbox/a.md']);
    expect(sameFolder('D:\\Notas\\', 'd:/notas')).toBe(true);
    expect(sameFolder('', '')).toBe(false);
    expect(sameFolder('/a', '/b')).toBe(false);
  });
});
