import { useEffect, useState } from 'react';
import { api, type PendentesStatus } from '../api';
import { resumoPendentes } from '../pendentes';

/** Fase 8: pasta de pendentes. O celular salva ideias e áudios ali; o Pegasus vira tudo nota no 01-Inbox. */
export function PendentesConfig() {
  const [s, setS] = useState<PendentesStatus | null>(null);
  const [pasta, setPasta] = useState('');
  const [erro, setErro] = useState('');
  const [aviso, setAviso] = useState('');
  const [busy, setBusy] = useState(false);

  const load = () =>
    api
      .pendentes()
      .then((d) => {
        setS(d);
        setPasta(d.pasta);
      })
      .catch((e: Error) => setErro(e.message));
  useEffect(() => {
    void load();
  }, []);

  const salvar = async () => {
    setErro('');
    setAviso('');
    setBusy(true);
    try {
      await api.salvarPendentes(pasta.trim());
      await load();
      setAviso(pasta.trim() ? 'Pasta salva.' : 'Pasta de pendentes desligada.');
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const processar = async () => {
    setErro('');
    setAviso('');
    setBusy(true);
    try {
      const out = await api.processarPendentes();
      setS(out.status);
      setAviso(resumoPendentes(out));
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="card">
      <h3>Pasta de pendentes</h3>
      <p className="muted">
        Uma pasta do OneDrive onde o celular salva ideias (.md ou .txt) e áudios. Quando o Pegasus abre, e depois a cada{' '}
        {s?.intervalo_min ?? 10} minutos, cada arquivo vira uma nota no 01-Inbox e o original vai para a subpasta
        processados. Nada é apagado. Vazio = desligado.
      </p>
      {erro && <div className="error" role="alert">{erro}</div>}
      {aviso && <p className="muted" role="status">{aviso}</p>}
      <div className="field-row">
        <label htmlFor="pendentes-pasta">Pasta</label>
        <input
          id="pendentes-pasta"
          spellCheck={false}
          placeholder={'C:\\Users\\SEU_USUARIO\\OneDrive\\Pegasus-Pendentes'}
          value={pasta}
          onChange={(e) => setPasta(e.target.value)}
        />
      </div>
      <div className="field-row">
        <button type="button" disabled={busy || pasta.trim() === (s?.pasta ?? '')} onClick={() => void salvar()}>
          Salvar pasta
        </button>
        <button type="button" disabled={busy || !s?.ativo} onClick={() => void processar()}>
          Processar agora
        </button>
      </div>
      {s?.ativo && !s.pasta_existe && <p className="err-text">Não achei essa pasta. Confira o caminho ou se o OneDrive está ligado.</p>}
      {s?.ativo && s.pasta_existe && (
        <p className="muted">
          {s.na_fila === 0 ? 'Nada na fila.' : `${s.na_fila} arquivo(s) na fila.`}
          {!s.transcreve_audio && ' Áudios esperam até você colar a chave Groq.'}
          {s.ultima_rodada && ` Última leitura: ${new Date(s.ultima_rodada).toLocaleString('pt-BR')}.`}
        </p>
      )}
      {s && s.recentes.length > 0 && (
        <ul className="muted">
          {s.recentes.map((r, i) => (
            <li key={`${r.arquivo}-${r.em}-${i}`}>
              {r.ok ? '✓' : '✗'} {r.arquivo}
              {r.ok ? (r.nota ? ` → ${r.nota}` : '') : ` (${r.erro ?? 'erro'})`}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
