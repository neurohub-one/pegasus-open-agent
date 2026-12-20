import { useEffect, useRef, useState } from 'react';
import { Terminal } from '@xterm/xterm';
import { FitAddon } from '@xterm/addon-fit';
import '@xterm/xterm/css/xterm.css';
import { entrada, interpretar, redimensionar, urlTerminal } from '../terminalws';

interface Props {
  /** Apelido da pasta permitida onde o terminal começa (ou a pasta efetiva, só para mostrar). */
  pasta: string;
  /** Fase 6: terminal da conversa ou do projeto (`chat:<id>`, `projeto:<id>`). */
  chave?: string;
  /** Sem a barra própria (o painel encaixado tem a dele). */
  semBarra?: boolean;
  onEstado?: (estado: 'conectando' | 'aberto' | 'fechado', erro: string) => void;
  /** Muda para reabrir o terminal. */
  reabrir?: number;
}

/** PowerShell real dentro do app. O que você digita roda direto: é o terminal do seu computador. */
export function TerminalPanel({ pasta, chave, semBarra, onEstado, reabrir: reabrirFora = 0 }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const [estado, setEstado] = useState<'conectando' | 'aberto' | 'fechado'>('conectando');
  const [erro, setErro] = useState('');
  const [reabrir, setReabrir] = useState(0);

  useEffect(() => {
    if (!host.current) return;
    setEstado('conectando');
    setErro('');
    const term = new Terminal({
      fontFamily: 'Consolas, "Cascadia Mono", monospace',
      fontSize: 13,
      cursorBlink: true,
      theme: { background: '#0a0a0c', foreground: '#e6e6e6' },
      scrollback: 5000,
    });
    const fit = new FitAddon();
    term.loadAddon(fit);
    term.open(host.current);
    const ajustar = () => {
      try {
        fit.fit();
      } catch {
        // painel ainda sem tamanho
      }
    };
    ajustar();
    const ws = new WebSocket(urlTerminal(pasta, window.location, chave));
    ws.onopen = () => {
      setEstado('aberto');
      ws.send(redimensionar(term.cols, term.rows));
      term.focus();
    };
    ws.onmessage = (ev) => {
      const m = interpretar(String(ev.data));
      if (m.tipo === 'saida') term.write(m.texto);
      else if (m.tipo === 'erro') setErro(m.mensagem);
      else setEstado('fechado');
    };
    ws.onclose = () => setEstado('fechado');
    ws.onerror = () => setErro('Não foi possível abrir o terminal. O servidor está rodando?');
    const dados = term.onData((d) => ws.readyState === WebSocket.OPEN && ws.send(entrada(d)));
    const tam = term.onResize(({ cols, rows }) => ws.readyState === WebSocket.OPEN && ws.send(redimensionar(cols, rows)));
    const obs = new ResizeObserver(ajustar);
    obs.observe(host.current);
    return () => {
      obs.disconnect();
      dados.dispose();
      tam.dispose();
      ws.onclose = null;
      ws.close();
      term.dispose();
    };
  }, [pasta, chave, reabrir, reabrirFora]);

  useEffect(() => onEstado?.(estado, erro), [estado, erro]);

  return (
    <div className="term-wrap">
      {!semBarra && (
      <div className="term-bar">
        <span className="muted small">
          Terminal em <code>{pasta}</code> · {estado === 'aberto' ? 'conectado' : estado === 'conectando' ? 'conectando…' : 'encerrado'}
        </span>
        <div className="spacer" />
        {estado === 'fechado' && (
          <button type="button" className="btn ghost small" onClick={() => setReabrir((n) => n + 1)}>
            Abrir de novo
          </button>
        )}
      </div>
      )}
      {erro && <div className="err-text small term-erro">{erro}</div>}
      <div className="term-host" ref={host} />
    </div>
  );
}
