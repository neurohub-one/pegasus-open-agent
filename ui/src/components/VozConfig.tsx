import { useEffect, useState } from 'react';
import { api, type VozStatus } from '../api';
import { esquecerVozLocal } from '../speech';
import { progressoDownload } from '../vozlocal';
import { MinhaVoz } from './MinhaVoz';

/** Fase 8: voz natural local (Kokoro). O modelo só é baixado quando a pessoa pede. */
export function VozConfig() {
  const [s, setS] = useState<VozStatus | null>(null);
  const [erro, setErro] = useState('');

  const load = () => api.voz().then(setS).catch((e: Error) => setErro(e.message));
  useEffect(() => {
    void load();
  }, []);
  useEffect(() => {
    if (!s?.download.rodando) return;
    const t = window.setInterval(() => void load(), 1500);
    return () => window.clearInterval(t);
  }, [s?.download.rodando]);

  const salvar = async (campos: { voz_motor?: string; voz_kokoro?: string; voz_velocidade?: string }) => {
    setErro('');
    try {
      await api.salvarVoz(campos);
      esquecerVozLocal();
      await load();
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  if (!s) return <section className="card"><h3>Voz</h3>{erro ? <div className="error">{erro}</div> : <p className="muted">Carregando…</p>}</section>;
  const d = s.download;
  return (
    <section className="card">
      <h3>Voz</h3>
      <p className="muted">
        {s.motor === 'propria'
          ? 'As respostas são lidas com a sua voz, gerada aqui no computador.'
          : s.motor === 'kokoro'
            ? 'As respostas são lidas com a voz Kokoro, gerada aqui no computador.'
            : 'As respostas são lidas com a voz do navegador.'}
      </p>
      {erro && <div className="error" role="alert">{erro}</div>}
      <div className="field-row">
        <label htmlFor="voz-motor">Voz para ler as respostas</label>
        <select id="voz-motor" value={s.configurado} onChange={(e) => void salvar({ voz_motor: e.target.value })}>
          <option value="auto">Automático (Kokoro quando estiver baixado)</option>
          <option value="kokoro">Kokoro</option>
          <option value="navegador">Voz do navegador</option>
          <option value="propria">Minha voz (XTTS, precisa do servidor da voz)</option>
        </select>
      </div>
      <div className="field-row">
        <label htmlFor="voz-kokoro">Voz do Kokoro</label>
        <select id="voz-kokoro" value={s.voz} onChange={(e) => void salvar({ voz_kokoro: e.target.value })}>
          {s.vozes.map((v) => <option key={v.id} value={v.id}>{v.nome}</option>)}
        </select>
      </div>
      <div className="field-row">
        <label htmlFor="voz-velocidade">Velocidade</label>
        <select id="voz-velocidade" value={String(s.velocidade)} onChange={(e) => void salvar({ voz_velocidade: e.target.value })}>
          {['0.8', '0.9', '1', '1.1', '1.2', '1.4'].map((v) => <option key={v} value={v}>{v.replace('.', ',')}x</option>)}
        </select>
      </div>
      {!s.instalado ? (
        <p className="muted">O pacote da voz ainda não está instalado. Rode <code>uv sync</code> na pasta do Pegasus e reinicie.</p>
      ) : !s.modelo_baixado ? (
        <div className="field-row">
          <button type="button" className="btn small" disabled={d.rodando} onClick={() => void api.baixarVoz().then(load).catch((e: Error) => setErro(e.message))}>
            {d.rodando ? `Baixando… ${progressoDownload(d)}` : `Baixar a voz Kokoro (${s.tamanho_mb} MB)`}
          </button>
          {d.erro && <span className="error">{d.erro}</span>}
        </div>
      ) : (
        <p className="muted small">Modelo do Kokoro baixado e conferido.</p>
      )}
      <MinhaVoz onMudou={() => { esquecerVozLocal(); void load(); }} />
    </section>
  );
}
