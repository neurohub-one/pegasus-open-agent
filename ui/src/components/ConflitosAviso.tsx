import { useState } from 'react';
import { type ConflitoCofre, detalheConflito, nomeNota, resumoConflitos } from '../conflitos';

interface Props {
  conflitos: ConflitoCofre[];
  /** Abre a nota editada à mão e, ao lado, a cópia com a versão do Pegasus. */
  onAbrirAsDuas: (c: ConflitoCofre) => void;
  /** Tira o aviso da lista (as duas notas ficam como estão). */
  onDispensar: (c: ConflitoCofre) => Promise<void>;
}

/** Fase 3: aviso discreto quando uma nota gerada pelo Pegasus foi editada no Obsidian. */
export function ConflitosAviso({ conflitos, onAbrirAsDuas, onDispensar }: Props) {
  const [aberto, setAberto] = useState(false);
  const [ocupado, setOcupado] = useState('');
  if (!conflitos.length) return null;
  return (
    <div className="conflitos-bar" role="status">
      <div className="conflitos-linha">
        <span>{resumoConflitos(conflitos)}</span>
        <button type="button" className="btn" aria-expanded={aberto} onClick={() => setAberto((a) => !a)}>
          {aberto ? 'Esconder' : 'Ver'}
        </button>
      </div>
      {aberto && (
        <ul className="conflitos-lista">
          {conflitos.map((c) => (
            <li key={c.original}>
              <div>
                <strong>{nomeNota(c.original)}</strong>
                <span className="muted"> · cópia: {nomeNota(c.copia)}</span>
                {detalheConflito(c) && <span className="muted"> · {detalheConflito(c)}</span>}
              </div>
              <div className="conflitos-acoes">
                <button type="button" className="btn" onClick={() => onAbrirAsDuas(c)}>
                  Abrir as duas
                </button>
                <button
                  type="button"
                  className="btn"
                  disabled={ocupado === c.original}
                  title="Tira o aviso; as duas notas ficam como estão"
                  onClick={() => {
                    setOcupado(c.original);
                    void onDispensar(c).finally(() => setOcupado(''));
                  }}
                >
                  Dispensar
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
