"""Documentos adjuntos del proyecto y expediente ZIP."""

from __future__ import annotations

import base64
import mimetypes
import os
import tempfile
import zipfile
from datetime import datetime

from . import gantt, modelo, pdf

LIMITE_AVISO_MB = 25


def agregar_archivo(datos: dict, carpeta_id: str, ruta: str) -> dict:
    d = modelo.asegurar_documentos(datos)
    nombre = os.path.basename(ruta)
    base, ext = os.path.splitext(nombre)
    existentes = {a["nombre"].lower() for a in d["archivos"] if a.get("carpetaId") == carpeta_id}
    k = 2
    while nombre.lower() in existentes:
        nombre = f"{base} ({k}){ext}"
        k += 1
    with open(ruta, "rb") as f:
        crudo = f.read()
    a = {"id": modelo.nuevo_id("doc"), "carpetaId": carpeta_id, "nombre": nombre,
         "ext": ext.lstrip(".").lower(), "mime": mimetypes.guess_type(nombre)[0] or "application/octet-stream",
         "size": len(crudo), "fecha": datetime.now().isoformat(timespec="seconds"),
         "subidoPor": "", "nota": "", "versiones": [], "cotas": [],
         "datos": base64.b64encode(crudo).decode("ascii")}
    d["archivos"].append(a)
    return a


def contenido(archivo: dict) -> bytes | None:
    if not archivo.get("datos"):
        return None
    return base64.b64decode(archivo["datos"])


def abrir_temporal(archivo: dict) -> str | None:
    crudo = contenido(archivo)
    if crudo is None:
        return None
    carpeta = tempfile.mkdtemp(prefix="sspp_")
    ruta = os.path.join(carpeta, archivo["nombre"])
    with open(ruta, "wb") as f:
        f.write(crudo)
    return ruta


def _seguro(nombre: str) -> str:
    return "".join(c if c not in '<>:"/\\|?*' else "_" for c in nombre).strip() or "archivo"


def crear_zip(datos: dict, ruta_zip: str, incluir_gantt: bool = True) -> list[str]:
    """Expediente: Presupuesto, EETT y Carta Gantt en PDF + documentos adjuntos por carpeta.
    Devuelve la lista de archivos sin contenido que no se pudieron incluir."""
    nombre = _seguro((datos["proyecto"].get("nombre") or "Proyecto")[:60])
    faltantes = []
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(ruta_zip, "w", zipfile.ZIP_DEFLATED) as z:
        generados = [("Presupuesto", pdf.generar_presupuesto), ("EETT", pdf.generar_eett)]
        if incluir_gantt and any(it.get("ganttSemanas") for it in datos["items"]):
            generados.append(("Carta Gantt", gantt.generar_pdf))
        for titulo, funcion in generados:
            r = os.path.join(tmp, f"{titulo} - {nombre}.pdf")
            funcion(datos, r)
            z.write(r, f"{titulo} - {nombre}.pdf")
        d = modelo.asegurar_documentos(datos)
        carpetas = {c["id"]: c for c in d["carpetas"]}
        for a in d["archivos"]:
            c = carpetas.get(a.get("carpetaId"), {"seccion": "final", "nombre": "Otros"})
            destino = "/".join(["Documentos", modelo.SECCIONES_DOC.get(c.get("seccion"), c.get("seccion", "")),
                                _seguro(c.get("nombre", "")), _seguro(a["nombre"])])
            crudo = contenido(a)
            if crudo is None:
                faltantes.append(a["nombre"])
                continue
            z.writestr(destino, crudo)
    return faltantes
