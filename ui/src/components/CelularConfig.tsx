import { useEffect, useState } from 'react';
import { Smartphone } from 'lucide-react';
import { Toggle } from './Toggle';
import { api, type CelularStatus } from '../api';
import { limparEndereco, problemaSenha } from '../celular';

/** Fase 8: Pegasus no celular pelo Tailscale, com senha. Tudo aqui só muda no PC. */
export function CelularConfig() {
  const [s, setS] = useState<CelularStatus | null>(null);
  const [endereco, setEndereco] = useState('');
  const [senha, setSenha] = useState('');
  const [repetida, setRepetida] = useState('');
  const [erro, setErro] = useState('');
  const [aviso, setAviso] = useState('');
  const [busy, setBusy] = useState(false);

  const load = () =>
    api
      .celular()
      .then((d) => {
        setS(d);
        setEndereco(d.endereco);
      })
      .catch((e: Error) => setErro(e.message));
  useEffect(() => {
    void load();
  }, []);

  const fazer = async (acao: () => Promise<unknown>, ok: string) => {
    setErro('');
    setAviso('');
    setBusy(true);
    try {
      await acao();
      await load();
      setAviso(ok);
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  if (!s) return <section className="card"><h3><Smartphone size={16} aria-hidden /> Celular</h3>{erro ? <div className="error">{erro}</div> : <p className="muted">Carregando…</p>}</section>;

  if (s.de_fora) {
    return (
      <section className="card">
        <h3><Smartphone size={16} aria-hidden /> Celular</h3>
        <p className="muted">Você está usando o Pegasus pelo celular. Essas opções só mudam no PC.</p>
        <button type="button" onClick={() => void api.sairCelular().then(() => window.location.assign('/celular/entrar'))}>
          Sair deste celular
        </button>
      </section>
    );
  }

  const senhaErro = senha || repetida ? problemaSenha(senha, repetida) : '';
  return (
    <section className="card">
      <h3><Smartphone size={16} aria-hidden /> Celular</h3>
      <p className="muted">
        Abre o Pegasus no celular pela sua rede Tailscale, com senha. O Pegasus continua fechado para a internet. Mudar
        configurações, aprovar ações no computador e o terminal ficam só no PC.
      </p>
      {erro && <div className="error" role="alert">{erro}</div>}
      {aviso && <p className="muted" role="status">{aviso}</p>}
      <div className="field-row">
        <label htmlFor="celular-ativo">Permitir acesso pelo celular</label>
        <Toggle
          id="celular-ativo"
          checked={s.ativo}
          onChange={(v) => {
            if (busy || (v && (!s.senha_definida || !s.endereco))) return;
            void fazer(() => api.salvarCelular({ celular_ativo: v ? 'true' : 'false' }),
              v ? 'Acesso pelo celular ligado.' : 'Acesso pelo celular desligado.');
          }}
        />
      </div>
      {!s.ativo && (!s.senha_definida || !s.endereco) && (
        <p className="muted">Para ligar, salve o endereço do PC e defina a senha abaixo.</p>
      )}
      <div className="field-row">
        <label htmlFor="celular-endereco">Endereço do PC no Tailscale</label>
        <input
          id="celular-endereco"
          spellCheck={false}
          placeholder="meu-pc.tail1234.ts.net"
          value={endereco}
          onChange={(e) => setEndereco(e.target.value)}
        />
        <button
          type="button"
          disabled={busy || limparEndereco(endereco) === s.endereco}
          onClick={() => void fazer(() => api.salvarCelular({ celular_endereco: limparEndereco(endereco) }), 'Endereço salvo.')}
        >
          Salvar endereço
        </button>
      </div>
      <div className="field-row">
        <label htmlFor="celular-senha">{s.senha_definida ? 'Trocar a senha' : 'Senha do celular'}</label>
        <input id="celular-senha" type="password" autoComplete="new-password" value={senha} onChange={(e) => setSenha(e.target.value)} />
        <input
          aria-label="Repita a senha"
          placeholder="Repita a senha"
          type="password"
          autoComplete="new-password"
          value={repetida}
          onChange={(e) => setRepetida(e.target.value)}
        />
        <button
          type="button"
          disabled={busy || !senha || !!senhaErro}
          onClick={() =>
            void fazer(async () => {
              await api.senhaCelular(senha);
              setSenha('');
              setRepetida('');
            }, 'Senha salva. Celulares que já tinham entrado precisam entrar de novo.')
          }
        >
          Salvar senha
        </button>
      </div>
      {senhaErro && <p className="err-text">{senhaErro}</p>}
      {s.senha_definida && (
        <div className="field-row">
          <button type="button" disabled={busy} onClick={() => void fazer(() => api.encerrarCelular(), 'Todos os celulares foram desconectados.')}>
            Desconectar todos os celulares
          </button>
        </div>
      )}
      <p className="muted">
        No PC, rode uma vez no terminal: <code>{s.comando}</code>
        {s.link && (
          <>
            {' '}e abra <code>{s.link}</code> no celular, com o Tailscale ligado.
          </>
        )}{' '}
        A sessão dura {s.sessao_dias} dias.
      </p>
    </section>
  );
}
