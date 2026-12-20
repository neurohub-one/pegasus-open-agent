import { useEffect, useState } from 'react';
import { ScrollText } from 'lucide-react';
import { api, type RegistroMaos } from '../api';
import { linhaRegistro } from '../maosRegistro';

/** O que as mãos no computador fizeram: pedidos, aprovações, comandos e resultados (sem o conteúdo dos arquivos). */
export function RegistroMaosView() {
  const [itens, setItens] = useState<RegistroMaos[] | null>(null);
  const [erro, setErro] = useState('');
  const load = () => api.maosRegistro(60).then(setItens).catch((e: Error) => setErro(e.message));
  useEffect(() => {
    void load();
  }, []);
  return (
    <details className="registro-maos">
      <summary>
        <ScrollText size={14} aria-hidden /> Registro do que foi feito
      </summary>
      {erro && <div className="err-text small">{erro}</div>}
      <button type="button" className="btn ghost small" onClick={() => void load()}>Atualizar</button>
      {itens && itens.length === 0 && <p className="muted small">Nada registrado ainda.</p>}
      <ul>
        {(itens || []).map((r, i) => {
          const l = linhaRegistro(r);
          return (
            <li key={`${r.ts}-${i}`} className={l.ruim ? 'err-text small' : 'small'}>
              <span className="muted">{l.quando}</span> · <strong>{l.oque}</strong>
              {l.onde && <> · <code>{l.onde}</code></>}
            </li>
          );
        })}
      </ul>
    </details>
  );
}
