import { type PropostaAgente, exigeClique, textoDisponivel } from '../intencao';

interface Props {
  proposta: PropostaAgente;
  /** Aciona o agente (só com o clique da pessoa; nunca é chamado sozinho). */
  onConfirmar: () => void;
  /** Some com o card e não pergunta de novo nesta conversa para este alvo. */
  onIgnorar: () => void;
}

/** Fase 4: card discreto abaixo da resposta, "Deseja acionar o agente X?". Sem estado próprio: quem guarda o que
 * foi ignorado ou acionado é a tela (App), e por isso o card pode ser testado chamando a função direto. */
export function PropostaAgenteCard({ proposta, onConfirmar, onIgnorar }: Props) {
  const destaque = exigeClique(proposta);
  return (
    <div
      className={`proposta-agente ${destaque ? 'proposta-destaque' : 'proposta-discreta'}`}
      role={destaque ? 'dialog' : 'note'}
      aria-label={proposta.pergunta}
      data-alvo={proposta.alvo}
    >
      <div className="proposta-linha">
        <strong className="proposta-rotulo">{proposta.rotulo}</strong>
        <span className={`proposta-estado ${proposta.disponivel ? 'ok' : 'indisponivel'}`}>{textoDisponivel(proposta)}</span>
      </div>
      <div className="proposta-pergunta">{proposta.pergunta}</div>
      {proposta.motivo && <div className="proposta-motivo muted">Por quê: {proposta.motivo}</div>}
      <div className="proposta-acoes">
        <button
          type="button"
          className="btn primary"
          data-acao="confirmar"
          disabled={!proposta.disponivel}
          title={proposta.disponivel ? 'Aciona o agente com a sua mensagem' : 'Este agente ainda não está disponível'}
          onClick={proposta.disponivel ? onConfirmar : undefined}
        >
          Confirmar e acionar
        </button>
        <button type="button" className="btn" data-acao="ignorar" onClick={onIgnorar}>
          Ignorar / Manter no chat
        </button>
      </div>
    </div>
  );
}
