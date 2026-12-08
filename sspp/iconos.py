"""Íconos de la barra lateral (Plan 03, punto 20).

Son íconos de línea de Tabler Icons (licencia MIT, ver recursos/iconos/LICENSE-tabler.txt),
guardados como archivos SVG dentro de SSPP: funcionan sin internet. Se pintan del mismo
color que el texto del botón (gris azulado normal, blanco en la sección activa).
"""

from __future__ import annotations

import os

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap, QTransform

CARPETA = os.path.join(os.path.dirname(__file__), "recursos", "iconos")

# sección de la barra lateral → (archivo, girar 90°)
SECCIONES = {
    "Datos y logos": ("id", False),
    "Partidas y EETT": ("list-details", False),
    "Presupuesto": ("calculator", False),
    "Especificaciones técnicas": ("file-text", False),
    "Carta Gantt": ("chart-bar", True),          # barras acostadas, como una carta Gantt
    "Documentos": ("folders", False),
    "Observaciones": ("message-check", False),
}
TAMANO = 20


def _pixmap(nombre: str, color: str, lado: int, girar: bool, escala: float = 2.0) -> QPixmap | None:
    from PySide6.QtSvg import QSvgRenderer
    ruta = os.path.join(CARPETA, nombre + ".svg")
    try:
        with open(ruta, "r", encoding="utf-8") as f:
            svg = f.read().replace("currentColor", QColor(color).name())
    except OSError:
        return None
    r = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    if not r.isValid():
        return None
    px = int(lado * escala)
    pm = QPixmap(px, px)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    r.render(p)
    p.end()
    if girar:
        pm = pm.transformed(QTransform().rotate(90), Qt.SmoothTransformation)
    pm.setDevicePixelRatio(escala)
    return pm


def icono_seccion(texto: str, color_normal: str = "#C9D5E3", color_activo: str = "#FFFFFF") -> QIcon:
    """Ícono para un botón de la barra lateral (vacío si no se encuentra el archivo)."""
    nombre, girar = SECCIONES.get(texto, (None, False))
    icono = QIcon()
    if not nombre:
        return icono
    for color, modo, estado in ((color_normal, QIcon.Normal, QIcon.Off), (color_activo, QIcon.Normal, QIcon.On),
                                (color_activo, QIcon.Active, QIcon.Off), (color_activo, QIcon.Active, QIcon.On)):
        pm = _pixmap(nombre, color, TAMANO, girar)
        if pm is not None:
            icono.addPixmap(pm, modo, estado)
    return icono


def tamano() -> QSize:
    return QSize(TAMANO, TAMANO)
