"""Historial para Deshacer (Ctrl+Z) y Rehacer (Ctrl+Y).

Guarda copias completas del proyecto. Los cambios seguidos hechos en menos
de `agrupar_seg` segundos (por ejemplo, escribir una palabra letra por
letra) se juntan en un solo paso, para que Ctrl+Z no deshaga de a una letra.
"""

from __future__ import annotations

import copy
import time


class Historial:
    def __init__(self, limite: int = 100, agrupar_seg: float = 1.2):
        self.limite = limite
        self.agrupar_seg = agrupar_seg
        self._atras: list[dict] = []
        self._adelante: list[dict] = []
        self._estado: dict | None = None     # último estado confirmado
        self._ultimo_cambio = 0.0

    def reiniciar(self, datos: dict) -> None:
        """Se llama al abrir o crear un proyecto: borra el historial."""
        self._atras.clear()
        self._adelante.clear()
        self._estado = copy.deepcopy(datos)
        self._ultimo_cambio = 0.0

    def registrar(self, datos: dict, agrupar: bool = True) -> None:
        """Se llama DESPUÉS de cada cambio, con los datos ya modificados."""
        ahora = time.monotonic()
        juntar = agrupar and self._atras and (ahora - self._ultimo_cambio) < self.agrupar_seg
        if not juntar and self._estado is not None:
            self._atras.append(self._estado)
            if len(self._atras) > self.limite:
                self._atras.pop(0)
        self._estado = copy.deepcopy(datos)
        self._adelante.clear()
        self._ultimo_cambio = ahora

    def puede_deshacer(self) -> bool:
        return bool(self._atras)

    def puede_rehacer(self) -> bool:
        return bool(self._adelante)

    def deshacer(self) -> dict | None:
        """Devuelve el estado anterior (una copia) o None si no hay."""
        if not self._atras:
            return None
        self._adelante.append(self._estado)
        self._estado = self._atras.pop()
        self._ultimo_cambio = 0.0
        return copy.deepcopy(self._estado)

    def rehacer(self) -> dict | None:
        if not self._adelante:
            return None
        self._atras.append(self._estado)
        self._estado = self._adelante.pop()
        self._ultimo_cambio = 0.0
        return copy.deepcopy(self._estado)
