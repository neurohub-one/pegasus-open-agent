import { useEffect, useState } from 'react';
import { api, type ItemPasta } from '../api';
import { Folder } from 'lucide-react';
import { LiberarPasta } from './LiberarPasta';

/** Escolhe uma pasta dentro das pastas permitidas, pela mesma listagem do editor (sem campo de texto livre). */
export function PastaPicker(p: {
  atual: string;
  herdada?: string;
  onEscolher: (pasta: string) => Promise<void> | void;
  rotulo?: string;
  /** Muda de valor para abrir a escolha por fora (menu "+" da conversa). */
  abrirSinal?: number;
  /** Fase 4: a pessoa fechou sem escolher (o card de intenção desiste de seguir com a mensagem). */
  onFechar?: () => void;
}) {
  const [aberto, setAberto] = useState(false);
  const [local, setLocal] = useState('');
  const [itens, setItens] = useState<ItemPasta[]>([]);
  const [raizes, setRaizes] = useState<string[]>([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!aberto) return;
    setError('');
    api
      .maosPasta(local || undefined)
      .then((d) => {
        if (local) setItens(d.itens.filter((i) => i.tipo === 'pasta'));
        else setRaizes(d.itens.filter((i) => i.tipo === 'pasta').map((i) => i.nome));
      })
      .catch((e: Error) => setError(e.message));
  }, [aberto, local]);

  const escolher = async (pasta: string) => {
    setBusy(true);
    setError('');
    try {
      await p.onEscolher(pasta);
      setAberto(false);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    if (!p.abrirSinal) return;
    setLocal(p.atual || '');
    setAberto(true);
  }, [p.abrirSinal]);

  const subir = () => setLocal(local.includes('/') ? local.slice(0, local.lastIndexOf('/')) : '');
  const lista = local ? itens.map((i) => `${local}/${i.nome}`) : raizes;

  return (
    <span className="pasta-picker">
      <button
        type="button"
        className={'chip-btn' + (p.atual || p.herdada ? ' on' : '')}
        onClick={() => {
          setLocal(p.atual || '');
          if (aberto) p.onFechar?.();
          setAberto((x) => !x);
        }}
        title="Pasta da conversa: o terminal abre nela e a IA e o OpenCode trabalham dentro dela"
      >
        <Folder size={14} aria-hidden />
        <span>{p.atual ? p.atual.split('/').pop() : p.herdada ? `${p.herdada.split('/').pop()} (do projeto)` : p.rotulo || 'Vincular pasta'}</span>
      </button>
      {aberto && (
        <div className="pasta-pop" role="dialog" aria-label="Escolher pasta">
          <div className="pasta-pop-head small">
            {local ? (
              <button type="button" className="link small" onClick={subir}>
                ↑ subir
              </button>
            ) : (
              <span className="muted">Pastas permitidas</span>
            )}
            <code>{local || ''}</code>
          </div>
          <ul>
            {lista.map((x) => (
              <li key={x}>
                <button type="button" className="link" onClick={() => setLocal(x)}>
                  ▸ {x.split('/').pop()}
                </button>
              </li>
            ))}
            {lista.length === 0 && (
              <li className="muted small">{local ? 'Nenhuma subpasta.' : 'Nenhuma pasta liberada ainda. Cole o caminho abaixo para liberar e usar aqui.'}</li>
            )}
          </ul>
          {error && <div className="err-text small">{error}</div>}
          {!local && <LiberarPasta rotulo="Liberar outra pasta e usar aqui" onLiberada={(nome) => escolher(nome)} />}
          <div className="doc-actions">
            {local && (
              <button type="button" className="btn small" disabled={busy} onClick={() => void escolher(local)}>
                Usar esta pasta
              </button>
            )}
            {p.atual && (
              <button type="button" className="btn ghost small" disabled={busy} onClick={() => void escolher('')}>
                Desvincular
              </button>
            )}
            <button
              type="button"
              className="link small"
              onClick={() => {
                setAberto(false);
                p.onFechar?.();
              }}
            >
              Fechar
            </button>
          </div>
        </div>
      )}
    </span>
  );
}
