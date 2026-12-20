import { useCallback, useEffect, useRef, useState } from 'react';
import { api, ApiError, type ItemPasta, type MaosStatus } from '../api';
import { carregarMonaco, linguagemDe } from '../monaco';
import { TerminaisAbertos } from './TerminaisAbertos';
import { LiberarPasta } from './LiberarPasta';
import { RegistroMaosView } from './RegistroMaosView';
import { TerminalPanel } from './TerminalPanel';

interface Aberto {
  caminho: string;
  hash: string | null;
  original: string;
  atual: string;
}

function Arvore({ pasta, nivel, onAbrir, ativo }: { pasta: string; nivel: number; onAbrir: (c: string) => void; ativo: string | null }) {
  const [itens, setItens] = useState<ItemPasta[] | null>(null);
  const [erro, setErro] = useState('');
  const [abertas, setAbertas] = useState<Record<string, boolean>>({});
  useEffect(() => {
    api
      .maosPasta(pasta)
      .then((d) => setItens(d.itens))
      .catch((e: Error) => setErro(e.message));
  }, [pasta]);
  if (erro) return <div className="err-text small" style={{ paddingLeft: nivel * 12 }}>{erro}</div>;
  if (!itens) return <div className="muted small" style={{ paddingLeft: nivel * 12 }}>…</div>;
  return (
    <ul className="tree">
      {itens.map((it) => {
        const caminho = `${pasta}/${it.nome}`;
        return (
          <li key={it.nome}>
            {it.tipo === 'pasta' ? (
              <>
                <button type="button" className="tree-item" style={{ paddingLeft: 6 + nivel * 12 }} onClick={() => setAbertas((a) => ({ ...a, [it.nome]: !a[it.nome] }))}>
                  {abertas[it.nome] ? '▾' : '▸'} {it.nome}
                </button>
                {abertas[it.nome] && <Arvore pasta={caminho} nivel={nivel + 1} onAbrir={onAbrir} ativo={ativo} />}
              </>
            ) : (
              <button type="button" className={'tree-item' + (ativo === caminho ? ' active' : '')} style={{ paddingLeft: 6 + nivel * 12 }} onClick={() => onAbrir(caminho)} title={caminho}>
                {it.nome}
              </button>
            )}
          </li>
        );
      })}
    </ul>
  );
}

/** Terminal real e editor de código (Monaco) dentro do app, nas pastas permitidas. */
export function ComputerView() {
  const [status, setStatus] = useState<MaosStatus | null>(null);
  const [erro, setErro] = useState('');
  const [info, setInfo] = useState('');
  const [aberto, setAberto] = useState<Aberto | null>(null);
  const [pastaTerm, setPastaTerm] = useState('');
  const [mostrarTerm, setMostrarTerm] = useState(true);
  const host = useRef<HTMLDivElement>(null);
  const editor = useRef<import('monaco-editor/editor/editor.api').editor.IStandaloneCodeEditor | null>(null);
  const abertoRef = useRef<Aberto | null>(null);
  abertoRef.current = aberto;

  useEffect(() => {
    api
      .maosStatus()
      .then((s) => {
        setStatus(s);
        setPastaTerm(s.pastas[0]?.nome || '');
      })
      .catch((e: Error) => setErro(e.message));
  }, []);

  const salvar = useCallback(async () => {
    const a = abertoRef.current;
    if (!a) return;
    setErro('');
    try {
      const r = await api.maosSalvar(a.caminho, a.atual, a.hash);
      setAberto({ ...a, hash: r.hash, original: a.atual });
      setInfo(`Salvo: ${a.caminho}`);
    } catch (e) {
      setErro(e instanceof ApiError ? e.message : (e as Error).message);
    }
  }, []);

  // Cria o editor uma vez; o conteúdo é trocado quando outro arquivo abre.
  useEffect(() => {
    if (!host.current || !status?.ativo) return;
    let vivo = true;
    let ed: typeof editor.current = null;
    void carregarMonaco().then((monaco) => {
      if (!vivo || !host.current) return;
      ed = monaco.editor.create(host.current, {
        value: '',
        theme: 'vs-dark',
        automaticLayout: true,
        minimap: { enabled: false },
        fontSize: 13,
        scrollBeyondLastLine: false,
        readOnly: true,
      });
      editor.current = ed;
      ed.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyS, () => void salvar());
      ed.onDidChangeModelContent(() => {
        const a = abertoRef.current;
        if (a && ed && ed.getValue() !== a.atual) setAberto({ ...a, atual: ed.getValue() });
      });
    });
    return () => {
      vivo = false;
      ed?.dispose();
      editor.current = null;
    };
  }, [status?.ativo, salvar]);

  useEffect(() => {
    const ed = editor.current;
    if (!ed) return;
    void carregarMonaco().then((monaco) => {
      if (!aberto) {
        ed.updateOptions({ readOnly: true });
        return;
      }
      const model = ed.getModel();
      if (model && ed.getValue() !== aberto.atual) ed.setValue(aberto.atual);
      if (model) monaco.editor.setModelLanguage(model, linguagemDe(aberto.caminho));
      ed.updateOptions({ readOnly: false });
    });
    // só quando muda o arquivo aberto (não a cada tecla)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [aberto?.caminho, aberto?.hash, status?.ativo]);

  const abrir = async (caminho: string) => {
    if (aberto && aberto.atual !== aberto.original && !window.confirm('Há alterações não salvas neste arquivo. Descartar?')) return;
    setErro('');
    setInfo('');
    try {
      const a = await api.maosAbrir(caminho);
      setAberto({ caminho: a.caminho, hash: a.hash, original: a.conteudo, atual: a.conteudo });
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  if (!status) return <div className="doc">{erro ? <div className="error">{erro}</div> : <p className="muted">Carregando…</p>}</div>;
  if (!status.ativo)
    return (
      <div className="doc">
        <h2>Terminal e editor</h2>
        <p className="muted">
          Para usar, libere ao menos uma pasta. O terminal e o editor só abrem dentro das pastas permitidas.
        </p>
        <LiberarPasta rotulo="Cole o caminho da pasta" onLiberada={() => api.maosStatus().then(setStatus)} />
        <RegistroMaosView />
      </div>
    );
  const sujo = !!aberto && aberto.atual !== aberto.original;
  return (
    <div className="computer">
      <aside className="computer-tree" aria-label="Arquivos">
        {status.pastas.map((p) => (
          <details key={p.nome} open={status.pastas.length === 1}>
            <summary>{p.nome}</summary>
            <Arvore pasta={p.nome} nivel={0} onAbrir={(c) => void abrir(c)} ativo={aberto?.caminho || null} />
          </details>
        ))}
      </aside>
      <section className="computer-main">
        <div className="computer-bar">
          <span className="doc-path">{aberto ? aberto.caminho + (sujo ? ' ●' : '') : 'Escolha um arquivo à esquerda'}</span>
          <div className="spacer" />
          {erro && <span className="err-text small">{erro}</span>}
          {info && !erro && <span className="muted small">{info}</span>}
          <button type="button" className="btn small" onClick={() => void salvar()} disabled={!sujo}>
            Salvar (Ctrl+S)
          </button>
          <button type="button" className="btn ghost small" onClick={() => setMostrarTerm((v) => !v)}>
            {mostrarTerm ? 'Esconder terminal' : 'Mostrar terminal'}
          </button>
        </div>
        <TerminaisAbertos />
        <RegistroMaosView />
        <div className="computer-editor" ref={host} />
        {mostrarTerm && (
          <div className="computer-term">
            {status.pastas.length > 1 && (
              <select aria-label="Pasta do terminal" value={pastaTerm} onChange={(e) => setPastaTerm(e.target.value)}>
                {status.pastas.map((p) => (
                  <option key={p.nome} value={p.nome}>
                    {p.nome}
                  </option>
                ))}
              </select>
            )}
            <TerminalPanel pasta={pastaTerm} />
          </div>
        )}
      </section>
    </div>
  );
}
