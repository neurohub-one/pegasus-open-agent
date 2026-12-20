import { useCallback, useEffect, useRef, useState } from 'react';
import { api, type PastaEfetiva } from '../api';
import { eAtalhoDock, lerDock, limitarAltura, salvarDock, type DockEstado } from '../terminalws';
import { TerminalPanel } from './TerminalPanel';

/** Fase 6: terminal da conversa ou do projeto, encaixado embaixo (como no VS Code), na pasta vinculada. */
export function TerminalDock(p: { chave: string | null; versao?: number }) {
  const [dock, setDock] = useState<DockEstado>(() => lerDock());
  const [info, setInfo] = useState<PastaEfetiva | null>(null);
  const [estado, setEstado] = useState<{ estado: string; erro: string }>({ estado: 'conectando', erro: '' });
  const [reabrir, setReabrir] = useState(0);
  const arrasto = useRef<{ y: number; h: number } | null>(null);

  const mudar = useCallback((d: DockEstado) => {
    setDock(d);
    salvarDock(d);
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!eAtalhoDock(e)) return;
      e.preventDefault();
      setDock((d) => {
        const n = { ...d, aberto: !d.aberto };
        salvarDock(n);
        return n;
      });
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  useEffect(() => {
    setInfo(null);
    if (!p.chave) return;
    api.pastaTerminal(p.chave).then(setInfo).catch(() => setInfo(null));
  }, [p.chave, p.versao]);

  const inicioArrasto = (e: React.PointerEvent) => {
    arrasto.current = { y: e.clientY, h: dock.altura };
    (e.target as HTMLElement).setPointerCapture(e.pointerId);
  };
  const moverArrasto = (e: React.PointerEvent) => {
    if (!arrasto.current) return;
    setDock((d) => ({ ...d, altura: limitarAltura(arrasto.current!.h + arrasto.current!.y - e.clientY, window.innerHeight) }));
  };
  const fimArrasto = () => {
    if (!arrasto.current) return;
    arrasto.current = null;
    salvarDock(dock);
  };

  const pasta = info?.pasta || '';
  const rotuloEstado = estado.estado === 'aberto' ? 'conectado' : estado.estado === 'conectando' ? 'conectando…' : 'encerrado';
  const podeAbrir = !!p.chave && !!info && !info.erro;

  return (
    <div className={'term-dock' + (dock.aberto && p.chave ? ' aberto' : '')} style={dock.aberto && p.chave ? { height: dock.altura } : undefined}>
      {dock.aberto && p.chave && (
        <div
          className="term-dock-alca"
          role="separator"
          aria-orientation="horizontal"
          aria-label="Altura do terminal"
          onPointerDown={inicioArrasto}
          onPointerMove={moverArrasto}
          onPointerUp={fimArrasto}
        />
      )}
      <div className="term-bar">
        <button type="button" className="link small" onClick={() => mudar({ ...dock, aberto: !dock.aberto })} title="Ctrl+'">
          {dock.aberto ? '▾' : '▸'} Terminal
        </button>
        <span className="muted small">
          {pasta ? (
            <>
              em <code>{pasta}</code>
              {info?.origem === 'projeto' ? ' (do projeto)' : ''}
              {info && !info.vinculada ? ' · sem pasta vinculada' : ''}
            </>
          ) : p.chave ? (
            ''
          ) : (
            'mande a primeira mensagem para a conversa ganhar um terminal'
          )}
          {dock.aberto && podeAbrir ? ` · ${rotuloEstado}` : ''}
        </span>
        <div className="spacer" />
        {dock.aberto && podeAbrir && (
          <button type="button" className="btn ghost small" onClick={() => setReabrir((n) => n + 1)} title="Fecha este shell e abre outro na mesma pasta">
            Reiniciar
          </button>
        )}
      </div>
      {dock.aberto && info?.erro && <div className="err-text small term-erro">{info.erro}</div>}
      {dock.aberto && podeAbrir && (
        <TerminalPanel
          key={p.chave}
          pasta={pasta}
          chave={p.chave!}
          semBarra
          reabrir={reabrir}
          onEstado={(e, erro) => setEstado({ estado: e, erro })}
        />
      )}
    </div>
  );
}
