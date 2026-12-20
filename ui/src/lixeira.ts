/** Lixeira de conversas: textos calculados na tela (sem chamar o servidor). */
const DIA = 24 * 3600 * 1000;

/** "some hoje", "some amanhã" ou "some em N dias", a partir do momento em que a conversa sai de vez. */
export function someEm(apagaEm: number, agora: number = Date.now()): string {
  const dias = Math.ceil((apagaEm - agora) / DIA);
  if (dias <= 0) return 'some hoje';
  if (dias === 1) return 'some amanhã';
  return `some em ${dias} dias`;
}

/** Resumo do que o "Guardar e apagar" fez, para mostrar à pessoa. */
export function resumoGuardada(r: { nota: string; ideias_na_inbox: number; pedidos_recusados: number }): string {
  const partes = [`Conversa guardada em ${r.nota} e movida para a lixeira (volta em até 30 dias).`];
  if (r.ideias_na_inbox) partes.push(`${r.ideias_na_inbox} ideia(s) foram para a Inbox.`);
  if (r.pedidos_recusados) partes.push(`${r.pedidos_recusados} pedido(s) de aprovação pendente(s) foram recusados.`);
  return partes.join(' ');
}
