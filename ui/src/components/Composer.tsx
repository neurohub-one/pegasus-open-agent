import { useEffect, useRef, useState } from 'react';
import * as Dropdown from '@radix-ui/react-dropdown-menu';
import { ArrowUp, Loader2, Mic, Plus, Square } from 'lucide-react';
import { PROVIDER_NAMES, type Mode, type OcAgent } from '../api';
import { findMention, mentionCandidates, removeMention, type NoteRef } from '../mention';
import { micErrorMessage, startRecording, transcribe, type Recording } from '../voice';
import { ditadoAoVivoDisponivel, ERROS_DITADO, iniciarDitado, juntarDitado, type Ditado } from '../ditado';

/** Texto posto no campo por fora (atalhos da tela inicial, próximo passo de uma nota). */
export interface Draft {
  text: string;
  mode?: Mode;
  send?: boolean;
  nonce: number;
}

interface Props {
  busy: boolean;
  /** Interrompe a resposta em andamento; sem ele, o botão só mostra que está respondendo. */
  onStop?: () => void;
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
  /** Liga o Hyper Research no modo profundo antes de cada resposta (fica ligado até desligar). */
  pesquisaProfunda?: boolean;
  onPesquisaProfunda?: (on: boolean) => void;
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
  /** Menu "+": vincular uma pasta do PC à conversa e abrir o terminal nela. */
  onPasta?: () => void;
  onTerminal?: () => void;
}

const MODELOS: { id: string; dica: string }[] = [
  { id: '', dica: 'Tenta os modelos ligados em ordem; se um falhar, passa para o próximo' },
  { id: 'groq', dica: 'Grátis e rápido' },
  { id: 'gemini', dica: 'Grátis com cota diária' },
  { id: 'nvidia', dica: 'Grátis com a chave da NVIDIA' },
  { id: 'local', dica: 'Roda neste PC (Ollama ou LM Studio)' },
  { id: 'opencode', dica: 'Os modelos do OpenCode; mais lento' },
  { id: 'claude', dica: 'Pago por uso' },
];

export function Composer(p: Props) {
  const { busy, autoSendVoice, agents, agent, onAgent, onSend, onError } = p;
  const [text, setText] = useState('');
  const [mode, setMode] = useState<Mode>('rapido');
  const [mention, setMention] = useState<{ start: number; end: number; items: NoteRef[]; index: number } | null>(null);
  const fixarNota = () => {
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
  const [voice, setVoice] = useState<'idle' | 'recording' | 'transcribing' | 'ditando'>('idle');
  const ditado = useRef<Ditado | null>(null);
  const textoAtual = useRef('');
  textoAtual.current = text;
  // Sem o ditado do navegador (ou se ele falhar), o microfone grava e o Whisper do Groq transcreve no fim.
  const [soGravacao, setSoGravacao] = useState(() => !ditadoAoVivoDisponivel());
  const [seconds, setSeconds] = useState(0);

  useEffect(() => {
    if (voice !== 'recording') return;
    setSeconds(0);
    const t = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(t);
  }, [voice]);

  useEffect(() => () => {
    rec.current?.cancel();
    ditado.current?.parar();
  }, []);

  const comecarDitado = () => {
    const base = textoAtual.current;
    const d = iniciarDitado({
      onTexto: (finais, parcial) => setText(juntarDitado(base, finais, parcial)),
      onFim: (erro) => {
        ditado.current = null;
        setVoice('idle');
        if (erro?.reserva) {
          setSoGravacao(true);
          onError('O ditado ao vivo não respondeu aqui. Toque no microfone de novo: eu gravo e transcrevo no fim.');
          return;
        }
        if (erro) return onError(ERROS_DITADO[erro.codigo] || 'O ditado parou com erro.');
        const final = textoAtual.current.trim();
        if (autoSendVoice && final && !busy) {
          onSend(final, mode);
          setText('');
        } else ref.current?.focus();
      },
    });
    if (!d) {
      setSoGravacao(true);
      return false;
    }
    ditado.current = d;
    setVoice('ditando');
    return true;
  };

  const toggleMic = async () => {
    if (voice === 'ditando') {
      ditado.current?.parar();
      return;
    }
    if (voice === 'idle' && !soGravacao && comecarDitado()) return;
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
                : 'Como posso ajudar hoje?'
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
            <Dropdown.Root>
              <Dropdown.Trigger
                className="plus-btn"
                aria-label="Mais opções da conversa"
                title="Mais opções: modelo, jeito de responder, olhar, raciocínio"
              >
                <Plus size={16} aria-hidden />
              </Dropdown.Trigger>
              <Dropdown.Portal>
                <Dropdown.Content className="plus-pop" side="top" align="start" sideOffset={8} aria-label="Opções da conversa" onCloseAutoFocus={(e) => { e.preventDefault(); ref.current?.focus(); }}>
                  <Dropdown.Group className="plus-sec">
                    <Dropdown.Label className="plus-head">Modelo</Dropdown.Label>
                    {MODELOS.filter((m) => !m.id || (p.provedores || []).includes(m.id)).map((m) => {
                      const ok = true;
                      return (
                        <Dropdown.Item key={m.id || 'auto'}
                          className="plus-item"
                          role="menuitemradio"
                          aria-checked={(p.provedor || '') === m.id}
                          disabled={!ok || !p.onProvedor}
                          onSelect={(e) => { e.preventDefault(); p.onProvedor?.(m.id); }}
                        >
                          <span>{m.id ? PROVIDER_NAMES[m.id] || m.id : 'Automático'}</span>
                          <small>{ok ? m.dica : 'sem chave · coloque em Configurações'}</small>
                        </Dropdown.Item>
                      );
                    })}
                  </Dropdown.Group>
                  <Dropdown.Group className="plus-sec">
                    <Dropdown.Label className="plus-head">Como responder</Dropdown.Label>
                    <Dropdown.Item className="plus-item" role="menuitemradio" aria-checked={mode === 'rapido'} onSelect={(e) => { e.preventDefault(); setMode('rapido'); }}>
                      <span>Rápido</span>
                      <small>Conversa, anotações e perguntas ao Vault</small>
                    </Dropdown.Item>
                    <Dropdown.Item className="plus-item"
                      role="menuitemradio"
                      aria-checked={mode === 'avaliar' && !p.modoConversa}
                      onSelect={(e) => {
                        e.preventDefault();
                        setMode('avaliar');
                        p.onModoConversa?.('');
                      }}
                    >
                      <span>Avaliar &amp; decidir</span>
                      <small>Dá as notas e o Python calcula o placar</small>
                    </Dropdown.Item>
                    <Dropdown.Item className="plus-item"
                      role="menuitemcheckbox"
                      aria-checked={p.thinkMore}
                      onSelect={(e) => { e.preventDefault(); p.onThinkMore(!p.thinkMore); }}
                    >
                      <span>Pensar mais</span>
                      <small>Raciocínio mais longo (mais lento e mais caro)</small>
                    </Dropdown.Item>
                    {p.onPesquisaProfunda && (
                      <Dropdown.Item className="plus-item"
                        role="menuitemcheckbox"
                        aria-checked={!!p.pesquisaProfunda}
                        onSelect={(e) => { e.preventDefault(); p.onPesquisaProfunda?.(!p.pesquisaProfunda); }}
                      >
                        <span>Pesquisa profunda</span>
                        <small>O Hyper Research pesquisa a fundo antes de responder (a pergunta vai para buscadores)</small>
                      </Dropdown.Item>
                    )}
                  </Dropdown.Group>
                  <Dropdown.Group className="plus-sec">
                    <Dropdown.Label className="plus-head">Mais</Dropdown.Label>
                    {p.onPasta && (
                      <Dropdown.Item className="plus-item" onSelect={p.onPasta}>
                        <span>Pasta da conversa</span>
                        <small>A IA e o OpenCode leem, editam (com sua aprovação) e registram ali</small>
                      </Dropdown.Item>
                    )}
                    {p.onTerminal && (
                      <Dropdown.Item className="plus-item" onSelect={p.onTerminal}>
                        <span>Terminal</span>
                        <small>PowerShell ou Git Bash na pasta da conversa, com Claude Code e OpenCode</small>
                      </Dropdown.Item>
                    )}
                    <Dropdown.Item className="plus-item" onSelect={fixarNota}>
                      <span>Fixar nota do Vault</span>
                      <small>Mesmo que digitar @</small>
                    </Dropdown.Item>
                  </Dropdown.Group>
                </Dropdown.Content>
              </Dropdown.Portal>

            </Dropdown.Root>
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
            mode === 'avaliar' || p.thinkMore || p.pesquisaProfunda ? (
              <button type="button" className="mini-btn on" title="Clique para voltar ao jeito normal"
                onClick={() => { setMode('rapido'); p.onThinkMore(false); p.onPesquisaProfunda?.(false); }}>
                {[mode === 'avaliar' ? 'Avaliar' : '', p.thinkMore ? 'Pensar mais' : '',
                  p.pesquisaProfunda ? 'Pesquisa profunda' : ''].filter(Boolean).join(' · ')} ×
              </button>
            ) : null
          )}
          <div className="spacer" />
          {voice === 'recording' && (
            <span className="rec-time" aria-live="polite">
              {Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, '0')}
            </span>
          )}
          {voice === 'ditando' && (
            <span className="ouvindo" aria-live="polite">
              <span className="onda" aria-hidden><i /><i /><i /><i /></span> Ouvindo…
            </span>
          )}
          <button
            type="button"
            className={'mic' + (voice === 'recording' || voice === 'ditando' ? ' on' : '')}
            onClick={() => void toggleMic()}
            disabled={voice === 'transcribing'}
            aria-pressed={voice === 'recording' || voice === 'ditando'}
            aria-label={voice === 'ditando' ? 'Parar o ditado' : voice === 'recording' ? 'Parar e transcrever' : 'Ditar'}
            title={
              voice === 'ditando'
                ? 'Parar o ditado'
                : voice === 'recording'
                  ? 'Parar e transcrever'
                  : voice === 'transcribing'
                    ? 'Transcrevendo…'
                    : soGravacao
                      ? 'Gravar e transcrever (Groq Whisper)'
                      : 'Ditar: o texto aparece enquanto você fala'
            }
          >
            {voice === 'transcribing' ? <Loader2 size={17} className="girando" aria-hidden /> : voice === 'recording' || voice === 'ditando' ? <Square size={14} aria-hidden /> : <Mic size={17} aria-hidden />}
          </button>
          {busy && p.onStop ? (
            <button type="button" className="send" onClick={p.onStop} aria-label="Parar a resposta" title="Parar a resposta">
              <Square size={14} aria-hidden />
            </button>
          ) : (
            <button type="button" className="send" onClick={send} disabled={busy || !text.trim()} aria-label={busy ? 'Respondendo' : 'Enviar'} title={busy ? 'Respondendo…' : 'Enviar (Enter)'}>
              {busy ? <Loader2 size={17} className="girando" aria-hidden /> : <ArrowUp size={18} aria-hidden />}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
