"""Bloque de firmas, igual en todos los documentos (PDF y Word).

- Hasta 3 firmas por fila. 1 → centrada · 2 → una a cada lado · 3 → una fila ·
  4 → 2 + 2 · 5 o más → filas de 3 (la última, centrada).
- Todas las líneas del mismo largo y a la misma altura en cada fila; nombre y cargo centrados.
- 25 mm libres sobre cada línea para firmar a mano.
- El bloque completo nunca se corta entre dos hojas.
"""

from __future__ import annotations

ESPACIO_FIRMA_MM = 25
LARGO_LINEA_MM = 62


def lista(datos: dict, clave_doc: str) -> list[dict]:
    return [f for f in datos["proyecto"].get("firmas", []) if f.get(clave_doc)
            and (f.get("nombre") or f.get("cargo"))]


def filas(n: int) -> list[int]:
    """Cuántas firmas van en cada fila."""
    if n <= 0:
        return []
    if n <= 3:
        return [n]
    if n == 4:
        return [2, 2]
    salida = [3] * (n // 3)
    if n % 3:
        salida.append(n % 3)
    return salida


# ---------------------------------------------------------------------------
# PDF (ReportLab)
# ---------------------------------------------------------------------------
def bloque_pdf(datos: dict, clave_doc: str, ancho_util: float, tam=8.5):
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import KeepTogether, Paragraph, Spacer, Table, TableStyle
    from xml.sax.saxutils import escape

    from . import fuentes

    fs = lista(datos, clave_doc)
    if not fs:
        return []
    e_n = ParagraphStyle("firma_n", fontName=fuentes.f("negrita"), fontSize=tam, leading=tam + 2.5,
                         alignment=TA_CENTER)
    e_c = ParagraphStyle("firma_c", fontName=fuentes.f("normal"), fontSize=tam - 0.5, leading=tam + 2,
                         alignment=TA_CENTER)
    max_cols = max(filas(len(fs)))
    ancho_col = min(ancho_util / max_cols, 95 * mm)
    largo = min(LARGO_LINEA_MM * mm, ancho_col - 8 * mm)
    contenido = [Spacer(1, 6 * mm)]
    k = 0
    for n in filas(len(fs)):
        celdas = []
        for f in fs[k:k + n]:
            b = Table([[""], [Paragraph(escape(f.get("nombre", "")), e_n)],
                       [Paragraph(escape(f.get("cargo", "")), e_c)]],
                      colWidths=[largo], rowHeights=[ESPACIO_FIRMA_MM * mm, None, None])
            b.setStyle(TableStyle([("LINEBELOW", (0, 0), (0, 0), 0.8, colors.black),
                                   ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                   ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                                   ("TOPPADDING", (0, 1), (-1, 1), 3)]))
            celdas.append(b)
        k += n
        t = Table([celdas], colWidths=[ancho_col] * n, hAlign="CENTER")
        t.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER"), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
        contenido += [t, Spacer(1, 6 * mm)]
    return [KeepTogether(contenido)]


# ---------------------------------------------------------------------------
# Word (python-docx)
# ---------------------------------------------------------------------------
def bloque_word(doc, datos: dict, clave_doc: str, ancho_util_mm: float) -> None:
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Mm, Pt

    fs = lista(datos, clave_doc)
    if not fs:
        return
    max_cols = max(filas(len(fs)))
    ancho_col = min(ancho_util_mm / max_cols, 95)
    largo = min(LARGO_LINEA_MM, ancho_col - 8)
    guiones = "_" * max(18, int(largo / 2.1))     # ~2,1 mm por guion bajo en Arial 10

    inicio = doc.add_paragraph()
    inicio.paragraph_format.keep_with_next = True
    k = 0
    grupos = filas(len(fs))
    for i, n in enumerate(grupos):
        t = doc.add_table(rows=3, cols=n)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        for col in t.columns:
            col.width = Mm(ancho_col)
        for r in range(3):
            tr_pr = t.rows[r]._tr.get_or_add_trPr()
            no_cortar = OxmlElement("w:cantSplit")
            tr_pr.append(no_cortar)
        for j, f in enumerate(fs[k:k + n]):
            textos = (guiones, f.get("nombre", ""), f.get("cargo", ""))
            for r, texto in enumerate(textos):
                celda = t.cell(r, j)
                celda.width = Mm(ancho_col)
                par = celda.paragraphs[0]
                par.alignment = WD_ALIGN_PARAGRAPH.CENTER
                fmt = par.paragraph_format
                fmt.space_after = Pt(0)
                fmt.keep_with_next = not (i == len(grupos) - 1 and r == 2)
                fmt.keep_together = True
                if r == 0:
                    fmt.space_before = Pt(ESPACIO_FIRMA_MM * 2.835)   # 25 mm libres para firmar
                run = par.add_run(texto)
                run.bold = r == 1
                run.font.size = Pt(9.5 if r else 10)
        k += n
        if i < len(grupos) - 1:
            sep = doc.add_paragraph()
            sep.paragraph_format.keep_with_next = True
        # sin bordes
        tbl_pr = t._tbl.tblPr
        bordes = OxmlElement("w:tblBorders")
        for lado in ("top", "left", "bottom", "right", "insideH", "insideV"):
            e = OxmlElement(f"w:{lado}")
            e.set(qn("w:val"), "nil")
            bordes.append(e)
        tbl_pr.append(bordes)
