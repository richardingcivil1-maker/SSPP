"""Punto de entrada: python -m sspp [archivo.json]"""

import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from .ventana import FiltroDeshacer, VentanaPrincipal, recientes, ruta_icono


def main():
    if "--autoprueba" in sys.argv:
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        app = QApplication(sys.argv)
        app.setApplicationName("SSPP")
        from .autoprueba import ejecutar
        res, texto = ejecutar()
        print(texto)
        sys.exit(0 if all(ok for ok, _ in res) else 1)
    if sys.platform == "win32":
        # Hace que Windows muestre el icono de SSPP en la barra de tareas
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("SSPP.Presupuesto")
    app = QApplication(sys.argv)
    app.setApplicationName("SSPP")
    app.setWindowIcon(QIcon(ruta_icono()))
    app.setStyle("Fusion")
    filtro = FiltroDeshacer(app)
    app.installEventFilter(filtro)
    ruta = sys.argv[1] if len(sys.argv) > 1 else None
    abrir_otro = False
    from . import estilo
    # ¿La vez anterior SSPP se cerró sin guardar? (Plan 03, punto 1)
    recuperar = None
    try:
        from . import respaldo
        huerfanos = respaldo.huerfanos()
    except Exception:  # noqa: BLE001
        huerfanos = []
    if huerfanos:
        from .dialogos import DialogoRecuperar
        dlg = DialogoRecuperar(huerfanos, al_iniciar=True)
        dlg.setStyleSheet(estilo.QSS)
        dlg.setWindowIcon(QIcon(ruta_icono()))
        if dlg.exec() and dlg.elegido:
            recuperar = dlg.elegido
    if recuperar is not None:
        ventana = VentanaPrincipal(None)
        ventana.show()
        ventana.cargar_recuperado(recuperar)
        sys.exit(app.exec())
    if ruta is None and recientes():
        from .dialogos import DialogoInicio
        dlg = DialogoInicio(recientes())
        dlg.setStyleSheet(estilo.QSS)
        dlg.setWindowIcon(QIcon(ruta_icono()))
        if dlg.exec():
            if dlg.accion == "abrir":
                ruta = dlg.elegido
            abrir_otro = dlg.accion == "otro"
    ventana = VentanaPrincipal(ruta)
    ventana.show()
    if abrir_otro:
        ventana.abrir()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
