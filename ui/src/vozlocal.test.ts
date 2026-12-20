import { describe, expect, it } from 'vitest';
import { progressoDownload } from './vozlocal';

describe('voz local (Fase 8)', () => {
  it('progresso do download', () => {
    expect(progressoDownload({ baixados: 0, total: 0 })).toBe('0%');
    expect(progressoDownload({ baixados: 50, total: 200 })).toBe('25%');
    expect(progressoDownload({ baixados: 300, total: 200 })).toBe('100%');
  });
});
