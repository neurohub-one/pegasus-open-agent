import { useEffect, useState } from 'react';
import { api, type Lembrete } from '../api';

const CONFERIR_MS = 30 * 60 * 1000;

/** Fase 7: lembretes que a pessoa aprovou e que venceram. "Feito" empurra para a próxima semana. */
export function LembretesAviso({ onAbrirEspelho }: { onAbrirEspelho: () => void }) {
  const [vencidos, setVencidos] = useState<Lembrete[]>([]);
  const load = () => {
    api.evolucao().then((e) => setVencidos(e.vencidos)).catch(() => setVencidos([]));
  };
  useEffect(() => {
    load();
    const t = window.setInterval(load, CONFERIR_MS);
    return () => window.clearInterval(t);
  }, []);
  if (!vencidos.length) return null;
  return (
    <div className="lembretes-aviso" role="status">
      {vencidos.map((l) => (
        <div key={l.id} className="lembrete">
          <span>{l.texto}</span>
          <button type="button" className="btn small" onClick={() => void api.lembreteFeito(l.id).then(load)}>
            Feito
          </button>
          <button type="button" className="btn small ghost" onClick={onAbrirEspelho}>
            Ver no Espelho
          </button>
        </div>
      ))}
    </div>
  );
}
