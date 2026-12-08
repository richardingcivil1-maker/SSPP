"""Corrector ortográfico en español (Plan 02, punto 2.12).

Usa el diccionario es_CL (Hunspell, proyecto RLA-ES) que viene en
sspp/recursos/diccionario, leído con la librería `spylls`.
Las palabras agregadas por el usuario se guardan en
%APPDATA%\\SSPP\\diccionario_usuario.txt (una por línea).
Si la librería no está instalada, el corrector simplemente no subraya nada.
"""

from __future__ import annotations

import os
import re

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QSyntaxHighlighter, QTextCharFormat

CARPETA = os.path.join(os.path.dirname(__file__), "recursos", "diccionario")

# Palabras técnicas de construcción que el diccionario general no trae
TECNICAS = """
enfierradura enfierraduras moldaje moldajes botadero botaderos sobretamaño sobreexcavación
emplantillado emplantillados radier radieres solerilla solerillas subrasante subrasantes
chancado chancados chancada chancadas geotextil geotextiles geomembrana geomembranas cubicación
cubicaciones itemizado itemizados traslapo traslapos sobrecimiento sobrecimientos hormigonado
hormigonados hormigonar hormigonera retiro tabiquería tabiquerías porcelanato porcelanatos
impermeabilizante impermeabilizantes epóxico epóxica epóxicos epóxicas ito mandante contratista
estabilizado estabilizada estabilizados estabilizadas compactación granulométrica granulométricas
volcanita volcanitas fibrocemento osb terciado terciados pino impregnado impregnados
cadeneta cadenetas alféizar dintel dinteles costanera costaneras cercha cerchas zincalum
hojalatería forjado escarpe escarpes rasante rasantes nivelación sello sellos dren drenes
pvc hdpe pead ppr hdg nch minvu serviu mop secplan gore fndr dom
""".split()


class Corrector:
    _instancia = None

    @classmethod
    def obtener(cls) -> "Corrector":
        if cls._instancia is None:
            cls._instancia = cls()
        return cls._instancia

    def __init__(self):
        self.disponible = False
        self._dic = None
        self._cache: dict[str, bool] = {}
        self._usuario: set[str] = set()
        try:
            from spylls.hunspell import Dictionary
            self._dic = Dictionary.from_files(os.path.join(CARPETA, "es_CL"))
            self.disponible = True
        except Exception:  # noqa: BLE001  (librería o archivos ausentes: corrector apagado)
            self.disponible = False
        self._cargar_usuario()

    # ----- diccionario del usuario
    @staticmethod
    def ruta_usuario() -> str:
        from .biblioteca import carpeta_usuario
        return os.path.join(carpeta_usuario(), "diccionario_usuario.txt")

    def _cargar_usuario(self):
        try:
            with open(self.ruta_usuario(), "r", encoding="utf-8") as f:
                self._usuario = {x.strip().lower() for x in f if x.strip()}
        except OSError:
            self._usuario = set()

    def agregar(self, palabra: str) -> None:
        p = palabra.strip().lower()
        if not p:
            return
        self._usuario.add(p)
        self._cache[p] = True
        with open(self.ruta_usuario(), "w", encoding="utf-8") as f:
            f.write("\n".join(sorted(self._usuario)))

    # ----- consulta
    def correcta(self, palabra: str) -> bool:
        if not self.disponible or len(palabra) < 3 or any(c.isdigit() for c in palabra):
            return True
        if palabra.isupper() and len(palabra) <= 5:        # siglas: ASTM, MINVU, NCh, CBR…
            return True
        clave = palabra.lower()
        if clave in self._cache:
            return self._cache[clave]
        ok = (clave in self._usuario or clave in TECNICAS
              or self._dic.lookup(palabra) or self._dic.lookup(clave) or self._dic.lookup(palabra.capitalize()))
        self._cache[clave] = bool(ok)
        return bool(ok)

    def sugerencias(self, palabra: str, maximo: int = 6) -> list[str]:
        if not self.disponible:
            return []
        try:
            base = palabra.lower() if palabra.isupper() else palabra
            salida = []
            for s in self._dic.suggest(base):
                s = s.upper() if palabra.isupper() else s
                if s not in salida:
                    salida.append(s)
                if len(salida) >= maximo:
                    break
            return salida
        except Exception:  # noqa: BLE001
            return []


_RE_PALABRA = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?", re.UNICODE)


class ResaltadorOrtografia(QSyntaxHighlighter):
    """Subraya en rojo ondulado las palabras que no están en el diccionario."""

    def __init__(self, documento):
        super().__init__(documento)
        self.corrector = Corrector.obtener()
        self.formato = QTextCharFormat()
        self.formato.setUnderlineStyle(QTextCharFormat.SpellCheckUnderline)
        self.formato.setUnderlineColor(QColor("#D92D20"))
        self.activo = self.corrector.disponible

    def highlightBlock(self, texto):
        if not self.activo:
            return
        for m in _RE_PALABRA.finditer(texto):
            if not self.corrector.correcta(m.group()):
                self.setFormat(m.start(), m.end() - m.start(), self.formato)


def palabra_en(texto: str, pos: int) -> tuple[int, int, str] | None:
    """Palabra que contiene la posición `pos` dentro de `texto`: (inicio, fin, palabra)."""
    for m in _RE_PALABRA.finditer(texto):
        if m.start() <= pos <= m.end():
            return m.start(), m.end(), m.group()
    return None


__all__ = ["Corrector", "ResaltadorOrtografia", "palabra_en", "Qt"]
