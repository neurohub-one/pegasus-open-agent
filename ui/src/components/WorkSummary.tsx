// "Como cheguei aqui": o que o Pegasus fez para responder (rota, pesquisa, fontes lidas, conferente, tokens).

interface Pesquisa {
  pergunta?: string;
  modo?: string;
  executor?: string;
  buscas?: number;
  paginas_lidas?: number;
  fontes?: { id?: string; url?: string; title?: string }[];
}

interface Meta {
  provider?: string;
  reasoning?: string;
  rota?: string;
  semantica?: boolean;
  usage?: Record<string, number>;
  conferente?: { ok?: boolean; problemas?: unknown[] } | null;
  pesquisa?: Pesquisa[];
  [key: string]: unknown;
}

const n = (v: unknown) => (typeof v === 'number' ? v.toLocaleString('pt-BR') : '0');

export function WorkSummary({ meta }: { meta: Meta }) {
  const pesquisas = Array.isArray(meta.pesquisa) ? meta.pesquisa : [];
  const u = meta.usage || {};
  const tokens = (u.input_tokens || 0) + (u.output_tokens || 0);
  const items: string[] = [];
  if (meta.rota) items.push(`Raciocínio ${meta.reasoning || ''}: ${meta.rota}`.replace('  ', ' '));
  if (meta.semantica) items.push('Buscou nas notas por significado');
  if (meta.conferente) {
    const prob = Array.isArray(meta.conferente.problemas) ? meta.conferente.problemas.length : 0;
    items.push(meta.conferente.ok ? 'Conferente: tudo bate com as notas' : `Conferente: ${prob} afirmação(ões) para conferir`);
  }
  if (tokens) items.push(`${n(u.input_tokens)} tokens de entrada e ${n(u.output_tokens)} de saída`);
  if (!items.length && !pesquisas.length) return null;
  return (
    <details className="work">
      <summary>
        Como cheguei aqui
        {pesquisas.length > 0 && ` · pesquisou ${pesquisas.reduce((a, p) => a + (p.paginas_lidas || 0), 0)} página(s)`}
      </summary>
      <ul>
        {items.map((t, i) => (
          <li key={i}>{t}</li>
        ))}
        {pesquisas.map((p, i) => (
          <li key={`p${i}`}>
            Pesquisa {p.modo || ''} {p.executor ? `(${p.executor})` : ''}: “{p.pergunta}” · {n(p.buscas)} busca(s), {n(p.paginas_lidas)} página(s) lida(s)
            {p.fontes && p.fontes.length > 0 && (
              <ul>
                {p.fontes.map((f, j) => (
                  <li key={j}>
                    {f.id && <span className="muted">[{f.id}] </span>}
                    {f.url && /^https?:\/\//.test(f.url) ? (
                      <a href={f.url} target="_blank" rel="noreferrer noopener">
                        {f.title || f.url}
                      </a>
                    ) : (
                      f.title
                    )}
                  </li>
                ))}
              </ul>
            )}
          </li>
        ))}
      </ul>
    </details>
  );
}
