import { useEffect, useRef, useState } from 'react';
import { PROVIDER_NAMES, type Mode, type OcAgent } from '../api';
import { findMention, mentionCandidates, removeMention, type NoteRef } from '../mention';
import { micErrorMessage, startRecording, transcribe, type Recording } from '../voice';

/** Texto posto no campo por fora (atalhos da tela inicial, próximo passo de uma nota). */
export interface Draft {
  text: string;
  mode?: Mode;
  send?: boolean;
  nonce: number;
}

interface Props {
  busy: boolean;
  autoSendVoice: boolean;
  /** Projeto OpenCode: escolhe o agente no lugar do modo. */
  agents?: OcAgent[];
  agent?: string;
  onAgent?: (id: string) => void;
  onSend: (text: string, mode: Mode) => void;
  onError: (message: string) => void;
  /** Notas do Vault para o @ e as já fixadas nesta mensagem. */
  notes: NoteRef[];
  pinned: NoteRef[];
  onPin: (n: NoteRef) => void;
  onUnpin: (path: string) => void;
  thinkMore: boolean;
  onThinkMore: (on: boolean) => void;
  draft?: Draft | null;
  /** Avisa que o rascunho já foi usado (para não voltar ao remontar). */
  onDraftUsed?: () => void;
  /** Conversa por voz mãos-livres (só fora dos projetos OpenCode). */
  voiceLive?: boolean;
  onVoiceLive?: () => void;
  /** Fase 6: modos de conversa (ângulo de olhar). Vazio = secretária normal. */
  modos?: { id: string; nome: string; resumo: string }[];
  modoConversa?: string;
  onModoConversa?: (id: string) => void;
  /** Menu "+": modelos com chave configurada e o escolhido para as próximas mensagens ('' = automático). */
  provedores?: string[];
  provedor?: string;
  onProvedor?: (id: string) => void;
  onAbrirModos?: () => void;
}

const MODELOS: { id: string; dica: string }[] = [
  { id: '', dica: 'Segue a ordem de Configurações, com reserva se um cair' },
  { id: 'claude', dica: 'Modelo forte, pago por uso' },
  { id: 'gemini', dica: 'Modelo forte, com cota diária' },
  { id: 'groq', dica: 'Gratuito e rápido; recebe a conversa só porque você escolheu' },
];

export function Composer(p: Props) {
  const { busy, autoSendVoice, agents, agent, onAgent, onSend, onError } = p;
  const [text, setText] = useState('');
  const [mode, setMode] = useState<Mode>('rapido');
  const [mention, setMention] = useState<{ start: number; end: number; items: NoteRef[]; index: number } | null>(null);
  const [menu, setMenu] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!menu) return;
    const fora = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) setMenu(false);
    };
    const esc = (e: KeyboardEvent) => e.key === 'Escape' && setMenu(false);
    document.addEventListener('mousedown', fora);
    document.addEventListener('keydown', esc);
    return () => {
      document.removeEventListener('mousedown', fora);
      document.removeEventListener('keydown', esc);
    };
  }, [menu]);

  const fixarNota = () => {
    setMenu(false);
    const el = ref.current;
    const pos = el?.selectionStart ?? text.length;
    const antes = text.slice(0, pos);
    const novo = antes + (antes && !/\s$/.test(antes) ? ' @' : '@') + text.slice(pos);
    const caret = novo.length - (text.length - pos);
    setText(novo);
    requestAnimationFrame(() => {
      el?.focus();
      el?.setSelectionRange(caret, caret);
      updateMention(novo, caret);
    });
  };

  useEffect(() => {
    const d = p.draft;
    if (!d) return;
    p.onDraftUsed?.();
    if (d.mode) setMode(d.mode);
    if (d.send) {
      if (!busy) onSend(d.text, d.mode || mode);
      return;
    }
    setText(d.text);
    requestAnimationFrame(() => {
      const el = ref.current;
      if (!el) return;
      el.focus();
      el.setSelectionRange(d.text.length, d.text.length);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [p.draft?.nonce]);

  const updateMention = (value: string, caret: number | null) => {
    const m = caret == null ? null : findMention(value, caret);
    if (!m) return setMention(null);
    const items = mentionCandidates(p.notes, m.query, p.pinned.map((n) => n.path));
    setMention((old) => ({ start: m.start, end: caret as number, items, index: old && old.index < items.length ? old.index : 0 }));
  };

  const chooseMention = (i: number) => {
    if (!mention) return;
    const note = mention.items[i];
    if (!note) return;
    const r = removeMention(text, mention.start, mention.end);
    setText(r.text);
    setMention(null);
    p.onPin(note);
    requestAnimationFrame(() => {
      ref.current?.focus();
      ref.current?.setSelectionRange(r.caret, r.caret);
    });
  };
  const ref = useRef<HTMLTextAreaElement>(null);
  const rec = useRef<Recording | null>(null);
  const [voice, setVoice] = useState<'idle' | 'recording' | 'transcribing'>('idle');
  const [seconds, setSeconds] = useState(0);

  useEffect(() => {
    if (voice !== 'recording') return;
    setSeconds(0);
    const t = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(t);
  }, [voice]);

  useEffect(() => () => rec.current?.cancel(), []);

  const toggleMic = async () => {
    if (voice === 'recording') {
      rec.current?.stop();
      return;
    }
    if (voice !== 'idle') return;
    try {
      rec.current = await startRecording(async (blob, mime) => {
        rec.current = null;
        if (!blob) {
          setVoice('idle');
          return;
        }
        setVoice('transcribing');
        try {
          const heard = await transcribe(blob, mime);
          if (!heard) {
            onError('Não entendi nada na gravação. Tente falar mais perto do microfone.');
            return;
          }
          const full = text.trimEnd() ? `${text.trimEnd()} ${heard}` : heard;
          if (autoSendVoice && !busy) {
            onSend(full, mode);
            setText('');
          } else {
            setText(full);
            ref.current?.focus();
          }
        } catch (e) {
          onError((e as Error).message);
        } finally {
          setVoice('idle');
        }
      });
      setVoice('recording');
    } catch (e) {
      onError(e instanceof DOMException ? micErrorMessage(e) : (e as Error).message);
      setVoice('idle');
    }
  };

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${el.scrollHeight}px`;
  }, [text]);

  const send = () => {
    const t = text.trim();
    if (!t || busy) return;
    onSend(t, mode);
    setText('');
  };

  return (
    <div className="composer">
      {mention && (
        <div className="mention-pop" id="mention-pop" role="listbox" aria-label="Fixar nota do Vault no contexto">
          <div className="mention-head">@ Fixar nota do Vault no contexto</div>
          {mention.items.map((n, i) => (
            <div
              key={n.path}
              id={`mention-${i}`}
              role="option"
              aria-selected={i === mention.index}
              className={'mention-item' + (i === mention.index ? ' active' : '')}
              onMouseDown={(e) => {
                e.preventDefault();
                chooseMention(i);
              }}
              onMouseMove={() => i !== mention.index && setMention({ ...mention, index: i })}
              title={n.path}
            >
              <span>{n.title}</span>
              <small>{n.folder || n.path}</small>
            </div>
          ))}
          {!mention.items.length && <div className="mention-empty">Nenhuma nota encontrada.</div>}
        </div>
      )}
      <div className="composer-box">
        {p.pinned.length > 0 && (
          <div className="chips pinned-chips" aria-label="Notas fixadas nesta mensagem">
            {p.pinned.map((n) => (
              <span key={n.path} className="chip" title={n.path}>
                @ {n.title}
                <button type="button" className="chip-x" aria-label={`Desafixar ${n.title}`} onClick={() => p.onUnpin(n.path)}>
                  ×
                </button>
              </span>
            ))}
          </div>
        )}
        <textarea
          ref={ref}
          rows={1}
          value={text}
          placeholder={
            voice === 'transcribing'
              ? 'Transcrevendo sua voz…'
              : agents
                ? 'Descreva a tarefa para o OpenCode…'
                : 'Anote, avalie ou decida uma ideia… (@ fixa uma nota)'
          }
          aria-label="Mensagem"
          onChange={(e) => {
            setText(e.target.value);
            updateMention(e.target.value, e.target.selectionStart === e.target.selectionEnd ? e.target.selectionStart : null);
          }}
          onBlur={() => setTimeout(() => setMention(null), 120)}
          aria-autocomplete="list"
          aria-controls={mention ? 'mention-pop' : undefined}
          aria-activedescendant={mention?.items.length ? `mention-${mention.index}` : undefined}
          onKeyDown={(e) => {
            if (mention) {
              const n = mention.items.length;
              if ((e.key === 'ArrowDown' || e.key === 'ArrowUp') && n) {
                e.preventDefault();
                setMention({ ...mention, index: (mention.index + (e.key === 'ArrowDown' ? 1 : -1) + n) % n });
                return;
              }
              if ((e.key === 'Enter' || e.key === 'Tab') && !e.shiftKey && n) {
                e.preventDefault();
                chooseMention(mention.index);
                return;
              }
              if (e.key === 'Escape') {
                e.preventDefault();
                setMention(null);
                return;
              }
            }
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              send();
            }
          }}
        />
        <div className="composer-row">
          {!agents && (
            <div className="plus-wrap" ref={menuRef}>
              <button
                type="button"
                className={'plus-btn' + (menu ? ' on' : '')}
                aria-haspopup="dialog"
                aria-expanded={menu}
                aria-label="Mais opções da conversa"
                title="Mais opções: modelo, jeito de responder, olhar, raciocínio"
                onClick={() => setMenu(!menu)}
              >
                +
              </button>
              {menu && (
                <div className="plus-pop" role="dialog" aria-label="Opções da conversa">
                  <div className="plus-sec">
                    <div className="plus-head">Modelo</div>
                    {MODELOS.map((m) => {
                      const ok = !m.id || (p.provedores || []).includes(m.id);
                      return (
                        <button
                          key={m.id || 'auto'}
                          type="button"
                          className="plus-item"
                          role="menuitemradio"
                          aria-checked={(p.provedor || '') === m.id}
                          disabled={!ok || !p.onProvedor}
                          onClick={() => p.onProvedor?.(m.id)}
                        >
                          <span>{m.id ? PROVIDER_NAMES[m.id] || m.id : 'Automático'}</span>
                          <small>{ok ? m.dica : 'sem chave · coloque em Configurações'}</small>
                        </button>
                      );
                    })}
                  </div>
                  <div className="plus-sec">
                    <div className="plus-head">Como responder</div>
                    <button type="button" className="plus-item" role="menuitemradio" aria-checked={mode === 'rapido'} onClick={() => setMode('rapido')}>
                      <span>Rápido</span>
                      <small>Conversa, anotações e perguntas ao Vault</small>
                    </button>
                    <button
                      type="button"
                      className="plus-item"
                      role="menuitemradio"
                      aria-checked={mode === 'avaliar' && !p.modoConversa}
                      onClick={() => {
                        setMode('avaliar');
                        p.onModoConversa?.('');
                      }}
                    >
                      <span>Avaliar &amp; decidir</span>
                      <small>Dá as notas e o Python calcula o placar</small>
                    </button>
                    <button
                      type="button"
                      className="plus-item"
                      role="menuitemcheckbox"
                      aria-checked={p.thinkMore}
                      onClick={() => p.onThinkMore(!p.thinkMore)}
                    >
                      <span>Pensar mais</span>
                      <small>Raciocínio mais longo (mais lento e mais caro)</small>
                    </button>
                  </div>
                  {p.modos && p.modos.length > 0 && p.onModoConversa && (
                    <div className="plus-sec">
                      <div className="plus-head">Olhar (ângulo, não muda os fatos)</div>
                      {[{ id: '', nome: 'Normal', resumo: 'Secretária de sempre' }, ...p.modos].map((m) => (
                        <button
                          key={m.id || 'normal'}
                          type="button"
                          className="plus-item"
                          role="menuitemradio"
                          aria-checked={(p.modoConversa || '') === m.id}
                          onClick={() => {
                            p.onModoConversa?.(m.id);
                            if (m.id) setMode('rapido');
                          }}
                        >
                          <span>{m.nome}</span>
                          <small>{m.resumo}</small>
                        </button>
                      ))}
                    </div>
                  )}
                  <div className="plus-sec">
                    <div className="plus-head">Mais</div>
                    <button type="button" className="plus-item" onClick={fixarNota}>
                      <span>Fixar nota do Vault</span>
                      <small>Mesmo que digitar @</small>
                    </button>
                    {p.onAbrirModos && (
                      <button
                        type="button"
                        className="plus-item"
                        onClick={() => {
                          setMenu(false);
                          p.onAbrirModos?.();
                        }}
                      >
                        <span>Modos e Conselho</span>
                        <small>Criar, editar e pedir parecer</small>
                      </button>
                    )}
                  </div>
                </div>
              )}
            </div>
          )}
          {!agents && p.provedor && p.onProvedor && (
            <button
              type="button"
              className="mini-btn on"
              title="Modelo escolhido para as próximas mensagens. Clique para voltar ao automático."
              onClick={() => p.onProvedor?.('')}
            >
              {PROVIDER_NAMES[p.provedor] || p.provedor} ×
            </button>
          )}
          {agents ? (
            <select className="agent-select" aria-label="Agente do OpenCode" value={agent} onChange={(e) => onAgent?.(e.target.value)}>
              {agents.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.label}
                  {a.role ? ` · ${a.role}` : ''}
                </option>
              ))}
            </select>
          ) : (
            <div className="seg" role="group" aria-label="Modo">
              <button type="button" aria-pressed={mode === 'rapido'} onClick={() => setMode('rapido')}>
                Rápido
              </button>
              <button
                type="button"
                aria-pressed={mode === 'avaliar' && !p.modoConversa}
                onClick={() => {
                  setMode('avaliar');
                  p.onModoConversa?.('');
                }}
                title="Avaliar mexe no placar; os modos de conversa não"
              >
                Avaliar
              </button>
            </div>
          )}
          {!agents && p.modos && p.modos.length > 0 && p.onModoConversa && (
            <select
              className={'agent-select modo-select' + (p.modoConversa ? ' on' : '')}
              aria-label="Modo de conversa"
              value={p.modoConversa || ''}
              title={p.modos.find((m) => m.id === p.modoConversa)?.resumo || 'Mudar o ângulo de olhar, não os fatos'}
              onChange={(e) => {
                p.onModoConversa?.(e.target.value);
                if (e.target.value) setMode('rapido');
              }}
            >
              <option value="">Olhar: normal</option>
              {p.modos.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.nome}
                </option>
              ))}
            </select>
          )}
          {!agents && (
            <button
              type="button"
              className={'mini-btn' + (p.thinkMore ? ' on' : '')}
              aria-pressed={p.thinkMore}
              onClick={() => p.onThinkMore(!p.thinkMore)}
              title="Raciocínio mais longo na próxima mensagem (mais lento e mais caro)"
            >
              Pensar mais
            </button>
          )}
          <div className="spacer" />
          {voice === 'recording' && (
            <span className="rec-time" aria-live="polite">
              ● {Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, '0')}
            </span>
          )}
          <button
            type="button"
            className={'mic' + (voice === 'recording' ? ' on' : '')}
            onClick={() => void toggleMic()}
            disabled={voice === 'transcribing' || !!p.voiceLive}
            aria-pressed={voice === 'recording'}
            aria-label={voice === 'recording' ? 'Parar e transcrever' : 'Falar'}
            title={voice === 'recording' ? 'Parar e transcrever' : voice === 'transcribing' ? 'Transcrevendo…' : 'Falar (Groq Whisper)'}
          >
            {voice === 'transcribing' ? '…' : '🎙'}
          </button>
          {p.onVoiceLive && (
            <button
              type="button"
              className={'mic' + (p.voiceLive ? ' live' : '')}
              onClick={p.onVoiceLive}
              disabled={voice !== 'idle'}
              aria-pressed={!!p.voiceLive}
              aria-label={p.voiceLive ? 'Encerrar conversa por voz' : 'Conversa por voz'}
              title={p.voiceLive ? 'Encerrar conversa por voz' : 'Conversa por voz: fale, o Pegasus responde em voz alta e volta a ouvir'}
            >
              🗣
            </button>
          )}
          <button type="button" className="send" onClick={send} disabled={busy || !text.trim()}>
            {busy ? 'Respondendo…' : 'Enviar'}
          </button>
        </div>
      </div>
    </div>
  );
}
