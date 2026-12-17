// Gráficos (ECharts) e esquemas (Mermaid) dentro das respostas. As bibliotecas só são baixadas
// quando uma resposta tem um bloco ```grafico ou ```mermaid.
import { useEffect, useRef, useState } from 'react';
import { chartOptions, parseChart } from '../visual';

function themeVars() {
  const cs = getComputedStyle(document.documentElement);
  const v = (name: string, fb: string) => cs.getPropertyValue(name).trim() || fb;
  return { text: v('--text', '#fff'), muted: v('--text-muted', '#aaa'), border: v('--border', '#333'), font: v('--font', 'sans-serif') };
}

async function loadEcharts() {
  const [core, charts, comps, renderers] = await Promise.all([
    import('echarts/core'),
    import('echarts/charts'),
    import('echarts/components'),
    import('echarts/renderers'),
  ]);
  core.use([
    charts.BarChart, charts.LineChart, charts.PieChart, charts.ScatterChart,
    comps.GridComponent, comps.TooltipComponent, comps.LegendComponent, comps.TitleComponent, comps.ToolboxComponent,
    renderers.CanvasRenderer,
  ]);
  return core;
}

export function Grafico({ source }: { source: string }) {
  const box = useRef<HTMLDivElement>(null);
  const parsed = parseChart(source);
  const [loadError, setLoadError] = useState('');

  useEffect(() => {
    if (!('spec' in parsed) || !box.current) return;
    let chart: { dispose: () => void; resize: () => void } | null = null;
    let alive = true;
    const el = box.current;
    const ro = new ResizeObserver(() => chart?.resize());
    loadEcharts()
      .then((echarts) => {
        if (!alive) return;
        const c = echarts.init(el, undefined, { renderer: 'canvas' });
        c.setOption(chartOptions(parsed.spec, themeVars()) as never);
        chart = c;
        ro.observe(el);
      })
      .catch(() => alive && setLoadError('Não consegui carregar a biblioteca de gráficos.'));
    return () => {
      alive = false;
      ro.disconnect();
      chart?.dispose();
    };
  }, [source]); // o gráfico só muda quando o texto do bloco muda

  if ('error' in parsed) return <Fallback lang="grafico" source={source} note={parsed.error} />;
  if (loadError) return <Fallback lang="grafico" source={source} note={loadError} />;
  return <div className="visual chart" ref={box} role="img" aria-label={parsed.spec.titulo || 'Gráfico'} />;
}

let mermaidReady: Promise<typeof import('mermaid').default> | null = null;
let seq = 0;

function loadMermaid() {
  mermaidReady ??= import('mermaid').then((m) => {
    const cs = getComputedStyle(document.documentElement);
    const v = (name: string, fb: string) => cs.getPropertyValue(name).trim() || fb;
    // Cores do tema atual (padrão: preto e branco). Hex puro: o Mermaid não aceita rgba() em todas as variáveis.
    m.default.initialize({
      startOnLoad: false,
      securityLevel: 'strict',
      theme: 'base',
      fontFamily: v('--font', 'sans-serif'),
      themeVariables: {
        darkMode: true,
        background: v('--bg-surface', '#0e0f12'),
        primaryColor: v('--bg-elevated', '#15171c'),
        primaryTextColor: v('--text', '#ffffff'),
        primaryBorderColor: '#8a8f98',
        lineColor: '#8a8f98',
        secondaryColor: v('--bg-hover', '#1b1d23'),
        tertiaryColor: v('--bg-surface', '#0e0f12'),
        edgeLabelBackground: v('--bg-surface', '#0e0f12'),
      },
    });
    return m.default;
  });
  return mermaidReady;
}

export function Esquema({ source }: { source: string }) {
  const [svg, setSvg] = useState('');
  const [error, setError] = useState('');
  useEffect(() => {
    let alive = true;
    setError('');
    loadMermaid()
      .then((mermaid) => mermaid.render(`esquema-${++seq}`, source))
      .then((r) => alive && setSvg(r.svg))
      .catch(() => alive && setError('Não consegui desenhar este esquema.'));
    return () => {
      alive = false;
    };
  }, [source]);
  if (error) return <Fallback lang="mermaid" source={source} note={error} />;
  if (!svg) return <div className="visual loading">Desenhando o esquema…</div>;
  // securityLevel "strict": o Mermaid limpa o SVG (DOMPurify) antes de devolver.
  return <div className="visual diagram" dangerouslySetInnerHTML={{ __html: svg }} />;
}

function Fallback({ lang, source, note }: { lang: string; source: string; note: string }) {
  return (
    <div className="visual-fallback">
      <span className="err-text">{note}</span>
      <pre>
        <code className={`language-${lang}`}>{source}</code>
      </pre>
    </div>
  );
}
