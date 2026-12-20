import { useEffect, useState } from 'react';
import { api, type TerminalAberto } from '../api';

/** Fase 6: terminais de conversa e de projeto vivos no Pegasus (inclusive sem janela aberta). */
export function TerminaisAbertos() {
  const [lista, setLista] = useState<TerminalAberto[]>([]);
  const [erro, setErro] = useState('');
  const carregar = () =>
    api
      .terminais()
      .then((l) => {
        setLista(l);
        setErro('');
      })
      .catch((e: Error) => setErro(e.message));
  useEffect(() => {
    void carregar();
    const t = window.setInterval(() => void carregar(), 10000);
    return () => window.clearInterval(t);
  }, []);
  if (!lista.length && !erro) return null;
  return (
    <details className="terminais-abertos">
      <summary className="small">Terminais abertos ({lista.length})</summary>
      {erro && <div className="err-text small">{erro}</div>}
      <ul>
        {lista.map((t) => (
          <li key={t.chave} className="small">
            <code>{t.chave.startsWith('chat:') ? 'conversa' : 'projeto'}</code> em <code>{t.pasta}</code> · desde{' '}
            {new Date(t.desde).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })} ·{' '}
            {t.janelas ? `${t.janelas} janela(s)` : 'sem janela (fecha sozinho após o tempo de ociosidade)'}{' '}
            <button type="button" className="link small" onClick={() => void api.encerrarTerminal(t.chave).then(carregar)}>
              Encerrar
            </button>
          </li>
        ))}
      </ul>
    </details>
  );
}
