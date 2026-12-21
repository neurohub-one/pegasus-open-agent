import { AlertTriangle } from 'lucide-react';
import { explicarErro } from '../erros';

export interface ChatErro {
  message: string;
  code?: string;
  status: number;
  texto: string;
  modo?: string;
  /** Veio do navegador depois de recarregar: a mensagem não está mais na conversa, então aparece aqui. */
  restaurado?: boolean;
}

/** Aviso logo abaixo da mensagem que falhou: o que houve, como resolver e o erro técnico escondido. */
export function ErroChat(p: { erro: ChatErro; onTentar?: () => void; onConfiguracoes: () => void; onStatus: () => void }) {
  const e = explicarErro(p.erro.code, p.erro.status, p.erro.message);
  return (
    <div className="erro-chat" role="alert">
      <div className="erro-chat-titulo">
        <AlertTriangle size={16} aria-hidden /> {e.titulo}
      </div>
      {p.erro.restaurado && (
        <p className="small">
          Sua mensagem que não foi respondida: <q>{p.erro.texto.length > 300 ? p.erro.texto.slice(0, 300) + '…' : p.erro.texto}</q>
        </p>
      )}
      <ul>
        {e.como.map((c) => <li key={c}>{c}</li>)}
      </ul>
      <div className="erro-chat-acoes">
        {p.onTentar && <button type="button" className="btn primary small" onClick={p.onTentar}>Tentar de novo</button>}
        {e.abrir === 'configuracoes' && <button type="button" className="btn small" onClick={p.onConfiguracoes}>Abrir Configurações</button>}
        <button type="button" className="btn ghost small" onClick={p.onStatus}>Status do Pegasus</button>
      </div>
      <details>
        <summary>Ver detalhes</summary>
        <code>
          {p.erro.code || 'sem código'} · HTTP {p.erro.status || '—'} · {p.erro.message}
        </code>
      </details>
    </div>
  );
}
