// Markdown das respostas e notas. Blocos ```grafico e ```mermaid viram visual (fora do streaming).
// Um ```json (ou bloco sem linguagem) com um gráfico válido também vira gráfico.
import type { ReactNode } from 'react';
import Markdown, { type Components } from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { isChartBlock } from '../visual';
import { Esquema, Grafico } from './Visual';

function text(children: ReactNode): string {
  return String(Array.isArray(children) ? children.join('') : (children ?? '')).replace(/\n$/, '');
}

function components(live: boolean): Components {
  return {
    // O <pre> fica por conta do `code` abaixo, para o visual não nascer dentro de um bloco de código.
    pre: ({ children }) => <>{children}</>,
    code: ({ className, children }) => {
      const lang = /language-(\w+)/.exec(className || '')?.[1];
      const src = text(children);
      const block = !!lang || src.includes('\n');
      if (!block) return <code>{children}</code>;
      // Resiliência: o modelo às vezes escreve o gráfico em ```json (ou sem linguagem). Se o JSON passa
      // na validação do gráfico (tipo válido + séries com números), desenha igual a um ```grafico.
      if (!live && isChartBlock(lang, src)) return <Grafico source={src} />;
      if (!live && lang === 'mermaid') return <Esquema source={src} />;
      return (
        <pre>
          <code className={className}>{src}</code>
        </pre>
      );
    },
  };
}

const STATIC = components(false);
const LIVE = components(true);

/** Sem HTML cru: react-markdown não interpreta tags, só Markdown. */
export function Md({ children, live = false }: { children: string; live?: boolean }) {
  return (
    <Markdown remarkPlugins={[remarkGfm]} components={live ? LIVE : STATIC}>
      {children}
    </Markdown>
  );
}
