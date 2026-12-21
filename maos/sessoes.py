"""Fase 6: terminais que sobrevivem à troca de tela (docs/TERMINAL_POR_CONVERSA.md, N3, N6, S1 e S8).

Cada terminal tem uma chave (`chat:<id>` ou `projeto:<id>`). Fechar a aba, trocar de conversa ou cair o
WebSocket NÃO mata o shell: ao voltar, a janela reconecta pela chave e recebe primeiro o histórico guardado
(os últimos TERMINAL_BUFFER_KB) e depois a saída nova.

O shell só é encerrado quando:
- a pessoa clica em Encerrar;
- a conversa ou o projeto é excluído;
- fica TERMINAL_OCIOSO_MIN minutos sem nenhuma janela conectada;
- o Pegasus fecha ou reinicia (inclusive pela autoedição).
Encerrar mata a árvore inteira de processos (no Windows, `taskkill /T`), para não sobrar `claude`, `node`
ou `pwsh` órfão.

Uma chave tem no máximo UMA janela escrevendo por vez; outra janela na mesma chave entra só olhando e pode
"Assumir". O registro guarda abertura, reconexão e fechamento (com o motivo), nunca o que foi digitado nem a saída.
Nenhuma ferramenta da IA chega aqui: só o WebSocket da própria janela do Pegasus.
"""
from __future__ import annotations

import atexit
import itertools
import logging
import threading
import time
from collections import deque

from maos import pty_terminal
from maos import registro

log = logging.getLogger("pegasus.terminal")

VIGIA_S = 30
_ids = itertools.count(1)


class LimiteTerminais(Exception):
    def __init__(self, abertos: list[dict], maximo: int):
        nomes = ", ".join(f"{a['chave']} ({a['pasta']}{', sem janela' if not a['janelas'] else ''})" for a in abertos)
        super().__init__(f"Já existem {maximo} terminais abertos: {nomes}. Encerre um antes de abrir outro.")
        self.abertos = abertos


class Janela:
    """Uma aba conectada. `entregar` é chamado de outras threads; a fila é lida pelo WebSocket."""

    def __init__(self, entregar):
        self.id = next(_ids)
        self.entregar = entregar  # entregar(str | dict | None); None = o terminal acabou


class SessaoGerida:
    def __init__(self, gerenciador: "Gerenciador", chave: str, pasta: str, sessao, buffer_chars: int):
        self.g = gerenciador
        self.chave = chave
        self.pasta = pasta
        self.sessao = sessao
        self.criada = time.time()
        self._buffer: deque[str] = deque()
        self._tamanho = 0
        self._max = buffer_chars
        self._lock = threading.Lock()
        self.janelas: dict[int, Janela] = {}
        self.escritora: int | None = None
        self.sem_janela_desde: float | None = gerenciador.relogio()
        self.encerrada = False
        self._leitor = threading.Thread(target=self._ler, daemon=True, name=f"terminal-{chave}")
        self._leitor.start()

    # -- saída
    def _ler(self) -> None:
        while True:
            texto = self.sessao.ler()
            if texto is None:
                break
            with self._lock:
                self._buffer.append(texto)
                self._tamanho += len(texto)
                while self._tamanho > self._max and len(self._buffer) > 1:
                    self._tamanho -= len(self._buffer.popleft())
                if self._tamanho > self._max:  # um pedaço só maior que o buffer: guarda o final
                    so = self._buffer.pop()[-self._max:]
                    self._buffer.append(so)
                    self._tamanho = len(so)
                janelas = list(self.janelas.values())
            for j in janelas:
                j.entregar(texto)
        self.g._terminou(self, "saiu")

    def historico(self) -> str:
        with self._lock:
            return "".join(self._buffer)

    # -- janelas
    def conectar(self, janela: Janela) -> tuple[str, bool]:
        with self._lock:
            self.janelas[janela.id] = janela
            if self.escritora is None:
                self.escritora = janela.id
            self.sem_janela_desde = None
            return "".join(self._buffer), self.escritora == janela.id

    def desconectar(self, janela: Janela) -> None:
        avisar = None
        with self._lock:
            self.janelas.pop(janela.id, None)
            if self.escritora == janela.id:
                self.escritora = next(iter(self.janelas), None)  # a mais antiga que sobrou passa a escrever
                avisar = self.janelas.get(self.escritora) if self.escritora else None
            if not self.janelas:
                self.sem_janela_desde = self.g.relogio()
        if avisar:
            avisar.entregar({"type": "papel", "escritor": True})

    def assumir(self, janela: Janela) -> None:
        with self._lock:
            if janela.id not in self.janelas:
                return
            antiga = self.janelas.get(self.escritora) if self.escritora != janela.id else None
            self.escritora = janela.id
        if antiga:
            antiga.entregar({"type": "papel", "escritor": False})
        janela.entregar({"type": "papel", "escritor": True})

    def escrever(self, janela: Janela, texto: str) -> bool:
        if self.escritora != janela.id:
            return False
        self.sessao.escrever(texto)
        return True

    def redimensionar(self, janela: Janela, linhas: int, colunas: int) -> None:
        if self.escritora == janela.id:
            self.sessao.redimensionar(linhas, colunas)

    def resumo(self) -> dict:
        with self._lock:
            return {"chave": self.chave, "pasta": self.pasta, "desde": int(self.criada * 1000),
                    "janelas": len(self.janelas)}

    def _fechar(self) -> list[Janela]:
        with self._lock:
            if self.encerrada:
                return []
            self.encerrada = True
            janelas = list(self.janelas.values())
            self.janelas.clear()
        try:
            self.sessao.fechar()
        except Exception:  # fechar nunca derruba o servidor
            log.warning("Falha ao fechar o terminal %s", self.chave)
        return janelas


class Gerenciador:
    def __init__(self, relogio=time.monotonic, fabrica=None):
        self.relogio = relogio
        self.fabrica = fabrica or pty_terminal.Sessao
        self.sessoes: dict[str, SessaoGerida] = {}
        self._lock = threading.Lock()
        self._vigia: threading.Thread | None = None

    def obter_ou_abrir(self, cfg: dict, chave: str, cwd: str, pasta: str) -> tuple[SessaoGerida, bool]:
        """A sessão viva da chave, ou uma nova na pasta. `pasta` é o caminho relativo (vai para o registro)."""
        with self._lock:
            sg = self.sessoes.get(chave)
            if sg and not sg.encerrada:
                return sg, False
            maximo = int(cfg.get("terminal_max_sessoes") or 6)
            abertos = [s.resumo() for s in self.sessoes.values()]
            if max(pty_terminal.total(), len(self.sessoes)) >= maximo:
                raise LimiteTerminais(sorted(abertos, key=lambda a: (a["janelas"] > 0, a["desde"])), maximo)
            shell = cfg.get("terminal_shell")
            sessao = self.fabrica(cwd, limite=maximo, **({"shell": shell} if shell else {}))
            sg = SessaoGerida(self, chave, pasta, sessao, int(cfg.get("terminal_buffer_kb") or 256) * 1024)
            self.sessoes[chave] = sg
        registro.anotar("terminal_aberto", chave=chave, pasta=pasta)
        self._garantir_vigia()
        return sg, True

    def obter(self, chave: str) -> SessaoGerida | None:
        with self._lock:
            return self.sessoes.get(chave)

    def listar(self) -> list[dict]:
        with self._lock:
            return sorted((s.resumo() for s in self.sessoes.values()), key=lambda a: a["desde"])

    def encerrar(self, chave: str, motivo: str = "pessoa") -> bool:
        with self._lock:
            sg = self.sessoes.pop(chave, None)
        if not sg:
            return False
        self._finalizar(sg, motivo)
        return True

    def encerrar_prefixo(self, prefixo: str, motivo: str) -> int:
        with self._lock:
            chaves = [c for c in self.sessoes if c == prefixo or c.startswith(prefixo)]
        return sum(self.encerrar(c, motivo) for c in chaves)

    def _terminou(self, sg: SessaoGerida, motivo: str) -> None:
        with self._lock:
            if self.sessoes.get(sg.chave) is sg:
                self.sessoes.pop(sg.chave)
            else:
                motivo = ""  # já foi encerrada por outro caminho (e registrada lá)
        if motivo:
            self._finalizar(sg, motivo)

    def _finalizar(self, sg: SessaoGerida, motivo: str) -> None:
        janelas = sg._fechar()
        # Registra antes de avisar as janelas: quem recebe o "fim" pode ler o registro na mesma hora.
        if janelas or motivo:
            registro.anotar("terminal_fechado", chave=sg.chave, pasta=sg.pasta, motivo=motivo)
        for j in janelas:
            j.entregar(None)

    def limpar_ociosas(self, cfg: dict) -> list[str]:
        limite = int(cfg.get("terminal_ocioso_min") or 60) * 60
        agora = self.relogio()
        with self._lock:
            velhas = [c for c, s in self.sessoes.items()
                      if s.sem_janela_desde is not None and agora - s.sem_janela_desde >= limite]
        for c in velhas:
            self.encerrar(c, "ocioso")
        return velhas

    def encerrar_todas(self, motivo: str = "desligamento") -> None:
        with self._lock:
            chaves = list(self.sessoes)
        for c in chaves:
            self.encerrar(c, motivo)

    def _garantir_vigia(self) -> None:
        if self._vigia and self._vigia.is_alive():
            return

        def vigiar():
            import config  # import tardio: config lê o .env
            while True:
                time.sleep(VIGIA_S)
                with self._lock:
                    if not self.sessoes:
                        return
                try:
                    self.limpar_ociosas(config.load_config())
                except Exception:
                    log.warning("Falha ao conferir terminais ociosos")
        self._vigia = threading.Thread(target=vigiar, daemon=True, name="terminal-vigia")
        self._vigia.start()


gerenciador = Gerenciador()
atexit.register(gerenciador.encerrar_todas)
