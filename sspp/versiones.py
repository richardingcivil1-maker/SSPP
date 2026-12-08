"""Versiones del proyecto (REV01, REV02…) y comparación entre ellas (Plan 02, punto 2.6).

Cada versión es una copia del proyecto guardada DENTRO del mismo archivo .json
(en sspp.versiones), sin logos, imágenes ni documentos adjuntos para no agrandar
el archivo. Sirve para comparar y como respaldo para responder observaciones.
"""

from __future__ import annotations

import copy
import re
from datetime import datetime

from . import modelo

CAMPOS = [("codigo", "Código"), ("nombre", "Designación"), ("unidad", "Unidad"), ("cantidad", "Cantidad"),
          ("valorUnitario", "P. Unitario"), ("descripcion", "Especificación técnica")]


def lista(datos: dict) -> list[dict]:
    return datos.setdefault(modelo.CLAVE_SSPP, {}).setdefault("versiones", [])


def siguiente_nombre(datos: dict) -> str:
    mayor = 0
    for v in lista(datos):
        m = re.match(r"REV\s*0*(\d+)", v.get("nombre", ""), re.I)
        if m:
            mayor = max(mayor, int(m.group(1)))
    actual = re.match(r"REV\s*0*(\d+)", str(datos["proyecto"].get("version") or ""), re.I)
    if actual and not lista(datos):
        mayor = int(actual.group(1)) - 1
    return f"REV{mayor + 1:02d}"


def foto(datos: dict) -> dict:
    """Copia liviana del estado actual (sin logos, imágenes ni archivos)."""
    p = copy.deepcopy(datos["proyecto"])
    p["logo"] = p["logo2"] = None
    items = []
    for it in datos["items"]:
        c = {k: copy.deepcopy(it.get(k)) for k in ("id", "codigo", "nombre", "unidad", "cantidad",
                                                   "valorUnitario", "descripcion", "tablasFormato")}
        c["nImagenes"] = len(it.get("imagenes") or [])
        items.append(c)
    return {"proyecto": p, "items": items}


def guardar_version(datos: dict, nombre: str, nota: str = "") -> dict:
    v = {"id": modelo.nuevo_id("rev"), "nombre": nombre.strip() or siguiente_nombre(datos),
         "fecha": datetime.now().isoformat(timespec="minutes"), "nota": nota.strip(), **foto(datos)}
    lista(datos).append(v)
    return v


def eliminar_version(datos: dict, version_id: str) -> None:
    datos[modelo.CLAVE_SSPP]["versiones"] = [v for v in lista(datos) if v["id"] != version_id]


def _total(estado: dict) -> float:
    return modelo.totales({"proyecto": estado["proyecto"], "items": estado["items"]})["total"]


def _clave_nombre(it):
    return " ".join(str(it.get("nombre") or "").upper().split())


def comparar(a: dict, b: dict) -> dict:
    """Diferencias de la versión `a` (antes) a la `b` (después).
    Devuelve {"cambios": [...], "total_a", "total_b"}. Cada cambio:
    {tipo: agregada|eliminada|modificada, codigo, nombre, campo, antes, despues}."""
    items_a, items_b = a["items"], b["items"]
    por_id_b = {it.get("id"): it for it in items_b if it.get("id")}
    usados_b = set()
    pares = []
    sin_par_a = []
    for it in items_a:
        otro = por_id_b.get(it.get("id"))
        if otro is not None:
            pares.append((it, otro))
            usados_b.add(id(otro))
        else:
            sin_par_a.append(it)
    # Segundo intento: misma designación (por si las partidas se reimportaron)
    restantes_b = {}
    for it in items_b:
        if id(it) not in usados_b:
            restantes_b.setdefault(_clave_nombre(it), []).append(it)
    eliminadas = []
    for it in sin_par_a:
        candidatos = restantes_b.get(_clave_nombre(it)) or []
        if candidatos and _clave_nombre(it):
            otro = candidatos.pop(0)
            pares.append((it, otro))
            usados_b.add(id(otro))
        else:
            eliminadas.append(it)
    agregadas = [it for it in items_b if id(it) not in usados_b]

    cambios = []
    for it in eliminadas:
        cambios.append({"tipo": "eliminada", "codigo": it.get("codigo", ""), "nombre": it.get("nombre", ""),
                        "campo": "", "antes": "", "despues": ""})
    for it in agregadas:
        cambios.append({"tipo": "agregada", "codigo": it.get("codigo", ""), "nombre": it.get("nombre", ""),
                        "campo": "", "antes": "", "despues": ""})
    for ia, ib in pares:
        for campo, etiqueta in CAMPOS:
            va, vb = ia.get(campo), ib.get(campo)
            if campo == "descripcion":
                if (va or "").strip() != (vb or "").strip():
                    antes, despues = _fragmentos(va or "", vb or "")
                    cambios.append({"tipo": "modificada", "codigo": ib.get("codigo", ""), "nombre": ib.get("nombre", ""),
                                    "campo": etiqueta, "antes": antes, "despues": despues})
                continue
            if (va if va not in ("", None) else None) != (vb if vb not in ("", None) else None):
                cambios.append({"tipo": "modificada", "codigo": ib.get("codigo", ""), "nombre": ib.get("nombre", ""),
                                "campo": etiqueta, "antes": _valor(campo, va), "despues": _valor(campo, vb)})
        ta, tb = modelo.total_item(ia), modelo.total_item(ib)
        if ta != tb and (ta is not None or tb is not None):
            cambios.append({"tipo": "modificada", "codigo": ib.get("codigo", ""), "nombre": ib.get("nombre", ""),
                            "campo": "P. Total", "antes": modelo.fmt_dinero(ta), "despues": modelo.fmt_dinero(tb)})
    for campo, etiqueta in (("ggPct", "% Gastos generales"), ("utPct", "% Utilidades"), ("ivaPct", "% IVA")):
        va, vb = a["proyecto"].get(campo), b["proyecto"].get(campo)
        if float(va or 0) != float(vb or 0):
            cambios.append({"tipo": "modificada", "codigo": "", "nombre": "(proyecto)", "campo": etiqueta,
                            "antes": modelo.fmt_cantidad(float(va or 0)), "despues": modelo.fmt_cantidad(float(vb or 0))})
    orden = {"eliminada": 0, "agregada": 1, "modificada": 2}
    cambios.sort(key=lambda c: (orden[c["tipo"]], _orden_codigo(c["codigo"])))
    return {"cambios": cambios, "total_a": _total(a), "total_b": _total(b)}


def _orden_codigo(c):
    partes = re.findall(r"\d+|[A-Za-z]+", str(c or ""))
    return [(0, int(x)) if x.isdigit() else (1, x) for x in partes]


def _valor(campo, v):
    if v in (None, ""):
        return "—"
    if campo == "valorUnitario":
        return modelo.fmt_dinero(v)
    if campo == "cantidad":
        return modelo.fmt_cantidad(v)
    return str(v)


def _fragmentos(a: str, b: str, contexto: int = 30) -> tuple[str, str]:
    """Muestra solo la parte del texto que cambió, con un poco de contexto."""
    import difflib
    a, b = " ".join(a.split()), " ".join(b.split())
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    cambios = [op for op in sm.get_opcodes() if op[0] != "equal"]
    if not cambios:
        return _resumen(a), _resumen(b)
    i1, i2 = cambios[0][1], cambios[-1][2]
    j1, j2 = cambios[0][3], cambios[-1][4]
    def corte(t, x, y):
        ini, fin = max(0, x - contexto), min(len(t), y + contexto)
        frag = t[ini:fin]
        return ("…" if ini else "") + (frag or "(vacío)") + ("…" if fin < len(t) else "")
    return _resumen(corte(a, i1, i2), 160), _resumen(corte(b, j1, j2), 160)


def _resumen(texto, n=90):
    t = " ".join(str(texto or "").split())
    return (t[:n] + "…") if len(t) > n else (t or "—")


# ---------------------------------------------------------------------------
# Exportar la comparación
# ---------------------------------------------------------------------------
def exportar_pdf(resultado: dict, nombre_a: str, nombre_b: str, datos: dict, ruta: str) -> None:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from xml.sax.saxutils import escape

    from . import fuentes
    doc = SimpleDocTemplate(ruta, pagesize=landscape((215.9 * mm, 330.2 * mm)),
                            leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm, bottomMargin=12 * mm)
    t9 = ParagraphStyle("c", fontName=fuentes.f(), fontSize=8, leading=10)
    tb = ParagraphStyle("cb", parent=t9, fontName=fuentes.f("negrita"))
    tit = ParagraphStyle("t", fontName=fuentes.f("negrita"), fontSize=13, leading=16)
    h = [Paragraph(escape(f"Comparación de versiones: {nombre_a} → {nombre_b}"), tit),
         Paragraph(escape(datos["proyecto"].get("nombre") or ""), t9), Spacer(1, 4 * mm),
         Paragraph(escape(f"Total {nombre_a}: {modelo.fmt_dinero(resultado['total_a'])}   ·   "
                          f"Total {nombre_b}: {modelo.fmt_dinero(resultado['total_b'])}   ·   "
                          f"Diferencia: {modelo.fmt_dinero(resultado['total_b'] - resultado['total_a'])}"), tb),
         Spacer(1, 4 * mm)]
    filas = [[Paragraph(x, tb) for x in ("Cambio", "Ítem", "Designación", "Campo", "Antes", "Después")]]
    for c in resultado["cambios"]:
        filas.append([Paragraph(escape(str(c[k])), t9) for k in ("tipo", "codigo", "nombre", "campo", "antes", "despues")])
    if len(filas) == 1:
        filas.append([Paragraph("Sin diferencias", t9)] + [""] * 5)
    ancho = landscape((215.9 * mm, 330.2 * mm))[0] - 24 * mm
    t = Table(filas, colWidths=[ancho * f for f in (0.08, 0.06, 0.26, 0.12, 0.24, 0.24)], repeatRows=1)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9CA3AF")),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EDF4")),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    doc.build(h + [t])


def exportar_excel(resultado: dict, nombre_a: str, nombre_b: str, ruta: str) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Comparación"
    ws.append([f"Comparación de versiones: {nombre_a} → {nombre_b}"])
    ws["A1"].font = Font(bold=True, size=12)
    ws.append([f"Total {nombre_a}", resultado["total_a"], f"Total {nombre_b}", resultado["total_b"],
               "Diferencia", resultado["total_b"] - resultado["total_a"]])
    for col in ("B", "D", "F"):
        ws[f"{col}2"].number_format = '"$"#,##0'
    ws.append([])
    ws.append(["Cambio", "Ítem", "Designación", "Campo", "Antes", "Después"])
    for c in ws[4]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="E8EDF4")
    for c in resultado["cambios"]:
        ws.append([c["tipo"], c["codigo"], c["nombre"], c["campo"], c["antes"], c["despues"]])
    for col, w in zip("ABCDEF", (12, 9, 45, 22, 40, 40)):
        ws.column_dimensions[col].width = w
    wb.save(ruta)
