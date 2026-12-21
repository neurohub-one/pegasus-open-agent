import { useEffect, useState } from 'react';
import { Database, Hand, KeyRound, MessageSquare, Wallet } from 'lucide-react';
import { Toggle } from './Toggle';
import { LiberarPasta } from './LiberarPasta';
import { VozConfig } from './VozConfig';
import { PesquisaConfig } from './PesquisaConfig';
import { api, configDiff, cotaTexto, type ConfigUpdate, type Custos, type ProviderName, type PublicConfig } from '../api';
import type { SecaoConfig } from '../primeiroUso';

type CampoChave = 'anthropic_api_key' | 'gemini_api_key' | 'groq_api_key' | 'nvidia_api_key';
const PROVIDERS: { id: ProviderName; label: string; field: CampoChave; dica: string }[] = [
  { id: 'groq', label: 'Groq', field: 'groq_api_key', dica: 'Grátis em console.groq.com' },
  { id: 'gemini', label: 'Gemini', field: 'gemini_api_key', dica: 'Grátis no Google AI Studio' },
  { id: 'nvidia', label: 'NVIDIA', field: 'nvidia_api_key', dica: 'Grátis em build.nvidia.com (nvapi-...)' },
  { id: 'claude', label: 'Claude', field: 'anthropic_api_key', dica: 'Pago por uso' },
];
const SEM_CHAVE: { id: ProviderName; label: string; dica: string }[] = [
  { id: 'local', label: 'Modelo local', dica: 'Abra o Ollama ou o LM Studio neste PC: o Pegasus acha sozinho.' },
  { id: 'opencode', label: 'OpenCode', dica: 'Usa os modelos do OpenCode Desktop quando os outros falham.' },
];
const PROVEDOR_LABEL: Record<string, string> = {
  auto: 'Automático (tenta todos em ordem)', claude: 'Claude', gemini: 'Gemini', groq: 'Groq', nvidia: 'NVIDIA',
  local: 'Modelo local', opencode: 'OpenCode',
};

function formFrom(cfg: PublicConfig): Required<ConfigUpdate> {
  return {
    anthropic_api_key: '',
    gemini_api_key: '',
    groq_api_key: '',
    nvidia_api_key: '',
    modelos_reserva: cfg.modelos_reserva ?? 'todos',
    chat_provedor: cfg.chat_provedor,
    groq_chat_model: cfg.groq_chat_model,
    conferente: cfg.conferente,
    limite_mensal_usd: String(cfg.limite_mensal_usd),
    auto_send_voice: cfg.auto_send_voice,
    perfil_ativo: cfg.perfil_ativo ?? false,
    startup_enabled: cfg.startup_enabled,
    maos_pastas: (cfg.maos_pastas || '').split(';').filter(Boolean).join('\n'),
    maos_tempo_limite: String(cfg.maos_tempo_limite ?? 120),
  };
}

const usd = (n: number) => `US$ ${n.toFixed(2)}`;

// Só o essencial (pedido do Lucas, 20/12/2026): modelos, pesquisa, pastas do PC, voz e dados.
const SECOES: { id: SecaoConfig; rotulo: string }[] = [
  { id: 'modelos', rotulo: 'Modelos' },
  { id: 'pesquisa', rotulo: 'Pesquisa' },
  { id: 'computador', rotulo: 'Pastas e terminal' },
  { id: 'voz', rotulo: 'Voz' },
  { id: 'dados', rotulo: 'Dados' },
];
const LS_ABA = 'pegasus.configAba';

function abaInicial(pedida?: SecaoConfig): SecaoConfig {
  if (pedida && SECOES.some((x) => x.id === pedida)) return pedida;
  try {
    const salva = localStorage.getItem(LS_ABA) as SecaoConfig | null;
    if (salva && SECOES.some((x) => x.id === salva)) return salva;
  } catch {
    // sem localStorage: começa em Modelos
  }
  return 'modelos';
}

export function SettingsView({ secao, onLixeira }: { secao?: SecaoConfig; onLixeira?: () => void } = {}) {
  const [aba, setAbaState] = useState<SecaoConfig>(() => abaInicial(secao));
  useEffect(() => {
    if (secao) setAbaState(secao);
  }, [secao]);
  const setAba = (a: SecaoConfig) => {
    setAbaState(a);
    try {
      localStorage.setItem(LS_ABA, a);
    } catch {
      // ignora
    }
  };
  const [cfg, setCfg] = useState<PublicConfig | null>(null);
  const [form, setForm] = useState<Required<ConfigUpdate> | null>(null);
  const [custos, setCustos] = useState<Custos | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [info, setInfo] = useState('');
  const [tests, setTests] = useState<Partial<Record<ProviderName, { ok: boolean; text: string }>>>({});

  useEffect(() => {
    api.getConfig().then((c) => { setCfg(c); setForm(formFrom(c)); }).catch((e: Error) => setError(e.message));
    api.custos().then(setCustos).catch(() => setCustos(null));
  }, []);

  if (!cfg || !form) return <div className="doc">{error ? <div className="error">{error}</div> : <p className="muted">Carregando…</p>}</div>;

  const set = <K extends keyof ConfigUpdate>(k: K, v: Required<ConfigUpdate>[K]) => setForm({ ...form, [k]: v });
  const diff = configDiff(cfg, form);
  const dirty = Object.keys(diff).length > 0;

  const save = async () => {
    setSaving(true);
    setError('');
    setInfo('');
    try {
      const c = await api.saveConfig(diff);
      setCfg(c);
      setForm(formFrom(c));
      setInfo('Configurações salvas no .env local.');
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const test = async (p: { id: ProviderName; field?: CampoChave }) => {
    setTests((t) => ({ ...t, [p.id]: { ok: true, text: 'Testando…' } }));
    try {
      const r = await api.testProvider(p.id, p.field ? form[p.field] : '');
      setTests((t) => ({ ...t, [p.id]: { ok: true, text: r.message } }));
    } catch (e) {
      setTests((t) => ({ ...t, [p.id]: { ok: false, text: (e as Error).message } }));
    }
  };

  const configured = (p: ProviderName) =>
    p === 'claude' ? cfg.claude_key_configured : p === 'gemini' ? cfg.gemini_key_configured
      : p === 'nvidia' ? !!cfg.nvidia_key_configured : p === 'groq' ? cfg.groq_key_configured : cfg.ai.configured.includes(p);
  const masked = (p: ProviderName) => (p === 'claude' ? cfg.claude_key_masked : p === 'gemini' ? cfg.gemini_key_masked
    : p === 'nvidia' ? cfg.nvidia_key_masked || '' : cfg.groq_key_masked);

  return (
    <div className="doc settings">
      <div className="doc-head">
        <div className="doc-titles">
          <h2>Configurações</h2>
          <span className="doc-path">
            {cfg.ai.chain.length
              ? 'Ordem da conversa: ' + cfg.ai.chain.map((n) => PROVEDOR_LABEL[n] || n).join(' › ')
              : 'Nenhum modelo ligado'}
          </span>
        </div>
        <div className="doc-actions">
          <button type="button" className="btn primary" onClick={() => void save()} disabled={!dirty || saving}>
            {saving ? 'Salvando…' : 'Salvar'}
          </button>
        </div>
      </div>
      {error && <div className="error" role="alert">{error}</div>}
      {info && <div className="info" role="status">{info}</div>}

      <div className="settings-abas" role="tablist" aria-label="Seções das Configurações">
        {SECOES.map((x) => (
          <button key={x.id} type="button" role="tab" aria-selected={aba === x.id} onClick={() => setAba(x.id)}>
            {x.rotulo}
            {x.id === 'modelos' && !cfg.ai.active && <span className="aba-alerta" title="Falta uma chave de IA" />}
          </button>
        ))}
      </div>

      {aba === 'modelos' && (<>
      <section className="card">
        <h3><KeyRound size={16} aria-hidden /> Chaves de IA</h3>
        <p className="muted">
          Ligue quantos quiser. A conversa tenta um por um e pula para o próximo se algum falhar. As chaves ficam só
          no .env deste computador; deixe em branco para manter a chave salva. "Testar" manda uma pergunta de verdade.
        </p>
        {PROVIDERS.map((p) => (
          <div key={p.id} className="field-row">
            <label htmlFor={p.field} title={p.dica}>{p.label}</label>
            <input
              id={p.field}
              type="password"
              autoComplete="off"
              spellCheck={false}
              placeholder={configured(p.id) ? masked(p.id) : 'Não configurada'}
              value={form[p.field]}
              onChange={(e) => set(p.field, e.target.value)}
            />
            <button type="button" className="btn ghost" onClick={() => void test(p)} disabled={!configured(p.id) && !form[p.field].trim()}>
              Testar
            </button>
            {tests[p.id] && <span className={tests[p.id]!.ok ? 'ok-text' : 'err-text'}>{tests[p.id]!.text}</span>}
          </div>
        ))}
        {SEM_CHAVE.map((p) => (
          <div key={p.id} className="field-row">
            <label>{p.label}</label>
            <span className={configured(p.id) ? 'ok-text' : 'muted'}>{configured(p.id) ? 'Encontrado neste PC.' : p.dica}</span>
            <button type="button" className="btn ghost" onClick={() => void test(p)} disabled={!configured(p.id)}>Testar</button>
            {tests[p.id] && <span className={tests[p.id]!.ok ? 'ok-text' : 'err-text'}>{tests[p.id]!.text}</span>}
          </div>
        ))}
      </section>

      <section className="card">
        <h3><MessageSquare size={16} aria-hidden /> Conversa</h3>
        <div className="field-row">
          <label htmlFor="provedor">Começar por</label>
          <select id="provedor" value={form.chat_provedor} onChange={(e) => set('chat_provedor', e.target.value)}>
            {cfg.chat_providers.map((p) => <option key={p} value={p}>{PROVEDOR_LABEL[p] || p}</option>)}
          </select>
        </div>
        <div className="field-row">
          <label htmlFor="groq-modelo">Modelo da Groq</label>
          <select id="groq-modelo" value={form.groq_chat_model} onChange={(e) => set('groq_chat_model', e.target.value)}>
            {cfg.available_models.map((m) => <option key={m} value={m}>{m}</option>)}
          </select>
        </div>
        <div className="field-row">
          <label htmlFor="reserva">Se um modelo falhar</label>
          <select id="reserva" value={form.modelos_reserva} onChange={(e) => set('modelos_reserva', e.target.value)}>
            <option value="todos">Tentar qualquer outro ligado</option>
            <option value="privados">Só Claude, Gemini ou o modelo local</option>
          </select>
        </div>
        <div className="field-row">
          <label htmlFor="startup">Abrir com o Windows</label>
          <Toggle id="startup" checked={form.startup_enabled} onChange={(v) => set('startup_enabled', v)} />
        </div>
      </section>

      <section className="card">
        <h3><Wallet size={16} aria-hidden /> Custos do mês{custos ? ` (${custos.mes})` : ''}</h3>
        <div className="field-row">
          <label htmlFor="limite">Limite mensal (US$)</label>
          <input id="limite" inputMode="decimal" value={form.limite_mensal_usd} onChange={(e) => set('limite_mensal_usd', e.target.value)} />
          <span className="muted">0 = sem limite</span>
        </div>
        {custos && (
          <>
            <div className="meter" aria-label="Gasto do mês">
              <div className="meter-bar" style={{ width: `${Math.min(100, custos.percentual ?? 0)}%` }} />
            </div>
            <p className={custos.bloqueado ? 'err-text' : 'muted'}>
              {usd(custos.total_usd)}
              {custos.limite_usd ? ` de ${usd(custos.limite_usd)} (${custos.percentual ?? 0}%)` : ' gastos, sem limite definido'}
              {custos.bloqueado ? '. Limite atingido: modelos pagos pausados.' : ''}
            </p>
            {custos.modelos.length > 0 && (
              <table className="table">
                <thead>
                  <tr><th>Modelo</th><th>Chamadas</th><th>Tokens (entrada / saída)</th><th>Custo</th></tr>
                </thead>
                <tbody>
                  {custos.modelos.map((m) => (
                    <tr key={m.provider + m.model}>
                      <td>{m.provider} · {m.model}</td>
                      <td className="num">{m.chamadas}</td>
                      <td className="num">{m.input_tokens.toLocaleString('pt-BR')} / {m.output_tokens.toLocaleString('pt-BR')}</td>
                      <td className="num">{m.preco_conhecido ? usd(m.custo_usd) : 'sem preço'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {custos.cotas && custos.cotas.length > 0 && (
              <>
                <h4>Cota por provedor</h4>
                <p className="muted">
                  Sem cota, o provedor sai da fila e a conversa segue no próximo; quando a cota volta, ele volta sozinho.
                  Os limites ficam no .env (COTA_GEMINI_POR_DIA etc.; 0 = sem limite).
                </p>
                <table className="table">
                  <thead>
                    <tr><th>Provedor</th><th>Último minuto</th><th>Últimas 24 h</th><th>Tokens 24 h</th><th>Situação</th></tr>
                  </thead>
                  <tbody>
                    {custos.cotas.map((c) => (
                      <tr key={c.provider}>
                        <td>{c.provider}</td>
                        <td className="num">{cotaTexto(c.uso.por_minuto, c.limites.por_minuto)}</td>
                        <td className="num">{cotaTexto(c.uso.por_dia, c.limites.por_dia)}</td>
                        <td className="num">{cotaTexto(c.uso.tokens_dia, c.limites.tokens_dia)}</td>
                        <td className={c.disponivel ? 'muted' : 'err-text'}>{c.disponivel ? 'com cota' : c.motivo}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </>
            )}
          </>
        )}
      </section>

      </>)}

      {aba === 'pesquisa' && <PesquisaConfig />}

      {aba === 'voz' && <VozConfig />}

      {aba === 'computador' && (<>
      <section className="card">
        <h3><Hand size={16} aria-hidden /> Pastas do computador</h3>
        <p className="muted">
          Pastas que o Pegasus pode usar, uma por linha. Em cada conversa você vincula uma delas pelo "+": a IA e o OpenCode
          leem ali à vontade; criar, editar, mover arquivos e rodar comandos sempre pedem sua aprovação, um por um.
        </p>
        <div className="field-row">
          <label htmlFor="maos-pastas">Pastas permitidas</label>
          <textarea
            id="maos-pastas"
            rows={3}
            spellCheck={false}
            placeholder={'C:\\caminho\\da\\pasta'}
            value={form.maos_pastas}
            onChange={(e) => set('maos_pastas', e.target.value)}
          />
        </div>
        <LiberarPasta
          rotulo="Ou cole o caminho de uma pasta para liberar"
          onLiberada={async () => {
            const c = await api.getConfig();
            setCfg(c);
            setForm((f) => (f ? { ...f, maos_pastas: c.maos_pastas ?? '' } : f));
          }}
        />
        <div className="field-row">
          <label htmlFor="maos-tempo">Tempo máximo de um comando (s)</label>
          <input id="maos-tempo" inputMode="numeric" value={form.maos_tempo_limite} onChange={(e) => set('maos_tempo_limite', e.target.value)} />
        </div>
        <div className="field-row">
          <label htmlFor="terminal-shell">Terminal da conversa</label>
          <select
            id="terminal-shell"
            value={cfg.terminal_shell || 'powershell'}
            onChange={(e) => void api.salvarTerminal(e.target.value as 'powershell' | 'gitbash').then(setCfg).catch(() => undefined)}
          >
            <option value="powershell">PowerShell</option>
            <option value="gitbash">Git Bash</option>
          </select>
        </div>
        {cfg.maos === 'desligado' && <p className="err-text">Desligado no .env (MAOS=desligado).</p>}
      </section>

      </>)}

      {aba === 'dados' && (
      <section className="card">
        <h3><Database size={16} aria-hidden /> Dados</h3>
        <p className="muted">Vault: <code>{cfg.vault_path}</code></p>
        <p className="muted">
          O Vault é a pasta do Obsidian onde o Pegasus guarda as suas notas. Para trocar, mude OBSIDIAN_VAULT_PATH no
          .env (caminho completo) e reinicie o Pegasus.
        </p>
        <p className="muted">Conversas e banco: <code>{cfg.data_dir}</code></p>
        {cfg.data_dir_cloud_synced && <p className="err-text">A pasta de dados está numa pasta sincronizada (ex.: OneDrive). Mova para fora dela.</p>}
        <p className="muted">
          Cada conversa deixa uma nota em <code>07-Conversas</code>; a Biblioteca usa <code>09-Biblioteca</code> e{' '}
          <code>10-Insights</code>. Só o Pegasus escreve nessas pastas: o OpenCode e as outras IAs só leem.
        </p>
        {onLixeira && (
          <div>
            <button type="button" className="btn small" onClick={onLixeira}>Conversas apagadas (lixeira)</button>
          </div>
        )}
      </section>
      )}
    </div>
  );
}
