import { useCallback, useEffect, useRef, useState } from 'react';
import { BookOpen, FileText, Loader2, MessageSquare, RotateCw, Trash2, Upload } from 'lucide-react';
import { api, type Fonte } from '../api';
import { porcentagemLeitura, rotuloLerLivro, situacaoLeitura, situacaoVetores } from '../biblioteca';
import { Toggle } from './Toggle';

const SITUACAO: Record<Fonte['insights'], string> = {
  esperando: 'Insights na fila',
  gerando: 'Tirando os insights…',
  pronto: 'Insights prontos',
  falhou: 'Os insights falharam',
  desligado: 'Sem insights',
};

function tamanho(bytes: number) {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1).replace('.', ',')} MB`;
}

/** Biblioteca: envie arquivos, a IA tira os insights e as fontes ativas valem em qualquer conversa. */
export function BibliotecaView(p: { onOpenNote: (path: string) => void; onConversar: (texto: string) => void; onMudou?: () => void }) {
  const [fontes, setFontes] = useState<Fonte[] | null>(null);
  const [extensoes, setExtensoes] = useState<string[]>([]);
  const [enviando, setEnviando] = useState<string[]>([]);
  const [erro, setErro] = useState('');
  const [arrastando, setArrastando] = useState(false);
  const [lerAoEnviar, setLerAoEnviar] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  const carregar = useCallback(async () => {
    try {
      const d = await api.fontes();
      setFontes(d.fontes);
      setExtensoes(d.extensoes);
      p.onMudou?.();
    } catch (e) {
      setErro((e as Error).message);
      setFontes((f) => f || []);
    }
  }, []);

  useEffect(() => {
    void carregar();
  }, [carregar]);

  // Enquanto algum insight, vetor ou leitura estiver sendo feito, confere de novo a cada 3 segundos.
  const trabalhando = (fontes || []).some(
    (f) =>
      f.insights === 'esperando' ||
      f.insights === 'gerando' ||
      f.vetores === 'esperando' ||
      f.vetores === 'gerando' ||
      f.leitura === 'lendo',
  );
  useEffect(() => {
    if (!trabalhando) return;
    const t = window.setInterval(() => void carregar(), 3000);
    return () => window.clearInterval(t);
  }, [trabalhando, carregar]);

  const enviar = async (arquivos: FileList | File[]) => {
    setErro('');
    for (const f of Array.from(arquivos)) {
      setEnviando((x) => [...x, f.name]);
      try {
        await api.enviarFonte(f, lerAoEnviar);
      } catch (e) {
        setErro(`${f.name}: ${(e as Error).message}`);
      } finally {
        setEnviando((x) => x.filter((n) => n !== f.name));
      }
      await carregar();
    }
  };

  const mudar = async (f: Fonte, acao: () => Promise<unknown>) => {
    setErro('');
    try {
      await acao();
    } catch (e) {
      setErro(`${f.titulo}: ${(e as Error).message}`);
    }
    await carregar();
  };

  return (
    <div className="page biblioteca">
      <header className="page-head">
        <div>
          <h2>Biblioteca</h2>
          <p className="muted">
            Envie livros, artigos e anotações. O Pegasus acha os trechos pelo sentido, e um livro só entra na conversa
            quando toca o assunto. Com Ler livro, a IA faz o resumo e uma nota por capítulo no Obsidian.
          </p>
        </div>
        <button type="button" className="btn primary" onClick={() => input.current?.click()}>
          <Upload size={16} aria-hidden /> Enviar arquivos
        </button>
        <input
          ref={input}
          type="file"
          multiple
          hidden
          accept={extensoes.join(',')}
          onChange={(e) => {
            if (e.target.files?.length) void enviar(e.target.files);
            e.target.value = '';
          }}
        />
      </header>

      <div
        className={'drop' + (arrastando ? ' over' : '')}
        onDragOver={(e) => {
          e.preventDefault();
          setArrastando(true);
        }}
        onDragLeave={() => setArrastando(false)}
        onDrop={(e) => {
          e.preventDefault();
          setArrastando(false);
          if (e.dataTransfer.files.length) void enviar(e.dataTransfer.files);
        }}
        onClick={() => input.current?.click()}
        role="button"
        tabIndex={0}
        onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && input.current?.click()}
      >
        <Upload size={20} aria-hidden />
        <span>Arraste os arquivos para cá</span>
        <small className="muted">{extensoes.join(', ').replace(/\./g, '').toUpperCase() || 'PDF, EPUB, DOCX, TXT, MD'}</small>
      </div>

      <label className="ler-ao-enviar small">
        <input type="checkbox" checked={lerAoEnviar} onChange={(e) => setLerAoEnviar(e.target.checked)} /> Ler o livro inteiro
        ao enviar (resumo e notas por capítulo no Obsidian; roda em segundo plano)
      </label>

      {erro && (
        <div className="error" role="alert">
          {erro}
        </div>
      )}

      {enviando.map((n) => (
        <div key={n} className="fonte enviando">
          <Loader2 size={18} className="girando" aria-hidden />
          <div className="fonte-corpo">
            <strong>{n}</strong>
            <span className="muted small">Lendo o arquivo…</span>
          </div>
        </div>
      ))}

      {fontes === null ? (
        <p className="muted">Carregando…</p>
      ) : fontes.length === 0 && enviando.length === 0 ? (
        <p className="muted vazio">Nenhuma fonte ainda. Envie o primeiro arquivo para começar.</p>
      ) : (
        <ul className="fontes">
          {fontes.map((f) => (
            <li key={f.id} className={'fonte' + (f.ativa ? '' : ' desligada')}>
              <FileText size={18} aria-hidden className="fonte-icone" />
              <div className="fonte-corpo">
                <strong>{f.titulo}</strong>
                <span className="muted small">
                  {f.tipo.toUpperCase()} · {tamanho(f.tamanho)} ·{' '}
                  <span className={f.insights === 'falhou' ? 'err-text' : ''}>
                    {SITUACAO[f.insights]}
                    {f.insights === 'falhou' && f.erro ? `: ${f.erro}` : ''}
                  </span>
                  {situacaoVetores(f) && (
                    <span className={f.vetores === 'falhou' ? 'err-text' : ''} title={f.vetores_erro || undefined}>
                      {' · '}
                      {situacaoVetores(f)}
                    </span>
                  )}
                </span>
                {f.resumo && <p className="fonte-resumo">{f.resumo}</p>}
                {f.leitura === 'lendo' && (
                  <div className="leitura-progresso" role="status">
                    <div className="barra" aria-hidden>
                      <div style={{ width: `${porcentagemLeitura(f)}%` }} />
                    </div>
                    <span className="muted small">
                      Lendo o livro: {porcentagemLeitura(f)}%{f.leitura_texto ? ` · ${f.leitura_texto}` : ''}
                    </span>
                  </div>
                )}
                {situacaoLeitura(f) && (
                  <span className={situacaoLeitura(f)?.erro ? 'err-text small' : 'muted small'} role="status">
                    {situacaoLeitura(f)?.texto}
                  </span>
                )}
                {f.leitura === 'pronta' && !!f.leitura_avisos && (
                  <span className="muted small">
                    {f.leitura_avisos} citação(ões) saíram porque não estavam no texto do livro.
                  </span>
                )}
                <div className="fonte-acoes">
                  {f.nota_insights && (
                    <button type="button" className="link" onClick={() => p.onOpenNote(f.nota_insights)}>
                      Ver insights
                    </button>
                  )}
                  {f.nota && (
                    <button type="button" className="link" onClick={() => p.onOpenNote(f.nota)}>
                      Ficha
                    </button>
                  )}
                  {f.nota_resumo && f.leitura === 'pronta' && (
                    <button type="button" className="link" onClick={() => p.onOpenNote(f.nota_resumo || '')}>
                      Resumo do livro
                    </button>
                  )}
                  {f.leitura !== 'lendo' && (
                    <button type="button" className="link" onClick={() => void mudar(f, () => api.lerLivro(f.id))}>
                      <BookOpen size={13} aria-hidden /> {rotuloLerLivro(f)}
                    </button>
                  )}
                  {f.vetores === 'falhou' && (
                    <button type="button" className="link" onClick={() => void mudar(f, () => api.refazerVetores(f.id))}>
                      <RotateCw size={13} aria-hidden /> Busca pelo sentido
                    </button>
                  )}
                  <button type="button" className="link" onClick={() => p.onConversar(`Sobre a fonte "${f.titulo}" da minha biblioteca: `)}>
                    <MessageSquare size={13} aria-hidden /> Conversar
                  </button>
                  {(f.insights === 'falhou' || f.insights === 'desligado') && (
                    <button type="button" className="link" onClick={() => void mudar(f, () => api.refazerInsights(f.id))}>
                      <RotateCw size={13} aria-hidden /> Tirar insights
                    </button>
                  )}
                </div>
              </div>
              <label className="fonte-ativa" title={f.ativa ? 'Entra em todas as conversas' : 'Fica fora das conversas'}>
                <span className="small muted">{f.ativa ? 'Ativa' : 'Desligada'}</span>
                <Toggle id={`fonte-${f.id}`} checked={f.ativa} onChange={(v) => void mudar(f, () => api.ativarFonte(f.id, v))} />
              </label>
              <button
                type="button"
                className="icon-btn"
                aria-label={`Apagar ${f.titulo}`}
                title="Apagar a fonte (some do Pegasus e do Obsidian)"
                onClick={() => {
                  if (window.confirm(`Apagar "${f.titulo}"? A ficha e os insights saem do Obsidian.`)) void mudar(f, () => api.apagarFonte(f.id));
                }}
              >
                <Trash2 size={16} aria-hidden />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
