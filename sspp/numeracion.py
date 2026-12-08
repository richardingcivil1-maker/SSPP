"""Numeración automática de partidas (mismas reglas que SIGO).

- Los códigos numéricos (1, 1.1, 1.1.1…) se recalculan según el orden de la
  lista y el nivel de cada partida (cantidad de números del código).
- El primer capítulo conserva su número inicial (un presupuesto puede partir
  en 6); los subniveles parten siempre en 1.
- Los códigos con letra (A, A.1…) y los vacíos no se tocan.
- Las predecesoras de la Carta Gantt (que se guardan por código) se
  actualizan para seguir apuntando a la misma partida.
"""

from __future__ import annotations

import re

_RE_NUM = re.compile(r"^\d+(\.\d+)*$")


def partes(codigo) -> list[int] | None:
    c = str(codigo or "").strip()
    if not _RE_NUM.match(c):
        return None
    return [int(x) for x in c.split(".")]


def profundidad(it: dict) -> int | None:
    p = partes(it.get("codigo"))
    return len(p) if p else None


def es_titulo(it: dict) -> bool:
    return not (isinstance(it.get("cantidad"), (int, float))
                and isinstance(it.get("valorUnitario"), (int, float)))


def fin_bloque(items: list[dict], idx: int) -> int:
    """Índice (exclusivo) donde termina la partida idx junto con sus subpartidas."""
    base = partes(items[idx].get("codigo"))
    j = idx + 1
    if not base:
        return j
    pref = ".".join(map(str, base)) + "."
    while j < len(items):
        c = str(items[j].get("codigo") or "").strip()
        if partes(c) and c.startswith(pref):
            j += 1
        else:
            break
    return j


def remapear_predecesoras(items: list[dict], mapa: dict) -> None:
    if not mapa:
        return
    for it in items:
        pred = it.get("ganttPred")
        if not pred:
            continue
        nuevas = []
        cambio = False
        for raw in str(pred).split(","):
            t = raw.strip()
            if t in mapa:
                nuevas.append(raw.replace(t, mapa[t]))
                cambio = True
            else:
                nuevas.append(raw)
        if cambio:
            it["ganttPred"] = ",".join(nuevas)


def renumerar_todo(items: list[dict]) -> int:
    """Renumera todo el proyecto según el orden de la lista. Devuelve cuántos códigos cambiaron."""
    cnt: list[int] = []
    mapa: dict[str, str] = {}
    # El primer capítulo parte en el menor número existente (permite partir en 6
    # y también mover capítulos sin perder ese inicio)
    primeros = [partes(i.get("codigo"))[0] for i in items if partes(i.get("codigo"))]
    inicio = min(primeros) if primeros else 1
    for it in items:
        pt = partes(it.get("codigo"))
        if not pt:
            continue
        d = len(pt)
        while len(cnt) < d - 1:                 # niveles intermedios que faltan
            cnt.append(inicio if not cnt else 1)
        if len(cnt) >= d:
            cnt = cnt[:d]
            cnt[d - 1] += 1
        else:
            cnt.append(inicio if d == 1 else 1)
        nuevo = ".".join(map(str, cnt))
        viejo = ".".join(map(str, pt))
        if nuevo != str(it.get("codigo")).strip():
            mapa.setdefault(viejo, nuevo)
            it["codigo"] = nuevo
    remapear_predecesoras(items, mapa)
    return len(mapa)


def codigo_tentativo(items: list[dict], pos: int, titulo: bool) -> str:
    """Código provisorio para una fila nueva que se insertará en `pos`.
    Solo importa su nivel: luego renumerar_todo pone el número correcto.

    - Partida bajo un título → queda dentro del título (un nivel más).
    - Partida bajo otra partida → mismo nivel.
    - Título bajo un título → mismo nivel. Título bajo una partida → un nivel menos.
    """
    arriba = None
    for k in range(pos - 1, -1, -1):
        if partes(items[k].get("codigo")):
            arriba = items[k]
            break
    if arriba is None:
        return "1"
    pa = partes(arriba["codigo"])
    d = len(pa)
    if titulo:
        nivel = d if es_titulo(arriba) else max(1, d - 1)
    else:
        nivel = d + 1 if es_titulo(arriba) else d
    base = (pa[:nivel] + [1] * nivel)[:nivel]
    return ".".join(map(str, base))


def codigo_con_letra(items: list[dict], arriba: dict, nuevo_es_titulo: bool) -> str:
    """Código para una fila nueva debajo de una partida con letra (A, A.1…), que no se
    renumera sola: bajo el título "A" → siguiente "A.n" libre; bajo "A.1" → siguiente "A.n"."""
    c = str(arriba.get("codigo") or "").strip()
    if not c:
        return ""
    trozos = c.split(".")
    if es_titulo(arriba) and not nuevo_es_titulo:
        pref = c
    elif len(trozos) > 1:
        pref = ".".join(trozos[:-1])
    else:
        return ""                                   # título bajo título con letra: lo escribe el usuario
    usados = {str(x.get("codigo") or "").strip() for x in items}
    n = 1
    while f"{pref}.{n}" in usados:
        n += 1
    return f"{pref}.{n}"


def mover_bloque(items: list[dict], idx: int, paso: int) -> int | None:
    """Mueve la partida idx (con sus subpartidas) una posición entre sus hermanas.
    Devuelve el nuevo índice de la partida, o None si no se puede mover."""
    d = profundidad(items[idx])
    if d is None:                                   # código con letra o vacío: fila simple
        n = idx + paso
        if not 0 <= n < len(items):
            return None
        items[idx], items[n] = items[n], items[idx]
        return n
    fin = fin_bloque(items, idx)
    bloque = items[idx:fin]
    if paso < 0:
        k = idx - 1
        while k >= 0 and (profundidad(items[k]) is None or profundidad(items[k]) > d):
            k -= 1
        if k < 0 or profundidad(items[k]) != d:
            return None                             # arriba está su capítulo: no sube más
        items[k:fin] = bloque + items[k:idx]
        return k
    if fin >= len(items) or profundidad(items[fin]) != d:
        return None
    fin2 = fin_bloque(items, fin)
    otro = items[fin:fin2]
    items[idx:fin2] = otro + bloque
    return idx + len(otro)


def lugar_para_titulo(items: list[dict], sel: int) -> tuple[int, str]:
    """Dónde va un título nuevo pedido con la fila `sel` seleccionada, y su código provisorio.
    Siempre queda DESPUÉS del capítulo completo, para no quitarle partidas a ese capítulo:
    - sobre un título → título del mismo nivel, después de todo su bloque;
    - sobre una partida → título del nivel de su capítulo, después de ese capítulo."""
    d = profundidad(items[sel])
    if d is None:
        return sel + 1, ""
    if es_titulo(items[sel]):
        return fin_bloque(items, sel), ".".join(["1"] * d)
    if d == 1:
        return sel + 1, "1"
    for k in range(sel - 1, -1, -1):
        dk = profundidad(items[k])
        if dk is not None and dk == d - 1:
            return fin_bloque(items, k), ".".join(["1"] * (d - 1))
    return sel + 1, ".".join(["1"] * (d - 1))
