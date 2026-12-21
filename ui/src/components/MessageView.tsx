import { useState } from 'react';
import { api, type Action, type Aprovacao, type Message, type Source } from '../api';
import { ESTADO_FINAL, isAprovacao, textoContinuar } from '../maos';
import { nomeModo } from '../modos';
import { specSourcePaths } from '../ocpanel';
import { espelhoDaMensagem } from '../espelho';
import { isNotePath } from '../side';
import { speak, stopSpeaking, ttsSupported } from '../speech';
import { AprovacaoCard } from './AprovacaoCard';
import { Md } from './Md';
import { PendingCard } from './PendingCard';
import { WorkSummary } from './WorkSummary';

const ACTION_LABEL: Record<string, string> = {
  create_note: 'Nota criada',
  update_note: 'Nota atualizada',
  update_memory: 'Memória atualizada',
  pending_update: 'Alteração para revisar',
  create_asset: 'Salvo em Assets',
  maos_leitura: 'No computador',
};

function sourceLabel(s: Source): string {
  const nome = String(s.title || s.path || s.url || 'fonte');
  return s.tipo === 'notion' ? `Notion: ${nome}` : nome;
}

type Pending = Action & { path: string; old_content: string; new_content: string };
const isPending = (a: Action): a is Pending =>
  a.type === 'pending_update' && typeof a.path === 'string' && typeof a.old_content === 'string' && typeof a.new_content === 'string';

interface Props {
  msg: Message;
  steps?: string[];
  streaming?: boolean;
  onOpenNote: (path: string) => void;
  onVaultChanged: () => void;
  /** Presente quando o módulo OpenCode está instalado. */
  onSpec?: (notePaths: string[], excerpt: string) => void;
  /** Fase 4: manda uma mensagem para a IA seguir depois que os pedidos foram decididos. */
  onContinue?: (text: string) => void;
  /** Chat geral: a ideia desta resposta vira uma conversa própria, com as notas ligadas no Obsidian. */
  onVirarConversa?: () => void;
}

export function MessageView({ msg, steps, streaming, onOpenNote, onVaultChanged, onSpec, onContinue, onVirarConversa }: Props) {
  const [saved, setSaved] = useState<Action[]>([]);
  const [pedidos, setPedidos] = useState<Record<string, Aprovacao>>({});
  const [decididoAgora, setDecididoAgora] = useState(false);
  const [continuou, setContinuou] = useState(false);
  const [saveError, setSaveError] = useState('');
  const [saving, setSaving] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  if (msg.role === 'user') {
    return (
      <div className="msg user">
        <div className="bubble">{msg.content}</div>
      </div>
    );
  }
  const all: Action[] = [...(msg.actions || []), ...saved];
  const actions = all.filter((a) => a.type !== 'pending_update' && a.type !== 'error' && a.type !== 'aprovacao');
  const pending = all.filter(isPending);
  const aprovacoes = all.filter(isAprovacao);
  const todosDecididos =
    aprovacoes.length > 0 && aprovacoes.every((x) => pedidos[x.id] && ESTADO_FINAL.includes(pedidos[x.id].status));
  const mudouPedido = (x: Aprovacao) =>
    setPedidos((m) => {
      if (m[x.id] && m[x.id].status === 'pendente' && x.status !== 'pendente') setDecididoAgora(true);
      return { ...m, [x.id]: x };
    });
  const quickSave = async () => {
    setSaving(true);
    setSaveError('');
    try {
      const r = await api.quickSave(msg.content);
      setSaved((s) => [...s, { type: 'create_note', path: r.path, title: r.title }]);
      onVaultChanged();
    } catch (e) {
      setSaveError((e as Error).message);
    } finally {
      setSaving(false);
    }
  };
  const sources: Source[] = msg.meta?.sources || [];
  return (
    <div className="msg assistant">
      {streaming && (
        <ol className="live" aria-live="polite" aria-label="Trabalho ao vivo">
          {(steps?.length ? steps : [msg.content ? 'Escrevendo a resposta' : 'Pensando']).map((t, i, all) => (
            <li key={i} className={i === all.length - 1 ? 'now' : 'done'}>
              {t}
            </li>
          ))}
        </ol>
      )}
      <div className="bubble">
        <Md live={streaming}>{msg.content}</Md>
      </div>
      {actions.length > 0 && (
        <div className="chips" aria-label="Gravações no Vault">
          {actions.map((a, i) => (
            <button
              key={i}
              type="button"
              className="chip"
              title={a.path || ''}
              onClick={() => isNotePath(a.path) && onOpenNote(a.path)}
            >
              {ACTION_LABEL[a.type] || a.type}
              {a.title ? `: ${a.title}` : ''}
            </button>
          ))}
        </div>
      )}
      {!streaming && msg.meta && <WorkSummary meta={msg.meta} />}
      {!streaming && espelhoDaMensagem(msg.meta) && (
        <aside className="espelho-comentario" aria-label="Comentário do espelho">
          <strong>{espelhoDaMensagem(msg.meta)!.rotulo}:</strong> {espelhoDaMensagem(msg.meta)!.texto}
          <span className="muted small"> Vem só do seu diário e não muda a resposta, as notas nem o placar.</span>
        </aside>
      )}
      {!streaming &&
        pending.map((p) => (
          <PendingCard key={p.path} messageId={msg.id} pending={p} onOpenNote={onOpenNote} onApplied={onVaultChanged} />
        ))}
      {!streaming &&
        aprovacoes.map((x) => <AprovacaoCard key={x.id} acao={x} onChange={mudouPedido} onFileChanged={onVaultChanged} />)}
      {!streaming && onContinue && todosDecididos && decididoAgora && !continuou && (
        <div className="pending-actions">
          <button
            type="button"
            className="btn"
            onClick={() => {
              setContinuou(true);
              onContinue(textoContinuar(aprovacoes.map((x) => pedidos[x.id])));
            }}
          >
            Continuar com o resultado
          </button>
        </div>
      )}
      {sources.length > 0 && (
        <div className="chips" aria-label="Fontes">
          {sources.map((s, i) =>
            s.url ? (
              <a key={i} className="chip" href={String(s.url)} target="_blank" rel="noreferrer noopener">
                {sourceLabel(s)}
              </a>
            ) : isNotePath(s.path) ? (
              <button key={i} type="button" className="chip" title={s.path} onClick={() => onOpenNote(s.path as string)}>
                {sourceLabel(s)}
              </button>
            ) : (
              <span key={i} className="chip" title={String(s.path || '')}>
                {sourceLabel(s)}
              </span>
            ),
          )}
        </div>
      )}
      {!streaming && msg.content && (
        <div className="meta">
          {msg.meta?.provider && (
            <span>
              {msg.meta.provider}
              {msg.model ? ` · ${msg.model}` : ''}
              {msg.meta.reasoning ? ` · raciocínio ${msg.meta.reasoning}` : ''}
              {typeof msg.meta.modo_conversa === 'string' ? ` · modo ${nomeModo(msg.meta.modo_conversa)}` : ''}
            </span>
          )}
          <button type="button" className="link" onClick={() => void quickSave()} disabled={saving}>
            {saving ? 'Salvando…' : 'Salvar no Inbox'}
          </button>
          <button type="button" className="link" onClick={() => void navigator.clipboard?.writeText(msg.content)}>
            Copiar
          </button>
          {ttsSupported() && (
            <button
              type="button"
              className="link"
              aria-pressed={speaking}
              onClick={() => {
                if (speaking) return stopSpeaking();
                const off = () => setSpeaking(false);
                if (speak(msg.content, { onEnd: off, onStop: off, onError: () => (off(), setSaveError('Não foi possível ler em voz alta.')) })) setSpeaking(true);
              }}
              title="Ler esta resposta em voz alta"
            >
              {speaking ? 'Parar leitura' : 'Ouvir'}
            </button>
          )}
          {onVirarConversa && (
            <button type="button" className="link" onClick={onVirarConversa} title="Abre uma conversa só para esta ideia, ligada a esta no Obsidian">
              Virar conversa
            </button>
          )}
          {onSpec && msg.mode !== 'opencode' && (
            <button type="button" className="link" onClick={() => onSpec(specSourcePaths(all), msg.content)} title="Gerar um SPEC a partir desta resposta">
              Enviar ao OpenCode
            </button>
          )}
          {saveError && <span className="err-text">{saveError}</span>}
        </div>
      )}
    </div>
  );
}
