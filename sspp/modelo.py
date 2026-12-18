"""Modelo de datos de SSPP.

El proyecto se guarda en un archivo .json con la MISMA estructura del
respaldo de SIGO ("Descargar copia (JSON)"), para poder pasar proyectos
de un programa al otro:

    {
      "proyecto": {nombre, mandante, fecha, profesional, contrato,
                   ggPct, utPct, ivaPct, montoDisponible, logo, firmas[], ...},
      "items": [{id, codigo, nombre, unidad, cantidad, valorUnitario,
                 descripcion, imagenes[], ...}],
      "documentos": {...},
      "sspp": {...}      <- configuración propia de SSPP (tamaño de hoja, etc.)
    }

Todo lo que SSPP no usa (gantt, leyes sociales, apu, documentos...) se
conserva tal cual al guardar, para no perder información de SIGO.
"""

from __future__ import annotations

import copy
import json
import random
import re
import string
import time
from datetime import date

CLAVE_SSPP = "sspp"
VERSION_FORMATO = 1


# ---------------------------------------------------------------------------
# Identificadores
# ---------------------------------------------------------------------------
def nuevo_id(prefijo: str = "it") -> str:
    """Id con el mismo formato que usa SIGO: it_<milisegundos>_<6 caracteres>."""
    sufijo = "".join(random.choices(string.ascii_lowercase + string.digits, k=6))
    return f"{prefijo}_{int(time.time() * 1000)}_{sufijo}"


# ---------------------------------------------------------------------------
# Estructuras por defecto
# ---------------------------------------------------------------------------
TITULO_PRESUPUESTO = "Presupuesto oficial estimativo"      # nombre real (decidido por Richard, v1.5.5)
TITULO_PRESUPUESTO_ANTIGUO = "Presupuesto estimativo de obra"  # el que traía por defecto hasta v1.5.4
ENCABEZADO_EETT = "Especificaciones Técnicas Generales"         # 1ª línea del encabezado de las EETT (v1.6.0)


def encabezado_eett(datos: dict) -> str:
    return (datos.get(CLAVE_SSPP, {}).get("encabezadoEett") or "").strip() or ENCABEZADO_EETT


def titulo_presupuesto(datos: dict) -> str:
    return (datos.get(CLAVE_SSPP, {}).get("tituloPresupuesto") or "").strip() or TITULO_PRESUPUESTO


def config_sspp_por_defecto() -> dict:
    return {
        "version": VERSION_FORMATO,
        "documentos": {
            "presupuesto": {"papel": "oficio", "orientacion": "vertical",
                            "anchoMm": 216, "altoMm": 330, "margenMm": 15},
            "eett": {"papel": "oficio", "orientacion": "vertical",
                     "anchoMm": 216, "altoMm": 330, "margenMm": 20},
            "gantt": {"papel": "doble_carta", "orientacion": "horizontal",
                      "anchoMm": 432, "altoMm": 279, "margenMm": 10},
        },
        # Portada (decisión del usuario: disponible para EETT y Presupuesto)
        "portada": {"presupuesto": True, "eett": True},
        # Índice de contenidos (Plan 02, punto 2.8)
        "indice": {"eett": True},
        # Mostrar el total en UF en el presupuesto exportado (si hay valor UF)
        "mostrarUF": True,
        # Título del presupuesto (se puede cambiar en Datos y logos)
        "tituloPresupuesto": TITULO_PRESUPUESTO,
        "encabezadoEett": ENCABEZADO_EETT,
    }


def proyecto_en_blanco() -> dict:
    hoy = date.today().isoformat()
    datos = {
        "proyecto": {
            "nombre": "",
            "mandante": "",
            "fecha": hoy,
            "profesional": "",
            "contrato": "",
            "ggPct": 10,
            "utPct": 15,
            "ivaPct": 19,
            "montoDisponible": None,
            "logo": None,          # logo 1 (mismo campo que SIGO)
            "logo2": None,         # logo 2 (solo SSPP)
            "region": "",
            "provincia": "",
            "comuna": "",
            "ubicacion": "",
            "version": "REV01",
            "autoNumeracion": True,
            "valorUF": None,       # valor de la UF en pesos (se escribe a mano)
            "fechaUF": "",
            "gantt": {"inicioObra": hoy, "totalSemanas": 20},
            "firmas": [],
        },
        "items": [],
        "documentos": {},
        CLAVE_SSPP: config_sspp_por_defecto(),
    }
    asegurar_documentos(datos)
    return datos


def item_en_blanco(codigo: str = "", nombre: str = "") -> dict:
    return {
        "id": nuevo_id(),
        "codigo": codigo,
        "nombre": nombre,
        "unidad": "",
        "cantidad": None,
        "valorUnitario": None,
        "descripcion": "",
        "imagenes": [],
        "ganttSemanas": [],
        "ganttPred": "",
        "apu": [],
        "nota": "",
    }


def firma_en_blanco() -> dict:
    return {"id": nuevo_id("f"), "nombre": "", "cargo": "",
            "enPresupuesto": True, "enEett": False,
            "enGantt": False, "enApu": False}


# ---------------------------------------------------------------------------
# Abrir / guardar
# ---------------------------------------------------------------------------
def normalizar(datos: dict) -> dict:
    """Completa campos faltantes sin borrar nada de lo que ya trae el archivo."""
    if not isinstance(datos, dict) or "proyecto" not in datos or "items" not in datos:
        raise ValueError("El archivo no tiene el formato de proyecto SIGO/SSPP "
                         "(faltan 'proyecto' o 'items').")
    base = proyecto_en_blanco()
    p = datos["proyecto"]
    for clave, valor in base["proyecto"].items():
        p.setdefault(clave, copy.deepcopy(valor))
    if not isinstance(p.get("firmas"), list):
        p["firmas"] = []
    if not isinstance(p.get("gantt"), dict):
        p["gantt"] = copy.deepcopy(base["proyecto"]["gantt"])
    p["gantt"].setdefault("inicioObra", p.get("fecha") or date.today().isoformat())
    try:
        p["gantt"]["totalSemanas"] = max(1, int(p["gantt"].get("totalSemanas") or 20))
    except (TypeError, ValueError):
        p["gantt"]["totalSemanas"] = 20

    items = []
    for it in datos.get("items") or []:
        nuevo = item_en_blanco()
        nuevo.update(it)
        nuevo["codigo"] = "" if nuevo.get("codigo") is None else str(nuevo["codigo"])
        nuevo["unidad"] = unidad_normal(nuevo.get("unidad"))
        nuevo["cantidad"] = _num_o_none(nuevo.get("cantidad"))
        nuevo["valorUnitario"] = _num_o_none(nuevo.get("valorUnitario"))
        if not nuevo.get("id"):
            nuevo["id"] = nuevo_id()
        items.append(nuevo)
    datos["items"] = items

    cfg = datos.get(CLAVE_SSPP)
    defecto = config_sspp_por_defecto()
    if not isinstance(cfg, dict):
        datos[CLAVE_SSPP] = defecto
    else:
        cfg.setdefault("version", VERSION_FORMATO)
        cfg.setdefault("portada", copy.deepcopy(defecto["portada"]))
        cfg.setdefault("indice", copy.deepcopy(defecto["indice"]))
        cfg.setdefault("mostrarUF", True)
        cfg.setdefault("tituloPresupuesto", TITULO_PRESUPUESTO)
        cfg.setdefault("encabezadoEett", ENCABEZADO_EETT)
        if (cfg.get("tituloPresupuesto") or "").strip() == TITULO_PRESUPUESTO_ANTIGUO:
            cfg["tituloPresupuesto"] = TITULO_PRESUPUESTO        # el título por defecto antiguo pasa al nuevo
        docs = cfg.setdefault("documentos", {})
        for doc, conf in defecto["documentos"].items():
            actual = docs.setdefault(doc, {})
            for k, v in conf.items():
                actual.setdefault(k, v)
        # v1.5.9: la Carta Gantt pasa de A3 a doble carta (pedido de Richard). Se cambia una sola
        # vez; si después se elige A3 a mano, se respeta.
        if not cfg.get("ganttDobleCarta"):
            g = docs.get("gantt", {})
            if g.get("papel") == "a3":
                g["papel"] = "doble_carta"
                g["anchoMm"], g["altoMm"] = 432, 279
            cfg["ganttDobleCarta"] = True
    return datos


# ---------------------------------------------------------------------------
# Documentos del proyecto (mismas carpetas que SIGO)
# ---------------------------------------------------------------------------
ESPECIALIDADES = ["Arquitectura", "Topografía", "Mecánica de Suelos", "Cálculo Estructural",
                  "Instalaciones Eléctricas", "Corrientes Débiles", "Agua Potable y Alcantarillado",
                  "Aguas Lluvias", "Gas", "Climatización", "Pavimentación", "Paisajismo"]
CARPETAS_DEFECTO = {
    "final": ESPECIALIDADES + ["Otros"],
    "firmados": ESPECIALIDADES + ["Presupuesto, EETT y Carta Gantt", "Documentos administrativos", "Otros"],
}
SECCIONES_DOC = {"final": "Versión final", "firmados": "Firmados"}


def _slug(texto: str) -> str:
    import unicodedata
    t = unicodedata.normalize("NFD", texto.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "_", t).strip("_")


def asegurar_documentos(datos: dict) -> dict:
    d = datos.get("documentos")
    if not isinstance(d, dict):
        d = datos["documentos"] = {}
    if not isinstance(d.get("carpetas"), list):
        d["carpetas"] = [{"id": f"cf_{sec}_{_slug(n)}", "seccion": sec, "nombre": n}
                         for sec, nombres in CARPETAS_DEFECTO.items() for n in nombres]
    if not isinstance(d.get("archivos"), list):
        d["archivos"] = []
    for a in d["archivos"]:
        a.setdefault("versiones", [])
        a.setdefault("nota", "")
    return d


def abrir(ruta: str) -> dict:
    with open(ruta, "r", encoding="utf-8") as f:
        datos = json.load(f)
    datos = normalizar(datos)
    asegurar_documentos(datos)
    return datos


def guardar(datos: dict, ruta: str) -> None:
    """Guarda de forma segura: si se corta la luz justo al guardar, el archivo
    anterior queda intacto (ver respaldo.escribir_json_seguro)."""
    from .respaldo import escribir_json_seguro
    escribir_json_seguro(datos, ruta)


def exportar_para_sigo(datos: dict, ruta: str) -> None:
    """Guarda una copia sin la configuración propia de SSPP."""
    copia = copy.deepcopy(datos)
    copia.pop(CLAVE_SSPP, None)
    # El contenido de los archivos adjuntos solo lo entiende SSPP
    for a in (copia.get("documentos") or {}).get("archivos", []):
        a.pop("datos", None)
    # Campos propios de SSPP que SIGO no conoce (el contenido de las tablas queda en la descripción)
    for it in copia.get("items", []):
        it.pop("tablasFormato", None)
    for clave in ("logo2", "region", "provincia", "comuna", "ubicacion", "version", "valorUF", "fechaUF"):
        copia.get("proyecto", {}).pop(clave, None)
    guardar(copia, ruta)


def unidad_normal(unidad) -> str:
    """Unidades con números normales: M² -> M2, M³ -> M3 (decisión del usuario)."""
    return str(unidad or "").replace("²", "2").replace("³", "3").strip()


# ---------------------------------------------------------------------------
# Reglas de cálculo (iguales a SIGO)
# ---------------------------------------------------------------------------
_RE_NUMERICO = re.compile(r"^\d+(\.\d+)*$")


def _num_o_none(v):
    if v is None or v == "":
        return None
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    if n != n:  # NaN
        return None
    return int(n) if n.is_integer() else n


def es_codigo_numerico(codigo) -> bool:
    """'1', '4.1', '4.1.2' -> True. 'A', 'A.1' o vacío -> False.
    Los códigos con letra (generalidades) no entran al presupuesto."""
    return bool(_RE_NUMERICO.match(str(codigo or "").strip()))


_RE_ROMANO = re.compile(r"^[IVXLCDM]+(\.\d+)*$")


def es_codigo_romano(codigo) -> bool:
    """'IV', 'II.1' -> True (capítulos en números romanos, como a veces vienen de SIGO)."""
    return bool(_RE_ROMANO.match(str(codigo or "").strip().upper()))


def en_presupuesto(it: dict, items: list[dict] | None = None) -> bool:
    """¿Esta fila va al presupuesto (y suma)?
    - Código numérico ('1', '4.1'): sí, como siempre.
    - Código en número romano ('IV', 'IV.1') con cantidad y precio: sí
      (p. ej. 'IV Recepción de obras' importada desde SIGO).
    - Título romano sin precio: solo si dentro de su bloque hay partidas con precio.
    - Generalidades con letra ('A', 'A.1'): no, solo salen en las EETT."""
    cod = str(it.get("codigo") or "").strip()
    if es_codigo_numerico(cod):
        return True
    if not es_codigo_romano(cod):
        return False
    if es_partida(it):
        return True
    pref = cod + "."
    return any(es_partida(i) and str(i.get("codigo") or "").strip().startswith(pref) for i in (items or []))


def items_presupuesto(items: list[dict]) -> list[dict]:
    return [i for i in items if en_presupuesto(i, items)]


def nivel(codigo) -> int:
    """Profundidad según los puntos del código: '2' -> 0, '2.1' -> 1, '2.1.3' -> 2 (también 'IV.1' -> 1)."""
    c = str(codigo or "").strip()
    if _RE_NUMERICO.match(c) or es_codigo_romano(c):
        return c.count(".")
    return 0


def nivel_eett(codigo) -> int:
    """Como nivel(), pero también para códigos con letra: 'A' -> 0, 'A.1' -> 1."""
    c = str(codigo or "").strip()
    return c.count(".") if c else 0


def es_partida(it: dict) -> bool:
    """Una partida presupuestable tiene cantidad y valor unitario.
    Si le falta alguno, se trata como título/capítulo."""
    return isinstance(it.get("cantidad"), (int, float)) and \
        isinstance(it.get("valorUnitario"), (int, float))


def total_item(it: dict):
    return it["cantidad"] * it["valorUnitario"] if es_partida(it) else None


def subtotal_capitulo(items: list[dict], codigo: str) -> float:
    """Suma de las partidas cuyo código empieza con '<codigo>.'"""
    pref = str(codigo).strip() + "."
    return sum(total_item(i) or 0 for i in items
               if str(i.get("codigo", "")).startswith(pref))


def totales(datos: dict) -> dict:
    """Valor neto -> + GG -> + Utilidades -> + IVA (mismo orden que SIGO).
    GG y utilidades se calculan sobre el valor neto; el IVA sobre el subtotal."""
    p = datos["proyecto"]
    neto = sum(total_item(it) or 0 for it in datos["items"] if en_presupuesto(it))
    gg = neto * float(p.get("ggPct") or 0) / 100
    ut = neto * float(p.get("utPct") or 0) / 100
    sub1 = neto + gg
    sub2 = sub1 + ut
    iva = sub2 * float(p.get("ivaPct") or 0) / 100
    return {"neto": neto, "gg": gg, "sub1": sub1, "ut": ut,
            "sub2": sub2, "iva": iva, "total": sub2 + iva}


# ---------------------------------------------------------------------------
# Formatos chilenos
# ---------------------------------------------------------------------------
def fmt_dinero(n, decimales: int = 0) -> str:
    if n is None:
        return ""
    if decimales:
        return "$" + f"{n:,.{decimales}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return "$" + f"{round(n):,}".replace(",", ".")


def fmt_uf(n) -> str:
    if n is None:
        return ""
    return f"{n:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def total_uf(datos: dict):
    """Total del presupuesto en UF, o None si no hay valor UF."""
    uf = datos["proyecto"].get("valorUF")
    if not isinstance(uf, (int, float)) or uf <= 0:
        return None
    return totales(datos)["total"] / uf


def fecha_cl(iso) -> str:
    try:
        a, m, d = str(iso).split("-")
        return f"{d}-{m}-{a}"
    except ValueError:
        return str(iso or "")


def fmt_cantidad(n) -> str:
    if n is None:
        return ""
    texto = f"{n:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return texto.rstrip("0").rstrip(",")


def leer_numero(texto: str):
    """Interpreta '1.234,5' o '1234.5' o '12,5' -> número. Vacío -> None."""
    t = str(texto or "").strip().replace("$", "").replace(" ", "")
    if not t:
        return None
    if "," in t:                       # 1.234,5 -> coma decimal
        t = t.replace(".", "").replace(",", ".")
    elif t.count(".") > 1 or re.fullmatch(r"\d{1,3}\.\d{3}", t):
        t = t.replace(".", "")         # 45.000 o 1.234.567 -> separador de miles
    # un solo punto con 1-2 decimales (ej. 35.5) se lee como decimal
    return _num_o_none(t)
