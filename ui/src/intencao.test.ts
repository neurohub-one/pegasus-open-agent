import { describe, expect, it } from 'vitest';
import type { Message } from './api';
import {
  CHAVE_IGNORADAS,
  acaoDoAlvo,
  exigeClique,
  foiIgnorada,
  ignorar,
  perguntaOriginal,
  propostaDaMensagem,
  propostaValida,
  propostaVisivel,
} from './intencao';

const PESQ = {
  versao: 1,
  alvo: 'pesquisador',
  rotulo: 'Pesquisador',
  pergunta: 'Deseja acionar o agente Pesquisador?',
  motivo: 'a mensagem fala em "pesquisa a fundo"',
  disponivel: true,
  requer_confirmacao: true,
};

function memoria() {
  const m = new Map<string, string>();
  return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v), m };
}

const conversa = (meta: unknown): Message[] => [
  { id: 'u1', role: 'user', content: 'pesquisa a fundo o mercado de café', mode: 'rapido' },
  { id: 'a1', role: 'assistant', content: 'Resposta curta.', mode: 'rapido', meta: { proposta_agente: meta } },
];

describe('proposta_agente (contrato v1)', () => {
  it('aceita só o contrato v1 com alvo conhecido', () => {
    expect(propostaValida(PESQ)?.alvo).toBe('pesquisador');
    expect(propostaValida({ ...PESQ, versao: 2 })).toBeNull();
    expect(propostaValida({ ...PESQ, alvo: 'foguete' })).toBeNull();
    expect(propostaValida({ ...PESQ, rotulo: '' })).toBeNull();
    expect(propostaValida(null)).toBeNull();
    expect(propostaValida('x')).toBeNull();
  });
  it('na dúvida, fica no lado seguro (indisponível e com confirmação)', () => {
    const p = propostaValida({ versao: 1, alvo: 'navegador', rotulo: 'OpenCode Navegador' })!;
    expect(p.disponivel).toBe(false);
    expect(p.requer_confirmacao).toBe(true);
    expect(p.pergunta).toBe('Deseja acionar o agente OpenCode Navegador?');
    expect(propostaValida({ ...PESQ, disponivel: 'sim' })!.disponivel).toBe(false);
  });
  it('requer_confirmacao false só deixa o card discreto; nunca aciona sozinho', () => {
    expect(exigeClique(propostaValida(PESQ)!)).toBe(true);
    expect(exigeClique(propostaValida({ ...PESQ, requer_confirmacao: false })!)).toBe(false);
  });
  it('liga cada alvo à rota que já existe; indisponível não faz nada', () => {
    expect(acaoDoAlvo(propostaValida(PESQ)!)).toBe('refazer_com_pesquisa');
    expect(acaoDoAlvo(propostaValida({ ...PESQ, alvo: 'pastas', rotulo: 'Pastas e Terminal' })!)).toBe('escolher_pasta');
    expect(acaoDoAlvo(propostaValida({ ...PESQ, alvo: 'navegador', rotulo: 'Nav', disponivel: false })!)).toBe('nenhuma');
    expect(acaoDoAlvo(propostaValida({ ...PESQ, disponivel: false })!)).toBe('nenhuma');
  });
  it('corta textos longos (o card é dado, não a mensagem inteira)', () => {
    expect(propostaValida({ ...PESQ, motivo: 'x'.repeat(5000) })!.motivo).toHaveLength(200);
  });
});

describe('onde o card aparece', () => {
  it('só na última resposta do assistente, terminada e não tratada', () => {
    const s = memoria();
    const msgs = conversa(PESQ);
    expect(propostaDaMensagem(msgs[1])?.alvo).toBe('pesquisador');
    expect(propostaDaMensagem(msgs[0])).toBeNull();
    expect(propostaVisivel(msgs, { chatId: 'c1', ocupado: false, tratadas: new Set(), guardado: s })?.msgId).toBe('a1');
    expect(propostaVisivel(msgs, { chatId: 'c1', ocupado: true, tratadas: new Set(), guardado: s })).toBeNull();
    expect(propostaVisivel(msgs, { chatId: 'c1', ocupado: false, tratadas: new Set(['a1']), guardado: s })).toBeNull();
    const depois = [...msgs, { id: 'u2', role: 'user' as const, content: 'ok' }];
    expect(propostaVisivel(depois, { chatId: 'c1', ocupado: false, tratadas: new Set(), guardado: s })).toBeNull();
    expect(propostaVisivel(conversa(undefined), { chatId: 'c1', ocupado: false, tratadas: new Set(), guardado: s })).toBeNull();
  });
  it('"Ignorar" vale para a conversa e o alvo, e fica guardado', () => {
    const s = memoria();
    ignorar('c1', 'pesquisador', s);
    expect(foiIgnorada('c1', 'pesquisador', s)).toBe(true);
    expect(foiIgnorada('c1', 'pastas', s)).toBe(false);
    expect(foiIgnorada('c2', 'pesquisador', s)).toBe(false);
    expect(propostaVisivel(conversa(PESQ), { chatId: 'c1', ocupado: false, tratadas: new Set(), guardado: s })).toBeNull();
    expect(propostaVisivel(conversa(PESQ), { chatId: 'c2', ocupado: false, tratadas: new Set(), guardado: s })).not.toBeNull();
    s.m.set(CHAVE_IGNORADAS, 'lixo{');
    expect(foiIgnorada('c1', 'pesquisador', s)).toBe(false);
  });
  it('acha a pergunta que gerou a resposta', () => {
    expect(perguntaOriginal(conversa(PESQ), 'a1')).toBe('pesquisa a fundo o mercado de café');
    expect(perguntaOriginal(conversa(PESQ), 'nao-existe')).toBe('');
  });
});
