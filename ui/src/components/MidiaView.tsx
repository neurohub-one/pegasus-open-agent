import { useEffect, useRef, useState } from 'react';
import { Image as ImageIcon, Settings2, Wand2 } from 'lucide-react';
import { api, type MidiaStatus, type MidiaTarefa } from '../api';
import { avisoPlaca, faltaParaGerar, type MidiaModo, type MidiaTipo } from '../midia';

/** Fase 8: imagem e vídeo. Pago (chave do Gemini, cobrado pelo Google) ou local (ComfyUI neste PC). */
export function MidiaView() {
  const [s, setS] = useState<MidiaStatus | null>(null);
  const [tipo, setTipo] = useState<MidiaTipo>('imagem');
  const [modo, setModo] = useState<MidiaModo>('local');
  const [prompt, setPrompt] = useState('');
  const [proporcao, setProporcao] = useState('1:1');
  const [confirmando, setConfirmando] = useState(false);
  const [tarefa, setTarefa] = useState<MidiaTarefa | null>(null);
  const [erro, setErro] = useState('');
  const [cfg, setCfg] = useState({ midia_modelo_imagem: '', midia_modelo_video: '', midia_comfy_url: '', midia_fluxo_imagem: '', midia_fluxo_video: '' });
  const [aviso, setAviso] = useState('');
  const timer = useRef<number | null>(null);

  const load = () => {
    api.midia().then(setS).catch((e: Error) => setErro(e.message));
    api
      .getConfig()
      .then((c) =>
        setCfg({
          midia_modelo_imagem: c.midia_modelo_imagem ?? '',
          midia_modelo_video: c.midia_modelo_video ?? '',
          midia_comfy_url: c.midia_comfy_url ?? '',
          midia_fluxo_imagem: c.midia_fluxo_imagem ?? '',
          midia_fluxo_video: c.midia_fluxo_video ?? '',
        }),
      )
      .catch(() => undefined);
  };
  useEffect(() => {
    load();
    return () => {
      if (timer.current) window.clearTimeout(timer.current);
    };
  }, []);

  useEffect(() => {
    const ok = tipo === 'video' ? ['16:9', '9:16'] : s?.proporcoes.imagem ?? ['1:1'];
    if (!ok.includes(proporcao)) setProporcao(ok[0]);
  }, [tipo, s, proporcao]);

  const acompanhar = (id: string) => {
    api
      .midiaTarefa(id)
      .then((t) => {
        setTarefa(t);
        if (t.estado === 'gerando') timer.current = window.setTimeout(() => acompanhar(id), 2500);
        else load();
      })
      .catch((e: Error) => setErro(e.message));
  };

  const gerar = async () => {
    setErro('');
    setConfirmando(false);
    try {
      const t = await api.gerarMidia({ tipo, modo, prompt, proporcao, confirmar: modo === 'pago' });
      setTarefa(t);
      acompanhar(t.id);
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  const salvar = async () => {
    setErro('');
    setAviso('');
    try {
      await api.salvarMidia(cfg);
      setAviso('Configuração salva.');
      load();
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  if (!s) return <div className="doc"><h2>Imagem e vídeo</h2>{erro ? <div className="error">{erro}</div> : <p className="muted">Carregando…</p>}</div>;
  const falta = faltaParaGerar(tipo, modo, s);
  const placa = avisoPlaca(s.placa, tipo);
  const gerando = tarefa?.estado === 'gerando';
  const proporcoes = tipo === 'video' ? s.proporcoes.video : s.proporcoes.imagem;

  return (
    <div className="doc midia">
      <div className="doc-head">
        <div className="doc-titles">
          <h2>Imagem e vídeo</h2>
          <span className="doc-path">Pago usa a sua chave do Gemini e é cobrado pelo Google. Local usa o ComfyUI e a placa de vídeo deste PC.</span>
        </div>
      </div>
      {erro && <div className="error" role="alert">{erro}</div>}

      <section className="card">
        <div className="field-row">
          <label htmlFor="midia-tipo">O que gerar</label>
          <select id="midia-tipo" value={tipo} onChange={(e) => setTipo(e.target.value as MidiaTipo)}>
            <option value="imagem">Imagem</option>
            <option value="video">Vídeo</option>
          </select>
          <label htmlFor="midia-modo">Como</label>
          <select id="midia-modo" value={modo} onChange={(e) => setModo(e.target.value as MidiaModo)}>
            <option value="local">Local (ComfyUI, de graça)</option>
            <option value="pago">Pago (Gemini)</option>
          </select>
          <label htmlFor="midia-proporcao">Formato</label>
          <select id="midia-proporcao" value={proporcao} onChange={(e) => setProporcao(e.target.value)}>
            {proporcoes.map((p) => <option key={p} value={p}>{p}</option>)}
          </select>
        </div>
        {modo === 'local' && (
          <div className={placa.serio ? 'error' : 'info'} role="status">Placa de vídeo: {placa.texto}</div>
        )}
        <textarea
          aria-label="Descrição"
          rows={4}
          maxLength={2000}
          placeholder={tipo === 'imagem' ? 'Descreva a imagem…' : 'Descreva o vídeo…'}
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
        />
        {falta && <p className="muted">{falta}</p>}
        {confirmando ? (
          <div className="info" role="alert">
            Isso usa a sua chave do Gemini e é cobrado na sua conta do Google{tipo === 'video' ? ' (vídeo custa bem mais que imagem)' : ''}.{' '}
            <button type="button" onClick={() => void gerar()}>Gerar e pagar</button>{' '}
            <button type="button" onClick={() => setConfirmando(false)}>Cancelar</button>
          </div>
        ) : (
          <button
            type="button"
            disabled={!prompt.trim() || !!falta || gerando}
            onClick={() => (modo === 'pago' ? setConfirmando(true) : void gerar())}
          >
            <Wand2 size={14} aria-hidden /> {gerando ? 'Gerando…' : 'Gerar'}
          </button>
        )}
        {tarefa?.estado === 'erro' && <div className="error" role="alert">{tarefa.erro}</div>}
        {gerando && <p className="muted">{tipo === 'video' ? 'Vídeo leva alguns minutos.' : 'Gerando a imagem…'}</p>}
      </section>

      <section className="card">
        <h3><ImageIcon size={16} aria-hidden /> Gerados</h3>
        {s.itens.length === 0 && <p className="muted">Nada gerado ainda.</p>}
        <div className="midia-grade">
          {s.itens.map((i) => (
            <figure key={i.id} className="midia-item">
              {i.tipo === 'imagem' ? (
                <img src={api.midiaUrl(i.id)} alt={i.prompt} loading="lazy" />
              ) : (
                <video src={api.midiaUrl(i.id)} controls preload="metadata" />
              )}
              <figcaption className="muted small">
                {i.prompt} · {i.modo === 'pago' ? 'pago' : 'local'}{' '}
                <a href={api.midiaUrl(i.id)} download>Baixar</a>{' '}
                <button type="button" onClick={() => void api.apagarMidia(i.id).then(load).catch((e: Error) => setErro(e.message))}>
                  Apagar
                </button>
              </figcaption>
            </figure>
          ))}
        </div>
      </section>

      <section className="card">
        <h3><Settings2 size={16} aria-hidden /> Configurar</h3>
        {aviso && <p className="muted" role="status">{aviso}</p>}
        <div className="field-row">
          <label htmlFor="midia-modelo-imagem">Modelo de imagem do Gemini</label>
          <input id="midia-modelo-imagem" spellCheck={false} value={cfg.midia_modelo_imagem} onChange={(e) => setCfg({ ...cfg, midia_modelo_imagem: e.target.value })} />
        </div>
        <div className="field-row">
          <label htmlFor="midia-modelo-video">Modelo de vídeo do Gemini (vazio = desligado)</label>
          <input id="midia-modelo-video" spellCheck={false} value={cfg.midia_modelo_video} onChange={(e) => setCfg({ ...cfg, midia_modelo_video: e.target.value })} />
        </div>
        <div className="field-row">
          <label htmlFor="midia-comfy">Endereço do ComfyUI</label>
          <input id="midia-comfy" spellCheck={false} value={cfg.midia_comfy_url} onChange={(e) => setCfg({ ...cfg, midia_comfy_url: e.target.value })} />
        </div>
        <div className="field-row">
          <label htmlFor="midia-fluxo-imagem">Fluxo do ComfyUI para imagem (.json)</label>
          <input id="midia-fluxo-imagem" spellCheck={false} placeholder={'C:\\ComfyUI\\fluxos\\flux.json'} value={cfg.midia_fluxo_imagem} onChange={(e) => setCfg({ ...cfg, midia_fluxo_imagem: e.target.value })} />
        </div>
        <div className="field-row">
          <label htmlFor="midia-fluxo-video">Fluxo do ComfyUI para vídeo (.json)</label>
          <input id="midia-fluxo-video" spellCheck={false} placeholder={'C:\\ComfyUI\\fluxos\\wan.json'} value={cfg.midia_fluxo_video} onChange={(e) => setCfg({ ...cfg, midia_fluxo_video: e.target.value })} />
        </div>
        <button type="button" onClick={() => void salvar()}>Salvar</button>
        <p className="muted small">Exporte o fluxo no ComfyUI com "Save (API Format)" e troque o texto do prompt por {'{{PROMPT}}'}. Passo a passo em docs/MIDIA.md.</p>
      </section>
    </div>
  );
}
