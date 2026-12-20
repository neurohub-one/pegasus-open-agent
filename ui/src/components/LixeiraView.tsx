import { useEffect, useState } from 'react';
import { api, type ChatNaLixeira, type NotaNaLixeira } from '../api';
import { resumoGuardada, someEm } from '../lixeira';

/** Conversas e notas apagadas: ficam aqui por 30 dias, podem voltar ou sumir de vez. */
export function LixeiraView({ onRestaurada }: { onRestaurada: (id: string) => void }) {
  const [chats, setChats] = useState<ChatNaLixeira[] | null>(null);
  const [dias, setDias] = useState(30);
  const [erro, setErro] = useState('');
  const [info, setInfo] = useState('');
  const [busy, setBusy] = useState<string | null>(null);
  const [confirmar, setConfirmar] = useState<string | null>(null);
  const [notas, setNotas] = useState<NotaNaLixeira[] | null>(null);

  const load = () => {
    api.lixeira().then((d) => { setChats(d.chats); setDias(d.dias); }).catch((e: Error) => setErro(e.message));
    api.lixeiraNotas().then((d) => setNotas(d.notas)).catch(() => setNotas([]));
  };
  useEffect(load, []);

  const acao = async (id: string, fn: () => Promise<string | void>) => {
    setBusy(id);
    setErro('');
    setInfo('');
    try {
      const msg = await fn();
      if (msg) setInfo(msg);
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setBusy(null);
      setConfirmar(null);
      load();
    }
  };

  return (
    <div className="doc lixeira">
      <div className="doc-head">
        <div className="doc-titles">
          <h2>Lixeira</h2>
          <span className="doc-path">Conversas e notas apagadas ficam aqui por {dias} dias e depois somem de vez.</span>
        </div>
      </div>
      {erro && <div className="error" role="alert">{erro}</div>}
      {info && <div className="info" role="status">{info}</div>}
      <h3>Conversas</h3>
      {chats === null ? (
        <p className="muted">Carregando…</p>
      ) : chats.length === 0 ? (
        <p className="muted">A lixeira está vazia.</p>
      ) : (
        <ul className="lixeira-lista">
          {chats.map((c) => (
            <li key={c.id} className="card">
              <div>
                <strong>{c.title}</strong>
                <span className="muted small"> · {c.mensagens} mensagem(ns) · {someEm(c.apaga_em)}</span>
              </div>
              <div className="doc-actions">
                <button
                  type="button"
                  className="btn small"
                  disabled={busy === c.id}
                  onClick={() => void acao(c.id, async () => { await api.restaurarChat(c.id); onRestaurada(c.id); })}
                >
                  Restaurar
                </button>
                <button
                  type="button"
                  className="btn small ghost"
                  disabled={busy === c.id}
                  onClick={() =>
                    void acao(c.id, async () => {
                      const r = await api.guardarChat(c.id);
                      return [resumoGuardada(r), ...r.avisos].join(' ');
                    })
                  }
                  title="Grava resumo, ideias, decisões e a conversa numa nota em 07-Conversas/pegasus"
                >
                  {busy === c.id ? 'Guardando…' : 'Guardar no Vault'}
                </button>
                {confirmar === c.id ? (
                  <button
                    type="button"
                    className="btn small danger"
                    disabled={busy === c.id}
                    onClick={() => void acao(c.id, async () => { await api.apagarDeVez(c.id); return 'Conversa apagada de vez.'; })}
                  >
                    Confirmar: apagar de vez
                  </button>
                ) : (
                  <button type="button" className="btn small ghost" onClick={() => setConfirmar(c.id)}>
                    Apagar de vez
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
      <h3>Notas do Vault</h3>
      {notas === null ? (
        <p className="muted">Carregando…</p>
      ) : notas.length === 0 ? (
        <p className="muted">Nenhuma nota na lixeira.</p>
      ) : (
        <ul className="lixeira-lista">
          {notas.map((n) => (
            <li key={n.id} className="card">
              <div>
                <strong>{n.title}</strong>
                <span className="muted small"> · {n.path} · {someEm(n.apaga_em)}</span>
              </div>
              <div className="doc-actions">
                <button
                  type="button"
                  className="btn small"
                  disabled={busy === n.id}
                  onClick={() => void acao(n.id, async () => `Nota restaurada em ${await api.restaurarNota(n.id)}.`)}
                >
                  Restaurar
                </button>
                {confirmar === n.id ? (
                  <button
                    type="button"
                    className="btn small danger"
                    disabled={busy === n.id}
                    onClick={() => void acao(n.id, async () => { await api.apagarNotaDeVez(n.id); return 'Nota apagada de vez.'; })}
                  >
                    Confirmar: apagar de vez
                  </button>
                ) : (
                  <button type="button" className="btn small ghost" onClick={() => setConfirmar(n.id)}>
                    Apagar de vez
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
