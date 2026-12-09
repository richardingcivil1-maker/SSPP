"""Generación de los PDF (Presupuesto y EETT) con ReportLab.

El tamaño de hoja se fija en milímetros exactos, así que Oficio Chile
(216 × 330 mm) sale tal cual, sin aproximarlo a Legal.
"""

from __future__ import annotations

import base64
import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

from . import fuentes, modelo
from .papel import medidas_mm

AZUL = colors.HexColor("#1F3A5F")
GRIS = colors.HexColor("#6B7280")
LINEA = colors.HexColor("#9CA3AF")
FONDO_TITULO = colors.HexColor("#E8EDF4")


# ---------------------------------------------------------------------------
# Estilos
# ---------------------------------------------------------------------------
# Formato común de las EETT para PDF y Word (v1.6.1, pedido de Richard: que salgan iguales).
# h = (tamaño, ¿cursiva?, color) por nivel de título.
ESTILO_EETT = {"cuerpo": 10, "h": [(11, False, "1F3A5F"), (10, False, "000000"), (10, True, "000000")]}
ENC_ARRIBA_MM = 10      # distancia del encabezado al borde superior de la hoja
ENC_ALTO_MM = 18        # alto del encabezado (logo)
ENC_TOP_MM = ENC_ARRIBA_MM + ENC_ALTO_MM + 5      # margen superior mínimo cuando hay encabezado


def _estilos():
    return {
        "titulo": ParagraphStyle("titulo", fontName=fuentes.f("negrita"), fontSize=14,
                                 leading=17, textColor=AZUL, alignment=TA_LEFT),
        "meta": ParagraphStyle("meta", fontName=fuentes.f("normal"), fontSize=9, leading=12),
        "celda": ParagraphStyle("celda", fontName=fuentes.f("normal"), fontSize=8.5, leading=10.5),
        "celda_b": ParagraphStyle("celda_b", fontName=fuentes.f("negrita"), fontSize=8.5, leading=10.5),
        "num": ParagraphStyle("num", fontName=fuentes.f("normal"), fontSize=8.5, leading=10.5,
                              alignment=TA_RIGHT),
        "num_b": ParagraphStyle("num_b", fontName=fuentes.f("negrita"), fontSize=8.5,
                                leading=10.5, alignment=TA_RIGHT),
        "cab": ParagraphStyle("cab", fontName=fuentes.f("negrita"), fontSize=8, leading=10,
                              textColor=colors.white, alignment=TA_CENTER),
        # Mismos tamaños que el Word (v1.6.1): títulos 11/10/10, texto 10, Arial
        "h0": ParagraphStyle("h0", fontName=fuentes.f("negrita"), fontSize=ESTILO_EETT["h"][0][0],
                             leading=14, spaceBefore=10, spaceAfter=3, textColor=AZUL),
        "h1": ParagraphStyle("h1", fontName=fuentes.f("negrita"), fontSize=ESTILO_EETT["h"][1][0],
                             leading=12.5, spaceBefore=6, spaceAfter=2),
        "h2": ParagraphStyle("h2", fontName=fuentes.f("negrita_cursiva"), fontSize=ESTILO_EETT["h"][2][0],
                             leading=12.5, spaceBefore=4, spaceAfter=2),
        "cuerpo": ParagraphStyle("cuerpo", fontName=fuentes.f("normal"), fontSize=ESTILO_EETT["cuerpo"],
                                 leading=13, alignment=TA_JUSTIFY, spaceAfter=4),
        "pie_img": ParagraphStyle("pie_img", fontName=fuentes.f("cursiva"), fontSize=8,
                                  leading=10, textColor=GRIS, alignment=TA_CENTER),
        "firma_n": ParagraphStyle("firma_n", fontName=fuentes.f("negrita"), fontSize=8.5,
                                  leading=10.5, alignment=TA_CENTER),
        "firma_c": ParagraphStyle("firma_c", fontName=fuentes.f("normal"), fontSize=8, leading=10,
                                  alignment=TA_CENTER),
    }


def _p(texto, estilo):
    """Párrafo con el texto escapado y los saltos de línea respetados."""
    t = escape(str(texto or "")).replace("\t", "&nbsp;&nbsp;&nbsp;&nbsp;")
    return Paragraph(t.replace("\n", "<br/>"), estilo)


def _txt(texto):
    t = escape(str(texto or "")).replace("\t", "&nbsp;&nbsp;&nbsp;&nbsp;")
    return t.replace("\n", "<br/>")


class ParrafoAncla(Paragraph):
    """Párrafo que anota en `registro` (dict) en qué hoja y a qué altura quedó dibujada
    una partida. Lo usa la vista previa para saber qué partida se pinchó."""

    def __init__(self, texto, estilo, item_id=None, registro=None, **kw):
        super().__init__(texto, estilo, **kw)
        self._item_id = item_id
        self._registro = registro

    def drawOn(self, canvas, x, y, _sW=0):
        if self._registro is not None and self._item_id:
            ax, ay = canvas.absolutePosition(x, y)
            self._registro[self._item_id] = {"pagina": canvas.getPageNumber(), "y0": ay,
                                             "y1": ay + self.height, "x0": ax}
        super().drawOn(canvas, x, y, _sW)


# ---------------------------------------------------------------------------
# Imágenes en base64 (logo e imágenes de EETT)
# ---------------------------------------------------------------------------
def _imagen_desde_dataurl(data_url: str, ancho_max: float, alto_max: float):
    if not data_url or "," not in data_url:
        return None
    try:
        crudo = base64.b64decode(data_url.split(",", 1)[1])
        lector = ImageReader(io.BytesIO(crudo))
        w, h = lector.getSize()
    except Exception:
        return None
    escala = min(ancho_max / w, alto_max / h, 1e9)
    return Image(io.BytesIO(crudo), width=w * escala, height=h * escala)


# ---------------------------------------------------------------------------
# Encabezado, datos del proyecto, firmas, pie de página
# ---------------------------------------------------------------------------
MESES = ["ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO", "AGOSTO",
         "SEPTIEMBRE", "OCTUBRE", "NOVIEMBRE", "DICIEMBRE"]
AZUL_PORTADA = colors.HexColor("#1F6FB5")


def logos_del_proyecto(datos) -> list[str]:
    p = datos["proyecto"]
    return [x for x in (p.get("logo"), p.get("logo2")) if x]


def fila_logos(datos, ancho_util, alto_max=22 * mm, ancho_max=55 * mm):
    """1 logo → centrado. 2 logos → uno a la izquierda y otro a la derecha."""
    imgs = [i for i in (_imagen_desde_dataurl(x, ancho_max, alto_max) for x in logos_del_proyecto(datos)) if i]
    if not imgs:
        return None
    if len(imgs) == 1:
        t = Table([[imgs[0]]], colWidths=[ancho_util])
        t.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    else:
        t = Table([[imgs[0], "", imgs[1]]], colWidths=[ancho_util * 0.4, ancho_util * 0.2, ancho_util * 0.4])
        t.setStyle(TableStyle([("ALIGN", (0, 0), (0, 0), "LEFT"), ("ALIGN", (2, 0), (2, 0), "RIGHT"),
                               ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                               ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    return t


def mes_anio(fecha_iso: str) -> str:
    try:
        a, m, _ = str(fecha_iso).split("-")
        return f"{MESES[int(m) - 1]} - {a}"
    except (ValueError, IndexError):
        return ""


def _portada(datos, titulo, ancho_util, alto_util):
    """Portada como el modelo del usuario: logos · título · PROYECTO · ficha · mes y año."""
    p = datos["proyecto"]
    e_tit = ParagraphStyle("pt", fontName=fuentes.f("negrita"), fontSize=20, leading=24, alignment=TA_CENTER)
    e_proy = ParagraphStyle("pp", fontName=fuentes.f("negrita"), fontSize=15, leading=19, alignment=TA_CENTER)
    e_nom = ParagraphStyle("pn", fontName=fuentes.f("negrita"), fontSize=16, leading=21, alignment=TA_CENTER,
                           textColor=AZUL_PORTADA)
    e_fi = ParagraphStyle("pf", fontName=fuentes.f("normal"), fontSize=10, leading=13)
    e_mes = ParagraphStyle("pm", fontName=fuentes.f("negrita"), fontSize=13, leading=16, alignment=TA_CENTER)
    linea = Table([[""]], colWidths=[ancho_util * 0.85], rowHeights=[2])
    linea.setStyle(TableStyle([("LINEABOVE", (0, 0), (-1, -1), 0.8, colors.black)]))

    ficha = []
    for etiqueta, clave in (("REGIÓN", "region"), ("PROVINCIA", "provincia"), ("COMUNA", "comuna"),
                            ("PROYECTISTA", "profesional"), ("MANDANTE", "mandante"), ("VERSIÓN", "version")):
        if p.get(clave):
            ficha.append([_p(etiqueta, e_fi), _p(":", e_fi), _p(str(p[clave]).upper(), e_fi)])
    t_ficha = None
    if ficha:
        t_ficha = Table(ficha, colWidths=[32 * mm, 8 * mm, ancho_util * 0.85 - 40 * mm])
        t_ficha.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0),
                                     ("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))

    nombre = (p.get("nombre") or "").upper()
    bloque = []
    logos = fila_logos(datos, ancho_util, alto_max=30 * mm, ancho_max=60 * mm)
    bloque.append(logos if logos else Spacer(1, 30 * mm))
    bloque += [Spacer(1, alto_util * 0.16), _p(titulo.upper(), e_tit), Spacer(1, 3 * mm), linea,
               Spacer(1, alto_util * 0.10), _p("PROYECTO:", e_proy), Spacer(1, 3 * mm),
               _p(f"“{nombre}”" if nombre else "", e_nom), Spacer(1, alto_util * 0.08)]
    if t_ficha:
        bloque += [t_ficha, Spacer(1, 4 * mm)]
    bloque += [linea, Spacer(1, 5 * mm), _p(mes_anio(p.get("fecha")), e_mes), PageBreak()]
    return bloque


def textos_encabezado(datos) -> list[str]:
    """Las dos líneas del encabezado de página de las EETT (título y nombre del proyecto)."""
    nombre = (datos["proyecto"].get("nombre") or "").strip()
    lineas = [modelo.encabezado_eett(datos)] + ([nombre] if nombre else [])
    return [x.rstrip() if x.rstrip().endswith(".") else x.rstrip() + "." for x in lineas]


def _dibujar_encabezado(canvas, doc, datos):
    """Encabezado de página (igual al del Word): texto | línea gris | logo."""
    ancho, alto = doc.pagesize
    util = ancho - doc.leftMargin - doc.rightMargin
    izq = util * 0.62
    y0 = alto - ENC_ARRIBA_MM * mm - ENC_ALTO_MM * mm         # parte de abajo de la franja
    est = ParagraphStyle("enc", fontName=fuentes.f("negrita_cursiva"), fontSize=9, leading=11,
                         alignment=TA_CENTER)
    par = Paragraph("<br/>".join(escape(x) for x in textos_encabezado(datos)), est)
    _, h = par.wrap(izq - 4 * mm, ENC_ALTO_MM * mm)
    par.drawOn(canvas, doc.leftMargin + 2 * mm, y0 + (ENC_ALTO_MM * mm - h) / 2)
    canvas.setStrokeColor(colors.HexColor("#808080"))
    canvas.setLineWidth(1.5)
    xl = doc.leftMargin + izq
    canvas.line(xl, y0, xl, y0 + ENC_ALTO_MM * mm)
    logos = logos_del_proyecto(datos)
    if logos and "," in logos[0]:
        try:
            lector = ImageReader(io.BytesIO(base64.b64decode(logos[0].split(",", 1)[1])))
            w, h = lector.getSize()
            esc = min((util - izq - 8 * mm) / w, ENC_ALTO_MM * mm / h)
            canvas.drawImage(lector, xl + 3 * mm, y0 + (ENC_ALTO_MM * mm - h * esc) / 2,
                             w * esc, h * esc, mask="auto")
        except Exception:  # noqa: BLE001
            pass


def _encabezado(datos, titulo, est, ancho_util, portada=False, alto_util=0, con_logos=False,
                logos_arriba=True):
    """Inicio del documento. Con portada: portada + título. Sin portada: logos + título + datos."""
    p = datos["proyecto"]
    tit = _p(titulo.upper(), est["titulo"])
    t = Table([[tit]], colWidths=[ancho_util])
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LINEBELOW", (0, 0), (-1, 0), 1.2, AZUL),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
    ]))
    if portada:
        # Después de la portada, la hoja del título también lleva los logos
        logos = fila_logos(datos, ancho_util) if con_logos else None
        return (_portada(datos, titulo, ancho_util, alto_util) + ([logos, Spacer(1, 4 * mm)] if logos else [])
                + [t, Spacer(1, 5 * mm)])
    salida = []
    logos = fila_logos(datos, ancho_util) if logos_arriba else None
    if logos:
        salida += [logos, Spacer(1, 4 * mm)]
    filas = []
    for etiqueta, clave in (("Proyecto", "nombre"), ("Mandante", "mandante"),
                            ("Fecha", "fecha"), ("Profesional", "profesional"),
                            ("N° Contrato", "contrato")):
        valor = p.get(clave)
        if clave == "contrato" and not valor:
            continue
        if clave == "fecha" and valor and len(str(valor)) == 10 and str(valor)[4] == "-":
            a, m, d = str(valor).split("-")
            valor = f"{d}-{m}-{a}"
        filas.append([_p(etiqueta + ":", est["celda_b"]), _p(valor, est["meta"])])
    meta = Table(filas, colWidths=[28 * mm, ancho_util - 28 * mm])
    meta.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                              ("LEFTPADDING", (0, 0), (-1, -1), 0),
                              ("TOPPADDING", (0, 0), (-1, -1), 1),
                              ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))
    return salida + [t, Spacer(1, 4 * mm), meta, Spacer(1, 5 * mm)]


NEGRO = colors.black
GRIS_TITULO_PRES = colors.HexColor("#D9D9D9")
GRIS_SUBTITULO_PRES = colors.HexColor("#EFEFEF")


def ficha_presupuesto(datos) -> list[tuple[str, str]]:
    """Datos del encabezado municipal: PROYECTO, UBICACIÓN, COMUNA, PROVINCIA, REGIÓN."""
    p = datos["proyecto"]
    filas = [("PROYECTO", (p.get("nombre") or "").upper())]
    for e, k in (("UBICACIÓN", "ubicacion"), ("COMUNA", "comuna"), ("PROVINCIA", "provincia"), ("REGIÓN", "region")):
        if p.get(k):
            filas.append((e, str(p[k]).upper()))
    return filas


def encabezado_presupuesto(datos, titulo, ancho_util):
    """Encabezado como el formato municipal: logo | título + ficha | logo."""
    e_tit = ParagraphStyle("pt_pres", fontName=fuentes.f("negrita_cursiva"), fontSize=10, leading=13,
                           alignment=TA_CENTER)
    e_f = ParagraphStyle("pf_pres", fontName=fuentes.f("cursiva"), fontSize=8.5, leading=10.5)
    ancho_logo = 42 * mm
    centro = ancho_util - 2 * ancho_logo
    imgs = [i for i in (_imagen_desde_dataurl(x, ancho_logo - 2 * mm, 30 * mm) for x in logos_del_proyecto(datos)) if i]
    izq = imgs[0] if imgs else ""
    der = imgs[1] if len(imgs) > 1 else ""
    ficha = Table([[_p(e, e_f), _p(":", e_f), _p(v, e_f)] for e, v in ficha_presupuesto(datos)],
                  colWidths=[24 * mm, 5 * mm, centro - 29 * mm])
    ficha.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 1),
                               ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0.5),
                               ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    bloque = [_p(titulo.upper(), e_tit), Spacer(1, 5 * mm), ficha]
    t = Table([[izq, bloque, der]], colWidths=[ancho_logo, centro, ancho_logo])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                           ("ALIGN", (0, 0), (0, 0), "LEFT"), ("ALIGN", (2, 0), (2, 0), "RIGHT"),
                           ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    return [t, Spacer(1, 3 * mm)]


def _firmas(datos, clave_doc, est, ancho_util):
    from . import firmas
    return firmas.bloque_pdf(datos, clave_doc, ancho_util)


def _pie_pagina(titulo, saltar_primera=False):
    def dibujar(canvas, doc):
        if saltar_primera and doc.page == 1:
            return
        canvas.saveState()
        canvas.setFont(fuentes.f("normal"), 7.5)
        canvas.setFillColor(GRIS)
        ancho, _ = doc.pagesize
        canvas.drawString(doc.leftMargin, doc.bottomMargin / 2, titulo)
        canvas.drawRightString(ancho - doc.rightMargin, doc.bottomMargin / 2,
                               f"Página {doc.page}")
        canvas.restoreState()
    return dibujar


def _documento(ruta, conf):
    ancho, alto = medidas_mm(conf)
    margen = float(conf.get("margenMm") or 15) * mm
    doc = SimpleDocTemplate(ruta, pagesize=(ancho * mm, alto * mm),
                            leftMargin=margen, rightMargin=margen,
                            topMargin=margen, bottomMargin=margen + 4 * mm)
    return doc, ancho * mm - 2 * margen


# ---------------------------------------------------------------------------
# PRESUPUESTO
# ---------------------------------------------------------------------------
def generar_itemizado(datos: dict, ruta: str, registro: dict | None = None) -> None:
    """Itemizado para licitación: el presupuesto sin precios (Plan 02, punto 2.5)."""
    generar_presupuesto(datos, ruta, registro, sin_precios=True)


def bloque_oferente(ancho_util, est):
    filas = [[_p(e, est["celda_b"]), ""] for e in ("Nombre o razón social del oferente:", "RUT:",
                                                  "Representante legal:", "Firma:", "Fecha:")]
    t = Table(filas, colWidths=[60 * mm, ancho_util - 60 * mm], rowHeights=[9 * mm] * 4 + [9 * mm])
    t.setStyle(TableStyle([("LINEBELOW", (1, 0), (1, -1), 0.6, colors.black),
                           ("VALIGN", (0, 0), (-1, -1), "BOTTOM"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    return [Spacer(1, 8 * mm), t]


def generar_presupuesto(datos: dict, ruta: str, registro: dict | None = None, sin_precios: bool = False) -> None:
    conf = datos[modelo.CLAVE_SSPP]["documentos"]["presupuesto"]
    doc, ancho_util = _documento(ruta, conf)
    est = _estilos()
    portada = bool(datos[modelo.CLAVE_SSPP].get("portada", {}).get("presupuesto"))
    titulo_doc = "Itemizado — oferta económica" if sin_precios else modelo.titulo_presupuesto(datos)
    historia = (_portada(datos, titulo_doc, ancho_util, doc.height) if portada else []) + \
        encabezado_presupuesto(datos, titulo_doc, ancho_util)

    # Anchos de columna proporcionales al ancho disponible
    fr = [0.08, 0.43, 0.08, 0.12, 0.145, 0.145]
    anchos = [ancho_util * f for f in fr]
    e_cab = ParagraphStyle("cab_pres", parent=est["cab"], textColor=NEGRO, fontSize=7.5, leading=9)
    filas = [[Paragraph(t, e_cab) for t in
              ("ITEM", "DESCRIPCIÓN", "UNIDAD", "CANT. OBRAS<br/>CONTRAT.", "PRECIO<br/>UNITARIO ($)", "TOTAL ($)")]]
    estilos_fila = []
    items = datos["items"]
    for it in items:
        if not modelo.es_codigo_numerico(it.get("codigo")):
            continue
        nv = modelo.nivel(it["codigo"])
        sangria = "&nbsp;" * (nv * 3)
        if modelo.es_partida(it):
            filas.append([
                _p(it["codigo"], est["celda"]),
                ParrafoAncla(sangria + escape(it.get("nombre", "")), est["celda"], it.get("id"), registro),
                _p(it.get("unidad", ""), est["celda"]),
                _p(modelo.fmt_cantidad(it["cantidad"]), est["num"]),
                "" if sin_precios else _p(modelo.fmt_dinero(it["valorUnitario"]), est["num"]),
                "" if sin_precios else _p(modelo.fmt_dinero(modelo.total_item(it)), est["num"]),
            ])
        else:
            # Títulos sin monto: los totales van solo al final del presupuesto
            filas.append([
                _p(it["codigo"], est["celda_b"]),
                ParrafoAncla(sangria + escape(it.get("nombre", "")), est["celda_b"], it.get("id"), registro),
                "", "", "", "",
            ])
            estilos_fila.append(("SPAN", (1, len(filas) - 1), (5, len(filas) - 1)))
            estilos_fila.append(("BACKGROUND", (0, len(filas) - 1), (-1, len(filas) - 1),
                                 GRIS_TITULO_PRES if nv == 0 else GRIS_SUBTITULO_PRES))
    n_items = len(filas)

    # Totales: van pegados al final de la misma tabla, bajo las columnas de precios
    p = datos["proyecto"]
    t = modelo.totales(datos)

    def pct(v):
        return modelo.fmt_cantidad(float(v or 0))
    if sin_precios:
        t = {k: None for k in t}
    filas_tot = [
        ("Valor neto", t["neto"]),
        (f"Gastos generales ({pct(p.get('ggPct'))}%)", t["gg"]),
        ("Subtotal + gastos generales", t["sub1"]),
        (f"Utilidades ({pct(p.get('utPct'))}%)", t["ut"]),
        ("Subtotal + GG + utilidades", t["sub2"]),
        (f"I.V.A. ({pct(p.get('ivaPct'))}%)", t["iva"]),
        ("TOTAL PRESUPUESTO", t["total"]),
    ]
    uf = modelo.total_uf(datos)
    if uf is not None and not sin_precios and datos[modelo.CLAVE_SSPP].get("mostrarUF"):
        filas_tot.append((f"Total en UF (UF {modelo.fmt_dinero(p['valorUF'], 2)} al {modelo.fecha_cl(p.get('fechaUF'))})",
                          None))

    def valor(e, v):
        if e.startswith("Total en UF"):
            return "UF " + modelo.fmt_uf(uf)
        return "" if v is None else modelo.fmt_dinero(v)
    e_tot = ParagraphStyle("tot", parent=est["celda_b"], fontSize=10, leading=12)
    e_tot_n = ParagraphStyle("totn", parent=est["num_b"], fontSize=10, leading=12)
    for e, v in filas_tot:
        es_total = e == "TOTAL PRESUPUESTO"
        filas.append(["", "", _p(e, e_tot if es_total else est["celda"]), "", "",
                      _p(valor(e, v), e_tot_n if es_total else est["num"])])
    fila_total = n_items + [e for e, _ in filas_tot].index("TOTAL PRESUPUESTO")
    estilos_tot = []
    for k in range(n_items, len(filas)):
        estilos_tot.append(("SPAN", (2, k), (4, k)))
        if k != fila_total - 1:
            estilos_tot.append(("LINEBELOW", (2, k), (5, k), 0.4, LINEA))
    estilos_tot += [
        ("TOPPADDING", (0, n_items), (-1, n_items), 6),
        ("LINEABOVE", (2, fila_total), (5, fila_total), 1.2, NEGRO),
        ("TOPPADDING", (0, fila_total), (-1, fila_total), 5),
        ("BOTTOMPADDING", (0, fila_total), (-1, fila_total), 5),
        # Las últimas partidas no se separan de los totales (nunca queda el cuadro solo en una hoja)
        ("NOSPLIT", (0, max(1, n_items - 2)), (-1, -1)),
    ]
    tabla = Table(filas, colWidths=anchos, repeatRows=1)
    tabla.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("VALIGN", (0, 0), (-1, 0), "MIDDLE"),
        ("GRID", (0, 0), (-1, n_items - 1), 0.5, NEGRO),
        ("BOX", (0, 0), (-1, n_items - 1), 0.9, NEGRO),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ("TOPPADDING", (0, 0), (-1, 0), 4), ("BOTTOMPADDING", (0, 0), (-1, 0), 4),
    ] + estilos_fila + estilos_tot))
    historia.append(tabla)
    final = bloque_oferente(ancho_util, est) if sin_precios else _firmas(datos, "enPresupuesto", est, ancho_util)
    historia += [Spacer(1, 2 * mm)] + final
    pie = ("Itemizado — " if sin_precios else "Presupuesto — ") + (p.get("nombre") or "")
    doc.build(historia, onFirstPage=_pie_pagina(pie, portada), onLaterPages=_pie_pagina(pie))


# ---------------------------------------------------------------------------
# ESPECIFICACIONES TÉCNICAS
# ---------------------------------------------------------------------------
def tabla_pdf(celdas, fmt, ancho_util, tam=8.5):
    """Tabla de la especificación técnica con su formato (combinadas, negrita, sombreado…)."""
    from . import tablas
    filas, cols = len(celdas), max(len(f) for f in celdas)
    alin = {"izquierda": TA_LEFT, "centro": TA_CENTER, "derecha": TA_RIGHT}
    tapadas = tablas.cubiertas(fmt)
    datos_t = []
    estilo = [("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#7F8A96")),
              ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
              ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
              ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
    for r in range(filas):
        fila = []
        for c in range(cols):
            if (r, c) in tapadas:
                fila.append("")
                continue
            e = ParagraphStyle(f"t{r}{c}", fontName=fuentes.f("negrita") if tablas.es_negrita(fmt, r, c) else fuentes.f("normal"),
                               fontSize=tam, leading=tam + 2.5, alignment=alin[tablas.alineacion(fmt, r, c)])
            fila.append(_p(celdas[r][c] if c < len(celdas[r]) else "", e))
            sombra = tablas.sombreado(fmt, r, c)
            if sombra:
                estilo.append(("BACKGROUND", (c, r), (c, r), colors.HexColor("#" + sombra)))
        datos_t.append(fila)
    for r, c, rs, cs in fmt.get("combinadas", []):
        if r + rs <= filas and c + cs <= cols:
            estilo.append(("SPAN", (c, r), (c + cs - 1, r + rs - 1)))
            sombra = tablas.sombreado(fmt, r, c)
            if sombra:
                estilo.append(("BACKGROUND", (c, r), (c + cs - 1, r + rs - 1), colors.HexColor("#" + sombra)))
    t = Table(datos_t, colWidths=[a * ancho_util for a in tablas.anchos(fmt, cols)],
              repeatRows=1 if fmt.get("encabezado") and filas > 1 else 0, hAlign="LEFT")
    t.setStyle(TableStyle(estilo))
    return t


def contenido_descripcion(it, est, ancho_util):
    """Párrafos, listas y tablas de la especificación técnica de una partida."""
    from . import tablas
    salida = []
    lista_e = ParagraphStyle("lista", parent=est["cuerpo"], leftIndent=14, bulletIndent=3, spaceAfter=2,
                             bulletFontName=fuentes.f("normal"))
    for sg in tablas.segmentos(it.get("descripcion") or "", it.get("tablasFormato")):
        if sg["tipo"] == "texto":
            salida.append(_p(sg["texto"], est["cuerpo"]))
        elif sg["tipo"] == "lista":
            marca = "•" if sg.get("marca", "-") in ("-", "•") else sg["marca"]
            salida.append(Paragraph(escape(sg["texto"]), lista_e, bulletText=marca))
        elif sg["tipo"] == "tabla":
            salida += [Spacer(1, 1.5 * mm), tabla_pdf(sg["celdas"], sg["fmt"], ancho_util), Spacer(1, 3 * mm)]
    return salida


class _DocConIndice(SimpleDocTemplate):
    """Documento que avisa al índice cada vez que dibuja un título de partida."""

    def afterFlowable(self, flowable):
        nivel = getattr(flowable, "_toc_nivel", None)
        if nivel is not None:
            self.notify("TOCEntry", (nivel, flowable.getPlainText(), self.page))


def _indice(est):
    from reportlab.platypus.tableofcontents import TableOfContents
    toc = TableOfContents()
    toc.levelStyles = [
        ParagraphStyle("toc0", fontName=fuentes.f("negrita"), fontSize=9.5, leading=13, leftIndent=0, firstLineIndent=0),
        ParagraphStyle("toc1", fontName=fuentes.f("normal"), fontSize=9, leading=12, leftIndent=14, firstLineIndent=0),
        ParagraphStyle("toc2", fontName=fuentes.f("normal"), fontSize=8.5, leading=11, leftIndent=28, firstLineIndent=0),
    ]
    toc.dotsMinLevel = 0
    return [_p("ÍNDICE", est["titulo"]), Spacer(1, 4 * mm), toc, PageBreak()]


def generar_eett(datos: dict, ruta: str, registro: dict | None = None) -> None:
    cfg = datos[modelo.CLAVE_SSPP]
    conf = cfg["documentos"]["eett"]
    ancho, alto = medidas_mm(conf)
    margen = float(conf.get("margenMm") or 20) * mm
    doc = _DocConIndice(ruta, pagesize=(ancho * mm, alto * mm), leftMargin=margen, rightMargin=margen,
                        topMargin=max(margen, ENC_TOP_MM * mm), bottomMargin=margen + 4 * mm)
    ancho_util = ancho * mm - 2 * margen
    est = _estilos()
    portada = bool(cfg.get("portada", {}).get("eett"))
    con_indice = bool(cfg.get("indice", {}).get("eett", True))
    historia = _encabezado(datos, "Especificaciones técnicas", est, ancho_util, portada, doc.height,
                           logos_arriba=False)      # el logo va en el encabezado de cada hoja
    if con_indice:
        if portada:     # después de la portada y antes del título del documento
            k = next(i for i, x in enumerate(historia) if isinstance(x, PageBreak)) + 1
            historia[k:k] = _indice(est)
        else:
            historia = _indice(est) + historia

    for it in datos["items"]:
        if not (it.get("nombre") or it.get("descripcion") or it.get("imagenes")):
            continue
        nv = min(modelo.nivel_eett(it.get("codigo")), 2)
        titulo = f"{it.get('codigo', '')}  {it.get('nombre', '')}".strip()
        if it.get("unidad"):
            titulo += f"  ({it['unidad']})"
        cab = ParrafoAncla(_txt(titulo), est[f"h{nv}"], it.get("id"), registro)
        cab._toc_nivel = nv
        bloque = [cab] + contenido_descripcion(it, est, ancho_util)
        for im in it.get("imagenes") or []:
            pct = im.get("sizePct") if isinstance(im.get("sizePct"), (int, float)) else 100
            img = _imagen_desde_dataurl(im.get("dataUrl"), ancho_util * 0.6 * pct / 100,
                                        110 * mm * pct / 100)
            if img:
                bloque.append(Spacer(1, 2 * mm))
                bloque.append(img)
                if im.get("caption"):
                    bloque.append(_p(im["caption"], est["pie_img"]))
                bloque.append(Spacer(1, 2 * mm))
        # El título nunca queda solo al final de una hoja
        historia.append(KeepTogether(bloque[:2]))
        historia.extend(bloque[2:])

    historia += _firmas(datos, "enEett", est, ancho_util)
    nombre = datos["proyecto"].get("nombre") or ""
    pie_1, pie_n = _pie_pagina("EETT — " + nombre, portada), _pie_pagina("EETT — " + nombre)

    def pie1(canvas, d):
        pie_1(canvas, d)
        if not portada:
            _dibujar_encabezado(canvas, d, datos)

    def pie(canvas, d):
        pie_n(canvas, d)
        _dibujar_encabezado(canvas, d, datos)
    if con_indice:
        doc.multiBuild(historia, onFirstPage=pie1, onLaterPages=pie)
    else:
        doc.build(historia, onFirstPage=pie1, onLaterPages=pie)
