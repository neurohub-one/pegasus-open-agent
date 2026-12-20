import { describe, expect, it } from 'vitest';
import { chaveConversa, guardarErro, lerErro, limparErro } from './rascunho';

class Mem implements Storage {
  private d = new Map<string, string>();
  get length() { return this.d.size; }
  clear() { this.d.clear(); }
  getItem(k: string) { return this.d.get(k) ?? null; }
  key(i: number) { return [...this.d.keys()][i] ?? null; }
  removeItem(k: string) { this.d.delete(k); }
  setItem(k: string, v: string) { this.d.set(k, v); }
}

describe('mensagem que falhou', () => {
  it('guarda, volta marcada como restaurada e some quando limpa', () => {
    const s = new Mem();
    const k = chaveConversa(null);
    expect(k).toBe('nova');
    guardarErro(k, { message: 'Sem chave', status: 400, code: 'ai_key_missing', texto: 'oi Pegasus', modo: 'rapido' }, s);
    expect(lerErro(k, s)).toMatchObject({ texto: 'oi Pegasus', code: 'ai_key_missing', restaurado: true });
    expect(lerErro('outra', s)).toBeNull();
    limparErro(k, s);
    expect(lerErro(k, s)).toBeNull();
  });

  it('não guarda mais que 30 conversas e aguenta lixo no armazenamento', () => {
    const s = new Mem();
    for (let i = 0; i < 35; i++) guardarErro(`c${i}`, { message: 'x', status: 500, texto: `t${i}` }, s);
    expect(Object.keys(JSON.parse(s.getItem('pegasus.chatErro') || '{}')).length).toBe(30);
    s.setItem('pegasus.chatErro', '{quebrado');
    expect(lerErro('c1', s)).toBeNull();
  });
});
