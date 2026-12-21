import * as Dropdown from '@radix-ui/react-dropdown-menu';
import { Check, ChevronDown } from 'lucide-react';
import { PROVIDER_NAMES, type ModoConversa } from '../api';

const FERRAMENTA: Record<string, string> = { pesquisa: 'web', notas: 'notas', pasta: 'pasta' };

/** Modo da conversa no topo: o jeito de falar, as ferramentas e o modelo preferido. Sem tela própria. */
export function ModoMenu(p: { modos: ModoConversa[]; atual: string; onEscolher: (id: string) => void }) {
  const atual = p.modos.find((m) => m.id === p.atual);
  return (
    <Dropdown.Root>
      <Dropdown.Trigger className={'chip-btn' + (atual ? ' on' : '')} aria-label="Modo da conversa" title="Modo: muda o jeito de falar">
        <span>{atual ? atual.nome : 'Padrão'}</span>
        <ChevronDown size={14} aria-hidden />
      </Dropdown.Trigger>
      <Dropdown.Portal>
        <Dropdown.Content className="menu modo-menu" align="start" sideOffset={6} onCloseAutoFocus={(e) => e.preventDefault()}>
          <Dropdown.Item className="menu-item modo-item" onSelect={() => p.onEscolher('')}>
            <span className="modo-txt">
              <span>Padrão</span>
              <small>Conversa normal, com todas as ferramentas</small>
            </span>
            {!atual && <Check size={15} aria-hidden />}
          </Dropdown.Item>
          <Dropdown.Separator className="menu-sep" />
          {p.modos.map((m) => {
            const extras = [
              ...(m.ferramentas || []).map((f) => FERRAMENTA[f] || f),
              ...(m.modelo ? [PROVIDER_NAMES[m.modelo] || m.modelo] : []),
            ];
            return (
              <Dropdown.Item key={m.id} className="menu-item modo-item" onSelect={() => p.onEscolher(m.id)}>
                <span className="modo-txt">
                  <span>{m.nome}</span>
                  <small>
                    {m.resumo}
                    {extras.length ? ` · ${extras.join(', ')}` : ''}
                  </small>
                </span>
                {atual?.id === m.id && <Check size={15} aria-hidden />}
              </Dropdown.Item>
            );
          })}
        </Dropdown.Content>
      </Dropdown.Portal>
    </Dropdown.Root>
  );
}
