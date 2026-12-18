import { describe, expect, it } from 'vitest';
import { nextSteps } from './components/NoteView';
import { findMention, mentionCandidates, removeMention } from './mention';
import { chunkForSpeech, cleanForSpeech, pickVoice } from './speech';

const notes = [
  { path: '01-Inbox/cafe.md', title: 'Clube do café' },
  { path: '02-Ideias-Avaliadas/podcast.md', title: 'Podcast sobre IA' },
  { path: '03-Decisoes/loja.md', title: 'Loja online' },
];

describe('@nota no campo de mensagem', () => {
  it('acha a menção antes do cursor', () => {
    expect(findMention('fala do @caf', 12)).toEqual({ start: 8, query: 'caf' });
    expect(findMention('@', 1)).toEqual({ start: 0, query: '' });
    expect(findMention('email@site', 10)).toBeNull();
    expect(findMention('@cafe depois', 12)).toBeNull();
  });

  it('filtra sem acento e sem as já fixadas', () => {
    expect(mentionCandidates(notes, 'CAFE').map((n) => n.title)).toEqual(['Clube do café']);
    expect(mentionCandidates(notes, 'decisoes').map((n) => n.title)).toEqual(['Loja online']);
    expect(mentionCandidates(notes, '', ['01-Inbox/cafe.md'])).toHaveLength(2);
  });

  it('tira o @consulta do texto', () => {
    expect(removeMention('fala do @caf sobre', 8, 12)).toEqual({ text: 'fala do sobre', caret: 8 });
    expect(removeMention('@caf', 0, 4)).toEqual({ text: '', caret: 0 });
  });
});

describe('leitura em voz alta', () => {
  it('limpa o Markdown', () => {
    const t = cleanForSpeech('# Título\n\nVeja **isto** [N1] e [o site](https://x.com).\n\n```js\nx()\n```\n\n| a | b |\n|---|---|\n| 1 | 2 |\n');
    expect(t).toBe('Título.\nVeja isto e o site.\nTrecho de código omitido.\nTabela com 1 linha omitida.');
  });

  it('corta em pedaços curtos no fim das frases', () => {
    const frase = 'Uma frase de tamanho médio para o teste. ';
    const chunks = chunkForSpeech(frase.repeat(12).trim());
    expect(chunks.length).toBeGreaterThan(1);
    expect(chunks.every((c) => c.length <= 200 && c.endsWith('.'))).toBe(true);
  });

  it('escolhe a melhor voz em português', () => {
    const v = (lang: string, name: string) => ({ lang, name });
    expect(pickVoice([v('en-US', 'A'), v('pt-PT', 'B'), v('pt-BR', 'C'), v('pt-BR', 'Microsoft Francisca Online (Natural)')])?.name).toBe(
      'Microsoft Francisca Online (Natural)',
    );
    expect(pickVoice([v('en-US', 'A')])).toBeNull();
  });
});

describe('próximo passo da nota', () => {
  it('sugere o passo pela pasta', () => {
    expect(nextSteps('01-Inbox/a.md').map((s) => s.label)).toEqual(['Avaliar esta ideia']);
    expect(nextSteps('02-Ideias-Avaliadas/a.md').map((s) => s.label)).toEqual(['Comparar e decidir', 'Executar no OpenCode']);
    expect(nextSteps('03-Decisoes/a.md')[0].spec).toBe(true);
    expect(nextSteps('05-Assets/a.md')).toEqual([]);
  });
});
