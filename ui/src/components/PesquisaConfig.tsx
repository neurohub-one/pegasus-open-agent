import { useEffect, useState } from 'react';
import { Globe } from 'lucide-react';
import { api, type PesquisaEstado } from '../api';
import { Toggle } from './Toggle';

/** Pesquisa na web: mostra qual fonte está valendo (SearXNG ou a busca reserva) e o que falta. */
export function PesquisaConfig() {
  const [s, setS] = useState<PesquisaEstado | null>(null);
  const [erro, setErro] = useState('');

  const load = () => api.pesquisa().then(setS).catch((e: Error) => setErro(e.message));
  useEffect(() => {
    void load();
  }, []);

  const salvar = async (campos: { pesquisa?: string; pesquisa_reserva?: string }) => {
    setErro('');
    try {
      await api.salvarPesquisa(campos);
      await load();
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  return (
    <section className="card">
      <h3><Globe size={16} aria-hidden /> Pesquisa na web</h3>
      {erro && <div className="error" role="alert">{erro}</div>}
      {s && (
        <>
          <div className={s.ativa ? 'info' : 'error'} role="status">
            {s.ativa
              ? s.fonte === 'searxng'
                ? 'Funcionando pelo SearXNG deste PC.'
                : 'Funcionando pela busca reserva (sem Docker). Com o SearXNG ligado fica mais estável.'
              : `Desligada: ${s.motivo}`}
          </div>
          <div className="field-row">
            <label htmlFor="pesquisa-ativa">Pesquisar na web quando a pergunta pedir</label>
            <Toggle id="pesquisa-ativa" checked={s.pesquisa !== 'desligado'} onChange={(v) => void salvar({ pesquisa: v ? 'auto' : 'desligado' })} />
          </div>
          <div className="field-row">
            <label htmlFor="pesquisa-reserva">Busca reserva sem Docker (quando o SearXNG não estiver rodando)</label>
            <Toggle
              id="pesquisa-reserva"
              checked={s.pesquisa_reserva !== 'desligado'}
              onChange={(v) => void salvar({ pesquisa_reserva: v ? 'ddgs' : 'desligado' })}
            />
          </div>
          <p className="muted small">Como ligar o SearXNG: docs/PESQUISA.md.</p>
        </>
      )}
    </section>
  );
}
