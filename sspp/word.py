"""Word (.docx): importar EETT y exportar EETT / Presupuesto.

Importar: cada título de partida pasa a ser una partida (código, nombre y unidad
al final del título); los párrafos, listas y tablas siguientes forman su
descripción, y las imágenes se guardan en la partida.
Se reconocen títulos que empiezan con número o letra (1, 1.1, A, A.1) y también
títulos con estilo "Título 1/2/3" (numeración automática de Word).
"""

from __future__ import annotations

import base64
import re

from . import modelo, numeracion
from .papel import medidas_mm


def _docx():
    try:
        import docx  # noqa: F401
        return docx
    except ImportError as e:  # pragma: no cover
        raise RuntimeError("Falta la librería 'python-docx'. Cierra SSPP y ábrelo con ejecutar.bat "
                           "para que se instale.") from e


# ===========================================================================
# IMPORTAR
# ===========================================================================
_RE_TITULO = re.compile(r"^\s*((?:\d+(?:\.\d+)*)|(?:[A-Z](?:\.\d+)*))[\.\)\-]?\s+(\S.*)$")
_UNIDADES = ["M2", "M3", "M²", "M³", "ML", "M", "UN", "UND", "U", "GL", "GLB", "KG", "MES", "MESES",
             "LT", "HA", "TON", "M.L.", "PZA", "JGO", "DIA", "DÍA", "HR", "VIAJE"]
_RE_UNIDAD = re.compile(r"[\s\-–]+\(?(" + "|".join(re.escape(u) for u in _UNIDADES) + r")\)?\.?\s*$", re.I)
_RE_NIVEL_ESTILO = re.compile(r"(heading|t[ií]tulo)\s*(\d)", re.I)


def _nivel_estilo(par) -> int | None:
    nombre = (par.style.name or "") if par.style is not None else ""
    m = _RE_NIVEL_ESTILO.search(nombre)
    return int(m.group(2)) if m else None


def _es_negrita(par) -> bool:
    runs = [r for r in par.runs if r.text.strip()]
    return bool(runs) and all(r.bold or (r.style is not None and r.style.font.bold) for r in runs)


def _es_lista(par) -> bool:
    nombre = (par.style.name or "").lower() if par.style is not None else ""
    if "list" in nombre or "lista" in nombre:
        return True
    ppr = par._p.pPr
    return ppr is not None and ppr.numPr is not None


def _separar_unidad(texto: str) -> tuple[str, str]:
    m = _RE_UNIDAD.search(texto)
    if not m:
        return texto.strip().rstrip("."), ""
    return texto[:m.start()].strip().rstrip(".").strip(), modelo.unidad_normal(m.group(1).upper())


def _imagenes_de(par, doc) -> list[dict]:
    salida = []
    for blip in par._p.xpath(".//a:blip"):
        rid = blip.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed")
        parte = doc.part.related_parts.get(rid) if rid else None
        if parte is None:
            continue
        mime = getattr(parte, "content_type", "image/png") or "image/png"
        if not mime.startswith("image/") or mime in ("image/x-emf", "image/x-wmf"):
            continue
        salida.append({"id": modelo.nuevo_id("img"), "caption": "", "sizePct": 100,
                       "dataUrl": f"data:{mime};base64," + base64.b64encode(parte.blob).decode("ascii")})
    return salida


def _leer_tabla_docx(tabla):
    """Lee una tabla de Word conservando su formato: celdas combinadas, negrita,
    alineación, sombreado, anchos de columna y fila de encabezado."""
    from docx.oxml.ns import qn
    from . import tablas
    tbl = tabla._tbl
    filas_xml = tbl.findall(qn("w:tr"))
    if not filas_xml:
        return None
    grid = [int(g.get(qn("w:w")) or 0) for g in tbl.findall(qn("w:tblGrid") + "/" + qn("w:gridCol"))]
    # Primera pasada: posición de cada celda en la cuadrícula
    origen = {}                 # (r, c) -> [tc, rowspan, colspan]
    abiertas = {}               # columna -> (r, c) de la celda que viene combinándose hacia abajo
    max_cols = 0
    for r, tr in enumerate(filas_xml):
        c = 0
        for tc in tr.findall(qn("w:tc")):
            pr = tc.find(qn("w:tcPr"))
            span = 1
            vmerge = None
            if pr is not None:
                gs = pr.find(qn("w:gridSpan"))
                if gs is not None:
                    span = int(gs.get(qn("w:val")) or 1)
                vm = pr.find(qn("w:vMerge"))
                if vm is not None:
                    vmerge = vm.get(qn("w:val")) or "continue"
            if vmerge == "continue" and c in abiertas:
                o = abiertas[c]
                origen[o][1] += 1
            else:
                origen[(r, c)] = [tc, 1, span]
                if vmerge == "restart":
                    abiertas[c] = (r, c)
                else:
                    abiertas.pop(c, None)
            c += span
        max_cols = max(max_cols, c)
    filas = len(filas_xml)
    cols = max(2, max_cols)
    fmt = tablas.formato_normal(filas, cols)
    celdas = [["" for _ in range(cols)] for _ in range(filas)]
    negritas = {}
    for (r, c), (tc, rs, cs) in origen.items():
        pars = tc.findall(qn("w:p"))
        texto = " ".join("".join(t.text or "" for t in p.iter(qn("w:t"))) for p in pars).strip()
        celdas[r][c] = " ".join(texto.split())
        if rs > 1 or cs > 1:
            fmt["combinadas"].append([r, c, rs, cs])
        runs = [rn for p in pars for rn in p.findall(qn("w:r")) if "".join(t.text or "" for t in rn.iter(qn("w:t"))).strip()]
        def es_b(rn):
            rpr = rn.find(qn("w:rPr"))
            b = rpr.find(qn("w:b")) if rpr is not None else None
            return b is not None and (b.get(qn("w:val")) in (None, "1", "true", "on"))
        negritas[(r, c)] = bool(runs) and all(es_b(rn) for rn in runs)
        jc = None
        if pars:
            ppr = pars[0].find(qn("w:pPr"))
            j = ppr.find(qn("w:jc")) if ppr is not None else None
            jc = j.get(qn("w:val")) if j is not None else None
        fmt["alineacion"][f"{r},{c}"] = {"center": "centro", "right": "derecha", "end": "derecha"}.get(jc, "izquierda")
        pr = tc.find(qn("w:tcPr"))
        shd = pr.find(qn("w:shd")) if pr is not None else None
        relleno = shd.get(qn("w:fill")) if shd is not None else None
        if relleno and relleno.lower() not in ("auto", "ffffff"):
            fmt["sombreado"][f"{r},{c}"] = relleno.upper()
    # ¿La primera fila es encabezado? (marcada como tal en Word, o toda en negrita)
    tr0 = filas_xml[0].find(qn("w:trPr"))
    marcada = tr0 is not None and tr0.find(qn("w:tblHeader")) is not None
    fila0 = [negritas.get((0, c)) for c in range(cols) if (0, c) in origen]
    fmt["encabezado"] = bool(marcada or (fila0 and all(fila0) and filas > 1))
    for (r, c), b in negritas.items():
        if b and not (fmt["encabezado"] and r == 0):
            fmt["negrita"].append([r, c])
        if fmt["encabezado"] and r == 0:
            if fmt["alineacion"].get(f"0,{c}") == "centro":
                fmt["alineacion"].pop(f"0,{c}")
    fmt["alineacion"] = {k: v for k, v in fmt["alineacion"].items()
                         if not (v == "izquierda" and not (fmt["encabezado"] and k.startswith("0,")))}
    if len(grid) == cols and sum(grid) > 0:
        fmt["anchos"] = [round(100 * g / sum(grid), 2) for g in grid]
    return celdas, fmt


def _bloques(doc):
    """Párrafos y tablas en el orden del documento."""
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    for hijo in doc.element.body.iterchildren():
        tag = hijo.tag.split("}")[-1]
        if tag == "p":
            yield Paragraph(hijo, doc)
        elif tag == "tbl":
            yield Table(hijo, doc)


def importar_eett(ruta: str) -> list[dict]:
    """Lee un .docx de EETT y devuelve la lista de partidas encontradas."""
    docx = _docx()
    doc = docx.Document(ruta)
    items: list[dict] = []
    actual: dict | None = None
    lineas: list[str] = []
    sin_numero = False

    def cerrar():
        if actual is not None:
            actual["descripcion"] = "\n".join(lineas).strip("\n")

    for bloque in _bloques(doc):
        if bloque.__class__.__name__ == "Table":
            if actual is None:
                continue
            leida = _leer_tabla_docx(bloque)
            if leida is None:
                continue
            celdas, fmt = leida
            if lineas and lineas[-1] != "":
                lineas.append("")                # separa la tabla del texto anterior
            for fila in celdas:
                lineas.append("\t".join(" ".join(c.replace("\t", " ").split()) for c in fila))
            lineas.append("")
            actual.setdefault("tablasFormato", []).append(fmt)
            continue

        par = bloque
        texto = par.text.strip()
        imgs = _imagenes_de(par, doc)
        nivel = _nivel_estilo(par)
        m = _RE_TITULO.match(texto) if texto else None
        numerico = bool(m and m.group(1)[0].isdigit())
        es_titulo = bool(texto) and len(texto) < 200 and (
            (m and (nivel or _es_negrita(par) or (numerico and texto.upper() == texto)))
            or (nivel and nivel <= 4))
        if es_titulo:
            cerrar()
            if m:
                codigo, resto = m.group(1), m.group(2)
            else:
                codigo, resto = ".".join(["1"] * nivel), texto   # Word numera solo: se renumera al final
                sin_numero = True
            nombre, unidad = _separar_unidad(resto)
            actual = modelo.item_en_blanco(codigo, nombre)
            actual["unidad"] = unidad
            items.append(actual)
            lineas = []
        elif actual is not None:
            if texto:
                lineas.append(("-\t" + texto) if _es_lista(par) else texto)
            elif lineas and lineas[-1] != "":
                lineas.append("")
        if imgs and actual is not None:
            actual["imagenes"].extend(imgs)
    cerrar()

    # "Índice" o "Contenidos" al final: se descarta
    while items and items[-1]["nombre"].strip().upper() in ("CONTENIDOS", "ÍNDICE", "INDICE"):
        items.pop()
    if sin_numero:
        numeracion.renumerar_todo(items)
    return items


# ===========================================================================
# EXPORTAR
# ===========================================================================
def _preparar(doc, conf):
    from docx.shared import Mm
    ancho, alto = medidas_mm(conf)
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Mm(ancho), Mm(alto)
    m = Mm(float(conf.get("margenMm") or 20))
    sec.left_margin = sec.right_margin = sec.top_margin = sec.bottom_margin = m
    estilo = doc.styles["Normal"]
    estilo.font.name = "Arial"
    estilo.font.size = __import__("docx.shared", fromlist=["Pt"]).Pt(10)
    return (ancho - 2 * float(conf.get("margenMm") or 20))


def _imagen(run, data_url, ancho_mm=None, alto_mm=None):
    import io
    from docx.shared import Mm
    try:
        crudo = base64.b64decode(data_url.split(",", 1)[1])
    except Exception:  # noqa: BLE001
        return
    from PIL import Image as PILImage
    try:
        w, h = PILImage.open(io.BytesIO(crudo)).size
    except Exception:  # noqa: BLE001
        return
    esc = min((ancho_mm or 1e9) / w, (alto_mm or 1e9) / h)
    run.add_picture(io.BytesIO(crudo), width=Mm(w * esc))


def _fila_logos(doc, datos, util_mm, alto_mm=25):
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from .pdf import logos_del_proyecto
    logos = logos_del_proyecto(datos)
    if not logos:
        return
    if len(logos) == 1:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _imagen(p.add_run(), logos[0], 60, alto_mm)
        return
    t = doc.add_table(rows=1, cols=2)
    t.autofit = True
    for k, al in ((0, WD_ALIGN_PARAGRAPH.LEFT), (1, WD_ALIGN_PARAGRAPH.RIGHT)):
        p = t.cell(0, k).paragraphs[0]
        p.alignment = al
        _imagen(p.add_run(), logos[k], 60, alto_mm)


def _encabezado_presupuesto(doc, datos, titulo, util_mm):
    """Encabezado como el formato municipal: logo | título + ficha | logo (sin bordes)."""
    from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt
    from .pdf import ficha_presupuesto, logos_del_proyecto
    logos = logos_del_proyecto(datos)
    t = doc.add_table(rows=1, cols=3)
    for c in t.rows[0].cells:
        _bordes(c, ninguno=True)
        c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    for k, celda, al in ((0, t.cell(0, 0), WD_ALIGN_PARAGRAPH.LEFT), (1, t.cell(0, 2), WD_ALIGN_PARAGRAPH.RIGHT)):
        if len(logos) > k:
            par = celda.paragraphs[0]
            par.alignment = al
            _imagen(par.add_run(), logos[k], 40, 30)   # mismo tamaño que el PDF
    centro = t.cell(0, 1)
    par = centro.paragraphs[0]
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    par.paragraph_format.space_after = Pt(10)
    r = par.add_run(titulo.upper())
    r.bold = r.italic = True
    r.font.size = Pt(10)
    ancho_centro = util_mm - 84
    ficha = centro.add_table(rows=0, cols=3)
    for e, v in ficha_presupuesto(datos):
        c = ficha.add_row().cells
        for x, txt in zip(c, (e, ":", v)):
            _bordes(x, ninguno=True)
            x.text = txt
            x.paragraphs[0].paragraph_format.space_after = Pt(0)
            for run in x.paragraphs[0].runs:
                run.italic = True
                run.font.size = Pt(8.5)
    _anchos(ficha, [24, 5, ancho_centro - 29])
    _anchos(t, [42, ancho_centro, 42])
    doc.add_paragraph().paragraph_format.space_after = Pt(0)


def _parrafo(doc, texto, negrita=False, tam=None, centro=False, color=None, antes=0, despues=4):
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt, RGBColor
    p = doc.add_paragraph()
    if centro:
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(antes)
    p.paragraph_format.space_after = Pt(despues)
    r = p.add_run(texto)
    r.bold = negrita
    if tam:
        r.font.size = Pt(tam)
    if color:
        r.font.color.rgb = RGBColor.from_string(color)
    return p


def _linea(doc, color="000000", grosor="8"):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    p = doc.add_paragraph()
    ppr = p._p.get_or_add_pPr()
    bdr = OxmlElement("w:pBdr")
    b = OxmlElement("w:bottom")
    for k, v in (("val", "single"), ("sz", grosor), ("space", "1"), ("color", color)):
        b.set(qn("w:" + k), v)
    bdr.append(b)
    ppr.append(bdr)


def _portada(doc, datos, titulo, util_mm):
    """Portada con las mismas medidas que la del PDF (pdf._portada): logos · título · PROYECTO ·
    ficha · mes y año. Los espacios se calculan con el alto útil de la hoja, igual que en el PDF."""
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_BREAK
    from docx.shared import Mm, Pt
    from .pdf import mes_anio
    p = datos["proyecto"]
    sec = doc.sections[0]
    alto_util = (sec.page_height - sec.top_margin - sec.bottom_margin) / 36000      # en mm
    pt = 72 / 25.4                                                                  # mm → pt

    def linea(antes_mm=0):
        par = _parrafo(doc, "", antes=antes_mm * pt, despues=0)
        sangria = Mm(util_mm * 0.075)
        par.paragraph_format.left_indent = par.paragraph_format.right_indent = sangria
        par.paragraph_format.line_spacing = Pt(2)
        _borde_abajo(par)

    if datos["proyecto"].get("logo") or datos["proyecto"].get("logo2"):
        _fila_logos(doc, datos, util_mm, 30)
    else:
        _parrafo(doc, "", despues=30 * pt)
    t1 = _parrafo(doc, titulo.upper(), True, 20, True, antes=alto_util * 0.16 * pt, despues=3 * pt)
    t1.paragraph_format.line_spacing = Pt(24)
    linea()
    _parrafo(doc, "PROYECTO:", True, 15, True, antes=alto_util * 0.10 * pt, despues=3 * pt)
    nombre = (p.get("nombre") or "").upper()
    pn = _parrafo(doc, f"“{nombre}”" if nombre else "", True, 16, True, color="1F6FB5",
                  despues=alto_util * 0.08 * pt)
    pn.paragraph_format.line_spacing = Pt(21)
    ficha = [(e, p.get(k)) for e, k in (("REGIÓN", "region"), ("PROVINCIA", "provincia"), ("COMUNA", "comuna"),
                                         ("PROYECTISTA", "profesional"), ("MANDANTE", "mandante"),
                                         ("VERSIÓN", "version")) if p.get(k)]
    if ficha:
        t = doc.add_table(rows=len(ficha), cols=3)
        for i, (e, v) in enumerate(ficha):
            for c, txt in zip(t.rows[i].cells, (e, ":", str(v).upper())):
                par = c.paragraphs[0]
                par.paragraph_format.space_before = Pt(1)
                par.paragraph_format.space_after = Pt(1)
                par.paragraph_format.line_spacing = Pt(13)
                par.add_run(txt).font.size = Pt(10)
        _margenes_celda(t, 0, 0, 0)
        _anchos(t, [32, 8, util_mm * 0.85 - 40])
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
    linea(4)
    pm = _parrafo(doc, mes_anio(p.get("fecha")), True, 13, True, antes=5 * pt)
    pm.paragraph_format.line_spacing = Pt(16)
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def _borde_abajo(par, color="000000", grosor="6"):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    ppr = par._p.get_or_add_pPr()
    bdr = OxmlElement("w:pBdr")
    b = OxmlElement("w:bottom")
    for k, v in (("val", "single"), ("sz", grosor), ("space", "1"), ("color", color)):
        b.set(qn("w:" + k), v)
    bdr.append(b)
    ppr.append(bdr)


def _indice_word(doc):
    """Índice de contenidos de Word (campo TOC). Word lo completa al abrir el documento."""
    from docx.enum.text import WD_BREAK
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    _parrafo(doc, "ÍNDICE", True, 14, color="1F3A5F", despues=6)
    par = doc.add_paragraph()
    run = par.add_run()
    for tipo, texto in (("begin", None), (None, 'TOC \\o "1-3" \\h \\z \\u'), ("separate", None),
                        (None, None), ("end", None)):
        if tipo:
            e = OxmlElement("w:fldChar")
            e.set(qn("w:fldCharType"), tipo)
            run._r.append(e)
        elif texto:
            e = OxmlElement("w:instrText")
            e.set(qn("xml:space"), "preserve")
            e.text = texto
            run._r.append(e)
        else:
            t = OxmlElement("w:t")
            t.text = "Abra este documento en Word y acepte actualizar los campos para ver el índice."
            run._r.append(t)
    # Pedir a Word que actualice los campos al abrir
    ajustes = doc.settings.element
    act = OxmlElement("w:updateFields")
    act.set(qn("w:val"), "true")
    ajustes.append(act)
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def _encabezado_ratio(doc, datos, util_mm, portada):
    """Encabezado de página estilo RATIO (v1.6.0), en todas las hojas salvo la portada:
    a la izquierda el título del documento y el nombre del proyecto (negrita cursiva, centrados);
    una línea vertical gris; a la derecha el logo."""
    from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Mm, Pt
    from .pdf import ENC_ALTO_MM, ENC_ARRIBA_MM, ENC_TOP_MM, logos_del_proyecto, textos_encabezado
    sec = doc.sections[0]
    sec.header_distance = Mm(ENC_ARRIBA_MM)
    sec.top_margin = max(sec.top_margin, Mm(ENC_TOP_MM))
    sec.different_first_page_header_footer = bool(portada)
    enc = sec.header
    par0 = enc.paragraphs[0]
    izq_mm = round(util_mm * 0.62, 1)
    t = enc.add_table(rows=1, cols=2, width=Mm(util_mm))
    for c in t.rows[0].cells:
        _bordes(c, ninguno=True)
        c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    # Línea vertical gris entre el texto y el logo
    tcpr = t.cell(0, 1)._tc.get_or_add_tcPr()
    bordes = tcpr.find(qn("w:tcBorders"))
    if bordes is None:
        bordes = OxmlElement("w:tcBorders")
        tcpr.append(bordes)
    for viejo in bordes.findall(qn("w:left")):
        bordes.remove(viejo)
    izq = OxmlElement("w:left")
    for k, v in (("val", "single"), ("sz", "12"), ("space", "0"), ("color", "808080")):
        izq.set(qn("w:" + k), v)
    bordes.insert(0, izq)
    lineas = textos_encabezado(datos)
    texto = t.cell(0, 0).paragraphs[0]
    texto.alignment = WD_ALIGN_PARAGRAPH.CENTER
    texto.paragraph_format.space_after = Pt(0)
    texto.paragraph_format.line_spacing = 1.0
    for i, linea in enumerate(lineas):
        if i:
            texto.add_run().add_break()
        r = texto.add_run(linea)
        r.bold = r.italic = True
        r.font.size = Pt(9)
    logos = logos_del_proyecto(datos)
    if logos:
        pl = t.cell(0, 1).paragraphs[0]
        pl.paragraph_format.left_indent = Mm(3)
        pl.paragraph_format.space_after = Pt(0)
        pl.paragraph_format.line_spacing = 1.0
        _imagen(pl.add_run(), logos[0], util_mm - izq_mm - 8, ENC_ALTO_MM)
    _anchos(t, [izq_mm, util_mm - izq_mm])
    # El párrafo vacío que trae el encabezado queda después de la tabla, como separación
    enc._element.remove(par0._p)
    enc._element.append(par0._p)
    par0.paragraph_format.space_after = Pt(0)
    par0.paragraph_format.line_spacing = 1.0


def _pie_word(doc, texto, util_mm, portada):
    """Pie de página igual al del PDF: texto a la izquierda y «Página N» a la derecha, gris 7,5."""
    from docx.enum.text import WD_TAB_ALIGNMENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Mm, Pt, RGBColor
    sec = doc.sections[0]
    sec.different_first_page_header_footer = sec.different_first_page_header_footer or bool(portada)
    par = sec.footer.paragraphs[0]
    par.paragraph_format.tab_stops.add_tab_stop(Mm(util_mm), WD_TAB_ALIGNMENT.RIGHT)

    def run(txt=None):
        r = par.add_run(txt or "")
        r.font.size = Pt(7.5)
        r.font.color.rgb = RGBColor(0x6B, 0x72, 0x80)
        return r
    run(texto + "\tPágina ")
    r = run()
    for tipo, instr in (("begin", None), (None, "PAGE"), ("separate", None), (None, "1"), ("end", None)):
        if tipo:
            e = OxmlElement("w:fldChar")
            e.set(qn("w:fldCharType"), tipo)
        elif instr == "PAGE":
            e = OxmlElement("w:instrText")
            e.set(qn("xml:space"), "preserve")
            e.text = " PAGE "
        else:
            e = OxmlElement("w:t")
            e.text = instr
        r._r.append(e)


def _titulo_eett(doc, texto, nv):
    """Título de partida con el mismo formato que el PDF (usa los estilos Título 1-3 para el índice)."""
    from docx.shared import Pt, RGBColor
    from .pdf import ESTILO_EETT
    tam, cursiva, color = ESTILO_EETT["h"][nv]
    h = doc.add_heading(level=nv + 1)
    h.paragraph_format.space_before = Pt((10, 6, 4)[nv])
    h.paragraph_format.space_after = Pt((3, 2, 2)[nv])
    r = h.add_run(texto)
    r.font.name = "Arial"
    r.font.size = Pt(tam)
    r.bold = True
    r.italic = cursiva
    r.font.color.rgb = RGBColor.from_string(color)
    return h


def _inicio(doc, datos, titulo, util_mm, portada, indice=False, logos_tras_portada=False,
            logos_arriba=True):
    p = datos["proyecto"]
    if portada:
        _portada(doc, datos, titulo, util_mm)
        if logos_tras_portada and logos_arriba:
            _fila_logos(doc, datos, util_mm)
    elif logos_arriba:
        _fila_logos(doc, datos, util_mm)
    if indice:
        _indice_word(doc)
    _parrafo(doc, titulo.upper(), True, 14, color="1F3A5F", despues=2)
    _linea(doc, "1F3A5F", "10")                    # igual que el PDF: línea azul bajo el título
    if not portada:
        for e, k in (("Proyecto", "nombre"), ("Mandante", "mandante"), ("Fecha", "fecha"),
                     ("Profesional", "profesional"), ("N° Contrato", "contrato")):
            v = p.get(k)
            if not v:
                continue
            if k == "fecha" and len(str(v)) == 10:
                a, m, d = str(v).split("-")
                v = f"{d}-{m}-{a}"
            # Igual que el PDF: etiqueta en negrita y el dato alineado en una columna a 28 mm
            from docx.shared import Mm, Pt
            par = doc.add_paragraph()
            par.paragraph_format.space_after = Pt(0)
            par.paragraph_format.line_spacing = Pt(11)
            par.paragraph_format.tab_stops.add_tab_stop(Mm(28))
            r = par.add_run(e + ":\t")
            r.bold = True
            r.font.size = Pt(8.5)
            par.add_run(str(v)).font.size = Pt(9)
        doc.add_paragraph()


def _firmas(doc, datos, clave, util_mm=170):
    from . import firmas
    firmas.bloque_word(doc, datos, clave, util_mm)


def _bordes(celda, ninguno=False, abajo=None, arriba=None, grosor_arriba=4):
    """Bordes de una celda. ninguno=True quita los cuatro; abajo/arriba = 'single' o 'nil'."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    tcPr = celda._tc.get_or_add_tcPr()
    for viejo in tcPr.findall(qn("w:tcBorders")):
        tcPr.remove(viejo)
    b = OxmlElement("w:tcBorders")
    for lado in ("top", "left", "bottom", "right"):
        valor = "nil" if ninguno else None
        if lado == "bottom" and abajo:
            valor = abajo
        if lado == "top" and arriba:
            valor = arriba
        if valor is None:
            continue
        e = OxmlElement(f"w:{lado}")
        e.set(qn("w:val"), valor)
        if valor == "single":
            e.set(qn("w:sz"), str(grosor_arriba if lado == "top" else 4))
            e.set(qn("w:color"), "000000" if lado == "top" else "9CA3AF")
        b.append(e)
    tcPr.append(b)


def _repetir_encabezado(fila):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    trPr = fila._tr.get_or_add_trPr()
    if trPr.find(qn("w:tblHeader")) is None:
        trPr.append(OxmlElement("w:tblHeader"))


def _no_cortar_fila(fila):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    trPr = fila._tr.get_or_add_trPr()
    if trPr.find(qn("w:cantSplit")) is None:
        trPr.append(OxmlElement("w:cantSplit"))


def _anchos(tabla, anchos_mm):
    from docx.shared import Mm
    tabla.autofit = False
    for col, w in zip(tabla.columns, anchos_mm):
        col.width = Mm(w)
    for fila in tabla.rows:
        for c, w in zip(fila.cells, anchos_mm):
            c.width = Mm(w)


def _sombrear(celda, color):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    tcpr = celda._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), color)
    tcpr.append(shd)


def exportar_itemizado(datos: dict, ruta: str) -> None:
    exportar_presupuesto(datos, ruta, sin_precios=True)


def exportar_presupuesto(datos: dict, ruta: str, sin_precios: bool = False) -> None:
    docx = _docx()
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt
    doc = docx.Document()
    conf = datos[modelo.CLAVE_SSPP]["documentos"]["presupuesto"]
    util = _preparar(doc, conf)
    titulo = "Itemizado — oferta económica" if sin_precios else modelo.titulo_presupuesto(datos)
    if datos[modelo.CLAVE_SSPP].get("portada", {}).get("presupuesto"):
        _portada(doc, datos, titulo, util)
    _encabezado_presupuesto(doc, datos, titulo, util)

    items = [i for i in datos["items"] if modelo.es_codigo_numerico(i.get("codigo"))]
    t = doc.add_table(rows=1, cols=6)
    t.style = "Table Grid"
    for k, txt in enumerate(("ITEM", "DESCRIPCIÓN", "UNIDAD", "CANT. OBRAS\nCONTRAT.", "PRECIO\nUNITARIO ($)",
                             "TOTAL ($)")):
        c = t.rows[0].cells[k]
        c.text = txt
        c.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        c.vertical_alignment = 1
        for run in c.paragraphs[0].runs:
            run.bold = True
    _repetir_encabezado(t.rows[0])
    for it in items:
        fila = t.add_row().cells
        nv = modelo.nivel(it["codigo"])
        fila[0].text = it["codigo"]
        fila[1].text = "    " * nv + (it.get("nombre") or "")
        if modelo.es_partida(it):
            fila[2].text = it.get("unidad") or ""
            fila[3].text = modelo.fmt_cantidad(it["cantidad"])
            if not sin_precios:
                fila[4].text = modelo.fmt_dinero(it["valorUnitario"])
                fila[5].text = modelo.fmt_dinero(modelo.total_item(it))
            for k in (3, 4, 5):
                fila[k].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
        else:                                      # título sin monto
            for c in fila:
                _sombrear(c, "D9D9D9" if nv == 0 else "EFEFEF")
            for c in fila[:2]:
                for r in c.paragraphs[0].runs:
                    r.bold = True
    for fila in t.rows:
        for c in fila.cells:
            for par in c.paragraphs:
                for r in par.runs:
                    r.font.size = Pt(8.5)

    tot = modelo.totales(datos)
    p = datos["proyecto"]
    n_items = len(t.rows)
    # Totales pegados al final de la misma tabla, bajo las columnas de precios
    filas_tot = [("Valor neto", tot["neto"]),
                 (f"Gastos generales ({modelo.fmt_cantidad(float(p.get('ggPct') or 0))}%)", tot["gg"]),
                 ("Subtotal + gastos generales", tot["sub1"]),
                 (f"Utilidades ({modelo.fmt_cantidad(float(p.get('utPct') or 0))}%)", tot["ut"]),
                 ("Subtotal + GG + utilidades", tot["sub2"]),
                 (f"I.V.A. ({modelo.fmt_cantidad(float(p.get('ivaPct') or 0))}%)", tot["iva"]),
                 ("TOTAL PRESUPUESTO", tot["total"])]
    uf = modelo.total_uf(datos)
    if uf is not None and not sin_precios and datos[modelo.CLAVE_SSPP].get("mostrarUF"):
        filas_tot.append((f"Total en UF (UF {modelo.fmt_dinero(p['valorUF'], 2)} al "
                          f"{modelo.fecha_cl(p.get('fechaUF'))})", "UF " + modelo.fmt_uf(uf)))
    for e, v in filas_tot:
        es_total = e == "TOTAL PRESUPUESTO"
        c = t.add_row().cells
        etiqueta = c[2].merge(c[3]).merge(c[4])
        etiqueta.text = e
        c[5].text = "" if sin_precios else (v if isinstance(v, str) else modelo.fmt_dinero(v))
        c[5].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
        _bordes(c[0], ninguno=True)
        _bordes(c[1], ninguno=True)
        abajo = "single" if not es_total else "nil"
        for x in (etiqueta, c[5]):
            _bordes(x, ninguno=True, abajo=abajo if e != filas_tot[-1][0] or es_total else "nil",
                    arriba="single" if es_total else None, grosor_arriba=12)
            for r in x.paragraphs[0].runs:
                r.font.size = Pt(10 if es_total else 8.5)
                if es_total:
                    r.bold = True
    for k, fila in enumerate(t.rows[:n_items]):
        for c in fila.cells:
            for par in c.paragraphs:
                for r in par.runs:
                    r.font.size = Pt(7.5 if k == 0 else 8.5)
    # Las últimas partidas y los totales no se separan entre hojas
    for k, fila in enumerate(t.rows):
        _no_cortar_fila(fila)
        if k >= max(1, n_items - 2) and k < len(t.rows) - 1:
            for c in fila.cells:
                for par in c.paragraphs:
                    par.paragraph_format.keep_with_next = True
    _anchos(t, [util * f for f in (0.08, 0.43, 0.08, 0.12, 0.145, 0.145)])
    # Mismo aire que el PDF: relleno de 2 pt arriba y abajo (4 pt en el encabezado y totales)
    from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
    _margenes_celda(t, 2, 2, 4)
    for k, fila in enumerate(t.rows):
        for c in fila.cells:
            c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            for par in c.paragraphs:
                par.paragraph_format.space_after = Pt(0)
                par.paragraph_format.space_before = Pt(2 if k == 0 or k >= n_items else 0)
                par.paragraph_format.line_spacing = Pt(10.5)
                if k == 0 or k >= n_items:
                    par.paragraph_format.space_after = Pt(2)
    pie_txt = ("Itemizado — " if sin_precios else "Presupuesto — ") + (p.get("nombre") or "")
    from docx.shared import Mm
    doc.sections[0].bottom_margin = doc.sections[0].bottom_margin + Mm(4)
    _pie_word(doc, pie_txt, util, bool(datos[modelo.CLAVE_SSPP].get("portada", {}).get("presupuesto")))
    if sin_precios:
        doc.add_paragraph()
        for e in ("Nombre o razón social del oferente:", "RUT:", "Representante legal:", "Firma:", "Fecha:"):
            par = doc.add_paragraph()
            par.paragraph_format.space_before = Pt(10)
            par.add_run(e + " ").bold = True
            par.add_run("_" * 50)
    else:
        _firmas(doc, datos, "enPresupuesto", util)
    doc.save(ruta)


def _margenes_celda(tabla, arriba_pt=2, abajo_pt=2, lados_pt=4):
    """Relleno interior de las celdas (como el «padding» del PDF)."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    tblpr = tabla._tbl.tblPr
    viejo = tblpr.find(qn("w:tblCellMar"))
    if viejo is not None:
        tblpr.remove(viejo)
    mar = OxmlElement("w:tblCellMar")
    for lado, pt in (("top", arriba_pt), ("left", lados_pt), ("bottom", abajo_pt), ("right", lados_pt)):
        e = OxmlElement(f"w:{lado}")
        e.set(qn("w:w"), str(int(pt * 20)))
        e.set(qn("w:type"), "dxa")
        mar.append(e)
    tblpr.append(mar)


def _tabla_word(doc, celdas, fmt, util_mm):
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt
    from . import tablas
    filas, cols = len(celdas), max(len(f) for f in celdas)
    t = doc.add_table(rows=filas, cols=cols)
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.LEFT
    tapadas = tablas.cubiertas(fmt)
    for r in range(filas):
        for c in range(cols):
            if (r, c) in tapadas:
                continue
            celda = t.cell(r, c)
            par = celda.paragraphs[0]
            par.alignment = {"centro": WD_ALIGN_PARAGRAPH.CENTER, "derecha": WD_ALIGN_PARAGRAPH.RIGHT}.get(
                tablas.alineacion(fmt, r, c), WD_ALIGN_PARAGRAPH.LEFT)
            par.paragraph_format.space_after = Pt(0)
            run = par.add_run(celdas[r][c] if c < len(celdas[r]) else "")
            run.bold = bool(tablas.es_negrita(fmt, r, c))
            run.font.size = Pt(9)
            sombra = tablas.sombreado(fmt, r, c)
            if sombra:
                _sombrear(celda, sombra)
    for r, c, rs, cs in fmt.get("combinadas", []):
        if r + rs <= filas and c + cs <= cols and (rs > 1 or cs > 1):
            t.cell(r, c).merge(t.cell(r + rs - 1, c + cs - 1))
    if fmt.get("encabezado") and filas > 1:            # repetir encabezado en cada hoja
        from docx.oxml import OxmlElement
        tr_pr = t.rows[0]._tr.get_or_add_trPr()
        tr_pr.append(OxmlElement("w:tblHeader"))
    _anchos(t, [a * util_mm for a in tablas.anchos(fmt, cols)])
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def _descripcion_word(doc, it, util_mm):
    from . import tablas
    for sg in tablas.segmentos(it.get("descripcion") or "", it.get("tablasFormato")):
        if sg["tipo"] == "texto":
            par = doc.add_paragraph(sg["texto"])
            par.alignment = 3      # justificado
        elif sg["tipo"] == "lista":
            estilo = "List Bullet" if sg.get("marca", "-") in ("-", "•") else "List Number"
            doc.add_paragraph(sg["texto"], style=estilo)
        elif sg["tipo"] == "tabla":
            _tabla_word(doc, sg["celdas"], sg["fmt"], util_mm)


def exportar_eett(datos: dict, ruta: str) -> None:
    docx = _docx()
    from docx.shared import Mm
    doc = docx.Document()
    conf = datos[modelo.CLAVE_SSPP]["documentos"]["eett"]
    util = _preparar(doc, conf)
    from docx.shared import Pt
    from .pdf import ESTILO_EETT
    normal = doc.styles["Normal"]
    normal.font.size = Pt(ESTILO_EETT["cuerpo"])
    normal.paragraph_format.space_after = Pt(4)
    # Interlineado como el PDF (13 pt con letra 10). Se usa «múltiple» y no «exacto»: con exacto
    # Word recorta las imágenes (el logo de la portada no se veía).
    normal.paragraph_format.line_spacing = 1.13
    portada = bool(datos[modelo.CLAVE_SSPP].get("portada", {}).get("eett"))
    _encabezado_ratio(doc, datos, util, portada)          # el logo va en el encabezado de cada hoja
    doc.sections[0].bottom_margin = doc.sections[0].bottom_margin + Mm(4)
    _pie_word(doc, "EETT — " + (datos["proyecto"].get("nombre") or ""), util, portada)
    _inicio(doc, datos, "Especificaciones técnicas", util, portada,
            indice=bool(datos[modelo.CLAVE_SSPP].get("indice", {}).get("eett", True)),
            logos_arriba=False)
    for it in datos["items"]:
        if not (it.get("nombre") or it.get("descripcion") or it.get("imagenes")):
            continue
        nv = min(modelo.nivel_eett(it.get("codigo")), 2)
        titulo = f"{it.get('codigo', '')}  {it.get('nombre', '')}".strip()
        if it.get("unidad"):
            titulo += f"  ({it['unidad']})"
        _titulo_eett(doc, titulo, nv)
        _descripcion_word(doc, it, util)
        for im in it.get("imagenes") or []:
            par = doc.add_paragraph()
            par.alignment = 1
            pct = im.get("sizePct") if isinstance(im.get("sizePct"), (int, float)) else 100
            _imagen(par.add_run(), im.get("dataUrl", ""), util * 0.6 * pct / 100, 110 * pct / 100)
            if im.get("caption"):
                c = doc.add_paragraph(im["caption"])
                c.alignment = 1
    _firmas(doc, datos, "enEett", util)
    doc.save(ruta)
