"""Módulo de Observaciones (Plan 03, punto 19).

Sirve para responder las observaciones que hacen las entidades revisoras
(GORE, FNDR, MDSF…) a un proyecto:

  1. Se carga la minuta / ficha de observaciones (Word .docx o PDF con texto,
     o se pega el texto).
  2. SSPP separa cada observación (1., 2.… con sus letras a), b)…).
  3. Richard escribe la respuesta de cada una dentro de SSPP, la vincula a
     partidas o documentos del proyecto y marca su estado.
  4. Se exporta la respuesta en Word con el "formato 02".

Las respuestas las escribe la persona; SSPP no redacta nada.

Dónde se guarda (compatible con SIGO): todo va dentro de  datos["sspp"]["observaciones"],
que es la parte propia de SSPP. "Exportar copia para SIGO" quita la parte "sspp"
completa, así que SIGO nunca ve estos datos.

    "observaciones": {
      "rondas": [
        {"id", "nombre": "1ª ronda", "entidad", "fechaMinuta", "fechaRespuesta",
         "codigo", "titulo", "archivoOrigen", "preambulo", "textoOriginal",
         "observaciones": [
            {"id", "numero": "1", "seccion": "", "tema": "", "texto": "",
             "respuesta": "", "estado": "pendiente"|"respondida",
             "vinculos": [{"tipo": "partida"|"documento", "id": "..."}]}
         ]}
      ]
    }
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from datetime import date

from . import modelo

PENDIENTE = "pendiente"
RESPONDIDA = "respondida"
ESTADOS = {PENDIENTE: "Pendiente", RESPONDIDA: "Respondida"}
TITULO_POR_DEFECTO = "MINUTA DE RESPUESTA OBSERVACIONES"


# ===========================================================================
# Datos
# ===========================================================================
def contenedor(datos: dict) -> dict:
    cfg = datos.setdefault(modelo.CLAVE_SSPP, {})
    obs = cfg.get("observaciones")
    if not isinstance(obs, dict):
        obs = cfg["observaciones"] = {}
    if not isinstance(obs.get("rondas"), list):
        obs["rondas"] = []
    for r in obs["rondas"]:
        normalizar_ronda(r)
    return obs


def rondas(datos: dict) -> list[dict]:
    return contenedor(datos)["rondas"]


def _ordinal(n: int) -> str:
    return f"{n}ª ronda"


def nueva_ronda(datos: dict, **campos) -> dict:
    n = len(rondas(datos)) + 1
    r = {"id": modelo.nuevo_id("ron"), "nombre": _ordinal(n), "entidad": "", "fechaMinuta": "",
         "fechaRespuesta": date.today().isoformat(), "codigo": "", "etiquetaCodigo": "CÓDIGO",
         "nombreProyecto": "", "titulo": TITULO_POR_DEFECTO, "respecto": {},
         "archivoOrigen": "", "preambulo": "", "textoOriginal": "", "observaciones": []}
    r.update({k: v for k, v in campos.items() if v is not None})
    normalizar_ronda(r)
    rondas(datos).append(r)
    return r


def normalizar_ronda(r: dict) -> dict:
    for k, v in (("nombre", ""), ("entidad", ""), ("fechaMinuta", ""), ("fechaRespuesta", ""), ("codigo", ""),
                 ("titulo", TITULO_POR_DEFECTO), ("archivoOrigen", ""), ("preambulo", ""), ("textoOriginal", ""),
                 ("etiquetaCodigo", "CÓDIGO"), ("nombreProyecto", ""), ("firmaNombre", ""),
                 ("firmaCargo", "")):
        r.setdefault(k, v)
    if not isinstance(r.get("respecto"), dict):
        r["respecto"] = {}
    r.setdefault("id", modelo.nuevo_id("ron"))
    if not isinstance(r.get("observaciones"), list):
        r["observaciones"] = []
    for o in r["observaciones"]:
        normalizar_obs(o)
    return r


def nueva_obs(numero="", texto="", seccion="", tema=None, grupo="") -> dict:
    o = {"id": modelo.nuevo_id("obs"), "numero": str(numero), "seccion": seccion, "grupo": grupo,
         "tema": tema if tema is not None else tema_de(texto), "texto": texto,
         "respuesta": "", "estado": PENDIENTE, "vinculos": []}
    return o


def normalizar_obs(o: dict) -> dict:
    for k, v in (("numero", ""), ("seccion", ""), ("grupo", ""), ("tema", ""), ("texto", ""), ("respuesta", ""),
                 ("estado", PENDIENTE)):
        o.setdefault(k, v)
    o.setdefault("id", modelo.nuevo_id("obs"))
    if o["estado"] not in ESTADOS:
        o["estado"] = PENDIENTE
    if not isinstance(o.get("vinculos"), list):
        o["vinculos"] = []
    return o


def conteo(ronda: dict) -> tuple[int, int]:
    """(respondidas, total)"""
    obs = ronda.get("observaciones") or []
    return sum(1 for o in obs if o.get("estado") == RESPONDIDA), len(obs)


def unir_con_anterior(ronda: dict, indice: int) -> None:
    obs = ronda["observaciones"]
    if 0 < indice < len(obs):
        a, b = obs[indice - 1], obs[indice]
        a["texto"] = (a["texto"].rstrip() + "\n" + b["texto"].lstrip()).strip()
        if b.get("respuesta"):
            a["respuesta"] = (a.get("respuesta", "").rstrip() + "\n" + b["respuesta"]).strip()
        a["vinculos"] += [v for v in b.get("vinculos", []) if v not in a["vinculos"]]
        del obs[indice]


def dividir(ronda: dict, indice: int, posicion: int) -> dict | None:
    """Corta la observación en la posición del cursor: lo de después pasa a una nueva."""
    obs = ronda["observaciones"]
    o = obs[indice]
    antes, despues = o["texto"][:posicion].rstrip(), o["texto"][posicion:].strip()
    if not antes or not despues:
        return None
    o["texto"] = antes
    numero, resto = _numero_inicial(despues)
    nueva = nueva_obs(numero or _siguiente_numero(o.get("numero")), resto if numero else despues, o.get("seccion", ""),
                      grupo=o.get("grupo", ""))
    obs.insert(indice + 1, nueva)
    return nueva


def _siguiente_numero(n) -> str:
    try:
        return str(int(str(n).strip()) + 1)
    except ValueError:
        return ""


def renumerar(ronda: dict) -> None:
    """1, 2, 3… (vuelve a 1 al cambiar de sección)."""
    k, sec = 0, None
    for o in ronda["observaciones"]:
        if o.get("seccion", "") != sec:
            sec, k = o.get("seccion", ""), 0
        k += 1
        o["numero"] = str(k)


# ===========================================================================
# Leer la minuta (Word, PDF o texto pegado)
# ===========================================================================
def texto_de_archivo(ruta: str) -> str:
    r = str(ruta).lower()
    if r.endswith(".docx"):
        return texto_de_docx(ruta)
    if r.endswith(".pdf"):
        return texto_de_pdf(ruta)
    if r.endswith(".txt"):
        with open(ruta, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    if r.endswith(".doc"):
        raise ValueError("Los archivos .doc antiguos no se pueden leer. Ábrelo en Word y guárdalo como .docx "
                         "(Archivo → Guardar como → Documento de Word).")
    raise ValueError("Formato no reconocido. Usa Word (.docx), PDF o texto (.txt).")


def texto_de_pdf(ruta: str) -> str:
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(ruta)
    paginas = []
    try:
        for i in range(len(pdf)):
            tp = pdf[i].get_textpage()
            paginas.append(tp.get_text_range())
            tp.close()
    finally:
        pdf.close()
    texto = "\n\f\n".join(p.replace("\r\n", "\n").replace("\r", "\n") for p in paginas)
    if len(re.sub(r"\s", "", texto)) < 20:
        raise ValueError("El PDF no tiene texto que se pueda leer (parece una imagen escaneada). "
                         "Pide la minuta en Word, o copia el texto y usa «Pegar texto».")
    return texto


def texto_de_docx(ruta: str) -> str:
    """Párrafos y tablas en el orden del documento. Las tablas con una columna
    'Observación' se convierten en líneas numeradas, una por fila."""
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    doc = Document(ruta)
    lineas: list[str] = []
    for el in doc.element.body.iterchildren():
        tag = el.tag.split("}")[-1]
        if tag == "p":
            par = Paragraph(el, doc)
            lineas.append(_texto_parrafo(par))
        elif tag == "tbl":
            lineas.extend(_lineas_tabla(Table(el, doc)))
            lineas.append("")
    return "\n".join(lineas)


def _texto_parrafo(par) -> str:
    """Texto del párrafo, agregando el número de la lista automática de Word
    (que no viene en el texto) para no perder la numeración 1., 2., a)…"""
    texto = par.text
    numpr = None
    ppr = par._p.pPr
    if ppr is not None and ppr.numPr is not None:
        numpr = ppr.numPr
    else:                                   # numeración que viene del estilo (Lista con números)
        try:
            est = par.style.element.pPr
            numpr = est.numPr if est is not None else None
        except AttributeError:
            numpr = None
    if numpr is not None and numpr.numId is not None and numpr.numId.val == 0:
        numpr = None                        # numId 0 = sin numeración
    if numpr is not None and texto.strip():
        try:
            nivel = int(numpr.ilvl.val) if numpr.ilvl is not None else 0
        except (TypeError, ValueError, AttributeError):
            nivel = 0
        if _formato_lista(par, numpr, nivel) == "bullet":
            return "- " + texto
        texto = ("\t" * nivel) + ("§LISTA%d§ " % nivel) + texto
    return texto


def _formato_lista(par, numpr, nivel) -> str:
    """'decimal', 'lowerLetter', 'bullet'… según la definición de la lista en el Word."""
    try:
        from docx.oxml.ns import qn
        numeracion = par.part.numbering_part.element
        num_id = str(numpr.numId.val)
        num = next(n for n in numeracion.findall(qn("w:num")) if n.get(qn("w:numId")) == num_id)
        abs_id = num.find(qn("w:abstractNumId")).get(qn("w:val"))
        absn = next(a for a in numeracion.findall(qn("w:abstractNum")) if a.get(qn("w:abstractNumId")) == abs_id)
        for lvl in absn.findall(qn("w:lvl")):
            if lvl.get(qn("w:ilvl")) == str(nivel):
                return lvl.find(qn("w:numFmt")).get(qn("w:val"))
    except Exception:  # noqa: BLE001
        pass
    return "decimal"


def _celdas_unicas(fila) -> list[str]:
    vistos, out = set(), []
    for c in fila.cells:
        if id(c._tc) in vistos:
            continue
        vistos.add(id(c._tc))
        out.append("\n".join(p.text for p in c.paragraphs).strip())
    return out


def _lineas_tabla(tabla) -> list[str]:
    filas = [_celdas_unicas(f) for f in tabla.rows]
    if not filas:
        return []
    col_obs = col_num = None
    enc = 0
    for k, fila in enumerate(filas[:3]):
        for j, c in enumerate(fila):
            cn = _sin_tildes(c).lower()
            if col_obs is None and cn.startswith("observ"):
                col_obs, enc = j, k
            if col_num is None and re.fullmatch(r"(n[°ºo]?\.?|nro\.?|numero|item|#)", cn.strip()):
                col_num = j
    if col_obs is None:
        # tabla común: cada fila como una línea (celdas separadas por " | ")
        return [" | ".join(c for c in fila if c) for fila in filas]
    out = []
    k = 0
    for fila in filas[enc + 1:]:
        if col_obs >= len(fila) or not fila[col_obs].strip():
            continue
        k += 1
        num = fila[col_num].strip().rstrip(".") if col_num is not None and col_num < len(fila) else ""
        if not re.fullmatch(r"\d{1,3}", num):
            num = str(k)
        out.append(f"{num}. {fila[col_obs].strip()}")
    return out


def _sin_tildes(t: str) -> str:
    t = unicodedata.normalize("NFD", t)
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


# --- separar en observaciones --------------------------------------------------
_RE_OBS = re.compile(
    r"^\s*(?:(?:observaci[oó]n|obs\.?)\s*(?:n[°ºo]\.?\s*)?(\d{1,3})\s*[:.\-–)]?"     # Observación N° 3:
    r"|n[°º]\s*(\d{1,3})\s*[:.\-–)]?"                                               # N° 3.
    r"|(\d{1,3})\s*(?:\.[-–)]|[.)\-–]|°(?!\s*c))(?!\d))\s*(.*)$", re.I)             # 3.  3)  3.-  3-
_RE_SUB = re.compile(r"^\s*(?:\(?([a-zñ])\)|([a-zñ])\.(?=\s))\s*\S", re.I)
_RE_LETRA = re.compile(r"^\s*\(?([a-zñ])\)\s*(\S.*)$", re.I)                         # d) Informe…
_RE_VINETA = re.compile(r"^\s*[-–•*]\s+(\S.*)$")
_RE_SUBNUM = re.compile(r"^\s*(\d{1,3})\.(\d{1,3})\.?\s+\S")
_RE_ROMANO = re.compile(r"^\s*([IVX]{1,5})[.)\-–]\s+(.+)$")
_RE_RUIDO = [re.compile(p, re.I) for p in (
    r"^\s*p[aá]g(?:ina)?\.?\s*\d+(\s*(de|/)\s*\d+)?\s*$",
    r"^\s*\d+\s*(de|/)\s*\d+\s*$",
    r"^\s*-?\s*\d{1,3}\s*-?\s*$",
    r"^\s*este documento ha sido firmado electr[oó]nicamente",               # pie de firma electrónica
    r"^\s*para verificar la integridad y autenticidad",
    r"^\s*https?://\S*(validador|doc\.digital)\S*\s*$",
)]
_RE_TEMA = re.compile(
    r"^\s*(?:respecto|en relaci[oó]n|con respecto|referente|en cuanto)\s+(?:(a\s+|al\s+|del\s+|de\s+))?"
    r"([^:.\n]{2,90}?)\s*[:,.]", re.I)
_RE_TEMA_CORTO = re.compile(r"^\s*([A-ZÁÉÍÓÚÑ][^:\n]{1,60}?):\s+\S")
_RE_CIERRE = re.compile(r"^\s*(saluda\s+atentamente|atentamente|sin otro particular|le saluda|evaluado\s+por"
                        r"|revisado\s+por|fecha\s+de\s+(ingreso|t[ée]rmino)\s+(a|de\s+la)\s+evaluaci)", re.I)
_ROMANOS_OK = {"I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"}


def tema_de(texto: str) -> str:
    """'Respecto al presupuesto: …' → 'el presupuesto'.  'EETT: …' → 'EETT'."""
    t = (texto or "").strip()
    m = _RE_TEMA.match(t)
    if m:
        prep = (m.group(1) or "").strip().lower()
        tema = m.group(2).strip()
        if prep in ("al", "del"):
            tema = "el " + tema           # «al presupuesto» → «el presupuesto»
        return tema
    m = _RE_TEMA_CORTO.match(t)
    if m and len(m.group(1).split()) <= 6:
        return m.group(1).strip()
    return ""


def respecto_de_seccion(nombre: str) -> str:
    """Título de sección de la minuta → texto para «Respecto a …» (como lo escribe Richard):
    GENERALES → observaciones generales · PRESUPUESTO → el presupuesto (= «al presupuesto») ·
    ESTUDIO PREINVERSIONAL → el estudio preinversional · TTR y,o EETT → TTR y/o EETT ·
    PLANOS E INGENIERÍA → planos e ingeniería · ANEXOS → anexos."""
    n = re.sub(r"\s+", " ", (nombre or "").strip().rstrip(":").strip())
    n = re.sub(r"\by\s*,\s*o\b", "y/o", n, flags=re.I)
    if not n:
        return ""
    palabras = []
    for w in n.split(" "):
        letras = re.sub(r"[^A-Za-zÁÉÍÓÚÑáéíóúñ]", "", w)
        sigla = letras.isupper() and len(letras) <= 4 and len(letras) >= 2
        palabras.append(w if sigla else w.lower())
    frase = " ".join(palabras)
    primera = _sin_tildes(palabras[0].lower())
    if primera.startswith("general"):
        return "observaciones " + frase
    if palabras[0] != palabras[0].lower():       # empieza con sigla (TTR, EETT…)
        return frase
    if primera.endswith(("os", "as", "es")):
        return frase                               # «anexos», «planos e ingeniería»
    if primera.endswith("a") or primera.endswith(("ion", "dad")):
        return "la " + frase
    return "el " + frase                           # «presupuesto», «estudio preinversional»


def _numero_inicial(texto: str) -> tuple[str, str]:
    m = _RE_OBS.match(texto.split("\n", 1)[0])
    if not m:
        return "", texto
    num = next(g for g in m.groups()[:3] if g)
    resto = (m.group(4) or "") if m.group(3) else texto.split("\n", 1)[0][m.end(m.lastindex or 0):]
    cola = texto.split("\n", 1)[1] if "\n" in texto else ""
    return num, (resto.strip() + ("\n" + cola if cola else "")).strip()


def _limpiar_lineas(texto: str) -> list[str]:
    # Guion de corte de palabra que pone el PDF al final de la línea (hor-\nmigón → hormigón)
    texto = re.sub("[\ufffe\u00ad\u2010][ \t]*\n[ \t]*", "", texto).replace("\ufffe", "").replace("\u00ad", "")
    texto = texto.replace("\u00a0", " ").replace("\u200b", "").replace("\t", " ")
    texto = re.sub("[\uf0b7\uf0a7\u2022\u25cf\u25aa\u2023\u2043]\\s*", "- ", texto)
    lineas = [ln.rstrip() for ln in texto.split("\n")]
    # Encabezados y pies de página que se repiten en cada hoja del PDF
    if "\f" in texto:
        cortas = Counter(ln.strip() for ln in lineas if 0 < len(ln.strip()) <= 80)
        n_pag = texto.count("\f") + 1
        repetidas = {ln for ln, n in cortas.items() if n >= max(2, n_pag - 1) and n_pag >= 2
                     and not _RE_OBS.match(ln) and not _RE_SUB.match(ln) and not _RE_VINETA.match(ln)}
    else:
        repetidas = set()
    out = []
    for ln in lineas:
        s = ln.strip()
        if s == "\f":
            continue
        if s in repetidas or any(r.match(s) for r in _RE_RUIDO):
            continue
        out.append(ln)
    return out


def _parece_titulo(s: str) -> bool:
    """Línea corta que puede ser el título de una sección: GENERALES, PRESUPUESTO,
    TTR y,o EETT, PLANOS E INGENIERÍA, II. OBSERVACIONES…"""
    s = s.strip().rstrip(":").strip()
    m = _RE_ROMANO.match(s)
    if m and m.group(1) in _ROMANOS_OK:
        s = m.group(2)
    if not s or len(s) > 60 or len(s.split()) > 7 or s[-1] in ".,;" or not s[0].isalpha():
        return False
    if _RE_LETRA.match(s) or _RE_VINETA.match(s):
        return False
    letras = [c for c in s if c.isalpha()]
    if len(letras) < 3:
        return False
    return sum(1 for c in letras if c.isupper()) / len(letras) >= 0.6


_es_titulo_seccion = _parece_titulo        # nombre antiguo


def _limpiar_titulo(s: str) -> str:
    return re.sub(r"^\s*[IVX]{1,5}[.)\-–]\s+", "", s.strip()).strip().rstrip(":").strip()


def separar(texto: str) -> dict:
    """Separa el texto de una minuta en observaciones.

    Devuelve {"preambulo": str, "observaciones": [obs…], "avisos": [str…]}.
    Reglas (tolerantes, ajustadas con la ficha de evaluación del GORE Los Lagos):
      - Una observación empieza en una línea con 1. 1) 1.- N° 1 u «Observación 1».
      - Un título corto (GENERALES, PRESUPUESTO, TTR y,o EETT…) seguido de una
        observación «1.» abre una sección nueva (la numeración vuelve a 1).
      - Si una sección no tiene números sino letras (ANEXOS: d) Informe…, j) Propiedad…),
        cada letra es un subtítulo y cada viñeta «- …» debajo es una observación
        (con su propia respuesta). Una letra sin viñetas es una observación.
      - Las letras a), b)… dentro de una observación numerada quedan en su texto.
      - Se juntan las líneas cortadas del PDF; se quitan «Página 1 de 2», los pies de
        firma electrónica y lo que se repite en cada hoja.
      - Lo de antes de la primera observación es el «preámbulo»; lo de después de
        «Atentamente» / «Evaluado por» se ignora.
    """
    lineas = _limpiar_lineas(texto or "")
    preambulo: list[str] = []
    obs: list[dict] = []
    cur: dict | None = None
    cur_lineas: list[str] = []
    seccion = ""
    ultimo_num = 0
    modo = None                  # "num" o "letra"
    grupo = ""
    candidato = ""               # último título visto (sección posible)
    avisos: list[str] = []
    fin = False

    def destino() -> list[str]:
        return cur_lineas if cur is not None else preambulo

    def quitar_titulo_final():
        """El título de la nueva sección quedó al final de la observación anterior: se quita."""
        lst = destino()
        while lst and (not lst[-1].strip() or lst[-1].startswith("§TITULO§")):
            lst.pop()

    def cerrar():
        nonlocal cur, cur_lineas
        if cur is not None:
            lst = [x for x in cur_lineas]
            while lst and (not lst[-1].strip() or lst[-1].startswith("§TITULO§")):
                lst.pop()
            cur["texto"] = _unir_lineas(lst).replace("§TITULO§", "")
            if not cur["texto"] and cur.get("grupo"):
                # Letra sin viñetas (ej. «k) Certificado del DOM»): la letra es la observación
                cur["texto"], cur["grupo"] = cur["grupo"], ""
            if not cur["seccion"]:
                cur["tema"] = tema_de(cur["texto"])
            obs.append(cur)
        cur, cur_lineas = None, []

    def abrir_seccion(nombre):
        nonlocal seccion, ultimo_num, modo, grupo, candidato
        quitar_titulo_final()
        if not obs and cur is None and _parece_titulo_general(nombre):
            nombre = ""
        seccion, ultimo_num, modo, grupo, candidato = nombre, 0, None, "", ""

    for ln in lineas:
        if fin:
            break
        s = ln.strip()
        lista = re.match(r"^§LISTA(\d)§\s*", s)
        if lista:
            s = s[lista.end():]
            s = f"{ultimo_num + 1}. {s}" if lista.group(1) == "0" else "- " + s
        if not s:
            destino().append("")
            continue
        if (obs or cur is not None) and _RE_CIERRE.match(s):
            fin = True
            break

        # 1) Observación numerada
        m = _RE_OBS.match(s)
        if m and not _RE_SUBNUM.match(s):
            num = int(next(g for g in m.groups()[:3] if g))
            explicito = bool(m.group(1) or m.group(2))
            nueva = False
            if num == 1 and candidato:
                abrir_seccion(candidato)
                nueva = True
            elif modo != "letra" and num == ultimo_num + 1 and (ultimo_num > 0 or num <= 3 or explicito):
                nueva = True
            elif num == 1 and ultimo_num >= 1:
                nueva = True                       # vuelve a 1 sin título: sigue en la misma sección
            if nueva:
                cerrar()
                ultimo_num, modo, grupo, candidato = num, "num", "", ""
                resto = (m.group(4) or "").strip() if m.group(3) else s[m.end():].strip()
                cur = nueva_obs(str(num), "", seccion, tema="")
                cur_lineas = [resto] if resto else []
                continue

        # 2) Letra como subtítulo (sección sin números, ej. ANEXOS)
        ml = _RE_LETRA.match(s)
        if ml and (candidato or modo == "letra"):
            if candidato:
                abrir_seccion(candidato)
            cerrar()
            modo = "letra"
            grupo = f"{ml.group(1).lower()}) {ml.group(2).strip()}"
            cur = nueva_obs(ml.group(1).lower(), "", seccion, tema="", grupo=grupo)
            cur_lineas = []
            continue

        # 3) Viñeta dentro de una letra: cada una es una observación
        mv = _RE_VINETA.match(s)
        if mv and modo == "letra" and cur is not None:
            if cur_lineas and any(x.strip() for x in cur_lineas):
                cerrar()
                cur = nueva_obs("-", "", seccion, tema="", grupo=grupo)
            cur_lineas = [mv.group(1)]
            candidato = ""
            continue

        # 4) Posible título de sección
        if _parece_titulo(s):
            candidato = _limpiar_titulo(s)
            destino().append("§TITULO§" + s)
            continue

        # 5) Texto normal
        if modo == "letra" and cur is not None and not any(x.strip() for x in cur_lineas):
            # texto bajo la letra que no viene con viñeta: completa el subtítulo
            cur["grupo"] = (cur["grupo"] + " " + s).strip()
            continue
        destino().append(s)
        candidato = ""

    cerrar()
    pre = "\n".join(x.replace("§TITULO§", "") for x in preambulo).strip()
    if not obs:
        avisos.append("No se encontraron observaciones numeradas (1., 2., 3…). Revisa el texto, o agrega "
                      "las observaciones a mano y usa «Dividir» para separarlas.")
    else:
        if len(obs) == 1:
            avisos.append("Solo se encontró una observación. Si la minuta tiene más, usa «Dividir».")
        secciones = list(dict.fromkeys(o["seccion"] for o in obs if o["seccion"]))
        if secciones:
            avisos.append(f"Se encontraron {len(secciones)} secciones: " + ", ".join(secciones) + ".")
    return {"preambulo": pre, "observaciones": obs, "avisos": avisos}


def _parece_titulo_general(t: str) -> bool:
    tn = _sin_tildes(t).upper()
    return any(p in tn for p in ("OBSERVACION", "MINUTA", "FICHA", "ANTECEDENTE", "INFORME", "RESULTADO",
                                 "EVALUACION", "FUENTE DE FINANCIAMIENTO", "DESCRIPCION"))


def _unir_lineas(lineas: list[str]) -> str:
    """Junta las líneas que el PDF cortó. Respeta: líneas en blanco (párrafos),
    letras a) b), 1.1, viñetas y títulos."""
    out: list[str] = []
    for ln in lineas:
        s = ln.strip()
        if not s:
            if out and out[-1] != "":
                out.append("")
            continue
        nueva_linea = (not out or out[-1] == "" or s.startswith("§TITULO§") or out[-1].startswith("§TITULO§")
                       or _RE_SUB.match(s) or _RE_SUBNUM.match(s) or re.match(r"^[-–•*]\s", s)
                       or re.search(r"[.:;]$", out[-1]))
        if nueva_linea and out and out[-1].endswith(":") and s[:1].islower() and not _RE_SUB.match(s):
            nueva_linea = False           # «…en el mismo párrafo:\nprimero 0,50…» es la misma oración
        if nueva_linea:
            out.append(s)
        elif out[-1].endswith("-") and not out[-1].endswith(" -") and s[:1].islower():
            out[-1] = out[-1][:-1] + s            # palabra cortada con guion
        else:
            out[-1] = out[-1] + " " + s
    while out and out[-1] == "":
        out.pop()
    return "\n".join(out).strip()


# --- datos de la minuta -----------------------------------------------------
_MESES = {m: i + 1 for i, m in enumerate(("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
                                           "agosto", "septiembre", "octubre", "noviembre", "diciembre"))}
_MESES["setiembre"] = 9


def _fecha_iso(texto: str) -> str:
    m = re.search(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](20\d{2})\b", texto)
    if m:
        d, mes, a = map(int, m.groups())
        if 1 <= mes <= 12 and 1 <= d <= 31:
            return f"{a:04d}-{mes:02d}-{d:02d}"
    m = re.search(r"\b(\d{1,2})\s+de\s+([a-záéíóú]+)\s+(?:de|del)\s+(20\d{2})", texto, re.I)
    if m and _sin_tildes(m.group(2).lower()) in _MESES:
        return f"{int(m.group(3)):04d}-{_MESES[_sin_tildes(m.group(2).lower())]:02d}-{int(m.group(1)):02d}"
    return ""


def adivinar_datos(texto: str) -> dict:
    """Entidad, fecha, código (IDI/BIP) y nombre del proyecto que aparecen en la minuta."""
    t = texto or ""
    tn = _sin_tildes(t).upper()
    entidad = ""
    for clave, nombre in (("MINISTERIO DE DESARROLLO SOCIAL", "MDSF"), ("MDSF", "MDSF"), ("MIDESO", "MDSF"),
                          ("GOBIERNO REGIONAL", "GORE"), ("GORE", "GORE"), ("FNDR", "GORE (FNDR)"),
                          ("SUBDERE", "SUBDERE"), ("SERVIU", "SERVIU"), ("MINVU", "MINVU")):
        if re.search(r"\b" + clave + r"\b", tn):
            entidad = nombre
            break
    codigo, etiqueta = "", "CÓDIGO"
    m = re.search(r"C[OÓ]DIGO\s*(IDI|BIP)?\s*(?:N[°ºO]\.?)?\s*:?\s*(\d{7,8}-\d)", t, re.I) or \
        re.search(r"\b(IDI|BIP)\s*(?:N[°ºO]\.?)?\s*:?\s*(\d{7,8}-?\d?)", t, re.I)
    if m:
        codigo = m.group(2)
        etiqueta = f"CODIGO {m.group(1).upper()}" if m.group(1) else "CÓDIGO"
    # Fecha: la de término de la evaluación; si no, la primera que aparezca
    fecha = ""
    for patron in (r"fecha\s+de\s+t[ée]rmino[^\n:]*:\s*([^\n]+)", r"\bfecha\s*:\s*([^\n]+)"):
        mf = re.search(patron, t, re.I)
        if mf and _fecha_iso(mf.group(1)):
            fecha = _fecha_iso(mf.group(1))
            break
    fecha = fecha or _fecha_iso(t)
    nombre = ""
    mn = re.search(r"^\s*NOMBRE(?:\s+DEL?\s+(?:PROYECTO|LA\s+INICIATIVA))?\s*:?\s+(\S[^\n]*)\n([^\n]*)", t, re.M)
    if mn:
        nombre = mn.group(1).strip()
        sig = mn.group(2).strip()
        if nombre.endswith(",") or (sig and sig.isupper() and len(sig.split()) <= 4
                                    and not re.match(r"(PROPONENTE|DESCRIPCI|FUENTE|MONTO|COMUNA)", _sin_tildes(sig))):
            nombre = f"{nombre} {sig}".strip()
    return {"entidad": entidad, "codigo": codigo, "etiquetaCodigo": etiqueta, "fechaMinuta": fecha,
            "nombreProyecto": nombre}


def ronda_desde_texto(datos: dict, texto: str, archivo: str = "") -> tuple[dict, list[str]]:
    """Crea una ronda nueva a partir del texto de la minuta."""
    res = separar(texto)
    extra = adivinar_datos(texto)
    r = nueva_ronda(datos, archivoOrigen=archivo, preambulo=res["preambulo"], textoOriginal=texto, **extra)
    r["observaciones"] = res["observaciones"]
    for o in r["observaciones"]:
        if o["seccion"] and o["seccion"] not in r["respecto"]:
            r["respecto"][o["seccion"]] = respecto_de_seccion(o["seccion"])
    return r, res["avisos"]


def respecto(ronda: dict, o: dict) -> str:
    """Texto que va después de «Respecto a» para la observación (o su sección)."""
    if o.get("seccion"):
        return (ronda.get("respecto") or {}).get(o["seccion"]) or respecto_de_seccion(o["seccion"])
    return o.get("tema") or ""


def fijar_respecto(ronda: dict, o: dict, texto: str) -> None:
    if o.get("seccion"):
        ronda.setdefault("respecto", {})[o["seccion"]] = texto
    else:
        o["tema"] = texto


# ===========================================================================
# Exportar la respuesta a Word ("formato 02", igual a la minuta de respuesta de Richard)
# ===========================================================================
LETRAS = "abcdefghijklmnopqrstuvwxyz"
FUENTE_WORD = "Arial"          # la misma letra de las EETT (pedido de Richard, v1.5.3)
TAMANO_WORD = 10               # igual que el texto de las EETT en Word
PAGINA_MM = (215.9, 279.4)     # Carta, como la minuta de Richard
MARGEN_LADO_MM = 30
MARGEN_ALTO_MM = 25


def _frase_respecto(tema: str) -> str:
    tema = (tema or "").strip()
    if not tema:
        return ""
    if re.match(r"(?i)^(respecto|en relaci|referente|en cuanto|con respecto)", tema):
        return tema
    return f"Respecto a {tema}".replace("Respecto a el ", "Respecto al ")


def _etiqueta_obs(o: dict) -> str:
    """Etiqueta de una observación SIN sección (cada una con su número)."""
    num = str(o.get("numero") or "").strip()
    frase = _frase_respecto(o.get("tema") or "")
    pre = f"{num}. " if num else ""
    return f"{pre}{frase}:" if frase else pre.strip()


def _texto_sin_tema(o: dict) -> str:
    """Si el texto parte con 'Respecto a X:' y eso ya va en la etiqueta, no se repite."""
    t = str(o.get("texto") or "").strip()
    tema = str(o.get("tema") or "").strip()
    if tema and not o.get("seccion"):
        m = _RE_TEMA.match(t)
        if m and tema_de(t).lower() == tema.lower():
            resto = t[m.end():].strip()
            return resto[:1].upper() + resto[1:]
        m = _RE_TEMA_CORTO.match(t)
        if m and m.group(1).strip().lower() == tema.lower():
            return t[len(m.group(1)) + 1:].strip().lstrip(":").strip()
    return t


def _descripcion_vinculos(datos: dict, o: dict) -> str:
    partes = []
    items = {it.get("id"): it for it in datos.get("items", [])}
    archivos = {a.get("id"): a for a in (datos.get("documentos") or {}).get("archivos", [])}
    for v in o.get("vinculos", []):
        if v.get("tipo") == "partida" and v.get("id") in items:
            it = items[v["id"]]
            partes.append(f"partida {it.get('codigo', '')} {it.get('nombre', '')}".strip())
        elif v.get("tipo") == "documento" and v.get("id") in archivos:
            partes.append(f"documento «{archivos[v['id']].get('nombre', '')}»")
    return "; ".join(partes)


def bloques(ronda: dict) -> list[dict]:
    """Ordena las observaciones como salen en el Word: cada sección es un «N. Respecto a …:»
    con sus observaciones a), b), c)…; una observación sin sección lleva su propio número."""
    out: list[dict] = []
    for o in ronda.get("observaciones", []):
        sec = o.get("seccion") or ""
        if sec and out and out[-1]["seccion"] == sec:
            out[-1]["obs"].append(o)
        else:
            out.append({"seccion": sec, "obs": [o]})
    return out


def contenido(datos: dict, ronda: dict, incluir_observacion: bool = True, incluir_vinculos: bool = False,
              respuesta_negrita: bool = False) -> list[dict]:
    """Arma el documento como una lista de párrafos, para dibujarlo igual en Word y en PDF.
    Cada párrafo: {"runs": [(texto, negrita, cursiva)], "centro", "subrayado", "sangria" (mm), "despues" (pt)}."""
    out: list[dict] = []
    marca = {"id": None}         # el primer párrafo de cada observación lleva su id (para la vista previa)

    def par(runs=(), centro=False, subrayado=False, sangria=0.0, despues=8, chico=False):
        out.append({"runs": [r if isinstance(r, tuple) else (r, False, False) for r in runs],
                    "centro": centro, "subrayado": subrayado, "sangria": sangria, "despues": despues,
                    "chico": chico, "obs": marca["id"]})
        marca["id"] = None

    def con_lineas(etiqueta, texto, sangria=0.0):
        lineas = (texto or "").split("\n")
        par([(etiqueta + " " if etiqueta else "") + lineas[0]], sangria=sangria,
            despues=4 if len(lineas) > 1 else 8)
        resto = [ln for ln in lineas[1:] if ln.strip()]
        for k, ln in enumerate(resto):
            extra = 5 if (_RE_SUB.match(ln) or _RE_VINETA.match(ln)) else 0
            par([ln], sangria=sangria + extra, despues=8 if k == len(resto) - 1 else 4)

    def respuesta(o):
        lineas = ((o.get("respuesta") or "").strip() or "....").split("\n")
        par([("Respuesta: ", True, False), (lineas[0], respuesta_negrita, False)], sangria=12.5)
        for ln in lineas[1:]:
            par([(ln, respuesta_negrita, False)], sangria=12.5)
        if incluir_vinculos:
            v = _descripcion_vinculos(datos, o)
            if v:
                par([(f"(Ver {v}.)", False, True)], sangria=12.5, chico=True)

    # --- Encabezado: 3 líneas centradas y subrayadas
    titulo = (ronda.get("titulo") or TITULO_POR_DEFECTO).strip()
    if ronda.get("fechaMinuta"):
        titulo += " " + modelo.fecha_cl(ronda["fechaMinuta"])
    nombre = (datos.get("proyecto", {}).get("nombre") or ronda.get("nombreProyecto") or "").strip().upper()
    lineas_enc = [titulo, nombre]
    if ronda.get("codigo"):
        lineas_enc.append(f"{(ronda.get('etiquetaCodigo') or 'CÓDIGO').strip()}: {ronda['codigo']}")
    for t in lineas_enc:
        if t:
            par([t], centro=True, subrayado=True, despues=0)
    par(despues=8)
    par(despues=8)

    # --- Cuerpo
    for n, b in enumerate(bloques(ronda), start=1):
        if b["seccion"]:
            frase = _frase_respecto(respecto(ronda, b["obs"][0])) or f"Respecto a {b['seccion'].lower()}"
            par([f"{n}. {frase}:"])
            letra = 0
            grupo_actual = None
            for o in b["obs"]:
                marca["id"] = o["id"]
                texto = _texto_sin_tema(o) if incluir_observacion else ""
                if o.get("grupo"):
                    if o["grupo"] != grupo_actual:
                        grupo_actual = o["grupo"]
                        par([grupo_actual if grupo_actual.endswith(":") else grupo_actual + ":"])
                    con_lineas("-", texto, sangria=5)
                else:
                    grupo_actual = None
                    num = str(o.get("numero") or "")
                    etiqueta = f"{num})" if re.fullmatch(r"[a-zñ]", num) else f"{LETRAS[letra % 26]})"
                    letra += 1
                    con_lineas(etiqueta, texto)
                respuesta(o)
                if not o.get("grupo"):
                    par(despues=0)
        else:
            o = b["obs"][0]
            marca["id"] = o["id"]
            etiqueta = _etiqueta_obs(o)
            etiqueta = re.sub(r"^\S+\.", f"{n}.", etiqueta) if etiqueta else f"{n}."
            con_lineas(etiqueta, _texto_sin_tema(o) if incluir_observacion else "")
            respuesta(o)
            par(despues=0)
    return out


CARGO_FIRMA = "Proyectista"


def firmante(datos: dict, ronda: dict) -> dict | None:
    """Quien firma la minuta de respuesta: una sola persona, por defecto el proyectista
    (el «Profesional» de Datos y logos). Se puede cambiar en Datos de la ronda."""
    nombre = (ronda.get("firmaNombre") or datos.get("proyecto", {}).get("profesional") or "").strip()
    cargo = (ronda.get("firmaCargo") or CARGO_FIRMA).strip()
    if not nombre:
        return None
    return {"nombre": nombre, "cargo": cargo}


def _datos_firma(datos: dict, ronda: dict) -> dict:
    f = firmante(datos, ronda)
    return {"proyecto": {"firmas": [dict(f, enObservaciones=True)] if f else []}}


def exportar_word(datos: dict, ronda: dict, ruta: str, incluir_observacion: bool = True,
                  incluir_vinculos: bool = False, firmas: bool = True, respuesta_negrita: bool = False) -> None:
    """Minuta de respuesta (formato 02, igual a la que hace Richard a mano):
    hoja Carta, márgenes 3 cm laterales y 2,5 cm arriba/abajo, letra Arial 10 (la de las EETT);
    logos arriba; 3 líneas centradas y subrayadas (título con fecha, proyecto, código);
    «N. Respecto a …:» → «a) observación» → «Respuesta: …» (en negrita, con sangría)."""
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.shared import Mm, Pt
    from . import word
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Mm(PAGINA_MM[0]), Mm(PAGINA_MM[1])
    sec.left_margin = sec.right_margin = Mm(MARGEN_LADO_MM)
    sec.top_margin = sec.bottom_margin = Mm(MARGEN_ALTO_MM)
    util = PAGINA_MM[0] - 2 * MARGEN_LADO_MM
    normal = doc.styles["Normal"]
    normal.font.name = FUENTE_WORD
    normal.font.size = Pt(TAMANO_WORD)
    rfonts = normal.element.get_or_add_rPr().find(qn("w:rFonts"))
    if rfonts is not None:
        for k in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
            rfonts.set(qn(k), FUENTE_WORD)
    word._fila_logos(doc, datos, util, 22)
    for e in contenido(datos, ronda, incluir_observacion, incluir_vinculos, respuesta_negrita):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER if e["centro"] else WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.space_after = Pt(e["despues"])
        if e["sangria"]:
            p.paragraph_format.left_indent = Mm(e["sangria"])
        for texto, negrita, cursiva in e["runs"]:
            r = p.add_run(texto)
            r.bold, r.italic = negrita, cursiva
            if e["subrayado"]:
                r.underline = True
            if e["chico"]:
                r.font.size = Pt(TAMANO_WORD - 2)
    if firmas and firmante(datos, ronda):
        word._firmas(doc, _datos_firma(datos, ronda), "enObservaciones", util)
    doc.save(ruta)


def exportar_pdf(datos: dict, ronda: dict, ruta: str, incluir_observacion: bool = True,
                 incluir_vinculos: bool = False, firmas: bool = True, respuesta_negrita: bool = False,
                 registro: dict | None = None) -> None:
    """La misma minuta de respuesta, en PDF (mismo contenido, hoja y márgenes que el Word).
    registro: si se entrega, se anota en qué hoja y altura quedó cada observación (vista previa)."""
    from html import escape
    from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
    from . import fuentes, pdf
    f_normal = fuentes.f()
    ancho, alto = PAGINA_MM[0] * mm, PAGINA_MM[1] * mm
    util = ancho - 2 * MARGEN_LADO_MM * mm
    historia = []
    logos = pdf.fila_logos(datos, util)
    if logos is not None:
        historia += [logos, Spacer(1, 4 * mm)]
    class ParrafoMarcado(Paragraph):
        def drawOn(self, canv, x, y, _sW=0):
            if registro is not None and getattr(self, "obs_id", None):
                registro[self.obs_id] = {"pagina": canv.getPageNumber(), "y1": y + self.height}
            super().drawOn(canv, x, y, _sW)

    for e in contenido(datos, ronda, incluir_observacion, incluir_vinculos, respuesta_negrita):
        tam = TAMANO_WORD - (1.5 if e["chico"] else 0)
        estilo = ParagraphStyle("m", fontName=f_normal, fontSize=tam, leading=tam * 1.25,
                                alignment=TA_CENTER if e["centro"] else TA_JUSTIFY,
                                leftIndent=e["sangria"] * mm, spaceAfter=e["despues"])
        partes = []
        for texto, negrita, cursiva in e["runs"]:
            t = escape(texto)
            if negrita:
                t = f"<b>{t}</b>"
            if cursiva:
                t = f"<i>{t}</i>"
            partes.append(t)
        html = "".join(partes)
        if e["subrayado"]:
            html = f"<u>{html}</u>"
        parrafo = ParrafoMarcado(html or "&nbsp;", estilo)
        parrafo.obs_id = e.get("obs")
        historia.append(parrafo)
    if firmas and firmante(datos, ronda):
        from . import firmas as _f
        bloque = _f.bloque_pdf(_datos_firma(datos, ronda), "enObservaciones", util, tam=TAMANO_WORD)
        if bloque:
            historia.extend(bloque if isinstance(bloque, list) else [bloque])
    SimpleDocTemplate(str(ruta), pagesize=(ancho, alto), leftMargin=MARGEN_LADO_MM * mm,
                      rightMargin=MARGEN_LADO_MM * mm, topMargin=MARGEN_ALTO_MM * mm,
                      bottomMargin=MARGEN_ALTO_MM * mm,
                      title=f"Minuta de respuesta {ronda.get('codigo', '')}").build(historia)


# ===========================================================================
# Importar una minuta de respuesta ya resuelta (Word) — v1.5.3
# ===========================================================================
_RE_RESPECTO = re.compile(r"^\s*(\d{1,3})[.)]\s*Respecto\s+(.+?)\s*:?\s*$", re.I)
_RE_RESPUESTA = re.compile(r"^\s*Respuesta\s*:\s*(.*)$", re.I)
_RE_CODIGO_LINEA = re.compile(r"^\s*(C[OÓ]DIGO(?:\s+[A-Z]{2,4})?)\s*:?\s*(\d{7,8}-?\d?)\s*$", re.I)
_VACIAS = {"", "....", "...", "…", "-", "pendiente", "[pendiente]"}


def _frase_a_tema(frase: str) -> str:
    """«a observaciones generales» → «observaciones generales»; «al presupuesto» → «el presupuesto»."""
    f = frase.strip().rstrip(":").strip()
    m = re.match(r"(?i)^(al|del)\s+(.*)$", f)
    if m:
        return "el " + m.group(2)
    m = re.match(r"(?i)^(a|de)\s+(.*)$", f)
    return m.group(2) if m else f


def leer_minuta_respuesta(ruta: str) -> dict:
    """Lee una minuta de respuesta en Word (como la que hace Richard a mano):
    encabezado (título con fecha, proyecto, código), «N. Respecto a …:», «a) observación»,
    «d) Subtítulo:» con viñetas «- …», y «Respuesta: …» después de cada una.
    Devuelve {"titulo", "fechaMinuta", "nombreProyecto", "codigo", "etiquetaCodigo",
              "respecto": {seccion: tema}, "observaciones": [obs…]}."""
    if not str(ruta).lower().endswith(".docx"):
        raise ValueError("La minuta de respuesta debe ser un Word .docx.")
    lineas = [re.sub(r"^\t*§LISTA\d§\s*", "", ln).strip() for ln in texto_de_docx(ruta).split("\n")]
    res = {"titulo": "", "fechaMinuta": "", "nombreProyecto": "", "codigo": "", "etiquetaCodigo": "CÓDIGO",
           "respecto": {}, "observaciones": []}
    obs = res["observaciones"]
    seccion, grupo = "", ""
    cur = None
    en_respuesta = False
    encabezado = True
    letra_pendiente = None        # «d) Informe…:» que puede ser subtítulo (si siguen viñetas) u observación

    def nueva(texto, numero, grp=""):
        nonlocal cur, en_respuesta
        cur = nueva_obs(numero, texto.strip(), seccion, tema="", grupo=grp)
        obs.append(cur)
        en_respuesta = False

    def soltar_letra():
        """Una letra que no tuvo viñetas era una observación."""
        nonlocal letra_pendiente
        if letra_pendiente is not None:
            nueva(letra_pendiente[1], letra_pendiente[0])
            letra_pendiente = None

    for s in lineas:
        if not s:
            continue
        m = _RE_RESPECTO.match(s)
        if m:
            soltar_letra()
            encabezado = False
            tema = _frase_a_tema(m.group(2))
            seccion = re.sub(r"(?i)^(el|la|los|las)\s+", "", tema).upper()
            res["respecto"][seccion] = tema
            grupo, cur, en_respuesta = "", None, False
            continue
        if encabezado:
            mc = _RE_CODIGO_LINEA.match(s)
            if mc:
                res["etiquetaCodigo"], res["codigo"] = mc.group(1).upper(), mc.group(2)
            elif not res["titulo"]:
                fecha = _fecha_iso(s)
                res["titulo"] = re.sub(r"\s*\d{1,2}[-/.]\d{1,2}[-/.]\d{4}\s*$", "", s).strip()
                res["fechaMinuta"] = fecha
            elif not res["nombreProyecto"]:
                res["nombreProyecto"] = s
            continue
        mr = _RE_RESPUESTA.match(s)
        if mr:
            if letra_pendiente is not None:
                soltar_letra()
            if cur is None:
                continue
            texto = mr.group(1).strip()
            cur["respuesta"] = "" if texto.lower() in _VACIAS else texto
            en_respuesta = True
            continue
        ml = _RE_LETRA.match(s)
        if ml:
            soltar_letra()
            texto = ml.group(2).strip()
            if texto.endswith(":"):
                letra_pendiente = (ml.group(1).lower(), texto)       # quizá subtítulo
                grupo = ""
            else:
                grupo = ""
                nueva(texto, ml.group(1).lower())
            continue
        mv = _RE_VINETA.match(s)
        if mv and (letra_pendiente is not None or grupo):
            if letra_pendiente is not None:
                grupo = f"{letra_pendiente[0]}) {letra_pendiente[1].rstrip(':').strip()}"
                letra_pendiente = None
            nueva(mv.group(1), "-", grupo)
            continue
        # Línea suelta: continúa la respuesta o la observación
        if cur is None:
            continue
        if en_respuesta:
            if s.lower() not in _VACIAS:
                cur["respuesta"] = (cur["respuesta"] + "\n" + s).strip()
        else:
            cur["texto"] = (cur["texto"] + "\n" + s).strip()
    soltar_letra()
    for o in obs:
        o["estado"] = RESPONDIDA if o["respuesta"].strip() else PENDIENTE
    return res


def _clave_texto(t: str) -> str:
    t = _sin_tildes((t or "").lower())
    t = re.sub(r"[\"“”«»'`]", "", t)
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9ñ.,%]+", " ", t)).strip()


def aplicar_respuestas(ronda: dict, leida: dict, sobrescribir: bool = False) -> tuple[int, list[dict]]:
    """Pasa las respuestas de una minuta leída a las observaciones de una ronda que ya existe,
    buscando cada observación por su texto (se toleran pequeñas diferencias de redacción).
    No borra respuestas ya escritas en SSPP, salvo sobrescribir=True.
    Devuelve (cuántas se aplicaron, observaciones de la minuta que no se encontraron)."""
    import difflib
    libres = list(ronda.get("observaciones", []))
    aplicadas, sin_par = 0, []
    for o in leida["observaciones"]:
        clave = _clave_texto(o["texto"])
        mejor, puntaje = None, 0.0
        for x in libres:
            r = difflib.SequenceMatcher(None, clave, _clave_texto(x.get("texto", ""))).ratio()
            if r > puntaje:
                mejor, puntaje = x, r
        if mejor is None or puntaje < 0.6:
            sin_par.append(o)
            continue
        libres.remove(mejor)
        if o["respuesta"] and (sobrescribir or not (mejor.get("respuesta") or "").strip()):
            mejor["respuesta"] = o["respuesta"]
            mejor["estado"] = RESPONDIDA
            aplicadas += 1
    return aplicadas, sin_par


def ronda_desde_respuesta(datos: dict, leida: dict, archivo: str = "") -> dict:
    """Crea una ronda nueva con lo leído de la minuta de respuesta."""
    r = nueva_ronda(datos, archivoOrigen=archivo, titulo=leida["titulo"] or TITULO_POR_DEFECTO,
                    fechaMinuta=leida["fechaMinuta"], nombreProyecto=leida["nombreProyecto"],
                    codigo=leida["codigo"], etiquetaCodigo=leida["etiquetaCodigo"])
    r["respecto"] = dict(leida["respecto"])
    r["observaciones"] = leida["observaciones"]
    return r


def nombre_archivo(datos: dict, ronda: dict) -> str:
    cod = re.sub(r'[\\/:*?"<>|]+', " ", ronda.get("codigo") or "").strip()
    base = (datos.get("proyecto", {}).get("nombre") or ronda.get("nombreProyecto") or "proyecto")[:50]
    base = re.sub(r'[\\/:*?"<>|]+', " ", base).strip()
    return re.sub(r"\s+", " ", f"Minuta Respuesta Obs {cod} {base} ({ronda.get('nombre', '')}).docx")
