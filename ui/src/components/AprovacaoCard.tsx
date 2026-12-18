import { useEffect, useMemo, useState } from 'react';
import { api, type Aprovacao } from '../api';
import { collapse, diffLines } from '../diff';
import { ESTADO_FINAL, STATUS_LABEL, TIPO_LABEL, resumoResultado, type AcaoAprovacao } from '../maos';

interface Props {
  acao: AcaoAprovacao;
  /** Avisa quem desenha a mensagem quando o pedido muda de estado (para o botão Continuar). */
  onChange?: (a: Aprovacao) => void;
  onFileChanged?: () => void;
}

function Diff({ antigo, novo }: { antigo: string; novo: string }) {
  const lines = useMemo(() => diffLines(antigo, novo), [antigo, novo]);
  const rows = useMemo(() => collapse(lines), [lines]);
  return (
    <div className="diff" role="region" aria-label="Diferenças">
      {rows.map((r, i) =>
        r.op === 'skip' ? (
          <div key={i} className="diff-line skip">
            … {r.count} linha{r.count > 1 ? 's' : ''} sem alteração
          </div>
        ) : (
          <div key={i} className={'diff-line ' + (r.op === '+' ? 'add' : r.op === '-' ? 'del' : 'ctx')}>
            <span className="diff-op">{r.op}</span>
            <span>{r.text || ' '}</span>
          </div>
        ),
      )}
    </div>
  );
}

export function AprovacaoCard({ acao, onChange, onFileChanged }: Props) {
  const [a, setA] = useState<Aprovacao | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const update = (x: Aprovacao) => {
    setA(x);
    onChange?.(x);
  };

  useEffect(() => {
    let vivo = true;
    api
      .aprovacao(acao.id)
      .then((x) => vivo && update(x))
      .catch((e: Error) => vivo && setError(e.message));
    return () => {
      vivo = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [acao.id]);

  const decide = async (aprovar: boolean) => {
    setBusy(true);
    setError('');
    try {
      const x = aprovar ? await api.aprovar(acao.id) : await api.recusar(acao.id);
      update(x);
      if (aprovar && x.tipo !== 'rodar_comando') onFileChanged?.();
    } catch (e) {
      setError((e as Error).message);
      api.aprovacao(acao.id).then(update).catch(() => undefined);
    } finally {
      setBusy(false);
    }
  };

  const p = a?.payload || {};
  const final = a ? ESTADO_FINAL.includes(a.status) : false;
  return (
    <div className={'pending aprovacao' + (final ? ` settled ${a!.status}` : '')} data-tipo={acao.tipo}>
      <div className="pending-head">
        <div className="pending-title">
          <span className="pending-kicker">{TIPO_LABEL[acao.tipo] || 'Pedido'}</span>
          <span className="aprov-resumo">{a?.resumo || acao.resumo}</span>
          {a?.motivo && <span className="muted small">Motivo: {a.motivo}</span>}
        </div>
        {a && <span className={'aprov-status st-' + a.status}>{STATUS_LABEL[a.status]}</span>}
      </div>
      {!a && !error && <span className="muted small">Carregando o pedido…</span>}
      {a && (a.tipo === 'escrever_arquivo' || a.tipo === 'editar_arquivo') && a.status !== 'recusado' && (
        <>
          {!p.existia && <span className="muted small">Arquivo novo: {p.caminho}</span>}
          <Diff antigo={p.conteudo_antigo || ''} novo={p.conteudo_novo || ''} />
        </>
      )}
      {a && a.tipo === 'mover_arquivo' && (
        <div className="aprov-mover">
          <code>{p.origem}</code> → <code>{p.destino}</code>
        </div>
      )}
      {a && a.tipo === 'rodar_comando' && (
        <>
          <div className="muted small">
            {p.shell || 'Terminal'} em <code>{p.pasta}</code> · até {p.tempo_limite ?? '?'} s
          </div>
          <pre className="aprov-cmd">{p.comando}</pre>
          {a.resultado?.saida !== undefined && (
            <details className="aprov-saida" open={a.status === 'falhou'}>
              <summary>Saída do comando</summary>
              <pre>{a.resultado.saida || '(sem saída)'}</pre>
            </details>
          )}
        </>
      )}
      {error && <div className="err-text">{error}</div>}
      <div className="pending-actions">
        {a && a.status === 'pendente' ? (
          <>
            <span className="muted small">Nada roda sem o seu ok.</span>
            <div className="spacer" />
            <button type="button" className="btn ghost" onClick={() => void decide(false)} disabled={busy}>
              Recusar
            </button>
            <button type="button" className="btn primary" onClick={() => void decide(true)} disabled={busy}>
              {busy ? 'Rodando…' : a.tipo === 'rodar_comando' ? 'Aprovar e rodar' : 'Aprovar e gravar'}
            </button>
          </>
        ) : (
          a && <span className={a.status === 'falhou' ? 'err-text' : 'muted'}>{resumoResultado(a)}</span>
        )}
      </div>
    </div>
  );
}
