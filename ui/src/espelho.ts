// Fase 7: diário de sinais do espelho. Regras puras (testadas em espelho.test.ts).
import type { Energia, Frente, Sinal } from './api';

export const ENERGIA_ROTULO: Record<Energia, string> = {
  animado: 'Animado',
  cansado: 'Cansado',
  travado: 'Travado',
  ansioso: 'Ansioso',
  neutro: 'Sem sinal',
};

export const DIA_ROTULO = ['seg', 'ter', 'qua', 'qui', 'sex', 'sáb', 'dom'];

/** Barras de um contador: cada item com a porcentagem do maior (0 a 100), na ordem recebida. */
export function barras(contagem: Record<string, number>): { nome: string; vezes: number; pct: number }[] {
  const itens = Object.entries(contagem || {});
  const maior = Math.max(0, ...itens.map(([, n]) => n));
  return itens.map(([nome, vezes]) => ({ nome, vezes, pct: maior ? Math.round((vezes / maior) * 100) : 0 }));
}

/** "dom, 20/12 às 15h": quando o sinal foi anotado, sem minutos (é um diário, não um relógio). */
export function quando(s: Pick<Sinal, 'data' | 'hora' | 'dia_semana'>): string {
  const [, mes, dia] = (s.data || '').split('-');
  return `${DIA_ROTULO[s.dia_semana] ?? ''}, ${dia}/${mes} às ${s.hora}h`;
}

/** Passos da mensagem em palavras: o que começou e o que andou. */
export function passos(s: Pick<Sinal, 'comecou' | 'avancou'>): string {
  const p: string[] = [];
  if (s.comecou) p.push(s.comecou === 1 ? 'começou 1 ideia' : `começou ${s.comecou} ideias`);
  if (s.avancou) p.push(s.avancou === 1 ? 'fez 1 ideia andar' : `fez ${s.avancou} ideias andarem`);
  return p.join(' · ');
}

/** Valor de uma frente do termômetro com a unidade ("40%", "12"); sem dado, um traço. */
export function valorFrente(v: number | null, unidade: string): string {
  return v === null || v === undefined ? '—' : `${v}${unidade}`;
}

/** Uma linha sobre a frente: "acima do seu normal (40% contra 10%)" ou "no seu normal". */
export function leituraFrente(f: Frente): string {
  if (f.id === 'temas') return f.fora_do_padrao ? 'temas novos nesta semana' : 'nos temas de sempre';
  if (!f.fora_do_padrao) return f.normal === null ? 'sem normal ainda' : 'no seu normal';
  const de = `${valorFrente(f.semana, f.unidade)} contra ${valorFrente(f.normal, f.unidade)}`;
  return `${f.direcao === 'acima' ? 'acima' : 'abaixo'} do seu normal (${de})`;
}

/** Comentário do espelho guardado na mensagem (meta.espelho), se houver e estiver bem formado. */
export function espelhoDaMensagem(meta?: Record<string, unknown>): { rotulo: string; texto: string } | null {
  const e = meta?.espelho as { rotulo?: unknown; texto?: unknown } | undefined;
  if (!e || typeof e.texto !== 'string' || !e.texto.trim()) return null;
  return { rotulo: typeof e.rotulo === 'string' && e.rotulo ? e.rotulo : 'Pelo seu padrão', texto: e.texto };
}
