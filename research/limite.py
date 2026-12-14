"""Pesquisa — limite de buscas por minuto (janela deslizante de 60 s, segura entre threads)."""
from __future__ import annotations

import collections
import threading
import time


class LimiteExcedido(Exception):
    """A janela não abriu dentro da espera máxima."""


class Limitador:
    def __init__(self, por_minuto: int, janela: float = 60.0, relogio=time.monotonic, dormir=time.sleep):
        self.por_minuto = max(int(por_minuto), 1)
        self.janela = janela
        self._relogio = relogio
        self._dormir = dormir
        self._marcas: collections.deque = collections.deque()
        self._lock = threading.Lock()

    def _limpar(self, agora: float) -> None:
        while self._marcas and agora - self._marcas[0] >= self.janela:
            self._marcas.popleft()

    def espera_necessaria(self) -> float:
        with self._lock:
            agora = self._relogio()
            self._limpar(agora)
            if len(self._marcas) < self.por_minuto:
                return 0.0
            return self.janela - (agora - self._marcas[0])

    def adquirir(self, espera_max: float = 20.0) -> None:
        """Reserva uma busca; espera a janela abrir até `espera_max` segundos, senão LimiteExcedido."""
        esperou = 0.0
        while True:
            with self._lock:
                agora = self._relogio()
                self._limpar(agora)
                if len(self._marcas) < self.por_minuto:
                    self._marcas.append(agora)
                    return
                falta = self.janela - (agora - self._marcas[0])
            if esperou + falta > espera_max:
                raise LimiteExcedido(f"Limite de {self.por_minuto} buscas por minuto atingido.")
            self._dormir(falta)
            esperou += falta
