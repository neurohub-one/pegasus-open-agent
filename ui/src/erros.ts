/** Explica em português por que uma resposta do chat falhou e o que fazer, a partir do código do erro. */
export interface ErroExplicado {
  titulo: string;
  como: string[];
  abrir?: 'configuracoes' | 'status';
}

const PROVEDOR: Record<string, string> = { claude: 'Claude', gemini: 'Gemini', groq: 'Groq' };
const CHAVE: Record<string, string> = { claude: 'ANTHROPIC_API_KEY', gemini: 'GEMINI_API_KEY', groq: 'GROQ_API_KEY' };

export function explicarErro(code: string | undefined, status: number, mensagem: string): ErroExplicado {
  const c = (code || '').toLowerCase();
  const prov = Object.keys(PROVEDOR).find((p) => c.startsWith(p + '_'));
  const nome = prov ? PROVEDOR[prov] : 'o modelo';

  if (c === 'offline' || status === 0 && c !== 'stream_cut') {
    return {
      titulo: 'O servidor do Pegasus não respondeu.',
      como: ['Confira se o Pegasus está aberto (a janela preta ou o ícone perto do relógio).', 'Se fechou, abra de novo pelo atalho e tente outra vez.'],
    };
  }
  if (c === 'stream_cut') {
    return { titulo: 'A resposta foi cortada no meio.', como: ['Tente de novo. Se repetir, a internet ou o modelo caiu; veja o Status do Pegasus.'], abrir: 'status' };
  }
  if (c === 'ai_key_missing' || c.endsWith('_key_missing')) {
    return {
      titulo: prov ? `Falta a chave do ${nome}.` : 'Nenhum modelo de IA tem chave configurada.',
      como: [prov ? `Cole a chave em Configurações › Chaves de IA (${CHAVE[prov]}).` : 'Cole pelo menos a chave do Claude, do Gemini ou do Groq em Configurações › Chaves de IA.'],
      abrir: 'configuracoes',
    };
  }
  if (c.endsWith('_unauthorized') || status === 401) {
    return {
      titulo: `A chave do ${nome} foi recusada.`,
      como: ['A chave pode estar errada, vencida ou sem permissão.', `Gere outra no site do ${nome} e cole em Configurações › Chaves de IA; use "Testar" para conferir.`],
      abrir: 'configuracoes',
    };
  }
  if (c === 'claude_sem_credito') {
    return { titulo: 'A conta do Claude está sem crédito.', como: ['Coloque crédito no console da Anthropic, ou escolha o Gemini em Configurações › Conversa.'], abrir: 'configuracoes' };
  }
  if (c === 'limite_mensal') {
    return { titulo: 'O limite mensal de gastos do Pegasus foi atingido.', como: ['Aumente o limite em Configurações › Custos do mês, ou espere o mês virar. O Groq gratuito continua, se estiver liberado.'], abrir: 'configuracoes' };
  }
  if (c === 'cota_esgotada' || c.endsWith('_http_429')) {
    return { titulo: `O ${nome} atingiu o limite de uso por agora.`, como: ['Espere um minuto e tente de novo.', 'Se acontecer sempre, ajuste as cotas em Configurações ou ligue outro modelo como reserva.'], abrir: 'configuracoes' };
  }
  if (c.endsWith('_timeout') || status === 504) {
    return { titulo: `O ${nome} demorou demais para responder.`, como: ['Tente de novo. Pedidos muito longos podem passar do tempo; divida em partes menores.'] };
  }
  if (c.endsWith('_network')) {
    return { titulo: `Sem conexão com o ${nome}.`, como: ['Confira a internet do PC e tente de novo.'] };
  }
  if (c.endsWith('_sdk_missing')) {
    return { titulo: `A biblioteca do ${nome} não está instalada.`, como: ['Feche o Pegasus, rode `uv sync` na pasta dele e abra de novo.'] };
  }
  if (c === 'privacidade_recusada') {
    return { titulo: 'A regra de privacidade barrou este pedido.', como: ['O modelo disponível não pode receber esse tipo de dado. Cole a chave do Claude ou do Gemini para conversas com o seu perfil.'], abrir: 'configuracoes' };
  }
  if (/_http_5\d\d$/.test(c) || status >= 500) {
    return { titulo: `O ${nome} está instável agora.`, como: ['Tente de novo em alguns minutos.', 'Se continuar, veja o Status do Pegasus e o pegasus.log na pasta de dados.'], abrir: 'status' };
  }
  return { titulo: 'Não deu para responder.', como: [mensagem || 'Erro sem detalhes.', 'Veja o Status do Pegasus para conferir o que está faltando.'], abrir: 'status' };
}
