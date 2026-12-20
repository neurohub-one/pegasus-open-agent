import type { PendentesRodada } from './api';

/** Uma frase sobre o que a rodada fez, para mostrar depois de "Processar agora". */
export function resumoPendentes(r: PendentesRodada): string {
  if (!r.ativo) return 'A pasta de pendentes está desligada.';
  if (r.ocupado) return 'Já estou lendo a pasta agora. Tente de novo em instantes.';
  const partes: string[] = [];
  const n = r.processados.length;
  partes.push(n === 0 ? 'Nenhum arquivo novo virou nota.' : n === 1 ? '1 arquivo virou nota no 01-Inbox.' : `${n} arquivos viraram notas no 01-Inbox.`);
  if (r.esperando.length) partes.push(`${r.esperando.length} ficou(aram) para a próxima rodada.`);
  if (r.erros.length) partes.push(`${r.erros.length} deu(ram) erro.`);
  return partes.join(' ');
}
