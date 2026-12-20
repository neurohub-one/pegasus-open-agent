import { useEffect, useRef, useState } from 'react';
import {
  api,
  type Acervo,
  type CapituloFonte,
  type ConceitoVisto,
  type DefinicaoAutor,
  type FonteDados,
  type Impacto,
  type OrigemLeitura,
  type PreviaLeitura,
  type Rascunho,
  type SugestaoBusca,
  type TarefaLeitura,
} from '../api';
import {
  BASES,
  POSICOES,
  SITUACOES,
  TIPOS,
  capituloVazio,
  deLinhas,
  deVirgulas,
  lentes,
  linhas,
  percentual,
  rotuloFonte,
  virgulas,
} from '../biblioteca';
import { AplicarIdeia, MapaConceitos, RevisarLeitura } from './BibliotecaExtras';
import { ImportarConversas } from './ImportarConversas';

type Modo = 'arquivo' | 'link' | 'texto';

/** Ficha de origem: o usuário confirma autor, ano, tipo e nível de base antes do tratamento. */
function OrigemForm({ o, set }: { o: OrigemLeitura; set: (o: OrigemLeitura) => void }) {
  return (
    <>
      <div className="field-row">
        <label htmlFor="bib-titulo">Título</label>
        <input id="bib-titulo" value={o.titulo || ''} onChange={(e) => set({ ...o, titulo: e.target.value })} />
      </div>
      <div className="field-row">
        <label htmlFor="bib-autor">Autor</label>
        <input id="bib-autor" value={o.autor || ''} onChange={(e) => set({ ...o, autor: e.target.value })} />
      </div>
      <div className="field-row">
        <label htmlFor="bib-ano">Ano</label>
        <input id="bib-ano" inputMode="numeric" value={o.ano || ''} onChange={(e) => set({ ...o, ano: e.target.value })} />
      </div>
      <div className="field-row">
        <label htmlFor="bib-tipo">Tipo de fonte</label>
        <select
          id="bib-tipo"
          value={o.tipo}
          onChange={(e) => set({ ...o, tipo: e.target.value, base: e.target.value === 'reflexao-propria' ? 'propria' : o.base === 'propria' ? '' : o.base })}
        >
          {Object.entries(TIPOS).map(([k, v]) => (
            <option key={k} value={k}>{v}</option>
          ))}
        </select>
      </div>
      <div className="field-row">
        <label htmlFor="bib-base">Base</label>
        <select id="bib-base" value={o.base} onChange={(e) => set({ ...o, base: e.target.value })}>
          <option value="">Escolha…</option>
          {Object.entries(BASES)
            .filter(([k]) => (o.tipo === 'reflexao-propria' ? k === 'propria' : k !== 'propria'))
            .map(([k, v]) => (
              <option key={k} value={k}>{v}</option>
            ))}
        </select>
      </div>
    </>
  );
}

function Adicionar({ onPronto }: { onPronto: (rid: string, avisos: string[]) => void }) {
  const [modo, setModo] = useState<Modo>('arquivo');
  const [origem, setOrigem] = useState<OrigemLeitura>({ tipo: 'livro', base: '' });
  const [previa, setPrevia] = useState<PreviaLeitura | null>(null);
  const [tarefa, setTarefa] = useState<TarefaLeitura | null>(null);
  const [erro, setErro] = useState('');
  const [busy, setBusy] = useState(false);
  const timer = useRef<number | null>(null);

  useEffect(() => () => { if (timer.current) window.clearTimeout(timer.current); }, []);

  const enviar = async (file: File) => {
    setErro('');
    setBusy(true);
    try {
      const r = await api.enviarOriginal(file);
      setPrevia(r.previa);
      setOrigem((o) => ({ ...o, arquivo: r.arquivo, titulo: o.titulo || r.previa.titulo, autor: o.autor || r.previa.autor, ano: o.ano || r.previa.ano }));
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const acompanhar = (id: string) => {
    timer.current = window.setTimeout(async () => {
      try {
        const t = await api.tarefaLeitura(id);
        setTarefa(t);
        if (t.situacao === 'rodando') acompanhar(id);
        else if (t.situacao === 'pronto' && t.rascunho) onPronto(t.rascunho, t.avisos);
        else if (t.situacao === 'erro') setErro(t.erro || 'O tratamento falhou.');
      } catch (e) {
        setErro((e as Error).message);
      }
    }, 1500);
  };

  const comecar = async () => {
    setErro('');
    setBusy(true);
    try {
      const body: OrigemLeitura = { ...origem };
      if (modo !== 'arquivo') delete body.arquivo;
      if (modo !== 'link') delete body.url;
      if (modo !== 'texto') delete body.texto;
      const t = await api.tratar(body);
      setTarefa(t);
      acompanhar(t.id);
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const pronto =
    !!origem.base && (modo === 'arquivo' ? !!origem.arquivo : modo === 'link' ? !!origem.url : !!origem.texto?.trim());
  const rodando = tarefa?.situacao === 'rodando';

  return (
    <section className="card">
      <h3>Adicionar conhecimento</h3>
      <p className="muted small">
        O livro é lido uma vez pelo modelo forte, que tira conceitos, sinais, perguntas, limites e definições com citação curta. O
        Python confere cada citação no texto e acha a página. Nada entra na biblioteca antes da sua aprovação, e o arquivo
        completo fica só no computador.
      </p>
      <div className="doc-actions">
        {(['arquivo', 'link', 'texto'] as Modo[]).map((m) => (
          <button key={m} type="button" className={'btn small' + (modo === m ? ' primary' : ' ghost')} onClick={() => setModo(m)}>
            {m === 'arquivo' ? 'PDF ou ePub' : m === 'link' ? 'Link' : 'Anotações ou texto'}
          </button>
        ))}
      </div>
      {modo === 'arquivo' && (
        <div className="field-row">
          <label htmlFor="bib-arquivo">Arquivo</label>
          <input id="bib-arquivo" type="file" accept=".pdf,.epub,.txt,.md" disabled={busy || rodando} onChange={(e) => e.target.files?.[0] && void enviar(e.target.files[0])} />
        </div>
      )}
      {modo === 'link' && (
        <div className="field-row">
          <label htmlFor="bib-url">Endereço</label>
          <input id="bib-url" placeholder="https://…" value={origem.url || ''} onChange={(e) => setOrigem({ ...origem, url: e.target.value })} />
        </div>
      )}
      {modo === 'texto' && (
        <textarea
          className="doc-editor short"
          rows={8}
          placeholder="Cole suas anotações ou o texto. Títulos com # viram capítulos."
          value={origem.texto || ''}
          onChange={(e) => setOrigem({ ...origem, texto: e.target.value })}
        />
      )}
      {previa && modo === 'arquivo' && (
        <p className="muted small">
          {previa.capitulos.length} capítulo(s) encontrados
          {previa.com_paginas ? '' : ' (sem páginas fixas: as citações usam seção e parágrafo)'}:{' '}
          {previa.capitulos.slice(0, 8).map((c) => c.titulo).join(' · ')}
          {previa.capitulos.length > 8 ? ' …' : ''}
        </p>
      )}
      <OrigemForm o={origem} set={setOrigem} />
      {tarefa && (
        <div aria-live="polite">
          <div className="meter" aria-label="Progresso do tratamento">
            <div className="meter-bar" style={{ width: `${percentual(tarefa.feito, tarefa.total)}%` }} />
          </div>
          <p className="muted small">{tarefa.texto}</p>
        </div>
      )}
      {erro && <p className="err-text small" role="alert">{erro}</p>}
      <div className="doc-actions">
        <button type="button" className="btn primary" disabled={!pronto || busy || rodando} onClick={() => void comecar()}>
          {rodando ? 'Lendo…' : 'Fazer o tratamento de leitura'}
        </button>
      </div>
    </section>
  );
}

function DefinicaoEditor({ d, set, remover }: { d: DefinicaoAutor; set: (d: DefinicaoAutor) => void; remover: () => void }) {
  return (
    <div className="bib-def">
      <div className="field-row">
        <label>Conceito</label>
        <input value={d.conceito} onChange={(e) => set({ ...d, conceito: e.target.value })} />
        <select value={d.posicao} onChange={(e) => set({ ...d, posicao: e.target.value as DefinicaoAutor['posicao'] })}>
          {Object.entries(POSICOES).map(([k, v]) => (
            <option key={k} value={k}>{v}</option>
          ))}
        </select>
        <button type="button" className="btn ghost small" onClick={remover}>Tirar</button>
      </div>
      <textarea rows={2} className="doc-editor short" placeholder="O que o autor diz do conceito" value={d.definicao} onChange={(e) => set({ ...d, definicao: e.target.value })} />
      <div className="field-row">
        <label>Citação</label>
        <input placeholder="frase curta, literal (até 300 caracteres)" value={d.citacao} onChange={(e) => set({ ...d, citacao: e.target.value })} />
        <input className="bib-pagina" placeholder="página" value={d.pagina} onChange={(e) => set({ ...d, pagina: e.target.value })} />
      </div>
      {d.posicao === 'diverge' && (
        <div className="field-row">
          <label>Afasta-se do padrão em</label>
          <input value={d.afastamento} onChange={(e) => set({ ...d, afastamento: e.target.value })} />
        </div>
      )}
    </div>
  );
}

function CapituloEditor({ c, set, remover }: { c: CapituloFonte; set: (c: CapituloFonte) => void; remover: () => void }) {
  const lista = (campo: 'ideias' | 'sinais' | 'perguntas' | 'limites', rotulo: string) => (
    <label className="bib-lista">
      <span className="muted small">{rotulo} (um por linha)</span>
      <textarea rows={3} className="doc-editor short" value={linhas(c[campo])} onChange={(e) => set({ ...c, [campo]: deLinhas(e.target.value) })} />
    </label>
  );
  return (
    <details className="bib-cap">
      <summary>
        {c.numero}. {c.titulo || '(sem título)'} {c.paginas && <span className="muted small">p. {c.paginas}</span>}
      </summary>
      <div className="field-row">
        <label>Título</label>
        <input value={c.titulo} onChange={(e) => set({ ...c, titulo: e.target.value })} />
        <input className="bib-pagina" placeholder="páginas" value={c.paginas} onChange={(e) => set({ ...c, paginas: e.target.value })} />
      </div>
      <textarea rows={2} className="doc-editor short" placeholder="Do que o capítulo trata, em uma frase" value={c.descricao} onChange={(e) => set({ ...c, descricao: e.target.value })} />
      <div className="field-row">
        <label>Conceitos</label>
        <input value={virgulas(c.conceitos)} onChange={(e) => set({ ...c, conceitos: deVirgulas(e.target.value) })} />
      </div>
      <div className="field-row">
        <label>Palavras-chave</label>
        <input value={virgulas(c.palavras_chave)} onChange={(e) => set({ ...c, palavras_chave: deVirgulas(e.target.value) })} />
      </div>
      {lista('ideias', 'Conceitos principais')}
      {lista('sinais', 'Sinais observáveis no comportamento')}
      {lista('perguntas', 'Perguntas de autoavaliação')}
      {lista('limites', 'Limites (quando a ideia não vale)')}
      <h4>Definições do autor</h4>
      {c.definicoes.map((d, i) => (
        <DefinicaoEditor
          key={i}
          d={d}
          set={(nd) => set({ ...c, definicoes: c.definicoes.map((x, j) => (j === i ? nd : x)) })}
          remover={() => set({ ...c, definicoes: c.definicoes.filter((_, j) => j !== i) })}
        />
      ))}
      <div className="doc-actions">
        <button
          type="button"
          className="btn ghost small"
          onClick={() => set({ ...c, definicoes: [...c.definicoes, { conceito: '', definicao: '', citacao: '', pagina: '', posicao: 'alinhada', afastamento: '' }] })}
        >
          + Definição
        </button>
        <button type="button" className="btn ghost small" onClick={remover}>Tirar capítulo</button>
      </div>
    </details>
  );
}

function Revisao({ rid, avisos, onFim }: { rid: string; avisos: string[]; onFim: (msg: string) => void }) {
  const [r, setR] = useState<Rascunho | null>(null);
  const [fonte, setFonte] = useState<FonteDados | null>(null);
  const [erro, setErro] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.rascunho(rid).then((x) => { setR(x); setFonte(x.fonte); }).catch((e: Error) => setErro(e.message));
  }, [rid]);

  if (!r || !fonte) return <section className="card">{erro ? <p className="err-text">{erro}</p> : <p className="muted">Carregando…</p>}</section>;

  const salvar = async () => {
    const x = await api.salvarRascunho(rid, fonte);
    setR(x);
    setFonte(x.fonte);
    return x;
  };
  const acao = async (fn: () => Promise<void>) => {
    setBusy(true);
    setErro('');
    try {
      await fn();
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const setCap = (i: number, c: CapituloFonte) => setFonte({ ...fonte, capitulos: fonte.capitulos.map((x, j) => (j === i ? c : x)) });
  const origem: OrigemLeitura = { titulo: fonte.titulo, autor: fonte.autor, ano: fonte.ano, tipo: fonte.tipo, base: fonte.base };

  return (
    <section className="card">
      <h3>Revisar antes de entrar na biblioteca{r.revisa ? ' (revisão de fonte aprovada)' : ''}</h3>
      {avisos.map((a, i) => (
        <p key={i} className="muted small">⚠ {a}</p>
      ))}
      <OrigemForm o={origem} set={(o) => setFonte({ ...fonte, titulo: o.titulo || '', autor: o.autor || '', ano: o.ano || '', tipo: o.tipo, base: o.base })} />
      {fonte.capitulos.map((c, i) => (
        <CapituloEditor key={i} c={c} set={(nc) => setCap(i, nc)} remover={() => setFonte({ ...fonte, capitulos: fonte.capitulos.filter((_, j) => j !== i) })} />
      ))}
      <button type="button" className="btn ghost small" onClick={() => setFonte({ ...fonte, capitulos: [...fonte.capitulos, capituloVazio(fonte.capitulos.length + 1)] })}>
        + Capítulo
      </button>
      {r.erros.length > 0 && (
        <div className="err-text small" role="alert">
          <strong>Ainda não pode ser aprovado:</strong>
          <ul>{r.erros.slice(0, 12).map((e, i) => <li key={i}>{e}</li>)}</ul>
        </div>
      )}
      {erro && <p className="err-text small" role="alert">{erro}</p>}
      <div className="doc-actions">
        <button type="button" className="btn" disabled={busy} onClick={() => void acao(async () => { await salvar(); })}>Salvar rascunho</button>
        <button
          type="button"
          className="btn primary"
          disabled={busy}
          onClick={() => void acao(async () => {
            const x = await salvar();
            if (x.erros.length) throw new Error('Corrija os problemas listados antes de aprovar.');
            const a = await api.aprovarRascunho(rid);
            onFim(`Fonte aprovada: ${a.fichas} ficha(s) na biblioteca.`);
          })}
        >
          Aprovar e guardar na biblioteca
        </button>
        <button type="button" className="btn danger" disabled={busy} onClick={() => void acao(async () => { await api.descartarRascunho(rid); onFim('Rascunho descartado.'); })}>
          Descartar
        </button>
      </div>
    </section>
  );
}

function Conceito({ nome, acervo }: { nome: string; acervo: Acervo }) {
  const [lente, setLente] = useState('padrao');
  const [v, setV] = useState<ConceitoVisto | null>(null);
  const [padrao, setPadrao] = useState('');
  const [erro, setErro] = useState('');
  const [info, setInfo] = useState('');

  useEffect(() => {
    api.conceito(nome, lente).then((x) => { setV(x); setPadrao(x.padrao); setErro(''); }).catch((e: Error) => setErro(e.message));
  }, [nome, lente]);

  const ativas = acervo.fontes.filter((f) => f.situacao !== 'retirada');
  return (
    <section className="card">
      <h3>{nome.replace(/-/g, ' ')}</h3>
      <div className="field-row">
        <label htmlFor="bib-lente">Lente</label>
        <select id="bib-lente" value={lente} onChange={(e) => setLente(e.target.value)}>
          {lentes(ativas).map((l) => (
            <option key={l.id} value={l.id}>{l.label}</option>
          ))}
        </select>
      </div>
      <label className="bib-lista">
        <span className="muted small">Definição padrão (o sentido do dia a dia; a âncora)</span>
        <textarea rows={3} className="doc-editor short" value={padrao} onChange={(e) => setPadrao(e.target.value)} />
      </label>
      <div className="doc-actions">
        <button
          type="button"
          className="btn small"
          disabled={!padrao.trim() || padrao === v?.padrao}
          onClick={() => api.definirPadrao(nome, padrao).then(() => { setInfo('Definição padrão salva.'); setV(v ? { ...v, padrao } : v); }).catch((e: Error) => setErro(e.message))}
        >
          Salvar definição padrão
        </button>
        {info && <span className="muted small">{info}</span>}
      </div>
      {v?.conflito && <p className="err-text small">Autores discordam sobre este conceito: veja os dois lados em "Comparar autores".</p>}
      {v && lente === 'padrao' && !!v.outros_angulos && (
        <p className="muted small">{v.outros_angulos} visão(ões) de autores disponível(is). Troque a lente para ver.</p>
      )}
      {v?.autores.map((d, i) => (
        <blockquote key={i} className="bib-visao">
          <strong>{d.livro}</strong> <span className="muted small">({BASES[d.base] || d.base}, peso {d.peso}; {POSICOES[d.posicao]})</span>
          <p>{d.definicao}</p>
          {d.citacao && <p className="muted">“{d.citacao}”{d.pagina ? ` (p. ${d.pagina})` : ''}</p>}
          {d.afastamento && <p className="muted small">Afasta-se do padrão: {d.afastamento}</p>}
        </blockquote>
      ))}
      {!!v?.proprias.length && <h4>Suas reflexões</h4>}
      {v?.proprias.map((d, i) => (
        <blockquote key={i} className="bib-visao propria">
          <strong>{d.livro}</strong>
          <p>{d.definicao}</p>
        </blockquote>
      ))}
      {erro && <p className="err-text small">{erro}</p>}
    </section>
  );
}

function SituacaoForm({ slug, onFeito }: { slug: string; onFeito: (msg: string) => void }) {
  const [impacto, setImpacto] = useState<Impacto | null>(null);
  const [situacao, setSituacao] = useState('rebaixada');
  const [motivo, setMotivo] = useState('');
  const [erro, setErro] = useState('');
  useEffect(() => {
    api.fonteAcervo(slug).then((d) => setImpacto(d.impacto)).catch((e: Error) => setErro(e.message));
  }, [slug]);
  return (
    <div className="bib-situacao">
      {impacto && (
        <p className="muted small">
          Depende desta fonte: {impacto.fichas.length} ficha(s), {impacto.conceitos.length} conceito(s), {impacto.notas.length} nota(s) do Vault
          {impacto.notas.length ? ` (${impacto.notas.join(', ')})` : ''}.
          {impacto.conceitos_sem_fonte.length > 0 && ` Ficariam sem nenhuma fonte: ${impacto.conceitos_sem_fonte.join(', ')}.`}
        </p>
      )}
      <div className="field-row">
        <select value={situacao} onChange={(e) => setSituacao(e.target.value)}>
          {Object.entries(SITUACOES).map(([k, v]) => (
            <option key={k} value={k}>{v}</option>
          ))}
        </select>
        <input placeholder="Motivo (ex.: superado por estudo novo)" value={motivo} onChange={(e) => setMotivo(e.target.value)} />
        <button
          type="button"
          className="btn small"
          onClick={() => api.mudarSituacao(slug, situacao, motivo).then(() => onFeito(`Fonte agora está: ${SITUACOES[situacao].toLowerCase()}.`)).catch((e: Error) => setErro(e.message))}
        >
          Confirmar
        </button>
      </div>
      {erro && <p className="err-text small">{erro}</p>}
    </div>
  );
}

/** Fase 5: biblioteca curada (adicionar, revisar e aprovar fontes; conceitos em duas camadas; regras do acervo). */
/** Lacunas → o que buscar, do tema mais citado no Vault para o menos. A busca roda no chat (Hyper Research). */
function SugestoesBusca({ onPesquisar }: { onPesquisar?: (texto: string) => void }) {
  const [sug, setSug] = useState<SugestaoBusca[] | null>(null);
  const [erro, setErro] = useState('');
  const [busy, setBusy] = useState(false);
  const carregar = () => {
    setBusy(true);
    api.sugestoesAcervo().then((x) => { setSug(x); setErro(''); }).catch((e: Error) => setErro(e.message)).finally(() => setBusy(false));
  };
  return (
    <div className="small">
      {sug === null ? (
        <button type="button" className="btn small ghost" disabled={busy} onClick={carregar}>
          {busy ? 'Procurando…' : 'Sugerir o que buscar'}
        </button>
      ) : sug.length === 0 ? (
        <p className="muted small">Nenhuma lacuna de fonte agora.</p>
      ) : (
        <ul className="bib-sugestoes">
          {sug.map((x) => (
            <li key={x.conceito}>
              <span>
                <strong>{x.o_que_buscar}</strong>
                {x.mencoes > 0 && <span className="muted"> · citado em {x.mencoes} nota(s) suas</span>}
              </span>
              {onPesquisar && (
                <button type="button" className="btn small" onClick={() => onPesquisar(x.pesquisa)}>
                  Pesquisar no chat
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
      {erro && <p className="err-text small">{erro}</p>}
    </div>
  );
}

export function BibliotecaView({ onOpenNote, onPesquisar }: { onOpenNote?: (path: string) => void; onPesquisar?: (texto: string) => void }) {
  const [acervo, setAcervo] = useState<Acervo | null>(null);
  const [uso, setUso] = useState<{ usadas: { ficha: string; vezes: number }[]; nunca_usadas: string[] } | null>(null);
  const [revisando, setRevisando] = useState<{ id: string; avisos: string[] } | null>(null);
  const [conceito, setConceito] = useState<string | null>(null);
  const [situacao, setSituacao] = useState<string | null>(null);
  const [error, setError] = useState('');
  const [info, setInfo] = useState('');

  const load = () => {
    api.acervo().then((a) => { setAcervo(a); setError(''); }).catch((e: Error) => setError(e.message));
    api.usoAcervo().then(setUso).catch(() => setUso(null));
  };
  useEffect(load, []);

  const fim = (msg: string) => {
    setRevisando(null);
    setSituacao(null);
    setInfo(msg);
    load();
  };

  const conflitos = new Set((acervo?.conflitos || []).map((c) => c.conceito));
  const lac = acervo?.lacunas;

  return (
    <div className="doc biblioteca">
      <div className="doc-head">
        <div className="doc-titles">
          <h2>Biblioteca</h2>
          <span className="doc-path">Fichas de livros e textos curados. Pergunte no chat: "o que meus livros dizem sobre…?"</span>
        </div>
      </div>
      {error && <div className="error" role="alert">{error}</div>}
      {info && <div className="info" role="status">{info}</div>}

      {revisando ? (
        <Revisao rid={revisando.id} avisos={revisando.avisos} onFim={fim} />
      ) : (
        <Adicionar onPronto={(id, avisos) => { setInfo(''); setRevisando({ id, avisos }); }} />
      )}

      {acervo && acervo.rascunhos.length > 0 && !revisando && (
        <section className="card">
          <h3>Rascunhos para revisar</h3>
          <ul className="bib-lista-simples">
            {acervo.rascunhos.map((r) => (
              <li key={r.id}>
                <button type="button" className="btn ghost small" onClick={() => setRevisando({ id: r.id, avisos: [] })}>
                  {r.titulo || '(sem título)'}
                </button>{' '}
                <span className="muted small">
                  {r.capitulos} capítulo(s){r.erros ? `, ${r.erros} problema(s) a corrigir` : ', pronto para aprovar'}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="card">
        <h3>Fontes</h3>
        {!acervo?.fontes.length && <p className="muted small">Nenhuma fonte aprovada ainda. Comece com uns 5 livros bem escolhidos.</p>}
        {!!acervo?.fontes.length && (
          <table className="table">
            <thead>
              <tr><th>Fonte</th><th>Tipo</th><th>Base</th><th>Situação</th><th>Peso</th><th /></tr>
            </thead>
            <tbody>
              {acervo.fontes.map((f) => (
                <tr key={f.slug}>
                  <td>{rotuloFonte(f)} <span className="muted small">· {f.capitulos} ficha(s)</span></td>
                  <td>{TIPOS[f.tipo] || f.tipo}</td>
                  <td>{BASES[f.base]?.split(' ')[0] || f.base}</td>
                  <td className={f.situacao === 'aprovada' ? '' : 'err-text'} title={f.motivo_situacao}>{SITUACOES[f.situacao]}</td>
                  <td className="num">{f.peso}</td>
                  <td>
                    <button type="button" className="btn ghost small" onClick={() => api.revisarFonte(f.slug).then((r) => setRevisando({ id: r.id, avisos: [] })).catch((e: Error) => setError(e.message))}>
                      Revisar
                    </button>
                    <button type="button" className="btn ghost small" onClick={() => setSituacao(situacao === f.slug ? null : f.slug)}>
                      Rebaixar ou retirar
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {situacao && <SituacaoForm slug={situacao} onFeito={fim} />}
      </section>

      {acervo && acervo.conceitos.length > 0 && (
        <section className="card">
          <h3>Conceitos</h3>
          <div className="bib-chips">
            {acervo.conceitos.map((c) => (
              <button
                key={c.conceito}
                type="button"
                className={'btn small ' + (conceito === c.conceito ? 'primary' : 'ghost')}
                title={`${c.fontes.length} fonte(s)${c.tem_padrao ? '' : ', sem definição padrão'}`}
                onClick={() => setConceito(conceito === c.conceito ? null : c.conceito)}
              >
                {c.conceito.replace(/-/g, ' ')}
                {conflitos.has(c.conceito) ? ' ⇄' : ''}
                {!c.tem_padrao ? ' ·' : ''}
              </button>
            ))}
          </div>
          <p className="muted small">⇄ autores discordam · ponto = falta a definição padrão</p>
          {lac && (lac.sem_padrao.length > 0 || lac.sem_fonte.length > 0 || lac.so_opiniao.length > 0) && (
            <div className="small">
              <strong>Lacunas</strong>
              <ul>
                {lac.sem_padrao.length > 0 && <li>Sem definição padrão: {lac.sem_padrao.join(', ')}</li>}
                {lac.sem_fonte.length > 0 && <li>Sem nenhuma fonte de autor: {lac.sem_fonte.join(', ')}</li>}
                {lac.so_opiniao.length > 0 && <li>Só com fontes de opinião (vale buscar pesquisa): {lac.so_opiniao.join(', ')}</li>}
              </ul>
              {(lac.sem_fonte.length > 0 || lac.so_opiniao.length > 0) && <SugestoesBusca onPesquisar={onPesquisar} />}
            </div>
          )}
        </section>
      )}
      {conceito && acervo && <Conceito nome={conceito} acervo={acervo} />}

      {acervo && acervo.fontes.length > 0 && (
        <>
          <MapaConceitos onConceito={setConceito} onOpenNote={onOpenNote} />
          <RevisarLeitura fontes={acervo.fontes} />
          <AplicarIdeia fontes={acervo.fontes} onOpenNote={onOpenNote} />
        </>
      )}

      <ImportarConversas onOpenNote={onOpenNote} />

      {uso && (uso.usadas.length > 0 || uso.nunca_usadas.length > 0) && (
        <section className="card">
          <h3>Uso das fichas</h3>
          <p className="muted small">
            {uso.usadas.length} ficha(s) já apareceram em respostas; {uso.nunca_usadas.length} nunca foram usadas.
          </p>
          {uso.usadas.length > 0 && (
            <ul className="small">
              {uso.usadas.slice(0, 8).map((u) => (
                <li key={u.ficha}><code>{u.ficha}</code>: {u.vezes}×</li>
              ))}
            </ul>
          )}
        </section>
      )}
    </div>
  );
}
