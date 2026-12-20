/** Primeiro uso: os passos que fazem o Pegasus funcionar, montados a partir do Status (GET /api/diagnostico). */
import type { DiagnosticoItem } from './api';

export type SecaoConfig = 'modelos' | 'pesquisa' | 'voz' | 'computador' | 'celular' | 'dados';

export interface Passo {
  id: string;
  titulo: string;
  essencial: boolean; // sem ele o chat não responde
  estado: DiagnosticoItem['estado'] | 'desconhecido';
  texto: string; // o que está acontecendo, em uma frase
  como: string; // o que fazer, se não estiver ok
  secao: SecaoConfig;
}

const PASSOS: { id: string; titulo: string; essencial: boolean; secao: SecaoConfig }[] = [
  { id: 'conversa', titulo: 'Um modelo de IA para conversar', essencial: true, secao: 'modelos' },
  { id: 'vault', titulo: 'O Vault, onde ficam as suas notas', essencial: true, secao: 'dados' },
  { id: 'pesquisa', titulo: 'Pesquisa na web', essencial: false, secao: 'pesquisa' },
  { id: 'maos', titulo: 'Mãos no computador (pastas e terminal)', essencial: false, secao: 'computador' },
  { id: 'leitura', titulo: 'Ler as respostas em voz alta', essencial: false, secao: 'voz' },
];

export function montarPassos(itens: DiagnosticoItem[]): Passo[] {
  const porId = new Map(itens.map((i) => [i.id, i]));
  return PASSOS.map((p) => {
    const i = porId.get(p.id);
    return {
      ...p,
      estado: i ? i.estado : 'desconhecido',
      texto: i ? i.detalhe : 'Não consegui conferir agora.',
      como: i && i.estado !== 'ok' ? i.como : '',
    };
  });
}

export interface Resumo {
  pronto: boolean; // os essenciais funcionam: dá para conversar
  faltam: number; // passos que não estão ok (essenciais ou não)
  titulo: string;
}

export function resumir(passos: Passo[]): Resumo {
  const essenciaisOk = passos.filter((p) => p.essencial).every((p) => p.estado === 'ok');
  const conversaOk = passos.find((p) => p.id === 'conversa')?.estado === 'ok';
  const faltam = passos.filter((p) => p.estado !== 'ok').length;
  let titulo: string;
  if (essenciaisOk && faltam === 0) titulo = 'Tudo pronto.';
  else if (essenciaisOk) titulo = `Pronto para conversar. ${faltam === 1 ? 'Falta 1 extra' : `Faltam ${faltam} extras`}, se quiser.`;
  else if (!conversaOk) titulo = 'Falta uma chave de IA para o Pegasus responder.';
  else titulo = 'Quase pronto: falta o Vault para guardar as notas.';
  return { pronto: essenciaisOk, faltam, titulo };
}
