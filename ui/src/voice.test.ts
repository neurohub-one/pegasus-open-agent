import { describe, expect, it } from 'vitest';
import { extFor, micErrorMessage, pickMime } from './voice';

describe('voz', () => {
  it('escolhe o primeiro formato suportado', () => {
    expect(pickMime((t) => t === 'audio/ogg;codecs=opus' || t === 'audio/mp4')).toBe('audio/ogg;codecs=opus');
    expect(pickMime(() => false)).toBe('');
  });
  it('dá a extensão certa para cada formato', () => {
    expect(extFor('audio/webm')).toBe('webm');
    expect(extFor('audio/ogg')).toBe('ogg');
    expect(extFor('audio/mp4')).toBe('m4a');
  });
  it('explica a permissão negada', () => {
    expect(micErrorMessage({ name: 'NotAllowedError' })).toMatch(/Permissão/);
  });
});
