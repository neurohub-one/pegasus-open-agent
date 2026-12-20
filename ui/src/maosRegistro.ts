import type { RegistroMaos } from './api';

const ROTULO: Record<string, string> = {
  proposta: 'Pediu aprovação',
  aprovado: 'Você aprovou',
  recusado: 'Você recusou',
  executado: 'Executou',
  falhou: 'Falhou',
  erro: 'Falhou',
  expirado: 'Expirou sem resposta',
  listar: 'Listou pasta',
  ler: 'Leu arquivo',
  buscar: 'Buscou nos arquivos',
  editor_salvou: 'Você salvou no editor',
  terminal_aberto: 'Terminal aberto',
  terminal_fechado: 'Terminal fechado',
  terminal_reconectado: 'Terminal reconectado',
  claude_code_iniciado: 'Claude Code iniciado',
  pasta_liberada: 'Pasta liberada',
  pasta_removida: 'Pasta removida',
  autoedicao_iniciada: 'Autoedição iniciada',
  autoedicao_testes: 'Autoedição: testes',
  autoedicao_aplicada: 'Autoedição aplicada',
  autoedicao_barrada: 'Autoedição barrada (chave ou caminho pessoal)',
  autoedicao_revertida: 'Autoedição revertida',
  autoedicao_descartada: 'Autoedição descartada',
};

/** Uma linha legível do registro: o que foi feito, onde e o resultado, sem o conteúdo dos arquivos. */
export function linhaRegistro(r: RegistroMaos): { quando: string; oque: string; onde: string; ruim: boolean } {
  const ev = String(r.evento || '');
  const falha = ev === 'falhou' && r.resultado && typeof r.resultado === 'object' ? String((r.resultado as { mensagem?: unknown }).mensagem || '') : '';
  const onde = String(r.resumo || r.caminho || r.pasta || r.texto || r.titulo || r.chave || '') + (falha ? ` · ${falha}` : '');
  const res = (r.resultado && typeof r.resultado === 'object' ? r.resultado : {}) as { codigo_saida?: unknown; mensagem?: unknown; duracao_ms?: unknown };
  const codigo = typeof res.codigo_saida === 'number' ? res.codigo_saida : typeof r.codigo === 'number' ? r.codigo : null;
  const tempo = typeof res.duracao_ms === 'number' ? `, ${(res.duracao_ms / 1000).toFixed(1).replace('.', ',')} s` : '';
  const extra =
    codigo !== null ? ` (código ${codigo}${tempo})` : r.passou === false ? ' (falhou)' : r.passou === true ? ' (passou)' : tempo ? ` (${tempo.slice(2)})` : '';
  return {
    quando: new Date(Number(r.ts) || 0).toLocaleString('pt-BR'),
    oque: (ROTULO[ev] || ev) + extra,
    onde,
    ruim: ['recusado', 'falhou', 'erro', 'expirado'].includes(ev) || r.passou === false || (codigo !== null && codigo !== 0),
  };
}
