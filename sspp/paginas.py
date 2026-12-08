"""Páginas de la ventana: Carta Gantt y Documentos."""

from __future__ import annotations

import os

from PySide6.QtCore import QDate, Qt, QUrl
from PySide6.QtGui import QBrush, QColor, QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QDateEdit, QFileDialog, QFrame, QHBoxLayout,
                               QHeaderView, QLabel, QMessageBox, QPushButton, QSpinBox, QTableWidget,
                               QTableWidgetItem, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from . import expediente, gantt, modelo, numeracion, papel

COLUMNAS_FIJAS = ["Ítem", "Designación", "Un.", "Inicio", "Duración", "Fin"]
C_INI, C_DUR, C_FIN = 3, 4, 5


# ===========================================================================
# CARTA GANTT
# ===========================================================================
class PaginaGantt(QWidget):
    def __init__(self, ventana):
        super().__init__()
        self.v = ventana
        self._filas: list[dict] = []
        self._cargando = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(12)

        barra = QHBoxLayout()
        barra.addWidget(QLabel("Inicio de obra:"))
        self.ed_inicio = QDateEdit()
        self.ed_inicio.setCalendarPopup(True)
        self.ed_inicio.setDisplayFormat("dd-MM-yyyy")
        self.ed_inicio.dateChanged.connect(self._leer_proyecto)
        barra.addWidget(self.ed_inicio)
        barra.addSpacing(12)
        barra.addWidget(QLabel("Semanas del proyecto:"))
        self.sp_semanas = QSpinBox()
        self.sp_semanas.setRange(1, 260)
        self.sp_semanas.valueChanged.connect(self._leer_proyecto)
        barra.addWidget(self.sp_semanas)
        barra.addSpacing(12)
        self.lbl_hoja = QLabel()
        self.lbl_hoja.setObjectName("ayuda")
        barra.addWidget(self.lbl_hoja)
        barra.addStretch()
        b_vp = QPushButton("Vista previa")
        b_vp.clicked.connect(lambda: self.v.vista_previa("gantt"))
        barra.addWidget(b_vp)
        b_xls = QPushButton("Exportar Excel…")
        b_xls.clicked.connect(lambda: self.v.exportar("gantt", "xlsx"))
        b_pdf = QPushButton("Exportar PDF (A3)…")
        b_pdf.setObjectName("primario")
        b_pdf.clicked.connect(lambda: self.v.exportar("gantt", "pdf"))
        barra.addWidget(b_xls)
        barra.addWidget(b_pdf)
        lay.addLayout(barra)

        tarjeta = QFrame()
        tarjeta.setObjectName("tarjeta")
        tv = QVBoxLayout(tarjeta)
        tv.setContentsMargins(0, 0, 0, 0)
        self.tabla = QTableWidget(0, 6)
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.verticalHeader().setDefaultSectionSize(28)
        self.tabla.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tabla.itemChanged.connect(self._editado)
        tv.addWidget(self.tabla)
        lay.addWidget(tarjeta, 1)
        ayuda = QLabel("Escribe la semana de INICIO y la DURACIÓN (en semanas) de cada partida; el FIN y la "
                       "barra se calculan solos. Los títulos no llevan barra. Cada mes son 4 semanas.")
        ayuda.setObjectName("ayuda")
        ayuda.setWordWrap(True)
        lay.addWidget(ayuda)

    def _leer_proyecto(self, *_):
        if self._cargando:
            return
        g = self.v.datos["proyecto"].setdefault("gantt", {})
        g["inicioObra"] = self.ed_inicio.date().toString("yyyy-MM-dd")
        g["totalSemanas"] = self.sp_semanas.value()
        self.v._marcar(agrupar=True)
        self.refrescar()

    def refrescar(self):
        datos = self.v.datos
        self._cargando = True
        g = datos["proyecto"].get("gantt", {})
        f = QDate.fromString(str(g.get("inicioObra") or ""), "yyyy-MM-dd")
        self.ed_inicio.setDate(f if f.isValid() else QDate.currentDate())
        self.sp_semanas.setValue(int(g.get("totalSemanas") or 20))
        self.lbl_hoja.setText("Hoja: " + papel.descripcion(datos[modelo.CLAVE_SSPP]["documentos"]["gantt"]))
        self._filas = gantt.filas_gantt(datos)
        n = gantt.total_semanas(datos)
        self.tabla.blockSignals(True)
        self.tabla.clear()
        self.tabla.setColumnCount(6 + n)
        self.tabla.setHorizontalHeaderLabels(COLUMNAS_FIJAS + [str(i + 1) for i in range(n)])
        hh = self.tabla.horizontalHeader()
        hh.setMinimumSectionSize(18)
        hh.setSectionResizeMode(QHeaderView.Fixed)
        for c, w in enumerate((60, 260, 44, 58, 66, 44)):
            self.tabla.setColumnWidth(c, w)
        for i in range(n):
            self.tabla.setColumnWidth(6 + i, 26)
            self.tabla.horizontalHeaderItem(6 + i).setToolTip(f"Mes {i // gantt.SEMANAS_POR_MES + 1}, semana {i + 1}")
        self.tabla.setRowCount(len(self._filas))
        for r, it in enumerate(self._filas):
            self._pintar(r, it, n)
        self.tabla.blockSignals(False)
        self._cargando = False

    def _pintar(self, r, it, n):
        titulo = numeracion.es_titulo(it)
        ini, dur = (None, None) if titulo else gantt.rango(it)
        fin = ini + dur - 1 if ini else None
        valores = [it.get("codigo", ""), it.get("nombre", ""), it.get("unidad", ""),
                   "" if ini is None else str(ini), "" if dur is None else str(dur),
                   "" if fin is None else str(fin)]
        gris = QBrush(QColor("#D9D9D9"))
        verde = QBrush(QColor(gantt.VERDE_BARRA))
        for c, v in enumerate(valores):
            celda = QTableWidgetItem(v)
            editable = c in (C_INI, C_DUR) and not titulo
            celda.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled | (Qt.ItemIsEditable if editable else Qt.NoItemFlags))
            if c >= 2:
                celda.setTextAlignment(Qt.AlignCenter)
            if titulo:
                f = celda.font()
                f.setBold(True)
                celda.setFont(f)
                if c < 2:
                    celda.setBackground(gris)
            elif editable:
                celda.setBackground(QBrush(QColor("#FFFBEA")))
            self.tabla.setItem(r, c, celda)
        for i in range(n):
            celda = QTableWidgetItem("")
            celda.setFlags(Qt.ItemIsEnabled)
            if ini and ini - 1 <= i <= fin - 1:
                celda.setBackground(verde)
            elif (i // gantt.SEMANAS_POR_MES) % 2:
                celda.setBackground(QBrush(QColor("#FAFBFC")))
            self.tabla.setItem(r, 6 + i, celda)

    def _editado(self, celda):
        if self._cargando:
            return
        r, c = celda.row(), celda.column()
        if c not in (C_INI, C_DUR) or r >= len(self._filas):
            return
        it = self._filas[r]
        ini = modelo.leer_numero(self.tabla.item(r, C_INI).text())
        dur = modelo.leer_numero(self.tabla.item(r, C_DUR).text())
        if c == C_INI and ini and not dur:
            dur = 1
        if ini and dur:
            gantt.fijar_rango(it, int(ini), int(dur))
        elif not ini and not dur:
            gantt.fijar_rango(it, None, None)
        else:
            return
        self.v._marcar()
        n = gantt.total_semanas(self.v.datos)
        if n != self.tabla.columnCount() - 6:
            self.refrescar()
        else:
            self.tabla.blockSignals(True)
            self._pintar(r, it, n)
            self.tabla.blockSignals(False)


# ===========================================================================
# DOCUMENTOS
# ===========================================================================
class PaginaDocumentos(QWidget):
    def __init__(self, ventana):
        super().__init__()
        self.v = ventana
        lay = QHBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(16)

        izq = QFrame()
        izq.setObjectName("tarjeta")
        izq.setFixedWidth(300)
        li = QVBoxLayout(izq)
        t = QLabel("Carpetas")
        t.setObjectName("etiquetaCampo")
        li.addWidget(t)
        self.arbol = QTreeWidget()
        self.arbol.setHeaderHidden(True)
        self.arbol.currentItemChanged.connect(lambda *a: self._llenar_archivos())
        li.addWidget(self.arbol)
        lay.addWidget(izq)

        der = QFrame()
        der.setObjectName("tarjeta")
        ld = QVBoxLayout(der)
        barra = QHBoxLayout()
        self.lbl_carpeta = QLabel("")
        self.lbl_carpeta.setObjectName("tituloPartida")
        barra.addWidget(self.lbl_carpeta)
        barra.addStretch()
        for texto, f, nombre in (("+ Agregar archivos…", self.agregar, "suave"), ("Abrir", self.abrir, ""),
                                 ("Guardar copia…", self.guardar_copia, ""), ("Eliminar", self.eliminar, "gris")):
            b = QPushButton(texto)
            if nombre:
                b.setObjectName(nombre)
            b.clicked.connect(f)
            barra.addWidget(b)
        ld.addLayout(barra)
        self.tabla = QTableWidget(0, 3)
        self.tabla.setHorizontalHeaderLabels(["Nombre", "Tamaño", "Fecha"])
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabla.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tabla.doubleClicked.connect(self.abrir)
        ld.addWidget(self.tabla, 1)
        ayuda = QLabel("Los archivos quedan guardados dentro del proyecto (.json). Para entregar todo junto usa "
                       "Exportar → Expediente ZIP: incluye Presupuesto, EETT y Carta Gantt en PDF y estas carpetas.")
        ayuda.setObjectName("ayuda")
        ayuda.setWordWrap(True)
        ld.addWidget(ayuda)
        lay.addWidget(der, 1)
        self._archivos: list[dict] = []

    def refrescar(self):
        d = modelo.asegurar_documentos(self.v.datos)
        actual = self._carpeta_id()
        self.arbol.blockSignals(True)
        self.arbol.clear()
        conteo = {}
        for a in d["archivos"]:
            conteo[a.get("carpetaId")] = conteo.get(a.get("carpetaId"), 0) + 1
        elegir = None
        for sec, titulo in modelo.SECCIONES_DOC.items():
            raiz = QTreeWidgetItem([titulo])
            f = raiz.font(0)
            f.setBold(True)
            raiz.setFont(0, f)
            self.arbol.addTopLevelItem(raiz)
            for c in d["carpetas"]:
                if c.get("seccion") != sec:
                    continue
                n = conteo.get(c["id"], 0)
                hijo = QTreeWidgetItem([f"{c['nombre']}  ({n})" if n else c["nombre"]])
                hijo.setData(0, Qt.UserRole, c["id"])
                raiz.addChild(hijo)
                if c["id"] == actual or (elegir is None and actual is None):
                    elegir = hijo
            raiz.setExpanded(True)
        self.arbol.blockSignals(False)
        if elegir:
            self.arbol.setCurrentItem(elegir)
        self._llenar_archivos()

    def _carpeta_id(self):
        it = self.arbol.currentItem() if self.arbol.topLevelItemCount() else None
        return it.data(0, Qt.UserRole) if it else None

    def _llenar_archivos(self):
        cid = self._carpeta_id()
        d = modelo.asegurar_documentos(self.v.datos)
        carpeta = next((c for c in d["carpetas"] if c["id"] == cid), None)
        self.lbl_carpeta.setText(carpeta["nombre"] if carpeta else "Elige una carpeta")
        self._archivos = [a for a in d["archivos"] if a.get("carpetaId") == cid]
        self.tabla.setRowCount(len(self._archivos))
        for r, a in enumerate(self._archivos):
            kb = (a.get("size") or 0) / 1024
            tam = f"{kb / 1024:.1f} MB" if kb > 1024 else f"{kb:.0f} KB"
            if not a.get("datos"):
                tam += " (sin contenido: está en SIGO)"
            for c, v in enumerate((a["nombre"], tam, str(a.get("fecha", ""))[:16].replace("T", " "))):
                self.tabla.setItem(r, c, QTableWidgetItem(v))

    def _seleccionado(self):
        r = self.tabla.currentRow()
        return self._archivos[r] if 0 <= r < len(self._archivos) else None

    def agregar(self):
        cid = self._carpeta_id()
        if not cid:
            QMessageBox.information(self, "Documentos", "Primero elige una carpeta a la izquierda.")
            return
        rutas, _ = QFileDialog.getOpenFileNames(self, "Agregar archivos", "", "Todos los archivos (*.*)")
        grandes = [r for r in rutas if os.path.getsize(r) > expediente.LIMITE_AVISO_MB * 1024 * 1024]
        if grandes and QMessageBox.question(
                self, "Archivos grandes",
                f"{len(grandes)} archivo(s) pesan más de {expediente.LIMITE_AVISO_MB} MB. Se guardan dentro del "
                "proyecto, así que el .json crecerá y tardará más en abrir y guardar. ¿Agregarlos igual?") \
                != QMessageBox.Yes:
            rutas = [r for r in rutas if r not in grandes]
        for r in rutas:
            expediente.agregar_archivo(self.v.datos, cid, r)
        if rutas:
            self.v._marcar()
            self.refrescar()

    def abrir(self, *_):
        a = self._seleccionado()
        if not a:
            return
        ruta = expediente.abrir_temporal(a)
        if ruta is None:
            QMessageBox.information(self, "Sin contenido", "Este archivo viene de SIGO y su contenido no está "
                                    "dentro del respaldo JSON. Ábrelo desde SIGO.")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(ruta))

    def guardar_copia(self):
        a = self._seleccionado()
        if not a:
            return
        crudo = expediente.contenido(a)
        if crudo is None:
            return
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar copia", a["nombre"])
        if ruta:
            with open(ruta, "wb") as f:
                f.write(crudo)

    def eliminar(self):
        a = self._seleccionado()
        if not a:
            return
        self.v.datos["documentos"]["archivos"] = [x for x in self.v.datos["documentos"]["archivos"] if x is not a]
        self.v._marcar()
        self.refrescar()
        self.v.statusBar().showMessage(f"«{a['nombre']}» eliminado — Ctrl+Z para deshacer", 4000)
