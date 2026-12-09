"""Presupuesto en Excel: exportar (con fórmulas y el formato del programa) e importar.
Plan 02, puntos 2.5 (itemizado), 2.9 y 2.10."""

from __future__ import annotations

import re

from . import modelo

AZUL = "1F3A5F"
TITULO = "D9D9D9"
SUBTITULO = "EFEFEF"
# Códigos de tamaño de papel de Excel (Folio = 8,5 × 13 pulgadas = Oficio Chile)
PAPEL_EXCEL = {"carta": 1, "legal": 5, "a4": 9, "a3": 8, "oficio": 14, "doble_carta": 3}  # 3 = Tabloide 11 × 17 pulg.


def _openpyxl():
    try:
        import openpyxl  # noqa: F401
        return openpyxl
    except ImportError as e:  # pragma: no cover
        raise RuntimeError("Falta la librería 'openpyxl'. Cierra SSPP y ábrelo con ejecutar.bat "
                           "para que se instale.") from e


# ===========================================================================
# EXPORTAR
# ===========================================================================
def _logos_excel(ws, logos):
    """Logo 1 arriba a la izquierda (A1) y logo 2 arriba a la derecha (F1)."""
    import base64
    import io
    from openpyxl.drawing.image import Image as XLImage
    for k, logo in enumerate(logos[:2]):
        try:
            img = XLImage(io.BytesIO(base64.b64decode(logo.split(",", 1)[1])))
        except Exception:  # noqa: BLE001
            continue
        esc = min(105 / img.width, 95 / img.height, 1)
        img.width, img.height = img.width * esc, img.height * esc
        ws.add_image(img, "A1" if k == 0 else "F1")


def exportar_presupuesto(datos: dict, ruta: str, sin_precios: bool = False) -> None:
    _openpyxl()
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.worksheet.properties import PageSetupProperties

    p = datos["proyecto"]
    wb = Workbook()
    ws = wb.active
    ws.title = "Itemizado" if sin_precios else "Presupuesto"
    fino = Side(style="thin", color="000000")
    borde = Border(left=fino, right=fino, top=fino, bottom=fino)
    f_n = Font(name="Arial", size=9)
    f_b = Font(name="Arial", size=9, bold=True)
    pesos = '"$"#,##0'

    # Encabezado como el formato municipal: logo | título + ficha | logo
    from .pdf import ficha_presupuesto, logos_del_proyecto
    titulo = "ITEMIZADO — OFERTA ECONÓMICA" if sin_precios else modelo.titulo_presupuesto(datos).upper()
    ws.merge_cells("B2:E2")
    ws["B2"] = titulo
    ws["B2"].font = Font(name="Arial", size=10, bold=True, italic=True)
    ws["B2"].alignment = Alignment(horizontal="center")
    f_fi = Font(name="Arial", size=8.5, italic=True)
    fila = 4
    for e, v in ficha_presupuesto(datos):
        ws.merge_cells(start_row=fila, start_column=2, end_row=fila, end_column=5)
        ws.cell(fila, 2, f"{e:<12}:  {v}").font = f_fi
        ws.cell(fila, 2).alignment = Alignment(horizontal="left", vertical="top", indent=8)
        fila += 1
    _logos_excel(ws, logos_del_proyecto(datos))
    fila = max(fila, 9) + 1
    cab = fila
    ws.row_dimensions[cab].height = 30
    for c, t in enumerate(("ITEM", "DESCRIPCIÓN", "UNIDAD", "CANT. OBRAS\nCONTRAT.", "PRECIO\nUNITARIO ($)",
                           "TOTAL ($)"), start=1):
        x = ws.cell(cab, c, t)
        x.font, x.border = f_b, borde
        x.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    r = cab + 1
    primera = r
    for it in datos["items"]:
        if not modelo.es_codigo_numerico(it.get("codigo")):
            continue
        nv = modelo.nivel(it["codigo"])
        ws.cell(r, 1, it["codigo"])
        ws.cell(r, 2, it.get("nombre", ""))
        ws.cell(r, 2).alignment = Alignment(indent=nv, wrap_text=True, vertical="top")
        if modelo.es_partida(it):
            ws.cell(r, 3, it.get("unidad") or None)
            cant = it["cantidad"]
            ws.cell(r, 4, cant).number_format = "#,##0" if float(cant).is_integer() else "#,##0.00"
            if not sin_precios:
                ws.cell(r, 5, it["valorUnitario"])
            ws.cell(r, 5).number_format = pesos
            ws.cell(r, 6, f'=IF(OR(D{r}="",E{r}=""),"",ROUND(D{r}*E{r},0))').number_format = pesos
            for c in range(1, 7):
                ws.cell(r, c).font = f_n
        else:                                          # título: sin monto
            relleno = PatternFill("solid", fgColor=TITULO if nv == 0 else SUBTITULO)
            for c in range(1, 7):
                ws.cell(r, c).font = f_b
                ws.cell(r, c).fill = relleno
        for c in range(1, 7):
            ws.cell(r, c).border = borde
        r += 1
    ultima = max(r - 1, primera)

    # Totales con fórmulas (los % se pueden cambiar en Excel), pegados bajo la tabla
    def total(fila_t, etiqueta, formula, pct=None, negrita=False):
        ws.merge_cells(start_row=fila_t, start_column=2, end_row=fila_t, end_column=4)
        ws.cell(fila_t, 2, etiqueta).font = f_b if negrita else f_n
        if pct is not None:
            ws.cell(fila_t, 5, pct / 100).number_format = "0.00%"
        ws.cell(fila_t, 6, formula).number_format = pesos
        ws.cell(fila_t, 6).font = f_b if negrita else f_n
        for c in range(2, 7):
            ws.cell(fila_t, c).border = borde
            if negrita:
                ws.cell(fila_t, c).fill = PatternFill("solid", fgColor=TITULO)
    neto, gg, s1, ut, s2, iva, tot = range(r, r + 7)
    total(neto, "Valor neto", f"=SUM(F{primera}:F{ultima})")
    total(gg, "Gastos generales", f"=ROUND(F{neto}*E{gg},0)", float(p.get("ggPct") or 0))
    total(s1, "Subtotal + gastos generales", f"=F{neto}+F{gg}")
    total(ut, "Utilidades", f"=ROUND(F{neto}*E{ut},0)", float(p.get("utPct") or 0))
    total(s2, "Subtotal + GG + utilidades", f"=F{s1}+F{ut}")
    total(iva, "I.V.A.", f"=ROUND(F{s2}*E{iva},0)", float(p.get("ivaPct") or 0))
    total(tot, "TOTAL PRESUPUESTO", f"=F{s2}+F{iva}", negrita=True)
    r = tot + 1
    uf = p.get("valorUF")
    if isinstance(uf, (int, float)) and uf > 0 and not sin_precios and datos[modelo.CLAVE_SSPP].get("mostrarUF"):
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=4)
        ws.cell(r, 2, f"Total en UF (valor UF al {modelo.fecha_cl(p.get('fechaUF'))})").font = f_n
        ws.cell(r, 5, uf).number_format = '"$"#,##0.00'
        ws.cell(r, 6, f"=F{tot}/E{r}").number_format = '"UF "#,##0.00'
        for c in range(2, 7):
            ws.cell(r, c).border = borde
        r += 1

    # Pie: oferente (itemizado) o firmas
    r += 2
    if sin_precios:
        for e in ("Nombre o razón social del oferente:", "RUT:", "Representante legal:", "Firma:", "Fecha:"):
            ws.cell(r, 1, e).font = f_b
            for c in range(2, 7):
                ws.cell(r, c).border = Border(bottom=Side(style="thin", color="000000"))
            r += 2
    else:
        firmas = [f for f in p.get("firmas", []) if f.get("enPresupuesto")]
        for k, fi in enumerate(firmas):
            col = 2 if k % 2 == 0 else 5
            fila_f = r + (k // 2) * 5
            ws.cell(fila_f + 2, col, "_" * 32).alignment = Alignment(horizontal="center")
            ws.cell(fila_f + 3, col, fi.get("nombre", "")).font = f_b
            ws.cell(fila_f + 4, col, fi.get("cargo", "")).font = f_n
            for d in (3, 4):
                ws.cell(fila_f + d, col).alignment = Alignment(horizontal="center", wrap_text=True)
        r += ((len(firmas) + 1) // 2) * 5

    for col, ancho in zip("ABCDEF", (9, 52, 7, 11, 15, 16)):
        ws.column_dimensions[col].width = ancho
    ws.freeze_panes = ws.cell(cab + 1, 1)

    # Impresión: la hoja elegida para el presupuesto, ajustada al ancho, encabezado repetido
    conf = datos[modelo.CLAVE_SSPP]["documentos"]["presupuesto"]
    ws.page_setup.paperSize = PAPEL_EXCEL.get(conf.get("papel"), 14)
    ws.page_setup.orientation = "landscape" if conf.get("orientacion") == "horizontal" else "portrait"
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.print_title_rows = f"{cab}:{cab}"
    ws.print_area = f"A1:F{r}"
    wb.save(ruta)


def exportar_itemizado(datos: dict, ruta: str) -> None:
    exportar_presupuesto(datos, ruta, sin_precios=True)


# ===========================================================================
# IMPORTAR
# ===========================================================================
CAMPOS = [("codigo", "Ítem / código"), ("nombre", "Designación"), ("unidad", "Unidad"),
          ("cantidad", "Cantidad"), ("valorUnitario", "Precio unitario")]
_PISTAS = {          # el orden importa: "Unitario" debe probarse antes que "Unidad"
    "codigo": re.compile(r"^(í|i)tem|^n[°ºo]?\.?$|^c[oó]d|^partida$", re.I),
    "nombre": re.compile(r"designaci|descripci|detalle|partida|glosa|nombre", re.I),
    "valorUnitario": re.compile(r"unitari|^p\.?\s*u\.?$|precio\s*u|valor\s*u", re.I),
    "cantidad": re.compile(r"^cant|cubicaci", re.I),
    "unidad": re.compile(r"^un(\.|d|id|idad)?\.?$|unidad", re.I),
}
_RESUMEN = re.compile(r"\b(total|neto|gastos generales|utilidad(es)?|i\.?v\.?a|subtotal)\b", re.I)
# Inicio del bloque de totales: desde aquí ya no hay más partidas
_FIN = re.compile(r"^(valor\s+)?neto\b|^total(\s+(neto|presupuesto|general|obras?|costo directo))?\s*:?$|"
                  r"^costo\s+directo|^gastos\s+generales", re.I)


def leer_hojas(ruta: str) -> dict:
    """{nombre_hoja: filas (lista de listas de valores)} con los valores calculados de las fórmulas."""
    _openpyxl()
    from openpyxl import load_workbook
    wb = load_workbook(ruta, data_only=True, read_only=True)
    salida = {}
    for ws in wb.worksheets:
        filas = []
        for fila in ws.iter_rows(values_only=True):
            filas.append(list(fila))
            if len(filas) > 3000:
                break
        salida[ws.title] = filas
    wb.close()
    return salida


def detectar_columnas(filas: list[list]) -> tuple[int, dict]:
    """Busca la fila de encabezados y adivina qué columna es cada campo.
    Devuelve (índice de la fila de encabezado o -1, {campo: columna})."""
    mejor, mapa_mejor = -1, {}
    for i, fila in enumerate(filas[:40]):
        mapa = {}
        for j, v in enumerate(fila):
            t = str(v or "").strip()
            if not t:
                continue
            for campo, patron in _PISTAS.items():
                if campo not in mapa and patron.search(t):
                    mapa[campo] = j
                    break
        if len(mapa) > len(mapa_mejor):
            mejor, mapa_mejor = i, mapa
        if len(mapa) >= 4:
            break
    return mejor, mapa_mejor


def _codigo(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float):
        return f"{v:g}"
    return str(v).strip().rstrip(".")


def _numero(v):
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return int(v) if float(v).is_integer() else float(v)
    return modelo.leer_numero(str(v))


def convertir(filas: list[list], fila_encabezado: int, mapa: dict) -> list[dict]:
    """Filas del Excel → partidas de SSPP. Se saltan filas vacías y las de totales."""
    items = []
    for fila in filas[fila_encabezado + 1:]:
        def val(campo):
            j = mapa.get(campo)
            return fila[j] if j is not None and j < len(fila) else None
        nombre = str(val("nombre") or "").strip()
        codigo = _codigo(val("codigo"))
        if not nombre and not codigo:
            continue
        if not codigo and _FIN.search(nombre):
            break                                          # empieza el bloque de totales
        if not codigo and _RESUMEN.search(nombre):
            continue                                       # subtotal de capítulo
        it = modelo.item_en_blanco(codigo, nombre)
        it["unidad"] = modelo.unidad_normal(val("unidad"))
        it["cantidad"] = _numero(val("cantidad"))
        it["valorUnitario"] = _numero(val("valorUnitario"))
        items.append(it)
    return items
