import { useEffect, useRef, useState } from 'react';
import { Terminal } from '@xterm/xterm';
import { FitAddon } from '@xterm/addon-fit';
import '@xterm/xterm/css/xterm.css';
import { assumir, entrada, esperaReconexao, interpretar, pedirClaude, pedirOpencode, redimensionar, urlTerminal } from '../terminalws';

export type EstadoTerminal = 'conectando' | 'aberto' | 'reconectando' | 'fechado';

interface Props {
  /** Apelido da pasta permitida onde o terminal começa (ou a pasta efetiva, só para mostrar). */
  pasta: string;
  /** Fase 6: terminal da conversa ou do projeto (`chat:<id>`, `projeto:<id>`). O shell vive no servidor:
   * se a conexão cair, a tela reconecta e recebe o histórico. */
  chave?: string;
  /** Sem a barra própria (o painel encaixado tem a dele). */
  semBarra?: boolean;
  onEstado?: (estado: EstadoTerminal, erro: string, escritor: boolean) => void;
  /** Muda para reabrir o terminal. */
  reabrir?: number;
  /** Muda para esta janela assumir a escrita. */
  assumirSinal?: number;
  /** Fase 6 (N4): botão Claude Code (o servidor escreve `claude` ou `claude --continue`). */
  claudeSinal?: { continuar: boolean; n: number; programa?: 'claude' | 'opencode' } | null;
  /** Fase 6 (N5): o trecho selecionado agora no terminal. */
  onSelecao?: (texto: string) => void;
}

/** PowerShell real dentro do app. O que você digita roda direto: é o terminal do seu computador. */
export function TerminalPanel({ pasta, chave, semBarra, onEstado, reabrir: reabrirFora = 0, assumirSinal = 0, claudeSinal, onSelecao }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const [estado, setEstado] = useState<EstadoTerminal>('conectando');
  const [erro, setErro] = useState('');
  const [escritor, setEscritor] = useState(true);
  const [reabrir, setReabrir] = useState(0);
  const onSelecaoRef = useRef(onSelecao);
  onSelecaoRef.current = onSelecao;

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
    let vivo = true;
    let tentativa = 0;
    let timer: number | undefined;
    let acabou = false; // o servidor mandou `fim` ou `erro`: não reconecta sozinho

    const conectar = () => {
      const ws = new WebSocket(urlTerminal(pasta, window.location, chave));
      wsRef.current = ws;
      ws.onopen = () => {
        tentativa = 0;
        setEstado('aberto');
        setErro('');
        ws.send(redimensionar(term.cols, term.rows));
        term.focus();
      };
      ws.onmessage = (ev) => {
        const m = interpretar(String(ev.data));
        if (m.tipo === 'saida') term.write(m.texto);
        else if (m.tipo === 'sessao') {
          term.reset(); // o histórico vem logo depois, inteiro
          setEscritor(m.escritor);
        } else if (m.tipo === 'papel') setEscritor(m.escritor);
        else if (m.tipo === 'erro') {
          acabou = true;
          setErro(m.mensagem);
        } else {
          acabou = true;
          setEstado('fechado');
        }
      };
      ws.onclose = () => {
        if (!vivo) return;
        if (chave && !acabou) {
          setEstado('reconectando');
          timer = window.setTimeout(conectar, esperaReconexao(tentativa++));
        } else setEstado('fechado');
      };
      ws.onerror = () => {
        if (!chave) setErro('Não foi possível abrir o terminal. O servidor está rodando?');
      };
    };
    conectar();
    const dados = term.onData((d) => wsRef.current?.readyState === WebSocket.OPEN && wsRef.current.send(entrada(d)));
    const sel = term.onSelectionChange(() => onSelecaoRef.current?.(term.getSelection()));
    const tam = term.onResize(({ cols, rows }) => wsRef.current?.readyState === WebSocket.OPEN && wsRef.current.send(redimensionar(cols, rows)));
    const obs = new ResizeObserver(ajustar);
    obs.observe(host.current);
    return () => {
      vivo = false;
      window.clearTimeout(timer);
      obs.disconnect();
      dados.dispose();
      sel.dispose();
      tam.dispose();
      const ws = wsRef.current;
      if (ws) {
        ws.onclose = null;
        ws.close();
      }
      wsRef.current = null;
      term.dispose();
    };
  }, [pasta, chave, reabrir, reabrirFora]);

  useEffect(() => onEstado?.(estado, erro, escritor), [estado, erro, escritor]);

  useEffect(() => {
    if (assumirSinal && wsRef.current?.readyState === WebSocket.OPEN) wsRef.current.send(assumir());
  }, [assumirSinal]);

  useEffect(() => {
    if (claudeSinal && wsRef.current?.readyState === WebSocket.OPEN) wsRef.current.send(claudeSinal.programa === 'opencode' ? pedirOpencode() : pedirClaude(claudeSinal.continuar));
  }, [claudeSinal?.n]);

  return (
    <div className="term-wrap">
      {!semBarra && (
        <div className="term-bar">
          <span className="muted small">
            Terminal em <code>{pasta}</code> · {estado === 'aberto' ? 'conectado' : estado === 'conectando' ? 'conectando…' : estado === 'reconectando' ? 'reconectando…' : 'encerrado'}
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
