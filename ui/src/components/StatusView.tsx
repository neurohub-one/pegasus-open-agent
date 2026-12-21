import { useEffect, useState } from 'react';
import { Activity, CheckCircle2, CircleDashed, CircleAlert, XCircle } from 'lucide-react';
import { api, type Diagnostico, type DiagnosticoItem } from '../api';

const ROTULO: Record<DiagnosticoItem['estado'], string> = { ok: 'Funciona', falta: 'Falta configurar', desligado: 'Desligado', quebrado: 'Com problema' };
const ICONE = { ok: CheckCircle2, falta: CircleAlert, desligado: CircleDashed, quebrado: XCircle };

/** Status do Pegasus: cada peça com o que funciona, o que falta e como resolver. Não gasta crédito. */
export function StatusView({ onConfiguracoes }: { onConfiguracoes: () => void }) {
  const [d, setD] = useState<Diagnostico | null>(null);
  const [erro, setErro] = useState('');
  const load = () => {
    setErro('');
    api.diagnostico().then(setD).catch((e: Error) => setErro(e.message));
  };
  useEffect(load, []);

  const grupos = d ? [...new Set(d.itens.map((i) => i.grupo))] : [];
  return (
    <div className="doc status-pegasus">
      <div className="doc-head">
        <div className="doc-titles">
          <h2><Activity size={18} aria-hidden /> Status do Pegasus</h2>
          <span className="muted">O que funciona, o que falta e como resolver. Nada aqui gasta crédito; para testar uma chave de verdade, use "Testar" em Configurações.</span>
        </div>
        <div className="doc-actions">
          <button type="button" className="btn ghost" onClick={load}>Atualizar</button>
          <button type="button" className="btn" onClick={onConfiguracoes}>Configurações</button>
        </div>
      </div>
      {erro && <div className="error" role="alert">{erro}</div>}
      {d && (
        <p className="muted">
          {d.resumo.ok} funcionando · {d.resumo.falta} faltando configurar · {d.resumo.quebrado} com problema · {d.resumo.desligado} desligado(s)
        </p>
      )}
      {grupos.map((g) => (
        <section key={g} className="card">
          <h3>{g}</h3>
          {d!.itens.filter((i) => i.grupo === g).map((i) => {
            const Icone = ICONE[i.estado];
            return (
              <div key={i.id} className={`status-item status-${i.estado}`}>
                <div className="status-linha">
                  <Icone size={16} aria-hidden />
                  <strong>{i.nome}</strong>
                  <span className="status-rotulo">{ROTULO[i.estado]}</span>
                </div>
                <p className="muted">{i.detalhe}</p>
                {i.como && <p>{i.como}</p>}
                {i.configuracao.length > 0 && i.estado !== 'ok' && (
                  <p className="muted small">Configuração: {i.configuracao.map((c) => <code key={c}>{c}</code>).reduce<React.ReactNode[]>((a, c, n) => (n ? [...a, ' ', c] : [c]), [])}</p>
                )}
              </div>
            );
          })}
        </section>
      ))}
    </div>
  );
}
