import { useEffect, useState } from 'react';
import { api, type Diario, type Energia, type Evolucao } from '../api';
import { barras, ENERGIA_ROTULO, leituraFrente, passos, quando, valorFrente } from '../espelho';
import { Md } from './Md';

const PERIODOS = [7, 30, 90];

/** Fase 7: diário de sinais do espelho. Só sinais (horário, tema, energia), num arquivo local, fora do Vault. */
export function EspelhoView({ onConfiguracoes }: { onConfiguracoes: () => void }) {
  const [dias, setDias] = useState(30);
  const [d, setD] = useState<Diario | null>(null);
  const [erro, setErro] = useState('');
  const [confirmar, setConfirmar] = useState(false);
  const [busy, setBusy] = useState(false);

  const [ev, setEv] = useState<Evolucao | null>(null);
  const load = () => {
    api.diario(dias).then(setD).catch((e: Error) => setErro(e.message));
    api.evolucao().then(setEv).catch((e: Error) => setErro(e.message));
  };
  useEffect(load, [dias]);

  const acao = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setErro('');
    try {
      await fn();
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setBusy(false);
      setConfirmar(false);
      load();
    }
  };

  const r = d?.resumo;
  const t = d?.termometro;
  const retrato = d?.retrato;
  return (
    <div className="doc espelho">
      <div className="doc-head">
        <div className="doc-titles">
          <h2>Espelho</h2>
          <span className="doc-path">
            Diário de sinais: horário, tema e a energia que as palavras mostram. Fica só neste computador, fora do Vault,
            e não muda notas, decisões nem o placar.
          </span>
        </div>
        <div className="doc-actions">
          <label className="muted small" htmlFor="espelho-dias">Período</label>
          <select id="espelho-dias" value={dias} onChange={(e) => setDias(Number(e.target.value))}>
            {PERIODOS.map((n) => <option key={n} value={n}>{n} dias</option>)}
          </select>
        </div>
      </div>
      {erro && <div className="error" role="alert">{erro}</div>}
      {d && !d.ativo && (
        <div className="info" role="status">
          O diário está desligado, então nada novo é anotado.{' '}
          <button type="button" className="btn small" onClick={onConfiguracoes}>Ligar em Configurações</button>
        </div>
      )}
      {d && (
        <section className="card espelho-retrato">
          <div className="doc-head">
            <h3>Retrato da semana</h3>
            <button type="button" className="btn small ghost" disabled={busy} onClick={() => void acao(() => api.gerarRetrato())}>
              {busy ? 'Escrevendo…' : 'Atualizar retrato'}
            </button>
          </div>
          {retrato ? (
            <>
              <Md>{retrato.texto}</Md>
              <p className="muted small">
                Escrito em {new Date(retrato.em).toLocaleDateString('pt-BR')} pelo {retrato.provedor || 'modelo forte'}, a partir de{' '}
                {retrato.mensagens} sinais. Ele recebe só as contas do diário.
              </p>
            </>
          ) : (
            <p className="muted">
              Ainda sem retrato. Uma vez por semana o Claude ou o Gemini lê as contas do diário e escreve um retrato curto.
            </p>
          )}
          {t && (
            <>
              <h3>Termômetro</h3>
              <p className="muted small">
                Últimos 7 dias ({t.mensagens_semana} mensagens) contra o seu normal ({t.semanas_no_normal} semana(s) antes).
                {!t.suficiente && ' Ainda há poucos dados para apontar o que foge do padrão.'}
              </p>
              <ul className="espelho-frentes">
                {t.frentes.map((f) => (
                  <li key={f.id} className={f.fora_do_padrao ? 'fora' : ''}>
                    <strong>{f.nome}</strong>
                    <span className="muted small"> · {f.medida}: {valorFrente(f.semana, f.unidade)}</span>
                    <span className="small"> · {leituraFrente(f)}</span>
                  </li>
                ))}
              </ul>
              {t.temas.novos.length > 0 && <p className="muted small">Temas novos: {t.temas.novos.join(', ')}</p>}
            </>
          )}
        </section>
      )}
      {ev && (ev.sugestoes.length > 0 || ev.preferencias.length > 0 || ev.lembretes.length > 0) && (
        <section className="card espelho-evolucao">
          <h3>Evolução</h3>
          {ev.sugestoes.map((s) => (
            <div key={s.id} className="espelho-sugestao">
              <span>{s.texto}</span>
              <span className="doc-actions">
                <button type="button" className="btn small" disabled={busy} onClick={() => void acao(() => api.decidirSugestao(s.id, true))}>
                  Sim
                </button>
                <button type="button" className="btn small ghost" disabled={busy} onClick={() => void acao(() => api.decidirSugestao(s.id, false))}>
                  Agora não
                </button>
              </span>
            </div>
          ))}
          {ev.preferencias.length > 0 && <p className="muted small">Padrões que você aprovou (entram no pedido à IA, nunca no placar):</p>}
          {ev.preferencias.map((p) => (
            <div key={p.id} className="espelho-sugestao">
              <span>{p.instrucao}</span>
              <button type="button" className="btn small ghost" disabled={busy} onClick={() => void acao(() => api.removerPreferencia(p.id))}>
                Remover
              </button>
            </div>
          ))}
          {ev.lembretes.length > 0 && <p className="muted small">Lembretes semanais:</p>}
          {ev.lembretes.map((l) => (
            <div key={l.id} className="espelho-sugestao">
              <span>
                {l.texto} <span className="muted small">(próximo em {new Date(l.proximo_em).toLocaleDateString('pt-BR')})</span>
              </span>
              <button type="button" className="btn small ghost" disabled={busy} onClick={() => void acao(() => api.removerLembrete(l.id))}>
                Remover
              </button>
            </div>
          ))}
        </section>
      )}
      {!d ? (
        <p className="muted">Carregando…</p>
      ) : !r || r.mensagens === 0 ? (
        <p className="muted">Nenhum sinal anotado neste período.</p>
      ) : (
        <>
          <section className="card espelho-resumo">
            <p>
              <strong>{r.mensagens}</strong> mensagem(ns) em <strong>{r.dias_ativos}</strong> dia(s).
              {' '}Ideias começadas: <strong>{r.comecou}</strong>. Ideias que andaram: <strong>{r.avancou}</strong>.
            </p>
            <div className="espelho-grade">
              {[
                ['Energia', barras(r.energia).map((b) => ({ ...b, nome: ENERGIA_ROTULO[b.nome as Energia] ?? b.nome }))],
                ['Horário', barras(r.faixas)],
                ['Dia da semana', barras(r.dias_semana)],
              ].map(([titulo, itens]) => (
                <div key={titulo as string}>
                  <h3>{titulo as string}</h3>
                  {(itens as ReturnType<typeof barras>).map((b) => (
                    <div key={b.nome} className="espelho-barra">
                      <span>{b.nome}</span>
                      <span className="meter"><span className="meter-bar" style={{ width: `${b.pct}%` }} /></span>
                      <small>{b.vezes}</small>
                    </div>
                  ))}
                </div>
              ))}
            </div>
            {r.temas.length > 0 && (
              <p className="muted">Temas que mais voltam: {r.temas.map((t) => `${t.tema} (${t.vezes})`).join(', ')}</p>
            )}
          </section>
          <ul className="lixeira-lista">
            {d.sinais.map((s) => (
              <li key={s.id} className="card">
                <div>
                  <strong>{quando(s)}</strong>
                  <span className="muted small">
                    {' '}· {ENERGIA_ROTULO[s.energia]}
                    {s.temas.length ? ` · ${s.temas.join(', ')}` : ''}
                    {passos(s) ? ` · ${passos(s)}` : ''}
                  </span>
                </div>
                <div className="doc-actions">
                  <button type="button" className="btn small ghost" disabled={busy} onClick={() => void acao(() => api.apagarSinal(s.id))}>
                    Apagar
                  </button>
                </div>
              </li>
            ))}
          </ul>
          <div className="doc-actions">
            {confirmar ? (
              <button type="button" className="btn small danger" disabled={busy} onClick={() => void acao(() => api.apagarDiario())}>
                Confirmar: apagar o diário inteiro
              </button>
            ) : (
              <button type="button" className="btn small ghost" onClick={() => setConfirmar(true)}>
                Apagar o diário inteiro
              </button>
            )}
          </div>
        </>
      )}
    </div>
  );
}
