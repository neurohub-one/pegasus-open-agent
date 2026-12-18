// Fase 4: textos da curadoria dos agentes.
import type { FichaAgente } from './api';

export const PAPEL_LABEL: Record<FichaAgente['papel'], string> = {
  decide: 'Decide',
  revisa: 'Revisa',
  executa: 'Executa',
  busca: 'Busca',
  resume: 'Resume',
};

export const CLASSE_LABEL: Record<string, string> = {
  forte: 'modelo forte',
  barato: 'modelo barato',
  qualquer: 'qualquer modelo',
  desconhecido: 'modelo não identificado',
};

/** "3 entregas: 2 de primeira, 1 depois de devolver" (ou vazio sem histórico). */
export function textoDesempenho(d?: FichaAgente['desempenho']): string {
  if (!d || !d.entregas) return '';
  const partes = [`${d.de_primeira} de primeira`];
  if (d.depois_de_devolver) partes.push(`${d.depois_de_devolver} depois de devolver`);
  if (d.paradas) partes.push(`${d.paradas} parada${d.paradas > 1 ? 's' : ''}`);
  return `${d.entregas} entrega${d.entregas > 1 ? 's' : ''} conferida${d.entregas > 1 ? 's' : ''}: ${partes.join(', ')}`;
}

/** Bom candidato a virar especialista salvo: ao menos 2 entregas e nenhuma parada. */
export function funcionaBem(d?: FichaAgente['desempenho']): boolean {
  return !!d && d.entregas >= 2 && d.paradas === 0 && d.de_primeira >= Math.ceil(d.entregas / 2);
}
