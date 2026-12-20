import { useState } from 'react';
import { FolderPlus } from 'lucide-react';
import { api } from '../api';

/** Cola o caminho de uma pasta (Explorer › Copiar como caminho, ou file:///) e libera para as mãos e o terminal. */
export function LiberarPasta(p: { onLiberada: (nome: string) => Promise<void> | void; rotulo?: string }) {
  const [caminho, setCaminho] = useState('');
  const [erro, setErro] = useState('');
  const [busy, setBusy] = useState(false);

  const liberar = async () => {
    setErro('');
    setBusy(true);
    try {
      const r = await api.liberarPasta(caminho);
      setCaminho('');
      await p.onLiberada(r.nome);
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="liberar-pasta">
      <label htmlFor="liberar-pasta-caminho" className="small">{p.rotulo || 'Liberar outra pasta'}</label>
      <div className="liberar-pasta-linha">
        <input
          id="liberar-pasta-caminho"
          spellCheck={false}
          placeholder={'Cole o caminho: C:\\Projetos\\meu-app'}
          value={caminho}
          onChange={(e) => setCaminho(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && caminho.trim()) void liberar();
          }}
        />
        <button type="button" className="btn small" disabled={busy || !caminho.trim()} onClick={() => void liberar()}>
          <FolderPlus size={14} aria-hidden /> Liberar
        </button>
      </div>
      <p className="muted small">No Explorer: botão direito na pasta › Copiar como caminho. Ler fica livre; escrever e rodar comando pedem aprovação.</p>
      {erro && <div className="err-text small">{erro}</div>}
    </div>
  );
}
