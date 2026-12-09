"""SSPP — Sistema de Presupuesto y Especificaciones Técnicas."""

__version__ = "1.6.2"


def carpeta_programa():
    """Carpeta desde donde se está ejecutando SSPP (para saber qué copia está abierta)."""
    import os
    import sys
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
