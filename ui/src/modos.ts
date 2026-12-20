import type { GrupoModo, ReferenciaModo } from './api';

const NOMES_MODO: Record<string, string> = {
  estudo: 'Estudo',
  socratico: 'Socrático',
  literario: 'Literário',
  criativo: 'Criativo',
  visionario: 'Visionário',
  filosofico: 'Filosófico',
  critico: 'Crítico',
  livre: 'Conversa livre',
};

/** Nome do modo de conversa para o rodapé da mensagem. */
export function nomeModo(id: string): string {
  return NOMES_MODO[id] || id;
}

export const GRUPO_LABEL: Record<GrupoModo, string> = {
  entender: 'Entender',
  ampliar: 'Ampliar',
  questionar: 'Questionar',
  livre: 'Livre',
};

export const BASE_LABEL: Record<ReferenciaModo['base'], string> = {
  cientifica: 'base científica',
  mista: 'base mista',
  opiniao: 'opinião do autor',
};

/** Ordem na tela: sugeridas (pedem decisão), aprovadas, recusadas; dentro de cada, as mais novas primeiro. */
export function ordenarReferencias(refs: ReferenciaModo[]): ReferenciaModo[] {
  const peso = { sugerida: 0, aprovada: 1, recusada: 2 } as const;
  return [...refs].sort((a, b) => peso[a.situacao] - peso[b.situacao] || b.criada.localeCompare(a.criada));
}

export const ETAPA_LABEL: Record<string, string> = {
  entender: 'entender',
  ampliar: 'ampliar',
  questionar: 'questionar',
  livre: 'livre',
};

/** A rodada do Conselho não muda mais (a tela para de perguntar ao servidor). */
export function rodadaAcabou(r: { situacao: string }): boolean {
  return r.situacao === 'pronto' || r.situacao === 'erro';
}
