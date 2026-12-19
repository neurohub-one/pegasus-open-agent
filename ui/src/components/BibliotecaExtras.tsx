// Fase 5: mapa de conceitos, revisar o que leu e aplicar a uma ideia (tela Biblioteca).
import { useEffect, useRef, useState } from 'react';
import { api, type Aplicacao, type Cartao, type FonteResumo, type NoGrafo, type VaultNoteRef } from '../api';
import { opcoesGrafo } from '../biblioteca';
import { Md } from './Md';

async function loadGraph() {
  const [core, charts, comps, renderers] = await Promise.all([
    import('echarts/core'),
    import('echarts/charts'),
    import('echarts/components'),
    import('echarts/renderers'),
  ]);
  core.use([charts.GraphChart, comps.TooltipComponent, comps.LegendComponent, renderers.CanvasRenderer]);
  return core;
}

/** Ver o mapa: como os conceitos se ligam entre livros, notas e conversas. */
export function MapaConceitos({ onConceito, onOpenNote }: { onConceito: (nome: string) => void; onOpenNote?: (path: string) => void }) {
  const box = useRef<HTMLDivElement>(null);
  const [vazio, setVazio] = useState(false);
  const [erro, setErro] = useState('');

  useEffect(() => {
    let alive = true;
    let chart: { dispose: () => void; resize: () => void } | null = null;
    const ro = new ResizeObserver(() => chart?.resize());
    Promise.all([api.grafoAcervo(), loadGraph()])
      .then(([g, echarts]) => {
        if (!alive || !box.current) return;
        if (!g.nos.length) {
          setVazio(true);
          return;
        }
        const texto = getComputedStyle(document.documentElement).getPropertyValue('--text').trim() || '#ddd';
        const c = echarts.init(box.current, undefined, { renderer: 'canvas' });
        c.setOption(opcoesGrafo(g.nos, g.ligacoes, texto) as never);
        const porId = new Map(g.nos.map((n) => [n.id, n]));
        c.on('click', (p) => {
          const id = (p.data as { id?: string } | null)?.id;
          const n: NoGrafo | undefined = id ? porId.get(id) : undefined;
          if (n?.tipo === 'conceito') onConceito(n.id.slice('conceito:'.length));
          else if (n?.tipo === 'nota' && n.path) onOpenNote?.(n.path);
        });
        chart = c;
        ro.observe(box.current);
      })
      .catch((e: Error) => alive && setErro(e.message || 'Não consegui desenhar o mapa.'));
    return () => {
      alive = false;
      ro.disconnect();
      chart?.dispose();
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <section className="card">
      <h3>Mapa de conceitos</h3>
      <p className="muted small">
        Conceitos (azul), livros (amarelo), reflexões suas (roxo) e notas ou conversas que falam do conceito (verde). Borda vermelha:
        autores discordam. Linha tracejada: o autor diverge do padrão. Clique num conceito para abrir, ou numa nota para ler.
      </p>
      {erro && <p className="err-text small">{erro}</p>}
      {vazio ? <p className="muted small">Aprove uma fonte para o mapa aparecer.</p> : <div className="bib-mapa" ref={box} role="img" aria-label="Mapa de conceitos" />}
    </section>
  );
}

/** Revisar o que leu: cartões das fichas, com repetição espaçada (lembrou: o intervalo dobra). */
export function RevisarLeitura({ fontes }: { fontes: FonteResumo[] }) {
  const [fonte, setFonte] = useState('');
  const [cartoes, setCartoes] = useState<Cartao[] | null>(null);
  const [i, setI] = useState(0);
  const [aberto, setAberto] = useState(false);
  const [info, setInfo] = useState('');
  const [erro, setErro] = useState('');

  const carregar = (f = fonte) => {
    setErro('');
    setInfo('');
    api.cartoes(f || undefined, 10).then((c) => { setCartoes(c); setI(0); setAberto(false); }).catch((e: Error) => setErro(e.message));
  };
  useEffect(() => carregar(), []); // eslint-disable-line react-hooks/exhaustive-deps

  const c = cartoes?.[i];
  const responder = async (lembrei: boolean) => {
    if (!c) return;
    try {
      const r = await api.revisado(c.ficha, lembrei);
      setInfo(lembrei ? `Volta em ${r.intervalo} dia(s).` : 'Volta amanhã.');
      setI(i + 1);
      setAberto(false);
    } catch (e) {
      setErro((e as Error).message);
    }
  };
  const ativas = fontes.filter((f) => f.situacao !== 'retirada');

  return (
    <section className="card">
      <h3>Revisar o que leu</h3>
      <div className="field-row">
        <label htmlFor="rev-fonte">Fonte</label>
        <select id="rev-fonte" value={fonte} onChange={(e) => { setFonte(e.target.value); carregar(e.target.value); }}>
          <option value="">Todas</option>
          {ativas.map((f) => <option key={f.slug} value={f.slug}>{f.livro}</option>)}
        </select>
      </div>
      {cartoes && !c && <p className="muted small">Nada para revisar hoje{cartoes.length ? ': você passou por todos os cartões.' : '.'}</p>}
      {c && (
        <div className="bib-cartao">
          <p className="muted small">
            {i + 1} de {cartoes!.length} · {c.livro}, cap. {c.capitulo}{c.paginas ? `, p. ${c.paginas}` : ''}
          </p>
          <p><strong>{c.pergunta}</strong></p>
          {!aberto ? (
            <button type="button" className="btn small" onClick={() => setAberto(true)}>Mostrar o que o livro diz</button>
          ) : (
            <>
              {c.resumo && <p>{c.resumo}</p>}
              {c.ideias.length > 0 && <ul>{c.ideias.map((x, k) => <li key={k}>{x}</li>)}</ul>}
              {c.definicoes.map((d, k) => (
                <p key={k} className="small">
                  <strong>{d.conceito.replace(/-/g, ' ')}:</strong> {d.definicao}
                  {d.citacao && <span className="muted"> “{d.citacao}”{d.pagina ? ` (p. ${d.pagina})` : ''}</span>}
                </p>
              ))}
              <div className="doc-actions">
                <button type="button" className="btn primary small" onClick={() => void responder(true)}>Lembrei</button>
                <button type="button" className="btn small" onClick={() => void responder(false)}>Não lembrei</button>
              </div>
            </>
          )}
        </div>
      )}
      {info && <p className="muted small">{info}</p>}
      {erro && <p className="err-text small">{erro}</p>}
    </section>
  );
}

/** Aplicar a uma ideia: passa uma nota do Vault pela ótica de um livro (ou dos livros mais ligados ao assunto). */
export function AplicarIdeia({ fontes, onOpenNote }: { fontes: FonteResumo[]; onOpenNote?: (path: string) => void }) {
  const [notas, setNotas] = useState<VaultNoteRef[]>([]);
  const [nota, setNota] = useState('');
  const [fonte, setFonte] = useState('');
  const [res, setRes] = useState<Aplicacao | null>(null);
  const [busy, setBusy] = useState(false);
  const [erro, setErro] = useState('');
  const [info, setInfo] = useState('');

  useEffect(() => {
    api.vaultTree().then((fs) => setNotas(fs.flatMap((f) => f.notes))).catch(() => setNotas([]));
  }, []);

  const rodar = async () => {
    setBusy(true);
    setErro('');
    setInfo('');
    setRes(null);
    try {
      setRes(await api.aplicar(nota, fonte || undefined));
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const salvar = async () => {
    if (!res) return;
    try {
      const r = await api.salvarAplicacao(res.nota, res.texto, res.fontes);
      setInfo('Análise acrescentada no fim da nota.');
      onOpenNote?.(r.path);
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  return (
    <section className="card">
      <h3>Aplicar a uma ideia</h3>
      <p className="muted small">O modelo forte lê a nota e as fichas, e diz o que se aplica, os riscos e perguntas para você. Não mexe no placar.</p>
      <div className="field-row">
        <label htmlFor="apl-nota">Nota</label>
        <select id="apl-nota" value={nota} onChange={(e) => setNota(e.target.value)}>
          <option value="">Escolha uma ideia, decisão ou projeto…</option>
          {notas.map((n) => <option key={n.path} value={n.path}>{n.title}</option>)}
        </select>
      </div>
      <div className="field-row">
        <label htmlFor="apl-fonte">Pela ótica de</label>
        <select id="apl-fonte" value={fonte} onChange={(e) => setFonte(e.target.value)}>
          <option value="">Os livros mais ligados ao assunto</option>
          {fontes.filter((f) => f.situacao !== 'retirada').map((f) => <option key={f.slug} value={f.slug}>{f.livro}</option>)}
        </select>
      </div>
      <div className="doc-actions">
        <button type="button" className="btn primary" disabled={!nota || busy} onClick={() => void rodar()}>{busy ? 'Lendo…' : 'Aplicar'}</button>
      </div>
      {res && (
        <div className="bib-aplicacao">
          <Md>{res.texto}</Md>
          <p className="muted small">
            Fichas citadas: {res.fontes.length ? res.fontes.map((f) => `[${f.id}] ${f.livro}, cap. ${f.capitulo}${f.paginas ? `, p. ${f.paginas}` : ''}`).join(' · ') : 'nenhuma'}
          </p>
          <button type="button" className="btn small" onClick={() => void salvar()}>Salvar na nota</button>
        </div>
      )}
      {info && <p className="muted small">{info}</p>}
      {erro && <p className="err-text small">{erro}</p>}
    </section>
  );
}
