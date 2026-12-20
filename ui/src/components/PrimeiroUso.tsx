import { useEffect, useState } from 'react';
import { CheckCircle2, CircleAlert, CircleMinus, CircleX } from 'lucide-react';
import { api } from '../api';
import { montarPassos, resumir, type Passo, type SecaoConfig } from '../primeiroUso';

const ICONE = {
  ok: <CheckCircle2 size={16} className="pu-ok" aria-label="funcionando" />,
  falta: <CircleAlert size={16} className="pu-falta" aria-label="falta configurar" />,
  desligado: <CircleMinus size={16} className="pu-desligado" aria-label="desligado" />,
  quebrado: <CircleX size={16} className="pu-quebrado" aria-label="com problema" />,
  desconhecido: <CircleMinus size={16} className="pu-desligado" aria-label="não conferido" />,
};

/** Cartão da tela inicial: o que já funciona e o que falta, com o botão que leva direto para resolver. */
type ProvComChave = 'groq' | 'gemini' | 'nvidia' | 'claude';
const CAMPO: Record<ProvComChave, 'groq_api_key' | 'gemini_api_key' | 'nvidia_api_key' | 'anthropic_api_key'> = {
  groq: 'groq_api_key',
  gemini: 'gemini_api_key',
  nvidia: 'nvidia_api_key',
  claude: 'anthropic_api_key',
};

/** Colar a chave aqui mesmo: salva no .env deste PC, testa e atualiza a lista. */
function ColarChave({ onPronto }: { onPronto: () => void }) {
  const [prov, setProv] = useState<ProvComChave>('groq');
  const [chave, setChave] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; texto: string } | null>(null);

  const salvar = async () => {
    setBusy(true);
    setMsg(null);
    try {
      await api.saveConfig({ [CAMPO[prov]]: chave.trim() });
      const r = await api.testProvider(prov);
      setMsg({ ok: true, texto: r.message || 'Chave salva e testada.' });
      setChave('');
      onPronto();
    } catch (e) {
      setMsg({ ok: false, texto: (e as Error).message });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="colar-chave">
      <select aria-label="Qual IA" value={prov} onChange={(e) => setProv(e.target.value as ProvComChave)}>
        <option value="groq">Groq (grátis)</option>
        <option value="gemini">Gemini (tem plano grátis)</option>
        <option value="nvidia">NVIDIA (grátis)</option>
        <option value="claude">Claude</option>
      </select>
      <input
        type="password"
        autoComplete="off"
        spellCheck={false}
        placeholder="Cole a chave aqui"
        aria-label="Chave de IA"
        value={chave}
        onChange={(e) => setChave(e.target.value)}
        onKeyDown={(e) => e.key === 'Enter' && chave.trim() && !busy && void salvar()}
      />
      <button type="button" className="btn small primary" disabled={!chave.trim() || busy} onClick={() => void salvar()}>
        {busy ? 'Testando…' : 'Salvar e testar'}
      </button>
      {msg && <div className={msg.ok ? 'pu-msg-ok small' : 'err-text'}>{msg.texto}</div>}
    </div>
  );
}

export function PrimeiroUso({ onConfigurar, onStatus, onMudou }: {
  onConfigurar: (secao: SecaoConfig) => void;
  onStatus: () => void;
  onMudou?: () => void;
}) {
  const [passos, setPassos] = useState<Passo[] | null>(null);
  const [erro, setErro] = useState(false);

  const carregar = () => {
    api.diagnostico().then((d) => setPassos(montarPassos(d.itens))).catch(() => setErro(true));
  };
  useEffect(carregar, []);

  if (erro) return null; // o aviso de servidor fora do ar já aparece no topo
  if (!passos) return <p className="muted small primeiro-uso">Conferindo o que já funciona…</p>;
  const r = resumir(passos);
  if (r.pronto && r.faltam === 0) return null;
  return (
    <section className={'card primeiro-uso' + (r.pronto ? '' : ' com-alerta')} aria-label="Comece por aqui">
      <h3>{r.pronto ? 'Comece por aqui' : 'Para o Pegasus funcionar'}</h3>
      <p className="primeiro-uso-titulo">{r.titulo}</p>
      <ul>
        {passos.map((p) => (
          <li key={p.id} className={p.estado === 'ok' ? 'feito' : ''}>
            {ICONE[p.estado]}
            <div>
              <strong>{p.titulo}</strong>
              {!p.essencial && <span className="muted small"> (opcional)</span>}
              <div className="muted small">{p.estado === 'ok' ? p.texto : p.como || p.texto}</div>
              {p.id === 'conversa' && p.estado !== 'ok' && (
                <ColarChave onPronto={() => { carregar(); onMudou?.(); }} />
              )}
            </div>
            {p.estado !== 'ok' && (
              <button type="button" className={'btn small' + (p.essencial ? ' primary' : '')} onClick={() => onConfigurar(p.secao)}>
                Resolver
              </button>
            )}
          </li>
        ))}
      </ul>
      <button type="button" className="link small" onClick={onStatus}>Ver o Status completo</button>
    </section>
  );
}
