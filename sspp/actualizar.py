"""Actualización de SSPP desde GitHub (Plan 03, punto 3).

SSPP vive en una copia del repositorio (por ejemplo C:\\SSPP-git). Al abrir, el
programa revisa en segundo plano si hay una versión nueva en GitHub y, si la hay,
pregunta antes de instalarla. Nunca actualiza sin permiso.

Funciones sin interfaz, para poder probarlas:
- buscar(carpeta)          -> dict con la versión nueva, o None si no hay
- actualizar(carpeta)      -> (ok, mensaje, commit_anterior)
- volver_a(carpeta, commit)-> (ok, mensaje)
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys

from . import carpeta_programa

RAMA = "main"
REMOTO = "origin"


def _git(carpeta: str, *args: str, timeout: float = 20) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    # Que git nunca abra ventanas pidiendo usuario o clave: si falla, falla callado.
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GCM_INTERACTIVE"] = "never"
    extra = {}
    if sys.platform == "win32":
        extra["creationflags"] = 0x08000000  # CREATE_NO_WINDOW
    return subprocess.run(["git", "-C", carpeta, *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, env=env, **extra)


def disponible(carpeta: str | None = None) -> bool:
    """True si SSPP se está ejecutando desde una copia de GitHub y git está instalado."""
    carpeta = carpeta or carpeta_programa()
    return os.path.isdir(os.path.join(carpeta, ".git")) and shutil.which("git") is not None


def commit_actual(carpeta: str) -> str:
    r = _git(carpeta, "rev-parse", "HEAD")
    return r.stdout.strip() if r.returncode == 0 else ""


def _version_en(carpeta: str, ref: str) -> str:
    r = _git(carpeta, "show", f"{ref}:sspp/__init__.py")
    m = re.search(r'__version__\s*=\s*"([^"]+)"', r.stdout or "")
    return m.group(1) if m else ""


def buscar(carpeta: str | None = None, omitir: str = "") -> dict | None:
    """Pregunta a GitHub si hay algo nuevo. Devuelve None si no hay o si no hay internet.

    omitir: commit que el usuario rechazó al volver a la versión anterior; no se
    vuelve a ofrecer hasta que exista uno más nuevo.
    """
    carpeta = carpeta or carpeta_programa()
    if not disponible(carpeta):
        return None
    try:
        if _git(carpeta, "fetch", "--quiet", REMOTO, RAMA, timeout=25).returncode != 0:
            return None
        remoto = _git(carpeta, "rev-parse", f"{REMOTO}/{RAMA}").stdout.strip()
        if not remoto or remoto == omitir:
            return None
        r = _git(carpeta, "log", "--format=%s", f"HEAD..{REMOTO}/{RAMA}")
        cambios = [x.strip() for x in r.stdout.splitlines() if x.strip()]
        if not cambios:
            return None
        return {"commit": remoto,
                "version": _version_en(carpeta, f"{REMOTO}/{RAMA}"),
                "version_actual": _version_en(carpeta, "HEAD"),
                "cambios": cambios}
    except (OSError, subprocess.SubprocessError):
        return None


def actualizar(carpeta: str | None = None) -> tuple[bool, str, str]:
    """Avanza la copia local a la versión de GitHub ya descargada por buscar()."""
    carpeta = carpeta or carpeta_programa()
    previo = commit_actual(carpeta)
    try:
        r = _git(carpeta, "merge", "--ff-only", f"{REMOTO}/{RAMA}", timeout=60)
    except (OSError, subprocess.SubprocessError) as e:
        return False, str(e), previo
    if r.returncode != 0:
        msg = (r.stderr or r.stdout).strip()
        return False, ("No se pudo actualizar. Probablemente hay archivos modificados a mano "
                       "en la carpeta del programa.\n\n" + msg), previo
    return True, "", previo


def volver_a(carpeta: str | None, commit: str) -> tuple[bool, str]:
    """Deja el programa como estaba en ese commit (la versión anterior)."""
    carpeta = carpeta or carpeta_programa()
    if not commit:
        return False, "No hay una versión anterior registrada."
    try:
        r = _git(carpeta, "reset", "--hard", commit, timeout=60)
    except (OSError, subprocess.SubprocessError) as e:
        return False, str(e)
    if r.returncode != 0:
        return False, (r.stderr or r.stdout).strip()
    return True, ""


def version_de(carpeta: str, commit: str) -> str:
    return _version_en(carpeta, commit) if commit else ""


def reiniciar(ruta_proyecto: str | None = None) -> None:
    """Vuelve a abrir SSPP (con ejecutar.bat en Windows, que instala librerías nuevas si hacen falta)."""
    carpeta = carpeta_programa()
    args = [ruta_proyecto] if ruta_proyecto else []
    if sys.platform == "win32":
        bat = os.path.join(carpeta, "ejecutar.bat")
        # Espera 2 s a que esta ventana se cierre (para no chocar con librerías en uso) y
        # abre ejecutar.bat en una consola propia: si hay librerías nuevas, ahí se ve el avance.
        extra = " ".join(f'"{a}"' for a in args)
        orden = f'ping -n 3 127.0.0.1 >nul & call "{bat}" {extra}'
        subprocess.Popen(f'cmd /c "{orden}"', cwd=carpeta,
                         creationflags=0x00000010 | 0x00000200)  # consola nueva, grupo propio
    else:
        subprocess.Popen([sys.executable, "-m", "sspp", *args], cwd=carpeta,
                         start_new_session=True)
