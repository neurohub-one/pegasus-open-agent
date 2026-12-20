import { useCallback, useEffect, useState } from 'react';
import { api, type Autoedicao } from '../api';

const STATUS: Record<Autoedicao['status'], string> = {
  ativa: 'Em andamento',
  aplicada: 'Aplicada',
  descartada: 'Descartada',
  revertida: 'Revertida',
};

function Sessao({ s, onChange }: { s: Autoedicao; onChange: () => void }) {
  const [diff, setDiff] = useState<string | null>(null);
  const [alertas, setAlertas] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [erro, setErro] = useState('');
  const [info, setInfo] = useState('');

  const rodar = async (fn: () => Promise<unknown>, ok?: string) => {
    setBusy(true);
    setErro('');
    setInfo('');
    try {
      await fn();
      if (ok) setInfo(ok);
      onChange();
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const ativa = s.status === 'ativa';
  const podeAplicar = ativa && s.arquivos.length > 0 && s.testes_validos && !s.testes_rodando;
  return (
    <article className={'ficha' + (s.testes && !s.testes.passou && ativa ? ' com-alerta' : '')}>
      <header className="ficha-head">
        <strong>{s.titulo}</strong>
        <span className="ficha-papel">{STATUS[s.status]}</span>
      </header>
      {ativa && (
        <p className="muted small">
          Cópia de trabalho: <code>{s.apelido}</code>. A IA (ou você, no editor) muda os arquivos lá; a versão em uso não é tocada.
        </p>
      )}
      {ativa && (
        <>
          <p className="small">
            {s.arquivos.length === 0
              ? 'Nenhuma mudança ainda.'
              : `${s.arquivos.length} arquivo(s) mudado(s): ${s.arquivos.map((a) => `${a.caminho} (+${a.adicionadas} −${a.removidas})`).join(', ')}`}
          </p>
          <p className={s.testes?.passou && s.testes_validos ? 'ok-text small' : s.testes && !s.testes.passou ? 'err-text small' : 'muted small'}>
            {s.testes_rodando
              ? 'Rodando os testes…'
              : !s.testes
                ? 'Testes ainda não rodaram.'
                : s.testes.passou && s.testes_validos
                  ? `Testes passaram (${s.testes.resumo || 'ok'}) em ${s.testes.duracao_s} s, no estado atual.`
                  : s.testes.passou
                    ? 'Os testes passaram, mas a cópia mudou depois. Rode de novo.'
                    : `Testes falharam: ${s.testes.resumo || 'veja a saída'}.`}
          </p>
          {s.testes && !s.testes.passou && (
            <details open>
              <summary className="small">Saída dos testes</summary>
              <pre className="ficha-instr">{s.testes.saida}</pre>
            </details>
          )}
          {diff !== null && alertas.length > 0 && (
            <div className="com-alerta small" role="alert">
              <strong>Confira antes de rodar os testes (eles executam este código no seu PC):</strong>
              <ul>{alertas.map((a) => <li key={a}>{a}</li>)}</ul>
            </div>
          )}
          {diff !== null && <pre className="ficha-instr diff-pre">{diff || '(sem diferenças)'}</pre>}
        </>
      )}
      {s.status === 'aplicada' && <p className="muted small">Aplicada. Se a versão nova não agradar, dá para reverter para o commit de antes.</p>}
      {s.erro && <p className="err-text small">{s.erro}</p>}
      {erro && <p className="err-text small">{erro}</p>}
      {info && <p className="ok-text small">{info}</p>}
      <div className="pending-actions">
        {ativa && (
          <>
            <button type="button" className="btn ghost small" disabled={busy} onClick={() => void rodar(async () => {
              const d = await api.autoedicaoDiff(s.id);
              setDiff(d.diff);
              setAlertas(d.alertas || []);
            })}>
              Ver mudanças
            </button>
            <div className="spacer" />
            <button type="button" className="btn ghost small" disabled={busy || s.testes_rodando} onClick={() => window.confirm('Descartar a cópia e tudo o que foi mudado nela?') && void rodar(() => api.autoedicaoDescartar(s.id))}>
              Descartar
            </button>
            <button
              type="button"
              className="btn small"
              disabled={busy || s.testes_rodando || s.arquivos.length === 0 || !s.diff_visto}
              title={s.diff_visto ? '' : 'Veja as mudanças primeiro: os testes executam o código da cópia no seu PC'}
              onClick={() => void rodar(() => api.autoedicaoTestar(s.id))}
            >
              Rodar testes
            </button>
            <button
              type="button"
              className="btn primary small"
              disabled={busy || !podeAplicar}
              title={podeAplicar ? '' : 'Precisa de mudanças e de testes passando no estado atual'}
              onClick={() => window.confirm('Aplicar a mudança na versão em uso e reiniciar o Pegasus?') && void rodar(async () => {
                const r = await api.autoedicaoAplicar(s.id);
                setInfo(r.mensagem);
              })}
            >
              Aplicar e reiniciar
            </button>
          </>
        )}
        {s.status === 'aplicada' && (
          <button type="button" className="btn ghost small" disabled={busy} onClick={() => window.confirm('Voltar a versão em uso para o commit de antes e reiniciar?') && void rodar(async () => {
            const r = await api.autoedicaoReverter(s.id);
            setInfo(r.mensagem);
          })}>
            Reverter
          </button>
        )}
      </div>
    </article>
  );
}

/** Mudanças no código do próprio Pegasus, sempre numa cópia de trabalho: testar, aplicar e reiniciar. */
export function AutoedicaoView() {
  const [sessoes, setSessoes] = useState<Autoedicao[] | null>(null);
  const [titulo, setTitulo] = useState('');
  const [erro, setErro] = useState('');
  const [busy, setBusy] = useState(false);

  const carregar = useCallback(() => {
    api
      .autoedicoes()
      .then((d) => {
        setSessoes(d);
        setErro('');
      })
      .catch((e: Error) => setErro(e.message));
  }, []);
  useEffect(() => {
    carregar();
  }, [carregar]);
  // Enquanto os testes rodam, consulta de tempos em tempos.
  const rodando = !!sessoes?.some((s) => s.testes_rodando);
  useEffect(() => {
    if (!rodando) return;
    const t = setInterval(carregar, 3000);
    return () => clearInterval(t);
  }, [rodando, carregar]);

  const iniciar = async () => {
    setBusy(true);
    try {
      await api.autoedicaoIniciar(titulo.trim());
      setTitulo('');
      carregar();
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="doc agentes">
      <div className="doc-head">
        <div className="doc-titles">
          <h2>Autoedição</h2>
          <span className="doc-path">O Pegasus nunca edita o código em uso: muda uma cópia, roda os testes e só então aplica.</span>
        </div>
      </div>
      {erro && <div className="error" role="alert">{erro}</div>}
      <section className="card">
        <h3>Nova mudança</h3>
        <p className="muted small">
          Cria uma cópia de trabalho do código. Depois, peça a mudança no chat (a IA edita a cópia, com a sua aprovação em cada gravação) ou edite
          você mesmo na tela Terminal e editor.
        </p>
        <div className="field-row">
          <label htmlFor="ae-titulo">Título</label>
          <input id="ae-titulo" value={titulo} onChange={(e) => setTitulo(e.target.value)} placeholder="ex.: mostrar o custo no topo" />
          <button type="button" className="btn primary" disabled={busy || !titulo.trim()} onClick={() => void iniciar()}>
            Criar cópia
          </button>
        </div>
      </section>
      <section className="card">
        <h3>Mudanças</h3>
        {sessoes && sessoes.length === 0 && <p className="muted small">Nenhuma ainda.</p>}
        <div className="fichas">{sessoes?.map((s) => <Sessao key={s.id} s={s} onChange={carregar} />)}</div>
      </section>
    </div>
  );
}
