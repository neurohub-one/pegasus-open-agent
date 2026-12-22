import { describe, expect, it, vi } from 'vitest';
import { isValidElement, type ReactElement, type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { propostaValida } from '../intencao';
import { PropostaAgenteCard } from './PropostaAgenteCard';

const BASE = {
  versao: 1,
  alvo: 'pesquisador',
  rotulo: 'Pesquisador',
  pergunta: 'Deseja acionar o agente Pesquisador?',
  motivo: 'a mensagem fala em "pesquisa a fundo"',
  disponivel: true,
  requer_confirmacao: true,
};

type Props = { [k: string]: unknown; children?: ReactNode; onClick?: () => void; disabled?: boolean };

/** O card não tem estado: chamar a função devolve a árvore, e dá para achar e "clicar" os botões sem DOM. */
function botao(el: ReactNode, acao: string): ReactElement<Props> | null {
  if (Array.isArray(el)) {
    for (const x of el) {
      const b = botao(x, acao);
      if (b) return b;
    }
    return null;
  }
  if (!isValidElement<Props>(el)) return null;
  if (el.type === 'button' && el.props['data-acao'] === acao) return el;
  return botao(el.props.children, acao);
}

function card(extra: Record<string, unknown> = {}) {
  const onConfirmar = vi.fn();
  const onIgnorar = vi.fn();
  const proposta = propostaValida({ ...BASE, ...extra })!;
  const arvore = PropostaAgenteCard({ proposta, onConfirmar, onIgnorar });
  const html = renderToStaticMarkup(<PropostaAgenteCard proposta={proposta} onConfirmar={onConfirmar} onIgnorar={onIgnorar} />);
  return { arvore, html, onConfirmar, onIgnorar };
}

describe('PropostaAgenteCard', () => {
  it('mostra rótulo, pergunta, motivo e disponibilidade', () => {
    const { html } = card();
    expect(html).toContain('Pesquisador');
    expect(html).toContain('Deseja acionar o agente Pesquisador?');
    expect(html).toContain('Por quê: a mensagem fala em &quot;pesquisa a fundo&quot;');
    expect(html).toContain('Disponível');
    expect(html).toContain('Confirmar e acionar');
    expect(html).toContain('Ignorar / Manter no chat');
    expect(html).toContain('role="dialog"');
  });
  it('não renderiza nada acionado: só monta o card', () => {
    const { onConfirmar, onIgnorar } = card();
    expect(onConfirmar).not.toHaveBeenCalled();
    expect(onIgnorar).not.toHaveBeenCalled();
  });
  it('bloqueia "Confirmar" quando indisponível', () => {
    const { arvore, html, onConfirmar } = card({ alvo: 'navegador', rotulo: 'OpenCode Navegador', disponivel: false });
    expect(html).toContain('Ainda não disponível');
    const b = botao(arvore, 'confirmar')!;
    expect(b.props.disabled).toBe(true);
    expect(b.props.onClick).toBeUndefined();
    expect(html).toMatch(/<button[^>]*data-acao="confirmar"[^>]*disabled=""/);
    expect(onConfirmar).not.toHaveBeenCalled();
  });
  it('"Confirmar e acionar" chama onConfirmar uma vez', () => {
    const { arvore, onConfirmar, onIgnorar } = card();
    const b = botao(arvore, 'confirmar')!;
    expect(b.props.disabled).toBe(false);
    b.props.onClick!();
    expect(onConfirmar).toHaveBeenCalledTimes(1);
    expect(onIgnorar).not.toHaveBeenCalled();
  });
  it('"Ignorar" chama onIgnorar, mesmo com o agente indisponível', () => {
    const { arvore, onConfirmar, onIgnorar } = card({ disponivel: false });
    botao(arvore, 'ignorar')!.props.onClick!();
    expect(onIgnorar).toHaveBeenCalledTimes(1);
    expect(onConfirmar).not.toHaveBeenCalled();
  });
  it('requer_confirmacao false vira indicação discreta, com o mesmo clique manual', () => {
    const { html, arvore } = card({ requer_confirmacao: false });
    expect(html).toContain('proposta-discreta');
    expect(html).toContain('role="note"');
    expect(botao(arvore, 'confirmar')).not.toBeNull();
  });
});
