"""Letra de los PDF.

Las letras básicas de los PDF (Helvetica) no traen algunos símbolos que se usan en
las EETT, como ≥, ≤, ±, Ø o ². Por eso se usa una letra TrueType con todos esos
símbolos: Arial en Windows; en otros sistemas, Liberation Sans o DejaVu Sans.
Si no se encuentra ninguna, se usa Helvetica (y esos símbolos podrían no verse).
"""

from __future__ import annotations

import os

NORMAL, NEGRITA, CURSIVA, NEGRITA_CURSIVA = "Helvetica", "Helvetica-Bold", "Helvetica-Oblique", "Helvetica-BoldOblique"

_CANDIDATAS = [
    # (normal, negrita, cursiva, negrita cursiva)
    [os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", n)
     for n in ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf")],
    ["/usr/share/fonts/truetype/liberation/LiberationSans-" + n + ".ttf"
     for n in ("Regular", "Bold", "Italic", "BoldItalic")],
    ["/usr/share/fonts/truetype/dejavu/DejaVuSans" + n + ".ttf"
     for n in ("", "-Bold", "-Oblique", "-BoldOblique")],
]
_listo = False


def registrar() -> None:
    """Registra la letra una sola vez y actualiza los nombres NORMAL, NEGRITA…"""
    global _listo, NORMAL, NEGRITA, CURSIVA, NEGRITA_CURSIVA
    if _listo:
        return
    _listo = True
    from reportlab.lib.fonts import addMapping
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    for rutas in _CANDIDATAS:
        if not all(os.path.exists(r) for r in rutas):
            continue
        try:
            nombres = ("SSPP", "SSPP-Bold", "SSPP-Italic", "SSPP-BoldItalic")
            for nombre, ruta in zip(nombres, rutas):
                pdfmetrics.registerFont(TTFont(nombre, ruta))
            addMapping("SSPP", 0, 0, "SSPP")
            addMapping("SSPP", 1, 0, "SSPP-Bold")
            addMapping("SSPP", 0, 1, "SSPP-Italic")
            addMapping("SSPP", 1, 1, "SSPP-BoldItalic")
            NORMAL, NEGRITA, CURSIVA, NEGRITA_CURSIVA = nombres
            return
        except Exception:  # noqa: BLE001  (archivo dañado: probar la siguiente)
            continue


def f(tipo: str = "normal") -> str:
    registrar()
    return {"normal": NORMAL, "negrita": NEGRITA, "cursiva": CURSIVA, "negrita_cursiva": NEGRITA_CURSIVA}[tipo]
