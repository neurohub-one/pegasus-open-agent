import { useEffect, useRef, useState } from 'react';
import type { Mode } from '../api';

/** Provedor que pode responder: `ok` = tem chave no .env. */
export interface ProvedorOpcao {
  id: string;
  nome: string;
  ok: boolean;
}

export interface Atalho {
  id: string;
  nome: string;
  abrir: () => void;
}

export interface OpcoesProps {
  provedores: ProvedorOpcao[];
  provedor: string;
  onProvedor: (id: string) => void;
  pesquisa: boolean;
  onPesquisa: (on: boolean) => void;
  atalhos?: Atalho[];
}

interface Props extends OpcoesProps {
  mode: Mode;
  onMode: (m: Mode) => void;
  modos: { id: string; nome: string; resumo: string }[];
  modoConversa: string;
  onModoConversa: (id: string) => void;
  thinkMore: boolean;
  onThinkMore: (on: boolean) => void;
  onFixarNota: () => void;
}

/** Menu "+" da caixa de mensagem: todas as opções da próxima mensagem num lugar só. */
export function OpcoesMenu(p: Props) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const btn = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const fora = (e: MouseEvent) => {
      if (!box.current?.contains(e.target as Node) && !btn.current?.contains(e.target as Node)) setOpen(false);
    };
    const esc = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setOpen(false);
        btn.current?.focus();
      }
    };
    document.addEventListener('mousedown', fora);
    document.addEventListener('keydown', esc);
    return () => {
      document.removeEventListener('mousedown', fora);
      document.removeEventListener('keydown', esc);
    };
  }, [open]);

  const fechar = (fn: () => void) => () => {
    fn();
    setOpen(false);
  };

  return (
    <div className="opcoes">
      <button
        ref={btn}
        type="button"
        className={'mini-btn opcoes-btn' + (open ? ' on' : '')}
        aria-expanded={open}
        aria-controls="opcoes-menu"
        aria-label="Mais opções"
        title="Mais opções: modelo, olhar, pesquisa e atalhos"
        onClick={() => setOpen(!open)}
      >
        +
      </button>
      {open && (
        <div ref={box} id="opcoes-menu" className="opcoes-menu" role="dialog" aria-label="Opções da mensagem">
          <section>
            <h4>Quem responde</h4>
            <div className="opcoes-lista">
              <button type="button" aria-pressed={p.provedor === 'auto'} onClick={() => p.onProvedor('auto')}>
                Automático <small>segue Configurações e a cota</small>
              </button>
              {p.provedores.map((x) => (
                <button
                  key={x.id}
                  type="button"
                  aria-pressed={p.provedor === x.id}
                  disabled={!x.ok}
                  onClick={() => p.onProvedor(x.id)}
                  title={x.ok ? undefined : 'Sem chave: configure em Configurações'}
                >
                  {x.nome} {!x.ok && <small>sem chave</small>}
                </button>
              ))}
            </div>
          </section>
          <section>
            <h4>Tipo de resposta</h4>
            <div className="opcoes-lista">
              <button type="button" aria-pressed={p.mode === 'rapido' && !p.modoConversa} onClick={() => p.onMode('rapido')}>
                Rápido <small>conversa normal</small>
              </button>
              <button type="button" aria-pressed={p.mode === 'avaliar' && !p.modoConversa} onClick={() => p.onMode('avaliar')}>
                Avaliar <small>notas e placar da matriz</small>
              </button>
              <button type="button" aria-pressed={p.thinkMore} onClick={() => p.onThinkMore(!p.thinkMore)}>
                Pensar mais <small>raciocínio longo, mais lento</small>
              </button>
            </div>
          </section>
          {p.modos.length > 0 && (
            <section>
              <h4>Olhar</h4>
              <div className="opcoes-lista">
                <button type="button" aria-pressed={!p.modoConversa} onClick={() => p.onModoConversa('')}>
                  Normal
                </button>
                {p.modos.map((m) => (
                  <button key={m.id} type="button" aria-pressed={p.modoConversa === m.id} onClick={() => p.onModoConversa(m.id)} title={m.resumo}>
                    {m.nome}
                  </button>
                ))}
              </div>
            </section>
          )}
          <section>
            <h4>Ferramentas</h4>
            <div className="opcoes-lista">
              <button type="button" aria-pressed={p.pesquisa} onClick={() => p.onPesquisa(!p.pesquisa)}>
                Pesquisa na web <small>{p.pesquisa ? 'ligada quando o SearXNG responde' : 'desligada'}</small>
              </button>
              <button type="button" onClick={fechar(p.onFixarNota)}>
                Fixar nota do Vault <small>o mesmo que digitar @</small>
              </button>
            </div>
          </section>
          {p.atalhos && p.atalhos.length > 0 && (
            <section>
              <h4>Abrir</h4>
              <div className="opcoes-lista">
                {p.atalhos.map((a) => (
                  <button key={a.id} type="button" onClick={fechar(a.abrir)}>
                    {a.nome}
                  </button>
                ))}
              </div>
            </section>
          )}
        </div>
      )}
    </div>
  );
}
