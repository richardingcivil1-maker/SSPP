"""Base de datos de partidas: partidas guardadas para reutilizar entre proyectos
(designación, unidad, precio unitario y especificación técnica).

Se guarda en un archivo del usuario de Windows:
    %APPDATA%\\SSPP\\biblioteca_partidas.json
y se puede exportar / importar para compartirla con los compañeros.
"""

from __future__ import annotations

import copy
import json
import os
from datetime import date

from . import modelo


def carpeta_usuario() -> str:
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    ruta = os.path.join(base, "SSPP")
    os.makedirs(ruta, exist_ok=True)
    return ruta


def ruta_biblioteca() -> str:
    return os.path.join(carpeta_usuario(), "biblioteca_partidas.json")


def cargar(ruta: str | None = None) -> list[dict]:
    ruta = ruta or ruta_biblioteca()
    if not os.path.exists(ruta):
        return []
    try:
        with open(ruta, "r", encoding="utf-8") as f:
            datos = json.load(f)
    except (OSError, ValueError):
        return []
    lista = datos.get("partidas", datos) if isinstance(datos, dict) else datos
    return [p for p in lista if isinstance(p, dict) and p.get("nombre")]


def guardar(lista: list[dict], ruta: str | None = None) -> None:
    ruta = ruta or ruta_biblioteca()
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump({"version": 1, "partidas": lista}, f, ensure_ascii=False, indent=2)


def desde_item(it: dict, categoria: str = "") -> dict:
    return {"id": modelo.nuevo_id("bib"), "nombre": it.get("nombre", ""), "unidad": it.get("unidad", ""),
            "valorUnitario": it.get("valorUnitario"), "descripcion": it.get("descripcion", ""),
            "categoria": categoria, "fecha": date.today().isoformat()}


def a_item(entrada: dict) -> dict:
    it = modelo.item_en_blanco(nombre=entrada.get("nombre", ""))
    it["unidad"] = modelo.unidad_normal(entrada.get("unidad"))
    it["descripcion"] = entrada.get("descripcion", "")
    it["cantidad"] = 0
    it["valorUnitario"] = entrada.get("valorUnitario") if entrada.get("valorUnitario") is not None else 0
    return it


def agregar(lista: list[dict], nueva: dict) -> list[dict]:
    """Agrega o reemplaza (misma designación y unidad) y devuelve la lista nueva."""
    clave = (nueva["nombre"].strip().upper(), (nueva.get("unidad") or "").upper())
    salida = [p for p in lista if (p["nombre"].strip().upper(), (p.get("unidad") or "").upper()) != clave]
    salida.append(copy.deepcopy(nueva))
    salida.sort(key=lambda p: (p.get("categoria") or "", p["nombre"].upper()))
    return salida


def importar(ruta_origen: str, lista: list[dict]) -> tuple[list[dict], int]:
    nuevas = cargar(ruta_origen)
    for p in nuevas:
        lista = agregar(lista, p)
    return lista, len(nuevas)
