import { useCallback, useEffect, useRef, useState } from 'react';
import { api, type ClaudeCodeStatus, type PastaEfetiva } from '../api';
import { eAtalhoDock, lerDock, limitarAltura, salvarDock, type DockEstado } from '../terminalws';
import { TerminalPanel, type EstadoTerminal } from './TerminalPanel';

/** Fase 6: terminal da conversa ou do projeto, encaixado embaixo (como no VS Code), na pasta vinculada. */
const SELO_CLASSE: Record<string, string> = { assinatura: 'ok', sem_login: 'warn', api: 'erro', desconhecido: 'warn', nao_instalado: 'warn' };

/** `onEnviarConversa`: põe o trecho selecionado no campo de mensagem, para revisar antes de mandar (N5). */
export function TerminalDock(p: {
  chave: string | null;
  versao?: number;
  onEnviarConversa?: (texto: string) => void;
  /** Muda de valor para abrir o terminal por fora (menu "+" da conversa). */
  abrirSinal?: number;
  /** PowerShell ou Git Bash (Configurações); trocar reinicia o shell na mesma pasta. */
  shell?: string;
  onShell?: (shell: 'powershell' | 'gitbash') => Promise<void> | void;
  /** Sem pasta: abre a escolha da pasta da conversa. */
  onEscolherPasta?: () => void;
}) {
  const [dock, setDock] = useState<DockEstado>(() => lerDock());
  const [info, setInfo] = useState<PastaEfetiva | null>(null);
  const [estado, setEstado] = useState<{ estado: EstadoTerminal; erro: string; escritor: boolean }>({ estado: 'conectando', erro: '', escritor: true });
  const [reabrir, setReabrir] = useState(0);
  const [assumirSinal, setAssumirSinal] = useState(0);
  const [claudeSinal, setClaudeSinal] = useState<{ continuar: boolean; n: number; programa?: 'claude' | 'opencode' } | null>(null);
  const [claude, setClaude] = useState<ClaudeCodeStatus | null>(null);
  const [selecao, setSelecao] = useState('');

  useEffect(() => {
    if (!dock.aberto || !p.chave) return;
    api.claudeCode().then(setClaude).catch(() => setClaude(null));
  }, [dock.aberto, p.chave, claudeSinal?.n]);

  const abrirClaude = (continuar: boolean) => setClaudeSinal((c) => ({ continuar, n: (c?.n || 0) + 1 }));
  const abrirOpencode = () => setClaudeSinal((c) => ({ continuar: false, n: (c?.n || 0) + 1, programa: 'opencode' }));
  // Só abre por fora quando o sinal MUDA depois de montar (trocar de conversa remonta o terminal com o sinal antigo).
  const sinalInicial = useRef(p.abrirSinal);
  useEffect(() => {
    if (!p.abrirSinal || p.abrirSinal === sinalInicial.current) return;
    sinalInicial.current = undefined;
    setDock((d) => {
      const n = { ...d, aberto: true };
      salvarDock(n);
      return n;
    });
  }, [p.abrirSinal]);
  const trocarShell = async (shell: 'powershell' | 'gitbash') => {
    await p.onShell?.(shell);
    await encerrar(() => setReabrir((n) => n + 1));
  };
  const enviarTrecho = async () => {
    if (!selecao.trim() || !p.onEnviarConversa) return;
    p.onEnviarConversa(await api.trechoTerminal(selecao));
  };

  const encerrar = async (depois?: () => void) => {
    try {
      if (p.chave) await api.encerrarTerminal(p.chave);
    } catch {
      // já estava encerrado
    }
    depois?.();
  };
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
  const rotuloEstado =
    estado.estado === 'aberto'
      ? estado.escritor
        ? 'conectado'
        : 'só olhando (outra janela escreve)'
      : estado.estado === 'conectando'
        ? 'conectando…'
        : estado.estado === 'reconectando'
          ? 'reconectando…'
          : 'encerrado';
  const podeAbrir = !!p.chave && !!info && !info.erro;
  // Fechado, o terminal não ocupa a tela: abre pelo ícone do topo, pelo "+" ou com Ctrl+'.
  if (!dock.aberto || !p.chave) return null;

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
        {dock.aberto && podeAbrir && claude && (
          <span className={'selo-claude ' + SELO_CLASSE[claude.selo]} title={claude.texto}>
            Claude Code: {claude.selo === 'assinatura' ? 'assinatura' : claude.selo === 'sem_login' ? 'sem login' : claude.selo === 'api' ? 'chave de API' : claude.selo === 'nao_instalado' ? 'não instalado' : '?'}
          </span>
        )}
        <div className="spacer" />
        {dock.aberto && podeAbrir && p.onShell && (
          <select
            className="term-shell"
            aria-label="Terminal"
            value={p.shell || 'powershell'}
            onChange={(e) => void trocarShell(e.target.value as 'powershell' | 'gitbash')}
            title="Trocar o terminal reinicia o shell na mesma pasta"
          >
            <option value="powershell">PowerShell</option>
            <option value="gitbash">Git Bash</option>
          </select>
        )}
        {dock.aberto && podeAbrir && estado.estado === 'aberto' && estado.escritor && claude?.instalado && (
          <button type="button" className="btn small" onClick={() => abrirClaude(false)} title="Escreve `claude` neste terminal (usa a sua assinatura)">
            Claude Code
          </button>
        )}
        {dock.aberto && podeAbrir && estado.estado === 'aberto' && estado.escritor && (
          <button type="button" className="btn small" onClick={abrirOpencode} title="Abre o OpenCode neste terminal, na pasta da conversa">
            OpenCode
          </button>
        )}
        {dock.aberto && podeAbrir && claude && !claude.instalado && (
          <a className="btn ghost small" href={claude.doc} target="_blank" rel="noreferrer noopener" title={claude.texto}>
            Como instalar o Claude Code
          </a>
        )}
        {dock.aberto && podeAbrir && p.onEnviarConversa && (
          <button
            type="button"
            className="btn ghost small"
            disabled={!selecao.trim()}
            onClick={() => void enviarTrecho()}
            title="Põe o trecho selecionado no campo de mensagem, sem chaves, para você revisar antes de mandar"
          >
            Enviar para a conversa
          </button>
        )}
        {dock.aberto && podeAbrir && estado.estado === 'aberto' && !estado.escritor && (
          <button type="button" className="btn small" onClick={() => setAssumirSinal((n) => n + 1)} title="Esta janela passa a escrever no terminal">
            Assumir
          </button>
        )}
        {dock.aberto && podeAbrir && (
          <>
            <button
              type="button"
              className="btn ghost small"
              onClick={() => void encerrar(() => setReabrir((n) => n + 1))}
              title="Fecha este shell (e o que rodava nele) e abre outro na mesma pasta"
            >
              {estado.estado === 'fechado' ? 'Abrir de novo' : 'Reiniciar'}
            </button>
            {estado.estado !== 'fechado' && (
              <button type="button" className="btn ghost small" onClick={() => void encerrar()} title="Fecha o shell e tudo o que rodava nele">
                Encerrar
              </button>
            )}
          </>
        )}
      </div>
      {dock.aberto && info?.erro && (
        <div className="err-text small term-erro">
          {info.erro.includes('pasta permitida') ? 'Vincule uma pasta a esta conversa para abrir o terminal nela.' : info.erro}
          {p.onEscolherPasta && (
            <button type="button" className="btn small" onClick={p.onEscolherPasta}>Escolher a pasta</button>
          )}
        </div>
      )}
      {dock.aberto && podeAbrir && claude && claude.selo === 'api' && <div className="err-text small term-erro">{claude.texto}</div>}
      {dock.aberto && podeAbrir && (
        <TerminalPanel
          key={p.chave}
          pasta={pasta}
          chave={p.chave!}
          semBarra
          reabrir={reabrir}
          assumirSinal={assumirSinal}
          claudeSinal={claudeSinal}
          onSelecao={setSelecao}
          onEstado={(e, erro, escritor) => setEstado({ estado: e, erro, escritor })}
        />
      )}
    </div>
  );
}
