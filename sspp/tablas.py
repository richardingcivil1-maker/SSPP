"""Tablas dentro de la especificación técnica (Plan 02, punto 2.1).

Cómo se guardan (compatible con SIGO):
- En `descripcion`, cada fila de la tabla es una línea con las celdas separadas
  por tabulador (así las guarda SIGO). Una celda tapada por una combinación va vacía.
- El formato (celdas combinadas, negrita, alineación, sombreado, anchos y si la
  primera fila es encabezado) va en `tablasFormato`, una lista con un formato por
  tabla, en el mismo orden en que aparecen en la descripción. Si una tabla cambia
  de tamaño sin pasar por SSPP, su formato se ignora y se usa el normal.

Las líneas de lista ("-\\t texto" o "1.\\t texto") NO son tablas.
"""

from __future__ import annotations

import copy
import re

_RE_LISTA = re.compile(r"^(-|•|\d+[\.\)])\t")


def es_linea_tabla(linea: str) -> bool:
    return "\t" in linea and not _RE_LISTA.match(linea)


def formato_normal(filas: int, cols: int) -> dict:
    return {"filas": filas, "cols": cols, "encabezado": True, "combinadas": [], "negrita": [],
            "alineacion": {}, "sombreado": {}, "anchos": []}


def _normalizar_fmt(fmt: dict | None, filas: int, cols: int) -> dict:
    if not isinstance(fmt, dict) or fmt.get("filas") != filas or fmt.get("cols") != cols:
        return formato_normal(filas, cols)
    salida = formato_normal(filas, cols)
    salida.update(copy.deepcopy(fmt))
    return salida


def segmentos(descripcion: str, formatos: list | None = None) -> list[dict]:
    """Divide la descripción en párrafos, líneas de lista y tablas.
    {"tipo": "texto"|"lista"|"vacio", "texto": str} · {"tipo": "tabla", "celdas": [[str]], "fmt": dict}"""
    formatos = formatos or []
    salida: list[dict] = []
    bloque: list[list[str]] = []
    k = 0

    def cerrar_tabla():
        nonlocal bloque, k
        if bloque:
            cols = max(len(f) for f in bloque)
            celdas = [f + [""] * (cols - len(f)) for f in bloque]
            fmt = _normalizar_fmt(formatos[k] if k < len(formatos) else None, len(celdas), cols)
            salida.append({"tipo": "tabla", "celdas": celdas, "fmt": fmt})
            k += 1
            bloque = []

    for linea in str(descripcion or "").split("\n"):
        if es_linea_tabla(linea):
            bloque.append([c.strip() for c in linea.split("\t")])
            continue
        cerrar_tabla()
        if not linea.strip():
            salida.append({"tipo": "vacio", "texto": ""})
        elif _RE_LISTA.match(linea):
            salida.append({"tipo": "lista", "texto": linea.split("\t", 1)[1].strip(),
                           "marca": linea.split("\t", 1)[0]})
        else:
            salida.append({"tipo": "texto", "texto": linea})
    cerrar_tabla()
    return salida


def unir(segs: list[dict]) -> tuple[str, list[dict]]:
    """Lo inverso de segmentos(): devuelve (descripcion, tablasFormato)."""
    lineas: list[str] = []
    formatos: list[dict] = []
    for s in segs:
        if s["tipo"] == "tabla":
            celdas = s["celdas"]
            cols = max(2, max((len(f) for f in celdas), default=0))   # una tabla tiene al menos 2 columnas
            for f in celdas:
                fila = [str(c).replace("\t", " ").replace("\n", " ").strip() for c in f]
                fila += [""] * (cols - len(fila))
                lineas.append("\t".join(fila))
            fmt = copy.deepcopy(s.get("fmt") or formato_normal(len(celdas), cols))
            fmt["filas"], fmt["cols"] = len(celdas), cols
            formatos.append(fmt)
        elif s["tipo"] == "lista":
            lineas.append(f"{s.get('marca', '-')}\t{s['texto']}")
        else:
            lineas.append(s.get("texto", ""))
    return "\n".join(lineas), formatos


def cubiertas(fmt: dict) -> set[tuple[int, int]]:
    """Celdas tapadas por una combinación (no la celda de origen)."""
    tapadas = set()
    for r, c, rs, cs in fmt.get("combinadas", []):
        for i in range(r, r + rs):
            for j in range(c, c + cs):
                if (i, j) != (r, c):
                    tapadas.add((i, j))
    return tapadas


def es_negrita(fmt: dict, r: int, c: int) -> bool:
    return (fmt.get("encabezado") and r == 0) or [r, c] in fmt.get("negrita", [])


def alineacion(fmt: dict, r: int, c: int) -> str:
    return fmt.get("alineacion", {}).get(f"{r},{c}", "centro" if fmt.get("encabezado") and r == 0 else "izquierda")


def sombreado(fmt: dict, r: int, c: int) -> str | None:
    s = fmt.get("sombreado", {}).get(f"{r},{c}")
    if s:
        return s
    return "E8EDF4" if fmt.get("encabezado") and r == 0 else None


def anchos(fmt: dict, cols: int) -> list[float]:
    a = fmt.get("anchos") or []
    if len(a) == cols and all(isinstance(x, (int, float)) and x > 0 for x in a):
        tot = sum(a)
        return [x / tot for x in a]
    return [1 / cols] * cols


def a_texto_sigo(descripcion: str) -> str:
    """SIGO guarda la tabla como filas con tabulador: la descripción ya está así."""
    return descripcion
