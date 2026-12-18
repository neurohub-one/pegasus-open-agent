import { useEffect, useRef, useState } from 'react';
import { api, type AndamentoImportacao, type ConversaAchada } from '../api';
import { percentual } from '../biblioteca';

const ORIGEM: Record<string, string> = { chatgpt: 'ChatGPT', claude: 'Claude', gemini: 'Gemini' };

/** Fase 5: importa conversas exportadas do ChatGPT, Claude e Gemini como notas em 07-Conversas. */
export function ImportarConversas({ onOpenNote }: { onOpenNote?: (path: string) => void }) {
  const [sessao, setSessao] = useState<{ id: string; origem: string; conversas: ConversaAchada[] } | null>(null);
  const [marcadas, setMarcadas] = useState<Set<string>>(new Set());
  const [resumir, setResumir] = useState(true);
  const [inbox, setInbox] = useState(false);
  const [filtro, setFiltro] = useState('');
  const [and, setAnd] = useState<AndamentoImportacao | null>(null);
  const [erro, setErro] = useState('');
  const [busy, setBusy] = useState(false);
  const timer = useRef<number | null>(null);
  useEffect(() => () => { if (timer.current) window.clearTimeout(timer.current); }, []);

  const abrir = async (f: File) => {
    setErro('');
    setAnd(null);
    setBusy(true);
    try {
      const r = await api.abrirExportacao(f);
      setSessao({ id: r.sessao, origem: r.origem, conversas: r.conversas });
      setMarcadas(new Set());
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const acompanhar = (id: string) => {
    timer.current = window.setTimeout(async () => {
      try {
        const a = await api.andamentoImportacao(id);
        setAnd(a);
        if (a.situacao === 'rodando') acompanhar(id);
      } catch (e) {
        setErro((e as Error).message);
      }
    }, 1500);
  };

  const importar = async () => {
    if (!sessao) return;
    setErro('');
    try {
      const a = await api.importarConversas(sessao.id, [...marcadas], resumir, inbox);
      setAnd(a);
      acompanhar(sessao.id);
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  const termo = filtro.trim().toLowerCase();
  const visiveis = (sessao?.conversas || []).filter((c) => !termo || c.titulo.toLowerCase().includes(termo));
  const alternar = (id: string) => {
    const n = new Set(marcadas);
    if (n.has(id)) n.delete(id);
    else n.add(id);
    setMarcadas(n);
  };
  const rodando = and?.situacao === 'rodando';

  return (
    <section className="card">
      <h3>Importar conversas de outros chats</h3>
      <p className="muted small">
        Use a exportação oficial: ChatGPT (Configurações → Controles de dados → Exportar), Claude (Configurações → Privacidade →
        Exportar dados) ou Gemini (Google Takeout, "Minha atividade" dos apps do Gemini). Envie o .zip inteiro. Cada conversa escolhida
        vira uma nota em 07-Conversas; com o resumo, o modelo forte tira temas, ideias e decisões.
      </p>
      <div className="field-row">
        <label htmlFor="imp-arquivo">Arquivo exportado</label>
        <input id="imp-arquivo" type="file" accept=".zip,.json" disabled={busy || rodando} onChange={(e) => e.target.files?.[0] && void abrir(e.target.files[0])} />
      </div>
      {sessao && (
        <>
          <p className="muted small">
            {sessao.conversas.length} conversa(s) do {ORIGEM[sessao.origem]}. Marcadas: {marcadas.size}.
          </p>
          <div className="field-row">
            <input placeholder="Filtrar pelo título" value={filtro} onChange={(e) => setFiltro(e.target.value)} />
            <button type="button" className="btn ghost small" onClick={() => setMarcadas(new Set(visiveis.filter((c) => !c.ja_importada).map((c) => c.id)))}>
              Marcar as visíveis
            </button>
            <button type="button" className="btn ghost small" onClick={() => setMarcadas(new Set())}>Limpar</button>
          </div>
          <ul className="imp-lista">
            {visiveis.slice(0, 300).map((c) => (
              <li key={c.id}>
                <label>
                  <input type="checkbox" disabled={c.ja_importada} checked={marcadas.has(c.id)} onChange={() => alternar(c.id)} />{' '}
                  {c.titulo} <span className="muted small">· {c.criada_em || 'sem data'} · {c.mensagens} msg{c.ja_importada ? ' · já importada' : ''}</span>
                </label>
              </li>
            ))}
          </ul>
          <div className="field-row">
            <label htmlFor="imp-resumir">Resumir com o modelo forte (temas, ideias e decisões)</label>
            <input id="imp-resumir" type="checkbox" checked={resumir} onChange={(e) => setResumir(e.target.checked)} />
          </div>
          <div className="field-row">
            <label htmlFor="imp-inbox">Mandar as ideias também para a Inbox</label>
            <input id="imp-inbox" type="checkbox" checked={inbox} disabled={!resumir} onChange={(e) => setInbox(e.target.checked)} />
          </div>
          <div className="doc-actions">
            <button type="button" className="btn primary" disabled={!marcadas.size || rodando} onClick={() => void importar()}>
              {rodando ? 'Importando…' : `Importar ${marcadas.size} conversa(s)`}
            </button>
          </div>
        </>
      )}
      {and && and.situacao !== 'escolhendo' && (
        <div aria-live="polite">
          <div className="meter" aria-label="Progresso da importação">
            <div className="meter-bar" style={{ width: `${percentual(and.feito, and.total)}%` }} />
          </div>
          <p className="muted small">{and.erro || and.texto}</p>
          {and.avisos.map((a, i) => <p key={i} className="muted small">⚠ {a}</p>)}
          {and.situacao === 'pronto' && and.notas.length > 0 && (
            <ul className="small">
              {and.notas.slice(0, 10).map((n) => (
                <li key={n}>
                  {onOpenNote ? <button type="button" className="btn ghost small" onClick={() => onOpenNote(n)}>{n}</button> : <code>{n}</code>}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      {erro && <p className="err-text small" role="alert">{erro}</p>}
    </section>
  );
}
