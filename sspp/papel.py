"""Tamaños de hoja disponibles (medidas en milímetros, vertical)."""

PAPELES = {
    "carta":  {"nombre": "Carta (21,6 × 27,9 cm)",           "ancho": 215.9, "alto": 279.4},
    "oficio": {"nombre": "Oficio Chile (21,6 × 33,0 cm)",    "ancho": 215.9, "alto": 330.2},
    "legal":  {"nombre": "Legal / Oficio EE.UU. (21,6 × 35,6 cm)", "ancho": 215.9, "alto": 355.6},
    "a4":     {"nombre": "A4 (21,0 × 29,7 cm)",              "ancho": 210.0, "alto": 297.0},
    "a3":     {"nombre": "A3 (29,7 × 42,0 cm)",              "ancho": 297.0, "alto": 420.0},
    "doble_carta": {"nombre": "Doble carta (27,9 × 43,2 cm)", "ancho": 279.4, "alto": 431.8},
    "personalizado": {"nombre": "Personalizado…",            "ancho": None,  "alto": None},
}


def medidas_mm(conf: dict) -> tuple[float, float]:
    """Devuelve (ancho, alto) en mm según la configuración de un documento,
    ya girado si la orientación es horizontal."""
    clave = conf.get("papel", "oficio")
    if clave == "personalizado":
        ancho = float(conf.get("anchoMm") or 216)
        alto = float(conf.get("altoMm") or 330)
    else:
        p = PAPELES.get(clave, PAPELES["oficio"])
        ancho, alto = p["ancho"], p["alto"]
    if conf.get("orientacion") == "horizontal":
        ancho, alto = max(ancho, alto), min(ancho, alto)
    else:
        ancho, alto = min(ancho, alto), max(ancho, alto)
    return ancho, alto


def descripcion(conf: dict) -> str:
    ancho, alto = medidas_mm(conf)
    clave = conf.get("papel", "oficio")
    nombre = "Personalizado" if clave == "personalizado" else PAPELES.get(clave, PAPELES["oficio"])["nombre"].split(" (")[0]
    return f"{nombre} {conf.get('orientacion', 'vertical')} — {ancho:.0f} × {alto:.0f} mm"
