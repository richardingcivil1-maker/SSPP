"""Revisión del proyecto antes de exportar (Plan 02, punto 2.4)."""

from __future__ import annotations

import re
from collections import Counter

from . import modelo, numeracion

ERROR, AVISO = "error", "aviso"


def _clave_unidad(u: str) -> str:
    return re.sub(r"[\s\.]", "", modelo.unidad_normal(u)).upper()


def revisar(datos: dict) -> list[dict]:
    """Devuelve una lista de avisos: {nivel, mensaje, item_id (o None)}."""
    avisos: list[dict] = []
    items = datos["items"]
    p = datos["proyecto"]

    def agregar(nivel, mensaje, it=None):
        avisos.append({"nivel": nivel, "mensaje": mensaje, "item_id": it.get("id") if it else None})

    # Códigos repetidos
    cuenta = Counter(str(i.get("codigo") or "").strip() for i in items if str(i.get("codigo") or "").strip())
    for cod, n in cuenta.items():
        if n > 1:
            it = next(i for i in items if str(i.get("codigo") or "").strip() == cod)
            agregar(ERROR, f"El código {cod} está repetido {n} veces.", it)

    # Unidades escritas de forma distinta (M2 / m2 / M² / m 2)
    variantes: dict[str, set] = {}
    for it in items:
        u = str(it.get("unidad") or "").strip()
        if u:
            variantes.setdefault(_clave_unidad(u), set()).add(u)
    for clave, formas in variantes.items():
        if len(formas) > 1:
            agregar(AVISO, f"La unidad {clave} está escrita de {len(formas)} formas: " + ", ".join(sorted(formas))
                    + ". Conviene escribirla siempre igual.")

    for idx, it in enumerate(items):
        cod = str(it.get("codigo") or "").strip()
        nombre = it.get("nombre") or ""
        etiqueta = f"{cod} {nombre}".strip() or "(fila sin código ni nombre)"
        if not cod and not nombre:
            agregar(AVISO, "Hay una fila vacía (sin código ni designación).", it)
            continue
        if not nombre:
            agregar(AVISO, f"{cod}: no tiene designación.", it)
        if not modelo.es_codigo_numerico(cod):
            continue
        tiene_cant = isinstance(it.get("cantidad"), (int, float))
        tiene_pu = isinstance(it.get("valorUnitario"), (int, float))
        hijos = numeracion.fin_bloque(items, idx) - idx > 1
        if tiene_cant != tiene_pu:
            falta = "precio unitario" if tiene_cant else "cantidad"
            agregar(ERROR, f"{etiqueta}: tiene {'cantidad' if tiene_cant else 'precio'} pero le falta {falta} "
                           "(así se trata como título y no suma al presupuesto).", it)
        elif tiene_cant and tiene_pu:
            if it["cantidad"] == 0 or it["valorUnitario"] == 0:
                agregar(AVISO, f"{etiqueta}: cantidad o precio en 0.", it)
            if not str(it.get("unidad") or "").strip():
                agregar(AVISO, f"{etiqueta}: no tiene unidad.", it)
            if not str(it.get("descripcion") or "").strip():
                agregar(AVISO, f"{etiqueta}: no tiene especificación técnica.", it)
        elif not hijos:
            agregar(AVISO, f"{etiqueta}: no tiene cantidad ni precio ni subpartidas (¿título vacío o partida "
                           "sin completar?).", it)

    # Monto disponible
    monto = p.get("montoDisponible")
    total = modelo.totales(datos)["total"]
    if monto and total > monto:
        agregar(ERROR, f"El total del presupuesto ({modelo.fmt_dinero(total)}) supera el monto disponible "
                       f"({modelo.fmt_dinero(monto)}) en {modelo.fmt_dinero(total - monto)}.")

    # Datos de portada
    portada = datos.get(modelo.CLAVE_SSPP, {}).get("portada", {})
    if portada.get("eett") or portada.get("presupuesto"):
        faltan = [e for e, k in (("nombre del proyecto", "nombre"), ("mandante", "mandante"),
                                 ("región", "region"), ("provincia", "provincia"), ("comuna", "comuna"),
                                 ("proyectista", "profesional"), ("versión", "version")) if not p.get(k)]
        if faltan:
            agregar(AVISO, "Portada incompleta: falta " + ", ".join(faltan) + " (Datos y logos).")
    if not p.get("nombre"):
        agregar(ERROR, "El proyecto no tiene nombre (Datos y logos).")

    # Observaciones de la entidad (GORE/FNDR/MDSF) sin responder en la última ronda
    rondas = (datos.get(modelo.CLAVE_SSPP, {}).get("observaciones") or {}).get("rondas") or []
    if rondas:
        ult = rondas[-1]
        pend = sum(1 for o in ult.get("observaciones", []) if o.get("estado") != "respondida")
        if pend:
            agregar(AVISO, f"Observaciones: quedan {pend} sin responder en «{ult.get('nombre', '')}».")

    orden = {ERROR: 0, AVISO: 1}
    avisos.sort(key=lambda a: orden[a["nivel"]])
    return avisos
