import { describe, expect, it } from 'vitest';
import { parseSse } from './api';

describe('parseSse', () => {
  it('separa eventos completos e guarda o resto', () => {
    const buf = 'data: {"type":"delta","text":"Olá"}\n\ndata: {"type":"status","text":"Pesquisando"}\n\ndata: {"type":"del';
    const { events, rest } = parseSse(buf);
    expect(events).toEqual([
      { type: 'delta', text: 'Olá' },
      { type: 'status', text: 'Pesquisando' },
    ]);
    expect(rest).toBe('data: {"type":"del');
  });

  it('aceita CRLF e ignora pedaços malformados ou sem tipo', () => {
    const { events } = parseSse('data: {quebrado}\r\n\r\ndata: {"x":1}\n\ndata: {"type":"done","ok":true}\n\n');
    expect(events).toHaveLength(1);
    expect(events[0].type).toBe('done');
  });

  it('junta várias linhas data: do mesmo evento', () => {
    const { events } = parseSse('data: {"type":"delta",\ndata: "text":"a"}\n\n');
    expect(events).toEqual([{ type: 'delta', text: 'a' }]);
  });
});
