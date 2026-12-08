"""Seguridad del trabajo (Plan 03, puntos 1 y 2).

1) AUTOGUARDADO Y RECUPERACIÓN
   Mientras SSPP está abierto y hay cambios sin guardar, cada pocos minutos se
   escribe una copia del proyecto en la carpeta del usuario:
       %APPDATA%\\SSPP\\autoguardado\\
   Al cerrar SSPP normalmente (o al guardar) esa copia se borra. Si SSPP se
   cierra de golpe (corte de luz, Windows se reinicia, el programa se cae), la
   copia queda ahí y al volver a abrir SSPP se ofrece recuperarla.
   El autoguardado NUNCA toca el archivo .json del proyecto.

2) RESPALDOS .bak
   Cada vez que se guarda encima de un proyecto que ya existe, SSPP primero
   copia la versión anterior a una carpeta "respaldos_SSPP" junto al proyecto:
       respaldos_SSPP\\<nombre>.<fecha_hora>.json.bak
   Se conservan los últimos N (10 por defecto); los más antiguos se borran solos.
   Un .bak es un .json normal: se puede abrir con Archivo → Restaurar respaldo.

Este módulo no usa Qt, para poder probarlo solo.
"""

from __future__ import annotations

import glob
import json
import os
import shutil
import sys
import time
from datetime import datetime

CARPETA_BAK = "respaldos_SSPP"
RESPALDOS_POR_DEFECTO = 10
MINUTOS_POR_DEFECTO = 3


# ===========================================================================
# Carpetas
# ===========================================================================
def carpeta_usuario() -> str:
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    ruta = os.path.join(base, "SSPP")
    os.makedirs(ruta, exist_ok=True)
    return ruta


def carpeta_autoguardado(base: str | None = None) -> str:
    ruta = os.path.join(base or carpeta_usuario(), "autoguardado")
    os.makedirs(ruta, exist_ok=True)
    return ruta


# ===========================================================================
# Escritura segura
# ===========================================================================
def escribir_json_seguro(datos: dict, ruta: str) -> None:
    """Escribe primero en un archivo temporal y después lo pone en lugar del
    original. Si se corta la luz a mitad de camino, el archivo anterior queda
    intacto (en vez de quedar un .json cortado por la mitad)."""
    ruta = str(ruta)
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)
        f.flush()
        try:
            os.fsync(f.fileno())
        except OSError:
            pass
    for intento in range(5):
        try:
            os.replace(tmp, ruta)
            return
        except PermissionError:
            # OneDrive o el antivirus pueden tener el archivo tomado un instante
            time.sleep(0.2 * (intento + 1))
    # Último recurso: escribir directo
    shutil.copyfile(tmp, ruta)
    try:
        os.remove(tmp)
    except OSError:
        pass


# ===========================================================================
# 1) Autoguardado
# ===========================================================================
def _proceso_vivo(pid: int) -> bool:
    if not pid:
        return False
    if sys.platform == "win32":
        import ctypes
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not h:
            return False
        try:
            codigo = ctypes.c_ulong()
            if not k32.GetExitCodeProcess(h, ctypes.byref(codigo)):
                return False
            return codigo.value == STILL_ACTIVE
        finally:
            k32.CloseHandle(h)
    try:
        os.kill(int(pid), 0)        # en Linux/Mac la señal 0 solo pregunta si existe
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


class Autoguardado:
    """Una sesión de autoguardado por ventana de SSPP."""

    def __init__(self, base: str | None = None):
        self.carpeta = carpeta_autoguardado(base)
        self.ruta = os.path.join(self.carpeta, f"autoguardado_{os.getpid()}_{int(time.time())}.json")

    def guardar(self, datos: dict, ruta_proyecto: str | None) -> str:
        p = datos.get("proyecto", {})
        envoltura = {
            "_autoguardadoSSPP": {
                "pid": os.getpid(),
                "fecha": datetime.now().isoformat(timespec="seconds"),
                "rutaProyecto": os.path.abspath(ruta_proyecto) if ruta_proyecto else None,
                "nombre": p.get("nombre") or "",
                "partidas": len(datos.get("items") or []),
            },
            "datos": datos,
        }
        escribir_json_seguro(envoltura, self.ruta)
        return self.ruta

    def borrar(self) -> None:
        borrar(self.ruta)


def borrar(ruta: str) -> None:
    for r in (ruta, ruta + ".tmp"):
        try:
            os.remove(r)
        except OSError:
            pass


def leer_info(ruta: str) -> dict | None:
    """Datos del autoguardado (sin cargar el proyecto completo en la pantalla)."""
    try:
        with open(ruta, "r", encoding="utf-8") as f:
            env = json.load(f)
        info = dict(env["_autoguardadoSSPP"])
        if not isinstance(env.get("datos"), dict):
            return None
    except (OSError, ValueError, KeyError, TypeError):
        return None
    info["archivo"] = ruta
    info["bytes"] = os.path.getsize(ruta)
    return info


def cargar(ruta: str) -> dict:
    with open(ruta, "r", encoding="utf-8") as f:
        return json.load(f)["datos"]


def huerfanos(base: str | None = None, excluir=()) -> list[dict]:
    """Autoguardados que quedaron de una sesión de SSPP que ya no está abierta
    (o sea, que se cerró sin alcanzar a guardar). El más nuevo primero."""
    lista = []
    for ruta in glob.glob(os.path.join(carpeta_autoguardado(base), "autoguardado_*.json")):
        info = leer_info(ruta)
        if info is None or os.path.abspath(ruta) in {os.path.abspath(x) for x in excluir if x}:
            continue
        pid = int(info.get("pid") or 0)
        if pid != os.getpid() and _proceso_vivo(pid):
            continue          # otra ventana de SSPP que sigue abierta
        lista.append(info)
    lista.sort(key=lambda i: i.get("fecha") or "", reverse=True)
    return lista


# ===========================================================================
# 2) Respaldos .bak
# ===========================================================================
def carpeta_respaldos(ruta_proyecto: str) -> str:
    return os.path.join(os.path.dirname(os.path.abspath(ruta_proyecto)), CARPETA_BAK)


def _base(ruta_proyecto: str) -> str:
    nombre = os.path.basename(ruta_proyecto)
    return nombre[:-5] if nombre.lower().endswith(".json") else nombre


def respaldos(ruta_proyecto: str) -> list[dict]:
    """Respaldos .bak de un proyecto, el más nuevo primero."""
    carpeta = carpeta_respaldos(ruta_proyecto)
    base = _base(ruta_proyecto)
    lista = []
    for r in glob.glob(os.path.join(glob.escape(carpeta), glob.escape(base) + ".*.json.bak")):
        sello = os.path.basename(r)[len(base) + 1:-len(".json.bak")]
        try:
            fecha = datetime.strptime(sello, "%Y-%m-%d_%H%M%S")
        except ValueError:
            continue
        lista.append({"ruta": r, "fecha": fecha, "bytes": os.path.getsize(r)})
    lista.sort(key=lambda x: x["fecha"], reverse=True)
    return lista


def crear_respaldo(ruta_proyecto: str, conservar: int = RESPALDOS_POR_DEFECTO) -> str | None:
    """Copia el archivo actual (antes de guardar encima) a respaldos_SSPP.
    Devuelve la ruta del .bak, o None si no había nada que respaldar."""
    if conservar <= 0 or not os.path.isfile(ruta_proyecto):
        return None
    carpeta = carpeta_respaldos(ruta_proyecto)
    os.makedirs(carpeta, exist_ok=True)
    # La fecha del respaldo es la fecha en que se guardó esa versión
    sello = datetime.fromtimestamp(os.path.getmtime(ruta_proyecto)).strftime("%Y-%m-%d_%H%M%S")
    destino = os.path.join(carpeta, f"{_base(ruta_proyecto)}.{sello}.json.bak")
    previos = respaldos(ruta_proyecto)
    if os.path.exists(destino) or (previos and _iguales(previos[0]["ruta"], ruta_proyecto)):
        destino = None            # esa misma versión ya estaba respaldada
    else:
        shutil.copy2(ruta_proyecto, destino)
    limpiar(ruta_proyecto, conservar)
    return destino


def limpiar(ruta_proyecto: str, conservar: int) -> None:
    for x in respaldos(ruta_proyecto)[max(conservar, 1):]:
        try:
            os.remove(x["ruta"])
        except OSError:
            pass


def _iguales(a: str, b: str) -> bool:
    try:
        if os.path.getsize(a) != os.path.getsize(b):
            return False
        with open(a, "rb") as fa, open(b, "rb") as fb:
            return fa.read() == fb.read()
    except OSError:
        return False


def resumen(ruta: str) -> str:
    """Texto corto para mostrar un respaldo o autoguardado en una lista."""
    try:
        with open(ruta, "r", encoding="utf-8") as f:
            d = json.load(f)
        if "_autoguardadoSSPP" in d:
            d = d["datos"]
        from . import modelo
        n = len(d.get("items") or [])
        total = modelo.totales(modelo.normalizar(d))["total"]
        return f"{n} partidas · total {modelo.fmt_dinero(total)}"
    except Exception:  # noqa: BLE001
        return "no se pudo leer"


def fmt_bytes(n: int) -> str:
    if n < 1024 * 1024:
        return f"{max(1, round(n / 1024))} KB"
    return f"{n / 1024 / 1024:.1f} MB".replace(".", ",")
