"""Carta Gantt: datos, PDF (doble carta horizontal) y Excel, según el modelo del usuario
(carta_gantt_reposicion_cancha_sintetica_estadio_cent.xlsx).

Se guarda igual que SIGO: cada partida tiene `ganttSemanas` (lista de semanas
marcadas, contadas desde 0) y el proyecto `gantt.totalSemanas`.
En SSPP se ingresa INICIO y DURACIÓN; FIN = INICIO + DURACIÓN − 1.
"""

from __future__ import annotations

import math

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from . import fuentes, modelo, numeracion
from .papel import medidas_mm

VERDE_BARRA = "#C4D79B"
VERDE_TITULO = "#D8E4BC"
GRIS_TITULO = "#BFBFBF"
SEMANAS_POR_MES = 4


# ---------------------------------------------------------------------------
# Datos
# ---------------------------------------------------------------------------
def rango(it: dict) -> tuple[int | None, int | None]:
    """(inicio, duración) en semanas, contando desde 1. (None, None) si no tiene."""
    sem = [s for s in (it.get("ganttSemanas") or []) if isinstance(s, int)]
    if not sem:
        return None, None
    return min(sem) + 1, max(sem) - min(sem) + 1


def fijar_rango(it: dict, inicio, duracion) -> None:
    if not inicio or not duracion or inicio < 1 or duracion < 1:
        it["ganttSemanas"] = []
        return
    it["ganttSemanas"] = list(range(int(inicio) - 1, int(inicio) - 1 + int(duracion)))


def filas_gantt(datos: dict) -> list[dict]:
    """Filas del presupuesto, en orden (como el modelo): códigos numéricos y
    partidas con precio aunque su código sea letra o romano (p. ej. 'IV')."""
    return modelo.items_presupuesto(datos["items"])


def total_semanas(datos: dict) -> int:
    """Semanas a dibujar: el total del proyecto o lo que ocupe la partida más larga,
    redondeado a meses completos de 4 semanas."""
    n = int(datos["proyecto"].get("gantt", {}).get("totalSemanas") or 20)
    for it in filas_gantt(datos):
        ini, dur = rango(it)
        if ini:
            n = max(n, ini + dur - 1)
    return int(math.ceil(n / SEMANAS_POR_MES) * SEMANAS_POR_MES)


def _largo_mes(m: int, n: int) -> int:
    """Semanas del mes m (0, 1, …) dentro de una carta de n semanas: el último puede quedar incompleto."""
    return max(0, min(SEMANAS_POR_MES, n - m * SEMANAS_POR_MES))


def semanas_documento(datos: dict) -> int:
    """Semanas del PDF/Excel: la carta termina en la semana en que termina la última actividad.
    Si todavía no hay actividades programadas, se usa el total del proyecto."""
    fines = [ini + dur - 1 for ini, dur in (rango(it) for it in filas_gantt(datos)) if ini]
    return max(fines) if fines else total_semanas(datos)


def anio(datos: dict) -> str:
    f = str(datos["proyecto"].get("fecha") or "")
    return f[:4] + "." if len(f) >= 4 else ""


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------
def generar_pdf(datos: dict, ruta: str, registro: dict | None = None) -> None:
    from .pdf import ParrafoAncla, _imagen_desde_dataurl, _txt, logos_del_proyecto  # evita import circular

    conf = datos[modelo.CLAVE_SSPP]["documentos"]["gantt"]
    ancho, alto = medidas_mm(conf)
    margen = float(conf.get("margenMm") or 10) * mm
    doc = SimpleDocTemplate(ruta, pagesize=(ancho * mm, alto * mm), leftMargin=margen,
                            rightMargin=margen, topMargin=margen, bottomMargin=margen)
    util = ancho * mm - 2 * margen
    p = datos["proyecto"]

    f9 = ParagraphStyle("g9", fontName=fuentes.f("normal"), fontSize=7.5, leading=9)
    f9b = ParagraphStyle("g9b", parent=f9, fontName=fuentes.f("negrita"))
    f9c = ParagraphStyle("g9c", parent=f9b, alignment=TA_CENTER)
    historia = []

    # Franja "CARTA GANTT"
    banda = Table([[Paragraph("CARTA GANTT", ParagraphStyle("cg", fontName=fuentes.f("negrita"), fontSize=11))]],
                  colWidths=[util])
    banda.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(VERDE_TITULO)),
                               ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    historia.append(banda)

    # Datos + logos (1 logo a la derecha como el modelo; 2 logos, uno a cada lado)
    info = [[Paragraph(e, f9), Paragraph(v, f9)] for e, v in (
        ("OBRA", (p.get("nombre") or "").upper()),
        ("UBICACIÓN", ": " + (p.get("ubicacion") or "").upper()),
        ("REGIÓN", ": " + (("REGIÓN DE " + p["region"].upper()) if p.get("region") else "")),
        ("FECHA", anio(datos)))]
    t_info = Table(info, colWidths=[25 * mm, util * 0.55 - 25 * mm])
    t_info.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 1),
                                ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))
    logos = [i for i in (_imagen_desde_dataurl(x, 55 * mm, 18 * mm) for x in logos_del_proyecto(datos)) if i]
    if len(logos) >= 2:
        cab = Table([[logos[0], t_info, logos[1]]], colWidths=[60 * mm, util - 120 * mm, 60 * mm])
    else:
        cab = Table([[t_info, logos[0] if logos else ""]], colWidths=[util - 60 * mm, 60 * mm])
    cab.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("ALIGN", (-1, 0), (-1, 0), "RIGHT"),
                             ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    historia += [Spacer(1, 2 * mm), cab, Spacer(1, 4 * mm)]

    # Tabla
    n = semanas_documento(datos)
    meses = math.ceil(n / SEMANAS_POR_MES)
    fijas = [18 * mm, None, 10 * mm, 15 * mm, 17 * mm, 13 * mm]
    ancho_sem = min(9 * mm, (util - 18 * mm - 10 * mm - 15 * mm - 17 * mm - 13 * mm - 70 * mm) / n)
    fijas[1] = util - sum(x for x in fijas if x) - ancho_sem * n
    anchos = fijas + [ancho_sem] * n

    f1 = [Paragraph(t, f9c) for t in ("ITEM", "DESCRIPCIÓN", "UN", "INICIO<br/>(sem)", "DURACIÓN<br/>(sem)", "FIN<br/>(sem)")]
    f1 += sum(([Paragraph(f"MES {m + 1}", f9c)] + [""] * (_largo_mes(m, n) - 1) for m in range(meses)), [])
    f2 = [""] * 6 + [Paragraph("SEM", ParagraphStyle("s", parent=f9c, fontSize=6))] * n
    f3 = [""] * 6 + [Paragraph(str(i + 1), f9c) for i in range(n)]
    filas = [f1, f2, f3]
    estilo = [
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#808080")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 2), ("RIGHTPADDING", (0, 0), (-1, -1), 2),
    ]
    for c in range(6):
        estilo.append(("SPAN", (c, 0), (c, 2)))
    for m in range(meses):
        c0 = 6 + m * SEMANAS_POR_MES
        estilo.append(("SPAN", (c0, 0), (c0 + _largo_mes(m, n) - 1, 0)))
        estilo.append(("LINEBEFORE", (c0, 0), (c0, -1), 1.2, colors.black))
    estilo.append(("LINEAFTER", (-1, 0), (-1, -1), 1.2, colors.black))
    estilo.append(("LINEBELOW", (0, 2), (-1, 2), 1.2, colors.black))
    estilo.append(("BOX", (0, 0), (-1, -1), 1.2, colors.black))

    for it in filas_gantt(datos):
        r = len(filas)
        titulo = numeracion.es_titulo(it)
        ini, dur = (None, None) if titulo else rango(it)
        fin = ini + dur - 1 if ini else None
        e = f9b if titulo else f9
        filas.append([Paragraph(_txt(it.get("codigo", "")), e),
                      ParrafoAncla(_txt(it.get("nombre", "")), e, it.get("id"), registro),
                      Paragraph(it.get("unidad", ""), ParagraphStyle("u", parent=f9, alignment=TA_CENTER)),
                      Paragraph(str(ini or ""), ParagraphStyle("n", parent=f9, alignment=TA_CENTER)),
                      Paragraph(str(dur or ""), ParagraphStyle("n", parent=f9, alignment=TA_CENTER)),
                      Paragraph(str(fin or ""), ParagraphStyle("n", parent=f9, alignment=TA_CENTER))] + [""] * n)
        if titulo:
            estilo.append(("BACKGROUND", (0, r), (1, r), colors.HexColor(GRIS_TITULO)))
        elif ini:
            estilo.append(("BACKGROUND", (6 + ini - 1, r), (6 + fin - 1, r), colors.HexColor(VERDE_BARRA)))
    tabla = Table(filas, colWidths=anchos, repeatRows=3)
    tabla.setStyle(TableStyle(estilo))
    historia.append(tabla)

    # Firmas marcadas "en Gantt" (mismo bloque que los demás documentos)
    from . import firmas
    historia += firmas.bloque_pdf(datos, "enGantt", util, tam=8)
    doc.build(historia)


# ---------------------------------------------------------------------------
# Excel (igual al modelo: fórmulas y formato condicional)
# ---------------------------------------------------------------------------
def generar_excel(datos: dict, ruta: str) -> None:
    try:
        from openpyxl import Workbook
        from openpyxl.drawing.image import Image as XLImage
        from openpyxl.formatting.rule import FormulaRule
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter
    except ImportError as e:  # pragma: no cover
        raise RuntimeError("Falta la librería 'openpyxl'. Cierra SSPP y ábrelo con ejecutar.bat "
                           "para que se instale.") from e

    p = datos["proyecto"]
    n = semanas_documento(datos)
    meses = math.ceil(n / SEMANAS_POR_MES)
    wb = Workbook()
    ws = wb.active
    ws.title = "Carta Gantt"
    fino = Side(style="thin", color="808080")
    grueso = Side(style="medium", color="000000")
    borde = Border(left=fino, right=fino, top=fino, bottom=fino)
    b9 = Font(name="Arial", size=9, bold=True)
    n9 = Font(name="Arial", size=9)
    centro = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ultima_col = get_column_letter(6 + n)

    ws.merge_cells(f"A1:{ultima_col}1")
    ws["A1"] = "CARTA GANTT"
    ws["A1"].font = Font(name="Arial", size=12, bold=True)
    for c in range(1, 7 + n):
        ws.cell(1, c).fill = PatternFill("solid", fgColor=VERDE_TITULO[1:])
    for fila, (e, v) in enumerate((("OBRA", (p.get("nombre") or "").upper()),
                                    ("UBICACIÓN", ": " + (p.get("ubicacion") or "").upper()),
                                    ("REGIÓN", ": " + (("REGIÓN DE " + p["region"].upper() + ".") if p.get("region") else "")),
                                    ("FECHA", anio(datos))), start=2):
        ws.cell(fila, 1, e).font = n9
        ws.cell(fila, 2, v).font = n9

    # Encabezado de la tabla (filas 7-9)
    for c, t in enumerate(("ITEM", "DESCRIPCION", "UN", "INICIO\n(sem)", "DURACIÓN\n(sem)", "FIN\n(sem)"), start=1):
        ws.merge_cells(start_row=7, start_column=c, end_row=9, end_column=c)
        ws.cell(7, c, t)
    for m in range(meses):
        c0 = 7 + m * SEMANAS_POR_MES
        if _largo_mes(m, n) > 1:
            ws.merge_cells(start_row=7, start_column=c0, end_row=7, end_column=c0 + _largo_mes(m, n) - 1)
        ws.cell(7, c0, f"MES {m + 1}")
    for i in range(n):
        ws.cell(8, 7 + i, "SEM")
        ws.cell(9, 7 + i, i + 1)
    for r in (7, 8, 9):
        for c in range(1, 7 + n):
            ws.cell(r, c).font = b9
            ws.cell(r, c).alignment = centro
            ws.cell(r, c).border = borde

    # Partidas
    r = 10
    gris = PatternFill("solid", fgColor=GRIS_TITULO[1:])
    for it in filas_gantt(datos):
        titulo = numeracion.es_titulo(it)
        ws.cell(r, 1, it.get("codigo", ""))
        ws.cell(r, 2, it.get("nombre", ""))
        ws.cell(r, 3, it.get("unidad", "") or None)
        ini, dur = (None, None) if titulo else rango(it)
        if ini:
            ws.cell(r, 4, ini)
            ws.cell(r, 5, dur)
        ws.cell(r, 6, f'=IF(D{r}="","",D{r}+E{r}-1)')
        for c in range(1, 7 + n):
            cel = ws.cell(r, c)
            cel.font = b9 if titulo else n9
            cel.border = borde
            if c >= 3:
                cel.alignment = Alignment(horizontal="center", vertical="center")
        if titulo:
            ws.cell(r, 1).fill = gris
            ws.cell(r, 2).fill = gris
        r += 1
    ult = max(r - 1, 10)

    # Barras: formato condicional como el modelo
    ws.conditional_formatting.add(
        f"G10:{ultima_col}{ult}",
        FormulaRule(formula=["AND(ISNUMBER($D10),G$9>=$D10,G$9<=$F10)"],
                    fill=PatternFill("solid", bgColor=VERDE_BARRA[1:], fgColor=VERDE_BARRA[1:])))
    # Líneas gruesas entre meses
    for m in range(meses + 1):
        c = min(7 + m * SEMANAS_POR_MES, 7 + n)
        for rr in range(7, ult + 1):
            if c <= 6 + n:
                cel = ws.cell(rr, c)
                cel.border = Border(left=grueso, right=cel.border.right, top=cel.border.top, bottom=cel.border.bottom)
            else:
                cel = ws.cell(rr, c - 1)
                cel.border = Border(left=cel.border.left, right=grueso, top=cel.border.top, bottom=cel.border.bottom)

    ws.column_dimensions["A"].width = 12.9
    ws.column_dimensions["B"].width = 46
    ws.column_dimensions["C"].width = 5
    for col in ("D", "E", "F"):
        ws.column_dimensions[col].width = 10
    for i in range(n):
        ws.column_dimensions[get_column_letter(7 + i)].width = 5
    ws.freeze_panes = "G10"

    # Logo(s): a la derecha (y a la izquierda si hay dos)
    import base64
    import io
    from .pdf import logos_del_proyecto
    for k, logo in enumerate(logos_del_proyecto(datos)[:2]):
        try:
            img = XLImage(io.BytesIO(base64.b64decode(logo.split(",", 1)[1])))
        except Exception:  # noqa: BLE001
            continue
        esc = min(260 / img.width, 70 / img.height, 1)
        img.width, img.height = img.width * esc, img.height * esc
        ws.add_image(img, get_column_letter(max(7, 6 + n - 6)) + "2" if k == 0 else "D2")

    # Impresión: el papel elegido para la Gantt (doble carta por defecto), horizontal,
    # ajustado al ancho, encabezado repetido
    from .excel import PAPEL_EXCEL
    ws.page_setup.paperSize = PAPEL_EXCEL.get(
        datos[modelo.CLAVE_SSPP]["documentos"]["gantt"].get("papel"), ws.PAPERSIZE_TABLOID)
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = "7:9"
    ws.print_area = f"A1:{ultima_col}{ult}"
    ws.page_margins.left = ws.page_margins.right = 0.4
    wb.save(ruta)
