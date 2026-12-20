import { useEffect, useRef, useState } from 'react';
import { Mic, Trash2 } from 'lucide-react';
import { api, type MinhaVozStatus } from '../api';

/** Fase 8: a própria voz. Gravações conferidas pelo Pegasus e o servidor do XTTS rodando neste PC. */
export function MinhaVoz({ onMudou }: { onMudou?: () => void }) {
  const [s, setS] = useState<MinhaVozStatus | null>(null);
  const [erro, setErro] = useState('');
  const [busy, setBusy] = useState(false);
  const arquivo = useRef<HTMLInputElement>(null);

  const load = () => api.minhaVoz().then(setS).catch((e: Error) => setErro(e.message));
  useEffect(() => {
    void load();
  }, []);

  const enviar = async (files: FileList | null) => {
    if (!files?.length) return;
    setErro('');
    setBusy(true);
    try {
      for (const f of Array.from(files)) await api.enviarMinhaVoz(f);
      await load();
      onMudou?.();
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setBusy(false);
      if (arquivo.current) arquivo.current.value = '';
    }
  };

  if (!s) return erro ? <div className="error">{erro}</div> : null;
  const p = s.prontidao;
  return (
    <div className="minha-voz">
      <h4><Mic size={14} aria-hidden /> Minha voz</h4>
      <p className={p.nivel === 'falta' ? 'err-text small' : 'muted small'}>
        {p.texto} ({p.gravacoes_boas} de {p.gravacoes} gravações boas, {String(p.segundos_bons).replace('.', ',')} s)
      </p>
      {erro && <div className="error" role="alert">{erro}</div>}
      <ul className="minha-voz-lista">
        {s.amostras.map((a) => (
          <li key={a.nome} className="small">
            {a.ok ? '✓' : '✗'} <code>{a.nome}</code> · {String(a.segundos).replace('.', ',')} s
            {a.problemas.length > 0 && <span className="err-text"> · {a.problemas.join(' ')}</span>}{' '}
            <button
              type="button"
              className="icon-btn"
              aria-label={`Apagar ${a.nome}`}
              onClick={() => void api.apagarMinhaVoz(a.nome).then(load).then(() => onMudou?.()).catch((e: Error) => setErro(e.message))}
            >
              <Trash2 size={12} aria-hidden />
            </button>
          </li>
        ))}
      </ul>
      <input
        ref={arquivo}
        type="file"
        multiple
        accept=".wav,.m4a,.mp3,.ogg,.flac,.webm,audio/*"
        aria-label="Enviar gravações"
        disabled={busy}
        onChange={(e) => void enviar(e.target.files)}
      />
      {!s.ffmpeg && <p className="muted small">Sem ffmpeg neste PC: envie em WAV (m4a e mp3 precisam do ffmpeg para virar WAV).</p>}
      <p className="small">
        Servidor da voz:{' '}
        {s.servidor.rodando ? (
          <strong>rodando ({s.servidor.dispositivo === 'cuda' ? 'placa de vídeo' : 'processador'})</strong>
        ) : (
          <span className="err-text">desligado</span>
        )}
      </p>
      {!s.servidor.rodando && (
        <p className="muted small">
          Para ligar, abra um terminal na pasta do Pegasus e rode (detalhes em docs/VOZ.md):
          <br />
          <code>{s.comando}</code>
          {s.comando_docker && (
            <>
              <br />
              Se o Windows bloquear o torch ("política de Controle de Aplicativo"), use o Docker:
              <br />
              <code>{s.comando_docker}</code>
            </>
          )}
        </p>
      )}
      <p className="muted small">Depois escolha "Minha voz" em "Voz para ler as respostas". Gravações em: <code>{s.pasta}</code></p>
    </div>
  );
}
