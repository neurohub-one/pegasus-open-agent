import { useEffect, useRef } from 'react';
import type { VaultFolder } from '../api';
import { clampSide, saveSideWidth } from '../side';
import { NoteView, type NoteTarget } from './NoteView';

interface Props {
  target: Exclude<NoteTarget, { kind: 'new' }>;
  width: number;
  folders: VaultFolder[];
  onWidth: (w: number) => void;
  onClose: () => void;
  onFull: () => void;
  onChanged: () => void;
  onSpec?: (path: string) => void;
}

/** Nota aberta ao lado da conversa, com largura ajustável (arrastar a borda ou setas do teclado). */
export function SidePanel({ target, width, folders, onWidth, onClose, onFull, onChanged, onSpec }: Props) {
  const drag = useRef<{ x: number; w: number } | null>(null);

  useEffect(() => {
    const move = (e: PointerEvent) => {
      if (!drag.current) return;
      onWidth(clampSide(drag.current.w + (drag.current.x - e.clientX), window.innerWidth - 264));
    };
    const up = () => {
      if (!drag.current) return;
      drag.current = null;
      document.body.classList.remove('resizing');
    };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', up);
    return () => {
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', up);
    };
  }, [onWidth]);

  useEffect(() => saveSideWidth(width), [width]);

  return (
    <aside className="side" aria-label="Painel lateral" style={{ width }}>
      <div
        className="side-handle"
        role="separator"
        aria-orientation="vertical"
        aria-label="Largura do painel lateral"
        aria-valuenow={width}
        tabIndex={0}
        onPointerDown={(e) => {
          drag.current = { x: e.clientX, w: width };
          document.body.classList.add('resizing');
        }}
        onKeyDown={(e) => {
          const step = e.shiftKey ? 80 : 24;
          if (e.key === 'ArrowLeft') onWidth(clampSide(width + step, window.innerWidth - 264));
          if (e.key === 'ArrowRight') onWidth(clampSide(width - step, window.innerWidth - 264));
        }}
      />
      <div className="side-bar">
        <span className="side-label">{target.kind === 'memory' ? 'Memória' : 'Nota'}</span>
        <button type="button" className="mini-btn" onClick={onFull} title="Abrir na área principal">
          Tela cheia
        </button>
        <button type="button" className="icon-btn xs" onClick={onClose} aria-label="Fechar painel lateral" title="Fechar (Esc)">
          ✕
        </button>
      </div>
      <div className="side-body">
        <NoteView target={target} folders={folders} onChanged={() => onChanged()} onClosed={onClose} onSpec={onSpec} />
      </div>
    </aside>
  );
}
