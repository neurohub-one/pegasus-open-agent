// Cliente da API do Pegasus (FastAPI em 127.0.0.1). Os contratos estão em docs/CONTRATOS.md.
import { conflitosValidos } from './conflitos';

export type Mode = 'rapido' | 'avaliar';

export interface Chat {
  id: string;
  title: string;
  updated_at: string;
  kind: string;
  pinned: boolean;
  oc_status?: string | null;
  opencode_agent?: string | null;
  project_id?: string | null;
  /** Fase 6: pasta vinculada (apelido/sub); vazio = herda do projeto ou usa a primeira permitida. */
  pasta?: string;
  /** Conversa que nasceu de uma ideia de outra (do chat geral, por exemplo). */
  origem?: string;
}

/** Biblioteca simples: um arquivo enviado, lido e com insights da IA. */
export interface Fonte {
  id: string;
  titulo: string;
  arquivo: string;
  tipo: string;
  tamanho: number;
  caracteres: number;
  ativa: boolean;
  criada: string;
  insights: 'esperando' | 'gerando' | 'pronto' | 'falhou' | 'desligado';
  erro: string;
  nota: string;
  nota_insights: string;
  resumo?: string;
  /** Busca pelo sentido: vetores gerados no computador. */
  vetores?: 'esperando' | 'gerando' | 'pronto' | 'falhou' | 'desligado' | null;
  vetores_feito?: number;
  vetores_total?: number;
  vetores_erro?: string;
  /** Ler livro: resumo e uma nota por capítulo no Obsidian, em segundo plano. */
  leitura?: 'nao' | 'lendo' | 'pronta' | 'falhou' | 'pausada';
  leitura_feito?: number;
  leitura_total?: number;
  leitura_texto?: string;
  leitura_erro?: string;
  /** Fase 2: por que a leitura pausou (continua de onde parou ao clicar em Ler livro) e a frase da tela. */
  leitura_motivo?: '' | 'orcamento' | 'cota_dia' | 'fechou';
  leitura_pausa?: string;
  leitura_avisos?: number;
  nota_resumo?: string;
}

export interface ProjectFile {
  id: string;
  name: string;
  chars: number;
  created_at: number;
}

/** Projeto de verdade: instruções, arquivos e notas fixas que entram em toda conversa dele. */
export interface Project {
  id: string;
  name: string;
  instructions: string;
  notes: string[];
  files: ProjectFile[];
  chat_count: number;
  pasta?: string;
  created_at: number;
  updated_at: number;
}

export const PROJECT_FILE_MAX_CHARS = 200_000;

export interface OcAgent {
  id: string;
  label: string;
  role?: string;
}

/** GET /api/opencode/chat/<id>/live (docs/CONTRATOS.md, seção 4.3). */
export interface OcLive {
  status: 'working' | 'done' | 'error' | 'idle' | 'unknown';
  run_id: string | null;
  agent?: string | null;
  active_agents?: string[];
  partial_text?: string;
  duration_sec?: number;
  tokens_in?: number;
  tokens_out?: number;
  alerts?: unknown[];
  reply_message_id?: string | null;
}

/** Uma execução de SPEC disparada pelo Pegasus (GET /api/opencode/status). */
export interface OcRun {
  run_id: string;
  title?: string | null;
  agent?: string | null;
  spec_path?: string | null;
  status?: string | null;
  started_at?: number | null;
  finished_at?: number | null;
  exit_code?: number | null;
  summary_path?: string | null;
}

export interface OcPanelAgent {
  id: string;
  label?: string;
  status?: string;
  model?: string | null;
  duration_sec?: number;
  latest_text?: string;
  tools?: { name: string; status?: string }[];
}

export interface OcTimelineItem {
  ts?: number | null;
  agent?: string;
  type?: string;
  label?: string;
}

/** Sessão ao vivo de uma execução: agentes, linha do tempo, alertas e totais. */
export interface OcSession {
  title?: string;
  status?: string;
  agents?: OcPanelAgent[];
  timeline?: OcTimelineItem[];
  alerts?: unknown[];
  totals?: { tokens_in?: number; tokens_out?: number; working_count?: number; subagents?: number };
}

export interface OcStatus {
  runs: OcRun[];
  live: OcSession | null;
}

export interface SpecDraft {
  suggested_title: string;
  suggested_agent: string;
  spec_markdown: string;
  model?: string;
}

export const OC_DEFAULT_AGENT = 'pesquisador'; // pesquisa segura, não altera o Vault (igual à tela antiga)
export const OC_ACTIVE = ['starting', 'running', 'working'];

export interface Action {
  type: string;
  title?: string;
  path?: string;
  [key: string]: unknown;
}

export interface Source {
  path?: string;
  title?: string;
  url?: string;
  [key: string]: unknown;
}

export interface Message {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  mode?: string;
  actions?: Action[];
  created_at?: string;
  model?: string;
  meta?: { provider?: string; reasoning?: string; sources?: Source[]; [key: string]: unknown };
}

export interface ChatDone {
  type: 'done';
  ok: boolean;
  chat_id: string;
  chat_title: string;
  user_message_id: string;
  assistant_message: Message;
  provider?: string;
  reasoning?: string;
  sources?: Source[];
  /** Fase 3/4: "Deseja acionar o agente X?" (só proposta; validada em intencao.ts). Também em meta da mensagem. */
  proposta_agente?: unknown;
}

export type StreamEvent =
  | { type: 'delta'; text: string }
  | { type: 'status'; text: string }
  | { type: 'actions'; actions: Action[] }
  | ChatDone
  | { type: 'error'; status?: number; error?: string; code?: string; chat_id?: string | null };

export class ApiError extends Error {
  constructor(message: string, public status = 0, public code?: string, public chatId?: string) {
    super(message);
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, {
      method,
      cache: 'no-store',
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError('Servidor do Pegasus indisponível. Ele está rodando?', 0, 'offline');
  }
  let data: unknown = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  if (!res.ok) {
    const d = data as { error?: string; code?: string } | null;
    // Pelo celular, sessão vencida: volta para a tela de senha.
    if (res.status === 401 && d?.code === 'precisa_entrar' && typeof window !== 'undefined') window.location.assign('/celular/entrar');
    throw new ApiError(d?.error || `Erro HTTP ${res.status}`, res.status, d?.code);
  }
  return data as T;
}

export interface VaultNoteRef {
  path: string;
  filename: string;
  title: string;
  status?: string | null;
  score?: number | null;
  updated_at?: string | number;
}

export interface VaultFolder {
  name: string;
  label: string;
  count: number;
  notes: VaultNoteRef[];
}

export interface VaultNote {
  path: string;
  title: string;
  frontmatter: Record<string, unknown>;
  content: string;
}

export type ProviderName = 'claude' | 'gemini' | 'groq' | 'nvidia' | 'local' | 'opencode';

/** GET /api/health: servidor no ar e quais IAs estão configuradas. */
export interface Health {
  ok: boolean;
  app: string;
  ai?: { configured: string[]; chain: string[]; active: string | null };
  vault_ok?: boolean;
}

export const PROVIDER_NAMES: Record<string, string> = {
  claude: 'Claude', gemini: 'Gemini', groq: 'Groq', nvidia: 'NVIDIA', local: 'Modelo local', opencode: 'OpenCode',
};

export interface CelularStatus {
  ativo: boolean;
  endereco: string;
  senha_definida: boolean;
  comando: string;
  link: string;
  sessao_dias: number;
  de_fora: boolean;
}

export interface PesquisaEstado {
  ativa: boolean;
  fonte: 'searxng' | 'reserva' | null;
  motivo: string;
  pesquisa: string;
  pesquisa_reserva: string;
}

export interface DiagnosticoItem {
  id: string;
  grupo: string;
  nome: string;
  estado: 'ok' | 'falta' | 'desligado' | 'quebrado';
  detalhe: string;
  como: string;
  configuracao: string[];
}

export interface Diagnostico {
  itens: DiagnosticoItem[];
  resumo: { ok: number; falta: number; desligado: number; quebrado: number };
}

export interface PublicConfig {
  groq_key_configured: boolean;
  groq_key_masked: string;
  groq_chat_model: string;
  available_models: string[];
  claude_key_configured: boolean;
  claude_key_masked: string;
  gemini_key_configured: boolean;
  gemini_key_masked: string;
  nvidia_key_configured?: boolean;
  nvidia_key_masked?: string;
  modelos_reserva?: string;
  local_ia_url?: string;
  chat_provedor: string;
  chat_providers: string[];
  ai: { configured: string[]; chain: string[]; active: string | null; strong_active: boolean };
  limite_mensal_usd: number | string;
  conferente: string;
  conferente_modos: string[];
  vault_path: string;
  auto_send_voice: boolean;
  /** Fase 7: diário de sinais do espelho (local), desligado até a pessoa ligar. */
  perfil_ativo?: boolean;
  voz_motor?: string;
  terminal_shell?: string;
  voz_kokoro?: string;
  voz_velocidade?: number;
  startup_enabled: boolean;
  data_dir: string;
  data_dir_cloud_synced: boolean;
  opencode_default_agent?: string;
  opencode_workdir?: string;
  maos?: string;
  maos_pastas?: string;
  maos_tempo_limite?: number;
}

/** Campos que o POST /api/config aceita. Chave vazia ou mascarada = manter a atual. */
export interface ConfigUpdate {
  anthropic_api_key?: string;
  gemini_api_key?: string;
  groq_api_key?: string;
  nvidia_api_key?: string;
  modelos_reserva?: string;
  chat_provedor?: string;
  groq_chat_model?: string;
  conferente?: string;
  limite_mensal_usd?: string;
  auto_send_voice?: boolean;
  perfil_ativo?: boolean;
  startup_enabled?: boolean;
  maos_pastas?: string;
  maos_tempo_limite?: string;
}

/** Fase 4: pedido da IA que só roda com aprovação (GET /api/maos/aprovacoes/<id>). */
export type AprovacaoStatus = 'pendente' | 'executando' | 'executado' | 'falhou' | 'recusado' | 'expirado';
export type AprovacaoTipo = 'escrever_arquivo' | 'editar_arquivo' | 'mover_arquivo' | 'rodar_comando';

export interface Aprovacao {
  id: string;
  chat_id: string | null;
  tipo: AprovacaoTipo;
  resumo: string;
  motivo: string;
  status: AprovacaoStatus;
  criado_em: number;
  decidido_em: number | null;
  payload: {
    caminho?: string;
    existia?: boolean;
    conteudo_antigo?: string;
    conteudo_novo?: string;
    origem?: string;
    destino?: string;
    comando?: string;
    pasta?: string;
    shell?: string;
    tempo_limite?: number;
  };
  resultado: {
    ok?: boolean;
    mensagem?: string;
    saida?: string;
    codigo_saida?: number | null;
    estourou_tempo?: boolean;
    duracao_ms?: number;
  } | null;
}

/** Fase 4: ficha de um agente (GET /api/agentes). */
export interface FichaAgente {
  id: string;
  nome: string;
  onde: 'opencode' | 'pegasus';
  papel: 'decide' | 'revisa' | 'executa' | 'busca' | 'resume' | 'regras';
  /** 'nenhum': regras em Python, sem modelo (o roteador, Fase 2). */
  classe_recomendada: 'forte' | 'barato' | 'qualquer' | 'nenhum';
  classe_atual: 'forte' | 'barato' | 'desconhecido' | 'nenhum';
  modelo?: string | null;
  descricao?: string;
  instrucoes?: string;
  ferramentas: string[];
  permissoes: string[];
  ferramentas_arquivo?: Record<string, string>;
  permissoes_arquivo?: Record<string, string>;
  configurado: boolean;
  alertas: string[];
  desempenho?: { entregas: number; de_primeira: number; depois_de_devolver: number; paradas: number } | null;
}

export interface Especialista {
  id: string;
  nome: string;
  base: string;
  papel: FichaAgente['papel'];
  modelo: string;
  descricao: string;
  instrucoes: string;
  exportado: boolean;
  classe_atual: FichaAgente['classe_atual'];
  classe_recomendada: FichaAgente['classe_recomendada'];
  alertas: string[];
  desempenho?: FichaAgente['desempenho'];
}

export interface Fichas {
  pegasus: FichaAgente[];
  opencode: FichaAgente[];
  especialistas: Especialista[];
}

export interface ClaudeCodeStatus {
  instalado: boolean;
  selo: 'assinatura' | 'sem_login' | 'api' | 'desconhecido' | 'nao_instalado';
  texto: string;
  doc?: string;
}

export interface TerminalAberto {
  chave: string;
  pasta: string;
  desde: number;
  janelas: number;
}

export interface PastaEfetiva {
  pasta: string;
  origem: 'conversa' | 'projeto' | 'padrao';
  vinculada: boolean;
  erro: string;
}

export interface ItemPasta {
  nome: string;
  tipo: 'pasta' | 'arquivo';
  tamanho?: number;
}

export interface ArquivoAberto {
  caminho: string;
  conteudo: string;
  hash: string;
  fim_de_linha: 'lf' | 'crlf';
  bytes: number;
}

export interface RegistroMaos {
  ts: number;
  evento: string;
  [campo: string]: unknown;
}

export interface MaosStatus {
  modo: string;
  ativo: boolean;
  ativo_na_conversa: boolean;
  tempo_limite: number;
  pastas: { nome: string; caminho: string }[];
}

export interface Custos {
  mes: string;
  total_usd: number;
  limite_usd: number;
  percentual: number | null;
  bloqueado: boolean;
  modelos: { provider: string; model: string; chamadas: number; input_tokens: number; output_tokens: number; custo_usd: number; preco_conhecido: boolean }[];
  cotas?: CotaProvedor[];
}

/** Cota por provedor (cota.py): limites do .env (0 = sem limite) e uso no último minuto e nas últimas 24 h. */
export interface CotaProvedor {
  provider: string;
  limites: { por_minuto: number; por_dia: number; tokens_dia: number };
  uso: { por_minuto: number; por_dia: number; tokens_dia: number };
  pausa_segundos: number;
  disponivel: boolean;
  motivo: string;
}

export function cotaTexto(uso: number, limite: number): string {
  const n = (x: number) => x.toLocaleString('pt-BR');
  return limite ? `${n(uso)} de ${n(limite)}` : `${n(uso)} (sem limite)`;
}

// ---- Fase 7: diário de sinais do espelho (local; nada daqui vai para a IA nem para o Vault)
export type Energia = 'animado' | 'cansado' | 'travado' | 'ansioso' | 'neutro';

export interface Sinal {
  id: number;
  em: number;
  data: string;
  hora: number;
  dia_semana: number;
  modo: string | null;
  temas: string[];
  energia: Energia;
  palavras: number;
  comecou: number;
  avancou: number;
}

export interface ResumoDiario {
  dias: number;
  mensagens: number;
  dias_ativos: number;
  energia: Record<Energia, number>;
  faixas: Record<string, number>;
  dias_semana: Record<string, number>;
  temas: { tema: string; vezes: number }[];
  comecou: number;
  avancou: number;
}

export interface Frente {
  id: string;
  nome: string;
  medida: string;
  unidade: string;
  semana: number | null;
  normal: number | null;
  fora_do_padrao: boolean;
  direcao: 'acima' | 'abaixo' | null;
}

export interface Termometro {
  mensagens_semana: number;
  semanas_no_normal: number;
  suficiente: boolean;
  frentes: Frente[];
  temas: { semana: string[]; normal: string[]; novos: string[] };
}

export interface Retrato {
  id: number;
  em: number;
  texto: string;
  provedor: string | null;
  modelo: string | null;
  mensagens: number;
}

export interface Diario {
  ativo: boolean;
  resumo: ResumoDiario;
  sinais: Sinal[];
  termometro?: Termometro;
  retrato?: Retrato | null;
}

// ---- Fase 7 (parte 4): ciclo de evolução e lembretes (só valem com a aprovação da pessoa)
export interface Sugestao { id: number; tipo: 'preferencia' | 'lembrete'; texto: string; criada_em: number }
export interface Preferencia { id: number; chave: string; instrucao: string; criada_em: number }
export interface Lembrete { id: number; chave: string; texto: string; proximo_em: number }
export interface Evolucao {
  ativo: boolean;
  sugestoes: Sugestao[];
  preferencias: Preferencia[];
  lembretes: Lembrete[];
  vencidos: Lembrete[];
}

// ---- Guardar e apagar conversas (lixeira de 30 dias)
export interface ConversaGuardada {
  nota: string;
  resumo: boolean;
  ideias_na_inbox: number;
  pedidos_recusados: number;
  notas_ligadas: string[];
  avisos: string[];
}
export interface NotaNaLixeira {
  id: string;
  path: string;
  title: string;
  apagada_em: number;
  apaga_em: number;
}

export interface ChatNaLixeira extends Chat {
  deleted_at: number;
  apaga_em: number;
  mensagens: number;
}

// ---- Fase 6: modos de conversa
export type GrupoModo = 'entender' | 'ampliar' | 'questionar' | 'livre';
export interface ReferenciaModo {
  id: string;
  titulo: string;
  autor: string;
  ano: string;
  tipo: 'livro' | 'artigo' | 'estudo' | 'outro';
  base: 'cientifica' | 'mista' | 'opiniao';
  motivo: string;
  url: string;
  situacao: 'sugerida' | 'aprovada' | 'recusada';
  origem: 'hyper' | 'manual';
  fonte: string;
  criada: string;
}
export interface ModoConversa {
  id: string;
  nome: string;
  grupo: GrupoModo;
  resumo: string;
  proposito: string;
  quando_usar: string;
  perguntas: string[];
  temas_referencia: string[];
  formato: string;
  limites: string[];
  /** Modelo preferido do modo ('' = o da conversa) e ferramentas que ele usa (pesquisa, notas, pasta). */
  modelo?: string;
  ferramentas?: string[];
  referencias: ReferenciaModo[];
  aprovadas: number;
  sugeridas: number;
  fontes: string[];
}

// ---- Fase 5: biblioteca de conhecimento
/** O que buscar para tapar uma lacuna (calculado pelo Python; `pesquisa` vai para o chat). */
export interface SugestaoBusca {
  conceito: string;
  motivo: 'sem_fonte' | 'so_opiniao';
  o_que_buscar: string;
  mencoes: number;
  pesquisa: string;
}
export interface DefinicaoAutor {
  conceito: string;
  definicao: string;
  citacao: string;
  pagina: string;
  posicao: 'alinhada' | 'amplia' | 'diverge';
  afastamento: string;
}
export interface CapituloFonte {
  numero: number;
  titulo: string;
  descricao: string;
  paginas: string;
  conceitos: string[];
  palavras_chave: string[];
  frentes?: string[];
  ideias: string[];
  sinais: string[];
  perguntas: string[];
  limites: string[];
  definicoes: DefinicaoAutor[];
}
export interface FonteDados {
  titulo: string;
  autor: string;
  ano: string;
  tipo: string;
  base: string;
  url?: string;
  resumo?: string;
  capitulos: CapituloFonte[];
}
export interface Rascunho {
  id: string;
  fonte: FonteDados;
  erros: string[];
  revisa: string;
  origem: string;
  atualizado_em: string;
}
export interface FonteResumo {
  slug: string;
  livro: string;
  autor: string;
  ano: string;
  tipo: string;
  base: string;
  situacao: 'aprovada' | 'rebaixada' | 'retirada';
  motivo_situacao: string;
  peso: number;
  capitulos: number;
}
export interface ConceitoResumo {
  conceito: string;
  tem_padrao: boolean;
  fontes: string[];
  peso_total: number;
  base_cientifica: boolean;
}
export interface Acervo {
  fontes: FonteResumo[];
  rascunhos: { id: string; titulo: string; autor: string; tipo: string; capitulos: number; erros: number; atualizado_em: string }[];
  conceitos: ConceitoResumo[];
  lacunas: { sem_padrao: string[]; sem_fonte: string[]; so_opiniao: string[] };
  conflitos: { conceito: string; diverge: string[]; alinha: string[] }[];
}
export interface DefinicaoVista extends DefinicaoAutor {
  fonte: string;
  livro: string;
  autor: string;
  base: string;
  peso: number;
  capitulo: number;
  ficha: string;
}
export interface ConceitoVisto {
  conceito: string;
  lente: string;
  padrao: string;
  conflito: boolean;
  autores: DefinicaoVista[];
  proprias: DefinicaoVista[];
  outros_angulos?: number;
}
export interface Impacto {
  fonte: string;
  fichas: string[];
  conceitos: string[];
  notas: string[];
  conceitos_sem_fonte: string[];
}
export interface PreviaLeitura {
  titulo: string;
  autor: string;
  ano: string;
  com_paginas: boolean;
  capitulos: { numero: number; titulo: string; paginas: string; caracteres: number }[];
}
export interface TarefaLeitura {
  id: string;
  situacao: 'rodando' | 'pronto' | 'erro';
  feito: number;
  total: number;
  texto: string;
  rascunho: string | null;
  avisos: string[];
  erro: string;
}
export interface OrigemLeitura {
  titulo?: string;
  autor?: string;
  ano?: string;
  tipo: string;
  base: string;
  arquivo?: string;
  url?: string;
  texto?: string;
}

export interface NoGrafo {
  id: string;
  tipo: 'conceito' | 'fonte' | 'reflexao' | 'nota';
  rotulo: string;
  peso?: number;
  conflito?: boolean;
  tem_padrao?: boolean;
  path?: string;
}
export interface LigacaoGrafo {
  de: string;
  para: string;
  tipo: 'define' | 'junto' | 'cita';
  posicao?: string;
  peso?: number;
}
export interface Cartao {
  ficha: string;
  fonte: string;
  livro: string;
  capitulo: number;
  titulo: string;
  paginas: string;
  pergunta: string;
  resumo: string;
  ideias: string[];
  definicoes: { conceito: string; definicao: string; citacao: string; pagina: string }[];
  revisoes: number;
}
export interface FonteAplicada {
  id: string;
  ficha: string;
  livro: string;
  capitulo: number;
  paginas: string;
}
export interface Aplicacao {
  nota: string;
  titulo: string;
  texto: string;
  fontes: FonteAplicada[];
  consultadas: FonteAplicada[];
}

export interface ConversaAchada {
  origem: string;
  id: string;
  titulo: string;
  criada_em: string;
  mensagens: number;
  ja_importada: boolean;
}
export interface AndamentoImportacao {
  situacao: 'escolhendo' | 'rodando' | 'pronto' | 'erro';
  feito: number;
  total: number;
  texto: string;
  notas: string[];
  avisos: string[];
  erro: string;
}

async function enviarArquivo<T>(path: string, file: File): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, {
      method: 'POST',
      cache: 'no-store',
      headers: { 'Content-Type': 'application/octet-stream', 'X-Filename': encodeURIComponent(file.name) },
      body: file,
    });
  } catch {
    throw new ApiError('Servidor do Pegasus indisponível. Ele está rodando?', 0, 'offline');
  }
  const data = (await res.json().catch(() => null)) as { error?: string; code?: string } | null;
  if (!res.ok) throw new ApiError(data?.error || `Erro HTTP ${res.status}`, res.status, data?.code);
  return data as T;
}

const q = (path: string) => `path=${encodeURIComponent(path)}`;

// ---- Fase 8: voz natural local (Kokoro)
export interface VozStatus {
  motor: 'kokoro' | 'navegador' | 'propria';
  configurado: string;
  instalado: boolean;
  modelo_baixado: boolean;
  voz: string;
  vozes: { id: string; nome: string }[];
  velocidade: number;
  download: { rodando: boolean; baixados: number; total: number; erro: string | null };
  tamanho_mb: number;
}

/** Áudio WAV do Kokoro para o texto (POST /api/voz/falar). Erro quando a voz local não está pronta. */
export async function falarKokoro(texto: string, signal?: AbortSignal): Promise<Blob> {
  const r = await fetch('/api/voz/falar', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ texto }),
    signal,
  });
  if (!r.ok) throw new Error(`voz ${r.status}`);
  return r.blob();
}

export const api = {
  listChats: () => request<{ chats: Chat[] }>('GET', '/api/chats').then((d) => d.chats),
  chatGeral: () => request<{ chat: Chat }>('GET', '/api/chats/geral').then((d) => d.chat),
  virarConversa: (id: string, texto: string) =>
    request<{ chat: Chat }>('POST', `/api/chats/${encodeURIComponent(id)}/virar-conversa`, { texto }).then((d) => d.chat),
  fontes: () => request<{ fontes: Fonte[]; extensoes: string[] }>('GET', '/api/biblioteca'),
  enviarFonte: async (f: File, lerLivro = false) => {
    const res = await fetch('/api/biblioteca', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/octet-stream',
        'X-Filename': encodeURIComponent(f.name),
        ...(lerLivro ? { 'X-Ler-Livro': '1' } : {}),
      },
      body: f,
    });
    const d = (await res.json().catch(() => null)) as { error?: string; code?: string; fonte?: Fonte } | null;
    if (!res.ok || !d?.fonte) throw new ApiError(d?.error || `Erro HTTP ${res.status}`, res.status, d?.code);
    return d.fonte;
  },
  ativarFonte: (id: string, ativa: boolean) =>
    request<{ fonte: Fonte }>('PATCH', `/api/biblioteca/${encodeURIComponent(id)}`, { ativa }).then((d) => d.fonte),
  refazerInsights: (id: string) =>
    request<{ fonte: Fonte }>('POST', `/api/biblioteca/${encodeURIComponent(id)}/insights`, {}).then((d) => d.fonte),
  lerLivro: (id: string) =>
    request<{ fonte: Fonte }>('POST', `/api/biblioteca/${encodeURIComponent(id)}/ler`, {}).then((d) => d.fonte),
  refazerVetores: (id: string) =>
    request<{ fonte: Fonte }>('POST', `/api/biblioteca/${encodeURIComponent(id)}/vetores`, {}).then((d) => d.fonte),
  apagarFonte: (id: string) => request<{ ok: boolean }>('DELETE', `/api/biblioteca/${encodeURIComponent(id)}`),
  salvarTerminal: (terminal_shell: 'powershell' | 'gitbash') => request<PublicConfig>('POST', '/api/config', { terminal_shell }),
  getChat: (id: string) =>
    request<{ chat: Chat; messages: Message[] }>('GET', `/api/chats/${encodeURIComponent(id)}`),
  /** Manda para a lixeira (volta em até 30 dias) e recusa os pedidos de aprovação pendentes da conversa. */
  deleteChat: (id: string) =>
    request<{ ok: boolean; pedidos_recusados: number }>('DELETE', `/api/chats/${encodeURIComponent(id)}`),
  /** Guarda a conversa no Vault (resumo, ideias, decisões, notas ligadas) e manda para a lixeira. */
  guardarChat: (id: string, opcoes: { resumir?: boolean; ideias_na_inbox?: boolean } = {}) =>
    request<ConversaGuardada>('POST', `/api/chats/${encodeURIComponent(id)}/guardar`, opcoes),
  voz: () => request<VozStatus>('GET', '/api/voz'),
  salvarVoz: (campos: { voz_motor?: string; voz_kokoro?: string; voz_velocidade?: string }) =>
    request<PublicConfig>('POST', '/api/config', campos),
  baixarVoz: () => request<{ download: VozStatus['download'] }>('POST', '/api/voz/baixar', {}),
  lixeira: () => request<{ chats: ChatNaLixeira[]; dias: number }>('GET', '/api/lixeira'),
  diario: (dias = 30) => request<Diario>('GET', `/api/perfil?dias=${encodeURIComponent(String(dias))}`),
  apagarSinal: (id: number) => request<{ ok: boolean }>('DELETE', `/api/perfil/sinais/${encodeURIComponent(String(id))}`),
  apagarDiario: () => request<{ apagados: number }>('DELETE', '/api/perfil/sinais'),
  diagnostico: () => request<Diagnostico>('GET', '/api/diagnostico'),
  pesquisa: () => request<PesquisaEstado>('GET', '/api/pesquisa'),
  salvarPesquisa: (campos: { pesquisa?: string; pesquisa_reserva?: string }) => request<PublicConfig>('POST', '/api/config', campos),
  celular: () => request<CelularStatus>('GET', '/api/celular'),
  salvarCelular: (campos: { celular_ativo?: string; celular_endereco?: string }) => request<PublicConfig>('POST', '/api/config', campos),
  senhaCelular: (senha: string) => request<CelularStatus>('POST', '/api/celular/senha', { senha }),
  encerrarCelular: () => request<{ ok: boolean }>('POST', '/api/celular/encerrar', {}),
  sairCelular: () => request<{ ok: boolean }>('POST', '/api/celular/sair', {}),
  evolucao: () => request<Evolucao>('GET', '/api/evolucao'),
  decidirSugestao: (id: number, aceitar: boolean) =>
    request<{ situacao: string }>('POST', `/api/evolucao/sugestoes/${encodeURIComponent(String(id))}/${aceitar ? 'aceitar' : 'recusar'}`, {}),
  removerPreferencia: (id: number) => request<{ ok: boolean }>('DELETE', `/api/evolucao/preferencias/${encodeURIComponent(String(id))}`),
  lembreteFeito: (id: number) => request<{ ok: boolean }>('POST', `/api/evolucao/lembretes/${encodeURIComponent(String(id))}/feito`, {}),
  removerLembrete: (id: number) => request<{ ok: boolean }>('DELETE', `/api/evolucao/lembretes/${encodeURIComponent(String(id))}`),
  gerarRetrato: () => request<{ retrato: Retrato }>('POST', '/api/perfil/retrato', {}).then((d) => d.retrato),
  restaurarChat: (id: string) =>
    request<{ chat: Chat }>('POST', `/api/lixeira/${encodeURIComponent(id)}/restaurar`, {}).then((d) => d.chat),
  apagarDeVez: (id: string) => request<{ ok: boolean }>('DELETE', `/api/lixeira/${encodeURIComponent(id)}`),
  pinChat: (id: string, pinned: boolean) =>
    request<{ chat: Chat }>('POST', `/api/chats/${encodeURIComponent(id)}/pin`, { pinned }),

  vincularPasta: (id: string, pasta: string) =>
    request<{ chat: Chat }>('PATCH', `/api/chats/${encodeURIComponent(id)}`, { pasta }).then((d) => d.chat),
  terminais: () => request<{ sessoes: TerminalAberto[] }>('GET', '/api/terminal/sessoes').then((d) => d.sessoes),
  encerrarTerminal: (chave: string) => request<{ ok: boolean }>('DELETE', `/api/terminal/sessoes/${encodeURIComponent(chave)}`),
  claudeCode: () => request<ClaudeCodeStatus>('GET', '/api/terminal/claude'),
  trechoTerminal: (texto: string) => request<{ texto: string }>('POST', '/api/terminal/trecho', { texto }).then((d) => d.texto),
  pastaTerminal: (chave: string) => request<PastaEfetiva>('GET', `/api/terminal/pasta?chave=${encodeURIComponent(chave)}`),
  renameChat: (id: string, title: string) =>
    request<{ chat: Chat }>('PATCH', `/api/chats/${encodeURIComponent(id)}`, { title }),
  quickSave: (content: string) =>
    request<{ path: string; title: string }>('POST', '/api/vault/quick-save', { content, source: 'chat' }),

  vaultTree: (search?: string) =>
    request<{ folders: VaultFolder[] }>('GET', '/api/vault/tree' + (search ? `?q=${encodeURIComponent(search)}` : '')).then(
      (d) => d.folders,
    ),
  readNote: (path: string) => request<VaultNote>('GET', `/api/vault/note?${q(path)}`),
  createNote: (folder: string, title: string, content: string) =>
    request<{ path: string }>('POST', '/api/vault/note', { folder, title, content }),
  /** `base`: o conteúdo que a pessoa viu (no diff ou ao abrir no editor). Se a nota mudou desde então, o servidor
   * recusa (409, nota_mudou) em vez de sobrescrever. */
  updateNote: (path: string, content: string, base?: string) =>
    request<{ path: string }>('PUT', '/api/vault/note', base === undefined ? { path, content } : { path, content, base }),
  /** Manda a nota para a lixeira do Vault (volta em até 30 dias). */
  deleteNote: (path: string) => request<{ ok: boolean; dias: number }>('DELETE', `/api/vault/note?${q(path)}`),
  readMemory: () => request<{ path: string; content: string }>('GET', '/api/vault/memory'),
  saveMemory: (content: string, base?: string) =>
    request<{ path: string }>('PUT', '/api/vault/memory', base === undefined ? { content } : { content, base }),
  lixeiraNotas: () => request<{ notas: NotaNaLixeira[]; dias: number }>('GET', '/api/vault/lixeira'),
  /** Fase 3: notas geradas pelo Pegasus que a pessoa editou no Obsidian (a versão nova ficou numa cópia). */
  conflitosCofre: () =>
    request<{ conflitos: unknown }>('GET', '/api/vault/conflitos').then((d) => conflitosValidos(d.conflitos)),
  /** Tira o aviso da lista; as duas notas ficam como estão. */
  dispensarConflito: (original: string) =>
    request<{ ok: boolean }>('DELETE', `/api/vault/conflitos?original=${encodeURIComponent(original)}`),
  restaurarNota: (id: string) =>
    request<{ path: string }>('POST', `/api/vault/lixeira/${encodeURIComponent(id)}/restaurar`, {}).then((d) => d.path),
  apagarNotaDeVez: (id: string) => request<{ ok: boolean }>('DELETE', `/api/vault/lixeira/${encodeURIComponent(id)}`),
  openVaultFolder: () => request<{ ok: boolean }>('POST', '/api/system/open-vault-folder', {}),

  ocAgents: () => request<{ agents: OcAgent[]; default_agent?: string }>('GET', '/api/opencode/agents'),
  ocChat: (body: { chat_id?: string | null; message: string; agent: string; pinned_notes?: string[] }) =>
    request<{ chat: Chat; user_message: Message; run_id: string; status: string }>('POST', '/api/opencode/chat', body),
  ocLive: (chatId: string) => request<OcLive>('GET', `/api/opencode/chat/${encodeURIComponent(chatId)}/live`),
  ocPrepareSpec: (body: { note_paths: string[]; extra_instructions: string; chat_excerpt: string }) =>
    request<SpecDraft>('POST', '/api/opencode/prepare-spec', body),
  ocRun: (body: { title: string; agent: string; spec_markdown: string; workdir: string; source_notes: string[] }) =>
    request<{ run_id: string; spec_path: string; chat?: Chat }>('POST', '/api/opencode/run', body),
  ocStatus: (runId?: string | null) =>
    request<OcStatus>('GET', '/api/opencode/status' + (runId ? `?run_id=${encodeURIComponent(runId)}` : '')),
  ocSaveSummary: (runId: string) => request<{ summary_path: string }>('POST', '/api/opencode/save-summary', { run_id: runId }),

  listProjects: () => request<{ projects: Project[] }>('GET', '/api/projects').then((d) => d.projects),
  createProject: (body: { name: string; instructions?: string; notes?: string[] }) =>
    request<{ project: Project }>('POST', '/api/projects', body).then((d) => d.project),
  updateProject: (id: string, body: { name?: string; instructions?: string; notes?: string[]; pasta?: string }) =>
    request<{ project: Project }>('PATCH', `/api/projects/${encodeURIComponent(id)}`, body).then((d) => d.project),
  deleteProject: (id: string) => request<{ ok: boolean }>('DELETE', `/api/projects/${encodeURIComponent(id)}`),
  addProjectFile: (id: string, name: string, content: string) =>
    request<{ project: Project }>('POST', `/api/projects/${encodeURIComponent(id)}/files`, { name, content }).then((d) => d.project),
  deleteProjectFile: (id: string, fileId: string) =>
    request<{ project: Project }>('DELETE', `/api/projects/${encodeURIComponent(id)}/files/${encodeURIComponent(fileId)}`).then(
      (d) => d.project,
    ),
  moveChat: (id: string, project_id: string | null) =>
    request<{ chat: Chat }>('PATCH', `/api/chats/${encodeURIComponent(id)}`, { project_id }),

  health: () => request<Health>('GET', '/api/health'),
  getConfig: () => request<PublicConfig>('GET', '/api/config'),
  saveConfig: (body: ConfigUpdate) => request<PublicConfig>('POST', '/api/config', body),
  testProvider: (provider: ProviderName, api_key?: string) =>
    request<{ message: string }>('POST', '/api/config/test-provider', { provider, api_key: api_key || '' }),
  custos: () => request<Custos>('GET', '/api/custos'),

  modos: () => request<{ modos: ModoConversa[] }>('GET', '/api/modos').then((d) => d.modos),
  novaReferencia: (modo: string, ref: Partial<ReferenciaModo> & { aprovar?: boolean }) =>
    request<{ referencia: ReferenciaModo }>('POST', `/api/modos/${encodeURIComponent(modo)}/referencias`, ref).then((d) => d.referencia),
  pesquisarReferencias: (modo: string, rapido = false) =>
    request<{ novas: ReferenciaModo[]; descartadas: number }>('POST', `/api/modos/${encodeURIComponent(modo)}/referencias/pesquisar`, {
      modo: rapido ? 'rapido' : 'profundo',
    }),
  mudarReferencia: (modo: string, id: string, mudanca: { situacao?: ReferenciaModo['situacao']; fonte?: string }) =>
    request<{ referencia: ReferenciaModo }>('PATCH', `/api/modos/${encodeURIComponent(modo)}/referencias/${encodeURIComponent(id)}`, mudanca).then(
      (d) => d.referencia,
    ),
  apagarReferencia: (modo: string, id: string) =>
    request<{ ok: boolean }>('DELETE', `/api/modos/${encodeURIComponent(modo)}/referencias/${encodeURIComponent(id)}`),

  acervo: () => request<Acervo>('GET', '/api/conhecimento'),
  conceito: (nome: string, lente = 'padrao') =>
    request<ConceitoVisto>('GET', `/api/conhecimento/conceito?nome=${encodeURIComponent(nome)}&lente=${encodeURIComponent(lente)}`),
  definirPadrao: (nome: string, definicao: string) => request<{ ok: boolean }>('PUT', '/api/conhecimento/conceito', { nome, definicao }),
  sugestoesAcervo: () =>
    request<{ sugestoes: SugestaoBusca[] }>('GET', '/api/conhecimento/sugestoes').then((d) => d.sugestoes),
  usoAcervo: () =>
    request<{ usadas: { ficha: string; vezes: number }[]; nunca_usadas: string[] }>('GET', '/api/conhecimento/uso'),
  fonteAcervo: (slug: string) =>
    request<{ fonte: FonteDados; impacto: Impacto }>('GET', `/api/conhecimento/fontes/${encodeURIComponent(slug)}`),
  mudarSituacao: (slug: string, situacao: string, motivo: string) =>
    request<Impacto & { situacao: string }>('POST', `/api/conhecimento/fontes/${encodeURIComponent(slug)}/situacao`, { situacao, motivo }),
  revisarFonte: (slug: string) =>
    request<{ rascunho: Rascunho }>('POST', `/api/conhecimento/fontes/${encodeURIComponent(slug)}/revisar`, {}).then((d) => d.rascunho),
  rascunho: (id: string) => request<{ rascunho: Rascunho }>('GET', `/api/conhecimento/rascunhos/${id}`).then((d) => d.rascunho),
  salvarRascunho: (id: string, fonte: FonteDados) =>
    request<{ rascunho: Rascunho }>('PUT', `/api/conhecimento/rascunhos/${id}`, fonte).then((d) => d.rascunho),
  aprovarRascunho: (id: string) => request<{ fonte: string; fichas: number }>('POST', `/api/conhecimento/rascunhos/${id}/aprovar`, {}),
  descartarRascunho: (id: string) => request<{ ok: boolean }>('DELETE', `/api/conhecimento/rascunhos/${id}`),
  enviarOriginal: (file: File) => enviarArquivo<{ arquivo: string; previa: PreviaLeitura }>('/api/conhecimento/originais', file),
  tratar: (origem: OrigemLeitura) =>
    request<{ tarefa: TarefaLeitura }>('POST', '/api/conhecimento/tratar', origem).then((d) => d.tarefa),
  grafoAcervo: () => request<{ nos: NoGrafo[]; ligacoes: LigacaoGrafo[] }>('GET', '/api/conhecimento/grafo'),
  cartoes: (fonte?: string, quantos = 5) =>
    request<{ cartoes: Cartao[] }>('GET', `/api/conhecimento/revisar?quantos=${quantos}` + (fonte ? `&fonte=${encodeURIComponent(fonte)}` : '')).then(
      (d) => d.cartoes,
    ),
  revisado: (ficha: string, lembrei: boolean) =>
    request<{ proxima: string; intervalo: number }>('POST', '/api/conhecimento/revisar', { ficha, lembrei }),
  aplicar: (nota: string, fonte?: string) =>
    request<Aplicacao>('POST', '/api/conhecimento/aplicar', fonte ? { nota, fonte } : { nota }),
  salvarAplicacao: (nota: string, texto: string, fontes: FonteAplicada[]) =>
    request<{ path: string }>('POST', '/api/conhecimento/aplicar/salvar', { nota, texto, fontes }),
  abrirExportacao: (file: File) =>
    enviarArquivo<{ sessao: string; origem: string; conversas: ConversaAchada[] }>('/api/importar', file),
  importarConversas: (sessao: string, ids: string[], resumir: boolean, ideias_na_inbox: boolean) =>
    request<{ andamento: AndamentoImportacao }>('POST', `/api/importar/${sessao}`, { ids, resumir, ideias_na_inbox }).then((d) => d.andamento),
  andamentoImportacao: (sessao: string) =>
    request<{ andamento: AndamentoImportacao }>('GET', `/api/importar/${sessao}`).then((d) => d.andamento),
  tarefaLeitura: (id: string) => request<{ tarefa: TarefaLeitura }>('GET', `/api/conhecimento/tratar/${id}`).then((d) => d.tarefa),

  agentes: () => request<Fichas>('GET', '/api/agentes'),
  salvarEspecialista: (body: { nome: string; base: string; papel?: string; modelo?: string; descricao?: string; instrucoes?: string }) =>
    request<{ especialista: Especialista }>('POST', '/api/agentes/especialistas', body).then((d) => d.especialista),
  apagarEspecialista: (id: string) => request<{ ok: boolean }>('DELETE', `/api/agentes/especialistas/${encodeURIComponent(id)}`),
  exportarEspecialista: (id: string) =>
    request<{ ok: boolean }>('POST', `/api/agentes/especialistas/${encodeURIComponent(id)}/exportar`, {}),

  maosPasta: (caminho?: string) =>
    request<{ pasta: string; itens: ItemPasta[]; cortado?: boolean }>(
      'GET', '/api/maos/pasta' + (caminho ? `?caminho=${encodeURIComponent(caminho)}` : '')),
  maosAbrir: (caminho: string) => request<ArquivoAberto>('GET', `/api/maos/arquivo?caminho=${encodeURIComponent(caminho)}`),
  maosSalvar: (caminho: string, conteudo: string, hash: string | null, criar = false) =>
    request<{ caminho: string; hash: string }>('PUT', '/api/maos/arquivo', { caminho, conteudo, hash, criar }),


  maosStatus: () => request<MaosStatus>('GET', '/api/maos'),
  liberarPasta: (caminho: string) => request<{ ok: boolean; nome: string; ja_estava: boolean }>('POST', '/api/maos/pastas', { caminho }),
  removerPasta: (nome: string) => request<{ ok: boolean }>('DELETE', `/api/maos/pastas/${encodeURIComponent(nome)}`),
  maosRegistro: (limite = 60) =>
    request<{ registro: RegistroMaos[] }>('GET', `/api/maos/registro?limite=${encodeURIComponent(String(limite))}`).then((d) => d.registro),
  aprovacao: (id: string) =>
    request<{ aprovacao: Aprovacao }>('GET', `/api/maos/aprovacoes/${encodeURIComponent(id)}`).then((d) => d.aprovacao),
  aprovar: (id: string) =>
    request<{ aprovacao: Aprovacao }>('POST', `/api/maos/aprovacoes/${encodeURIComponent(id)}/aprovar`, {}).then((d) => d.aprovacao),
  recusar: (id: string) =>
    request<{ aprovacao: Aprovacao }>('POST', `/api/maos/aprovacoes/${encodeURIComponent(id)}/recusar`, {}).then((d) => d.aprovacao),
};

/** Pastas permitidas: uma por linha na tela, separadas por ; no .env. */
export function normalizarPastas(texto: string): string {
  return texto
    .split(/[;\n]/)
    .map((p) => p.trim())
    .filter(Boolean)
    .join(';');
}

/** Monta o corpo do POST /api/config só com o que mudou; chaves em branco ficam de fora (mantém as salvas). */
export type FormConfig = Required<Omit<ConfigUpdate, 'nvidia_api_key' | 'modelos_reserva'>> &
  Pick<ConfigUpdate, 'nvidia_api_key' | 'modelos_reserva'>;

export function configDiff(cfg: PublicConfig, form: FormConfig): ConfigUpdate {
  const out: ConfigUpdate = {};
  for (const k of ['anthropic_api_key', 'gemini_api_key', 'groq_api_key', 'nvidia_api_key'] as const) {
    const v = (form[k] ?? '').trim();
    if (v && !v.includes('•')) out[k] = v;
  }
  if (form.chat_provedor !== cfg.chat_provedor) out.chat_provedor = form.chat_provedor;
  if (form.modelos_reserva && form.modelos_reserva !== (cfg.modelos_reserva ?? 'todos')) out.modelos_reserva = form.modelos_reserva;
  if (form.groq_chat_model !== cfg.groq_chat_model) out.groq_chat_model = form.groq_chat_model;
  if (form.conferente !== cfg.conferente) out.conferente = form.conferente;
  if (form.limite_mensal_usd.trim() !== String(cfg.limite_mensal_usd)) out.limite_mensal_usd = form.limite_mensal_usd.trim();
  if (form.auto_send_voice !== cfg.auto_send_voice) out.auto_send_voice = form.auto_send_voice;
  if (form.perfil_ativo !== (cfg.perfil_ativo ?? false)) out.perfil_ativo = form.perfil_ativo;
  if (form.startup_enabled !== cfg.startup_enabled) out.startup_enabled = form.startup_enabled;
  const pastas = normalizarPastas(form.maos_pastas ?? '');
  if (form.maos_pastas !== undefined && pastas !== normalizarPastas(cfg.maos_pastas || '')) out.maos_pastas = pastas;
  const tempo = (form.maos_tempo_limite ?? '').trim();
  if (tempo && tempo !== String(cfg.maos_tempo_limite ?? '')) out.maos_tempo_limite = tempo;
  return out;
}

/** Separa um buffer de Server-Sent Events em eventos completos e devolve o resto ainda incompleto. */
export function parseSse(buffer: string): { events: StreamEvent[]; rest: string } {
  const events: StreamEvent[] = [];
  let rest = buffer.replace(/\r\n/g, '\n');
  let idx: number;
  while ((idx = rest.indexOf('\n\n')) >= 0) {
    const chunk = rest.slice(0, idx);
    rest = rest.slice(idx + 2);
    const data = chunk
      .split('\n')
      .filter((l) => l.startsWith('data:'))
      .map((l) => l.slice(5).replace(/^ /, ''))
      .join('\n');
    if (!data) continue;
    try {
      const ev = JSON.parse(data);
      if (ev && typeof ev.type === 'string') events.push(ev as StreamEvent);
    } catch {
      // pedaço malformado: ignora, como a tela antiga
    }
  }
  return { events, rest };
}

export interface StreamHandlers {
  onDelta?: (text: string) => void;
  onStatus?: (text: string) => void;
  onActions?: (actions: Action[]) => void;
  signal?: AbortSignal;
}

/** POST /api/chat/stream: chama os handlers a cada evento e devolve o evento final `done`. */
export async function streamChat(
  body: {
    message: string;
    chat_id?: string | null;
    mode?: Mode;
    visual?: boolean;
    project_id?: string | null;
    pinned_notes?: string[];
    raciocinio?: 'longo';
    pesquisa_profunda?: boolean;
    modo_conversa?: string;
    provedor?: string;
  },
  h: StreamHandlers = {},
): Promise<ChatDone> {
  let res: Response;
  try {
    res = await fetch('/api/chat/stream', {
      method: 'POST',
      cache: 'no-store',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal: h.signal,
    });
  } catch (e) {
    if ((e as Error).name === 'AbortError') throw e;
    throw new ApiError('Servidor do Pegasus indisponível. Ele está rodando?', 0, 'offline');
  }
  if (!res.ok || !res.body) {
    let d: { error?: string; code?: string } | null = null;
    try {
      d = await res.json();
    } catch {
      d = null;
    }
    throw new ApiError(d?.error || `Erro HTTP ${res.status}`, res.status, d?.code);
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = '';
  let done: ChatDone | null = null;
  for (;;) {
    const { value, done: end } = await reader.read();
    if (value) buf += decoder.decode(value, { stream: true });
    const parsed = parseSse(end ? buf + '\n\n' : buf);
    buf = parsed.rest;
    for (const ev of parsed.events) {
      if (ev.type === 'delta') h.onDelta?.(ev.text || '');
      else if (ev.type === 'status') h.onStatus?.(ev.text || '');
      else if (ev.type === 'actions') h.onActions?.(ev.actions || []);
      else if (ev.type === 'done') done = ev;
      else if (ev.type === 'error') throw new ApiError(ev.error || 'Falha na resposta.', ev.status || 500, ev.code, ev.chat_id || undefined);
    }
    if (end) break;
  }
  if (!done) throw new ApiError('A resposta foi interrompida. Tente de novo.', 0, 'stream_cut');
  return done;
}
