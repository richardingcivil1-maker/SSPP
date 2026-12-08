"""Vista previa del documento final, con clic para editar (Plan 02, punto 2.3).

Muestra el PDF real (el mismo que se exportaría), hoja por hoja. Al armar el PDF,
SSPP anota en qué hoja y a qué altura quedó cada partida; al hacer clic en la vista
previa se busca la partida que está en ese lugar (o la más cercana hacia arriba) y se
salta a "Partidas y EETT" con esa partida seleccionada.
"""

from __future__ import annotations

import json
import os
import tempfile

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCursor, QImage, QPixmap
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from . import gantt, modelo, pdf

TITULOS = {"presupuesto": "Presupuesto", "eett": "Especificaciones técnicas", "gantt": "Carta Gantt",
           "itemizado": "Itemizado", "observaciones": "Minuta de respuesta a observaciones"}


def _pdfium():
    try:
        import pypdfium2 as pdfium
        return pdfium
    except ImportError as e:  # pragma: no cover
        raise RuntimeError("Falta la librería 'pypdfium2'. Cierra SSPP y ábrelo con ejecutar.bat "
                           "para que se instale.") from e


def buscar_partida(registro: dict, n_pagina: int, y_pdf: float, tolerancia: float = 3):
    """En orden de lectura (hoja, de arriba hacia abajo), la última partida que empieza
    antes del punto pinchado."""
    clic = (n_pagina, -(y_pdf - tolerancia))
    mejor, mejor_clave = None, None
    for item_id, r in registro.items():
        clave = (r["pagina"], -r["y1"])
        if clave <= clic and (mejor_clave is None or clave > mejor_clave):
            mejor, mejor_clave = item_id, clave
    return mejor


class HojaClic(QLabel):
    def __init__(self, vista, n_pagina):
        super().__init__()
        self.vista = vista
        self.n = n_pagina
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setStyleSheet("background:white; border:1px solid #C9D2DC;")

    def mouseReleaseEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            p = ev.position()
            self.vista.clic(self.n, p.x(), p.y())


class VistaPrevia(QDialog):
    def __init__(self, ventana, doc: str):
        super().__init__(ventana)
        self.v = ventana
        self.doc = doc
        self.setWindowTitle(f"Vista previa — {TITULOS[doc]}")
        self.resize(900, 900)
        self.setModal(False)
        self.zoom = 1.25
        self.registro: dict = {}
        self.tamanos: list = []
        self._huella = None
        self._ruta = os.path.join(tempfile.mkdtemp(prefix="sspp_vista_"), "vista.pdf")

        lay = QVBoxLayout(self)
        barra = QHBoxLayout()
        self.lbl = QLabel("")
        self.lbl.setObjectName("ayuda")
        barra.addWidget(self.lbl, 1)
        for texto, f in (("−", lambda: self._zoom(1 / 1.2)), ("+", lambda: self._zoom(1.2)),
                         ("Actualizar", self.actualizar)):
            b = QPushButton(texto)
            b.clicked.connect(f)
            barra.addWidget(b)
        lay.addLayout(barra)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setStyleSheet("QScrollArea{background:#8A949E;}")
        lay.addWidget(self.area, 1)
        ayuda = QLabel("Haz clic sobre una observación para ir a responderla. La vista se actualiza sola al volver "
                       "a esta ventana." if doc == "observaciones" else
                       "Haz clic sobre una partida para ir a editarla. La vista se actualiza sola al volver a "
                       "esta ventana.")
        ayuda.setObjectName("ayuda")
        lay.addWidget(ayuda)

    # ------------------------------------------------------------------ generar
    def _huella_datos(self):
        return hash(json.dumps(self.v.datos, sort_keys=True, ensure_ascii=False, default=str))

    def actualizar(self):
        pdfium = _pdfium()
        self.registro = {}
        funciones = {"presupuesto": pdf.generar_presupuesto, "eett": pdf.generar_eett,
                     "gantt": gantt.generar_pdf, "itemizado": pdf.generar_itemizado,
                     "observaciones": self._pdf_observaciones}
        try:
            funciones[self.doc](self.v.datos, self._ruta, self.registro)
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo armar la vista previa", str(e))
            return
        self._huella = self._huella_datos()
        documento = pdfium.PdfDocument(self._ruta)
        cont = QWidget()
        cont.setStyleSheet("background:#8A949E;")
        col = QVBoxLayout(cont)
        col.setAlignment(Qt.AlignHCenter)
        col.setSpacing(14)
        self.tamanos = []
        for i in range(len(documento)):
            pagina = documento[i]
            ancho, alto = pagina.get_size()
            self.tamanos.append((ancho, alto))
            img = pagina.render(scale=self.zoom).to_pil().convert("RGB")
            q = QImage(img.tobytes("raw", "RGB"), img.width, img.height, 3 * img.width, QImage.Format_RGB888).copy()
            hoja = HojaClic(self, i + 1)
            hoja.setPixmap(QPixmap.fromImage(q))
            hoja.setFixedSize(img.width + 2, img.height + 2)
            col.addWidget(hoja, 0, Qt.AlignHCenter)
        documento.close()
        posicion = self.area.verticalScrollBar().value()
        self.area.setWidget(cont)
        QTimer.singleShot(0, lambda: self.area.verticalScrollBar().setValue(posicion))
        if self.doc == "observaciones":
            hoja = "Carta (21,6 × 27,9 cm)"
        else:
            conf = self.v.datos[modelo.CLAVE_SSPP]["documentos"]["presupuesto" if self.doc == "itemizado" else self.doc]
            from .papel import descripcion
            hoja = descripcion(conf)
        self.lbl.setText(f"{len(self.tamanos)} hoja(s) · {hoja} · zoom {round(self.zoom * 100)}%")

    def _pdf_observaciones(self, datos, ruta, registro):
        from . import observaciones as ob
        pag = self.v.pag_obs
        ronda = pag._ronda()
        if ronda is None:
            raise RuntimeError("No hay una ronda de observaciones elegida.")
        ob.exportar_pdf(datos, ronda, ruta, registro=registro, **pag.opciones_export)

    def _zoom(self, f):
        self.zoom = max(0.5, min(3.0, self.zoom * f))
        self.actualizar()

    def event(self, ev):
        from PySide6.QtCore import QEvent
        if ev.type() == QEvent.WindowActivate and self._huella is not None and self._huella != self._huella_datos():
            QTimer.singleShot(50, self.actualizar)
        return super().event(ev)

    # ------------------------------------------------------------------ clic
    def partida_en(self, n_pagina, x_px, y_px):
        """Partida en la posición pinchada: la que está ahí o la más cercana hacia arriba
        (así, al pinchar el texto de una especificación se elige su partida)."""
        if not self.tamanos:
            return None
        _, alto = self.tamanos[n_pagina - 1]
        y_pdf = alto - (y_px - 1) / self.zoom
        return buscar_partida(self.registro, n_pagina, y_pdf)

    def clic(self, n_pagina, x_px, y_px):
        item_id = self.partida_en(n_pagina, x_px, y_px)
        if self.doc == "observaciones":
            if item_id and self.v.pag_obs.ir_a_observacion(item_id):
                self.v.raise_()
                self.v.activateWindow()
            return
        if item_id and self.v.ir_a_partida(item_id):
            self.v.raise_()
            self.v.activateWindow()
