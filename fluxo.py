"""Fluxo entre módulos (Fase 1): o contrato mínimo de entrada e saída e o orçamento das tarefas longas.

Por que existe: os módulos do Pegasus (leitura, avaliação, registro no cofre) se falavam por dicionários soltos e
cada um decidia sozinho como avisar erro, o que gravou e o que ficou esperando a pessoa. Com isso, ligar dois
módulos obrigava a passar pelo `brain.handle_chat`, que só crescia. Agora cada etapa fala o mesmo envelope:

    Entrada(etapa, dados, origem, orcamento)  ->  função da etapa  ->  Saida(etapa, ok, dados, gravados,
                                                                         pendentes, avisos, erro, codigo,
                                                                         checkpoint)

Regras do contrato (a diretriz Hub-Worker: o Python decide, o modelo só propõe):

- `dados` da Saida é o que a etapa produziu (o conteúdo proposto pelo modelo, já conferido pelo Python). Vira os
  `dados` da Entrada da etapa seguinte em `encadear`.
- `gravados` lista o que a etapa escreveu no cofre (caminhos relativos). Só o Python grava; o modelo nunca.
- `pendentes` lista o que espera o "ok" da pessoa (por exemplo, o diff de uma nota reescrita). Nada ali foi gravado.
- `ok=False` vem com `erro` (texto para a pessoa) e `codigo` (para o Python decidir: parar tudo, pular, tentar de
  novo). Exceção dentro da etapa vira Saida com ok=False; a etapa seguinte não roda.
- `checkpoint` diz como continuar se a etapa parou no meio (por exemplo, por falta de orçamento).
- `Orcamento` limita chamadas ao modelo e tempo de relógio. A etapa chama `orcamento.gastar()` antes de cada
  chamada; passou do limite, sai `OrcamentoEsgotado`, que vira Saida com codigo="orcamento". Quem chamou guarda o
  checkpoint e pode continuar depois, sem refazer o que já foi feito.

Etapas que já falam este contrato: `biblioteca.etapa_ler_bloco` (leitura de um bloco do livro),
`brain.etapa_avaliar` (o Python calcula o placar do que o modelo propôs), `brain.etapa_registrar` (gravar no cofre
as ações propostas pelo modelo) e, desde a Fase 3, o chat inteiro: `brain.handle_chat` é
`encadear(preparar -> conversar -> revisar -> entregar)`. Detalhes em docs/CONTRATOS.md, seções 5 e 7.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable

VERSAO_CONTRATO = 1


class OrcamentoEsgotado(Exception):
    """A tarefa chegou no limite de chamadas ou de tempo. O progresso até aqui deve ficar no checkpoint."""

    code = "orcamento"

    def __init__(self, motivo: str, chamadas: int, segundos: float):
        self.motivo, self.chamadas, self.segundos = motivo, chamadas, segundos
        super().__init__(motivo)


class Orcamento:
    """Limite claro para tarefa longa: no máximo `max_chamadas` ao modelo e `max_segundos` de relógio.

    `None` (ou 0) num limite = sem limite daquele tipo. Thread-safe o bastante para uma tarefa por thread."""

    def __init__(self, max_chamadas: int | None = None, max_segundos: float | None = None,
                 relogio: Callable[[], float] = time.monotonic):
        self.max_chamadas = int(max_chamadas) if max_chamadas else None
        self.max_segundos = float(max_segundos) if max_segundos else None
        self._relogio = relogio
        self._inicio = relogio()
        self.chamadas = 0

    @property
    def segundos(self) -> float:
        return max(0.0, self._relogio() - self._inicio)

    def restante_segundos(self) -> float | None:
        return None if self.max_segundos is None else max(0.0, self.max_segundos - self.segundos)

    def _motivo(self, n: int = 1) -> str:
        if self.max_chamadas is not None and self.chamadas + n > self.max_chamadas:
            return f"chegou no limite de {self.max_chamadas} chamadas ao modelo"
        if self.max_segundos is not None and self.segundos >= self.max_segundos:
            return f"chegou no limite de {int(self.max_segundos // 60)} min"
        return ""

    def gastar(self, n: int = 1) -> None:
        """Conta `n` chamadas, ou levanta OrcamentoEsgotado se elas não cabem mais (antes de chamar o modelo)."""
        motivo = self._motivo(n)
        if motivo:
            raise OrcamentoEsgotado(motivo, self.chamadas, self.segundos)
        self.chamadas += n

    def cabe_espera(self, segundos: float) -> bool:
        """Esperar `segundos` (cota por minuto do provedor) ainda cabe no tempo?"""
        resta = self.restante_segundos()
        return resta is None or segundos < resta

    def resumo(self) -> dict:
        return {"chamadas": self.chamadas, "max_chamadas": self.max_chamadas,
                "segundos": round(self.segundos, 1), "max_segundos": self.max_segundos}


@dataclass(frozen=True)
class Entrada:
    etapa: str
    dados: dict = field(default_factory=dict)
    origem: str = ""  # quem pediu: "chat:<id>", "biblioteca:<id>"...
    orcamento: Orcamento | None = field(default=None, compare=False)


@dataclass
class Saida:
    etapa: str
    ok: bool = True
    dados: dict = field(default_factory=dict)
    gravados: list[str] = field(default_factory=list)
    pendentes: list[dict] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    erro: str = ""
    codigo: str = ""
    checkpoint: dict | None = None
    # Fase 3: a exceção original de uma etapa que falhou (fica fora de para_dict). Quem chamou pode levantá-la
    # de novo para manter o comportamento de antes (por exemplo, o chat devolve 400/404 pelo tipo do erro).
    excecao: BaseException | None = field(default=None, repr=False, compare=False)

    def para_dict(self) -> dict:
        return {"versao": VERSAO_CONTRATO, "etapa": self.etapa, "ok": self.ok, "dados": self.dados,
                "gravados": list(self.gravados), "pendentes": list(self.pendentes), "avisos": list(self.avisos),
                "erro": self.erro, "codigo": self.codigo, "checkpoint": self.checkpoint}


Etapa = Callable[[Entrada], Saida]


def falha(etapa: str, erro: str, codigo: str = "erro", checkpoint: dict | None = None) -> Saida:
    return Saida(etapa=etapa, ok=False, erro=str(erro or "Falhou.")[:500], codigo=codigo or "erro",
                 checkpoint=checkpoint)


def _codigo(e: BaseException) -> str:
    return str(getattr(e, "code", "") or type(e).__name__)


def executar(fn: Etapa, entrada: Entrada) -> Saida:
    """Roda uma etapa e garante o contrato: sempre devolve Saida, nunca deixa exceção escapar."""
    if not isinstance(entrada, Entrada) or not isinstance(entrada.dados, dict):
        return falha(getattr(entrada, "etapa", "?"), "Entrada fora do contrato.", "contrato")
    try:
        saida = fn(entrada)
    except OrcamentoEsgotado as e:
        saida = falha(entrada.etapa, f"Parei: {e.motivo}.", "orcamento")
        saida.excecao = e
        return saida
    except Exception as e:  # noqa: BLE001 - o contrato transforma qualquer falha em Saida(ok=False)
        msg = getattr(e, "message", None) or str(e) or type(e).__name__
        saida = falha(entrada.etapa, msg, _codigo(e))
        saida.excecao = e
        return saida
    if not isinstance(saida, Saida) or not isinstance(saida.dados, dict):
        return falha(entrada.etapa, "A etapa devolveu algo fora do contrato.", "contrato")
    if not saida.ok and not saida.codigo:
        saida.codigo = "erro"
    return saida


def encadear(entrada: Entrada, etapas: list[tuple[str, Etapa]]) -> Saida:
    """Roda as etapas em sequência (ex.: leitura -> avaliação -> registro). Os `dados` de uma viram a entrada da
    próxima; `gravados`, `pendentes` e `avisos` se somam. Para na primeira que falhar (e devolve a falha dela,
    com o que as anteriores já gravaram)."""
    dados = dict(entrada.dados)
    gravados: list[str] = []
    pendentes: list[dict] = []
    avisos: list[str] = []
    saida = Saida(etapa=entrada.etapa, dados=dados)
    for nome, fn in etapas:
        saida = executar(fn, Entrada(etapa=nome, dados=dados, origem=entrada.origem, orcamento=entrada.orcamento))
        gravados += [g for g in saida.gravados if g not in gravados]
        pendentes += saida.pendentes
        avisos += saida.avisos
        if not saida.ok:
            break
        dados = saida.dados
    saida.gravados, saida.pendentes, saida.avisos = gravados, pendentes, avisos
    return saida
