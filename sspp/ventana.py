"""Ventana principal de SSPP (PySide6)."""

from __future__ import annotations

import base64
import copy
import json
import os
from html import escape

from PySide6.QtCore import QSettings, QTimer, QBuffer, QByteArray, QDate, QEvent, QMimeData, QIODevice, QObject, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QAction, QBrush, QColor, QDesktopServices, QIcon, QImage, QKeySequence, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QFrame, QMenu, QStackedWidget, QToolButton, QSizePolicy, QButtonGroup, QComboBox, QDateEdit,
                               QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog,
                               QFormLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMainWindow,
                               QMessageBox, QPushButton, QRadioButton,
                               QTableWidget, QTableWidgetItem, QTableWidgetSelectionRange,
                               QTextBrowser, QVBoxLayout, QWidget)

from . import carpeta_programa, __version__, biblioteca, estilo, gantt, modelo, numeracion, papel, pdf, respaldo
from .historial import Historial

CARPETA_RECURSOS = os.path.join(os.path.dirname(__file__), "recursos")


def ruta_icono() -> str:
    return os.path.join(CARPETA_RECURSOS, "sspp.ico" if os.name == "nt" else "sspp.png")


# ===========================================================================
# Diálogo: tamaño de hoja
# ===========================================================================
class DialogoHoja(QDialog):
    def __init__(self, conf: dict, titulo_doc: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Tamaño de hoja — {titulo_doc}")
        self.conf = dict(conf)
        lay = QVBoxLayout(self)
        form = QFormLayout()

        self.cb_papel = QComboBox()
        for clave, p in papel.PAPELES.items():
            self.cb_papel.addItem(p["nombre"], clave)
        self.cb_papel.setCurrentIndex(max(0, self.cb_papel.findData(self.conf.get("papel", "oficio"))))
        form.addRow("Hoja:", self.cb_papel)

        fila_or = QHBoxLayout()
        self.rb_vert = QRadioButton("Vertical")
        self.rb_hor = QRadioButton("Horizontal")
        grupo = QButtonGroup(self)
        grupo.addButton(self.rb_vert)
        grupo.addButton(self.rb_hor)
        (self.rb_hor if self.conf.get("orientacion") == "horizontal" else self.rb_vert).setChecked(True)
        fila_or.addWidget(self.rb_vert)
        fila_or.addWidget(self.rb_hor)
        fila_or.addStretch()
        form.addRow("Orientación:", fila_or)

        self.sp_ancho = self._spin(50, 1200, self.conf.get("anchoMm", 216))
        self.sp_alto = self._spin(50, 2000, self.conf.get("altoMm", 330))
        form.addRow("Ancho personalizado (mm):", self.sp_ancho)
        form.addRow("Alto personalizado (mm):", self.sp_alto)
        self.sp_margen = self._spin(5, 50, self.conf.get("margenMm", 15))
        form.addRow("Márgenes (mm):", self.sp_margen)
        lay.addLayout(form)

        self.lbl_res = QLabel()
        self.lbl_res.setStyleSheet("color:#1F3A5F; font-weight:bold; padding:6px 0;")
        lay.addWidget(self.lbl_res)

        botones = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botones.button(QDialogButtonBox.Ok).setText("Generar PDF")
        botones.button(QDialogButtonBox.Cancel).setText("Cancelar")
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        lay.addWidget(botones)

        for w in (self.cb_papel,):
            w.currentIndexChanged.connect(self._actualizar)
        for w in (self.rb_vert, self.rb_hor):
            w.toggled.connect(self._actualizar)
        for w in (self.sp_ancho, self.sp_alto, self.sp_margen):
            w.valueChanged.connect(self._actualizar)
        self._actualizar()

    @staticmethod
    def _spin(mini, maxi, valor):
        s = QDoubleSpinBox()
        s.setRange(mini, maxi)
        s.setDecimals(0)
        s.setValue(float(valor or mini))
        return s

    def resultado(self) -> dict:
        return {
            "papel": self.cb_papel.currentData(),
            "orientacion": "horizontal" if self.rb_hor.isChecked() else "vertical",
            "anchoMm": self.sp_ancho.value(),
            "altoMm": self.sp_alto.value(),
            "margenMm": self.sp_margen.value(),
        }

    def _actualizar(self):
        personal = self.cb_papel.currentData() == "personalizado"
        self.sp_ancho.setEnabled(personal)
        self.sp_alto.setEnabled(personal)
        self.lbl_res.setText("Resultado: " + papel.descripcion(self.resultado()))


# ===========================================================================
# Filtro: Ctrl+Z / Ctrl+Y siempre van al historial del proyecto
# ===========================================================================
class FiltroDeshacer(QObject):
    """Los cuadros de texto de Qt tienen su propio Ctrl+Z, que solo deshace
    dentro de ese cuadro. Este filtro lo desactiva para que Ctrl+Z y Ctrl+Y
    usen siempre el historial completo del proyecto."""

    def eventFilter(self, obj, ev):
        # Solo en la ventana principal: en los diálogos (Buscar, etc.) Ctrl+Z deshace dentro del cuadro
        if ev.type() == QEvent.ShortcutOverride and isinstance(getattr(obj, "window", lambda: None)(), QMainWindow) and (
                ev.matches(QKeySequence.Undo) or ev.matches(QKeySequence.Redo)
                or (ev.key() == Qt.Key_Y and ev.modifiers() == Qt.ControlModifier)):
            return True   # el cuadro de texto no lo toma; lo toma el menú Editar
        return False


# ===========================================================================
# Tabla de partidas con atajos de Windows (copiar / cortar / pegar filas)
# ===========================================================================
MIME_PARTIDAS = "application/x-sspp-partidas"


class TablaPartidas(QTableWidget):
    """Cuando NO se está escribiendo dentro de una celda:
    Ctrl+C / Ctrl+Insert copian las filas seleccionadas,
    Ctrl+X / Shift+Supr las cortan, Ctrl+V / Shift+Insert las pegan
    debajo de la selección, y Supr las elimina.
    Mientras se escribe en una celda, esas teclas actúan sobre el texto."""

    def __init__(self, *a, ventana=None):
        super().__init__(*a)
        self.ventana = ventana

    def keyPressEvent(self, ev):
        v = self.ventana
        if v is not None and self.state() != QAbstractItemView.EditingState:
            if ev.matches(QKeySequence.Copy):
                return v.copiar_partidas()
            if ev.matches(QKeySequence.Cut):
                return v.cortar_partidas()
            if ev.matches(QKeySequence.Paste):
                return v.pegar_partidas()
            if ev.matches(QKeySequence.Delete) or ev.key() == Qt.Key_Delete:
                return v.eliminar_partidas()
        super().keyPressEvent(ev)


# ===========================================================================
# Ventana principal
# ===========================================================================
COL_COD, COL_NOM, COL_UN, COL_CANT, COL_PU, COL_TOT = range(6)
PAG_PROYECTO, PAG_PARTIDAS, PAG_PRESUPUESTO, PAG_EETT, PAG_GANTT, PAG_DOCS, PAG_OBS = range(7)


def recientes() -> list[str]:
    v = QSettings("SSPP", "SSPP").value("recientes", [])
    if isinstance(v, str):
        v = [v]
    return [x for x in (v or []) if x][:10]


def agregar_reciente(ruta: str) -> None:
    import os
    ruta = os.path.abspath(ruta)
    lista = [ruta] + [x for x in recientes() if os.path.abspath(x) != ruta]
    QSettings("SSPP", "SSPP").setValue("recientes", lista[:10])


def _envolver(w):
    """Fondo gris claro para cada página."""
    w.setObjectName("contenido")
    return w


class _AvisoActualizacion(QObject):
    """Busca actualizaciones en un hilo aparte, para no demorar la apertura de SSPP."""
    encontrada = Signal(dict)

    def buscar(self, omitir: str = ""):
        import threading

        def trabajo():
            from . import actualizar
            info = actualizar.buscar(omitir=omitir)
            if info:
                self.encontrada.emit(info)
        threading.Thread(target=trabajo, daemon=True).start()


class VentanaPrincipal(QMainWindow):
    def __init__(self, ruta_inicial: str | None = None):
        super().__init__()
        self.datos = modelo.proyecto_en_blanco()
        self.ruta: str | None = None
        self.modificado = False
        self._cargando = False
        self.historial = Historial()

        self.setWindowIcon(QIcon(ruta_icono()))
        self.setStyleSheet(estilo.QSS)
        self.resize(1320, 820)

        # Páginas (cada una se elige desde la barra lateral)
        self.paginas = QStackedWidget()
        self.tabs = self.paginas            # nombre antiguo, se mantiene por compatibilidad
        from .paginas import PaginaDocumentos, PaginaGantt
        from .pagina_observaciones import PaginaObservaciones
        self.pag_gantt = PaginaGantt(self)
        self.pag_docs = PaginaDocumentos(self)
        self.pag_obs = PaginaObservaciones(self)
        for pagina in (self._tab_proyecto(), self._tab_partidas(), self._tab_presupuesto(),
                       self._tab_eett(), self.pag_gantt, self.pag_docs, self.pag_obs):
            self.paginas.addWidget(_envolver(pagina))
        self.paginas.currentChanged.connect(self._al_cambiar_tab)

        central = QWidget()
        central.setObjectName("contenido")
        h = QHBoxLayout(central)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        h.addWidget(self._barra_lateral())
        derecha = QVBoxLayout()
        derecha.setContentsMargins(0, 0, 0, 0)
        derecha.setSpacing(0)
        derecha.addWidget(self._encabezado())
        derecha.addWidget(self.paginas, 1)
        h.addLayout(derecha, 1)
        self.setCentralWidget(central)
        self.paginas.setCurrentIndex(PAG_PARTIDAS)
        self._al_cambiar_tab(PAG_PARTIDAS)

        self._menus()
        self.statusBar()
        # Autoguardado (Plan 03, punto 1): copia cada pocos minutos si hay cambios sin guardar
        self.autoguardado = respaldo.Autoguardado()
        self._pendiente_autoguardar = False
        self.timer_autoguardado = QTimer(self)
        self.timer_autoguardado.timeout.connect(self._autoguardar)
        self._programar_autoguardado()
        if ruta_inicial:
            self._abrir_ruta(ruta_inicial)
        else:
            self._cargar_en_pantalla()
            self._reiniciar_historial()
        # Actualizaciones desde GitHub (Plan 03, punto 3): revisa en segundo plano al abrir
        self._avisador = _AvisoActualizacion(self)
        self._avisador.encontrada.connect(self._ofrecer_actualizacion)
        if self._buscar_al_abrir() and QApplication.platformName() != "offscreen":
            QTimer.singleShot(2500, lambda: self._buscar_actualizacion(manual=False))

    # ------------------------------------------------------------------ menús
    def _menus(self):
        m = self.menuBar().addMenu("&Archivo")
        for texto, atajo, funcion in (
            ("Nuevo proyecto", QKeySequence.New, self.nuevo),
            ("Abrir…  (SSPP o respaldo SIGO .json)", QKeySequence.Open, self.abrir),
            ("Guardar", QKeySequence.Save, self.guardar),
            ("Guardar como…", QKeySequence.SaveAs, self.guardar_como),
            (None, None, None),
            ("Importar EETT desde Word…", None, self.importar_word),
            ("Importar presupuesto desde Excel…", None, self.importar_excel),
            ("Exportar PDF del documento…", QKeySequence.Print, self._exportar_pdf_actual),
            ("Exportar expediente ZIP…", None, self.exportar_expediente),
            ("Exportar copia para SIGO…", None, self.exportar_sigo),
            (None, None, None),
            ("Restaurar un respaldo (.bak)…", None, self.restaurar_respaldo),
            ("Recuperar autoguardado…", None, self.recuperar_autoguardado),
            ("Autoguardado y respaldos: opciones…", None, self.opciones_respaldo),
            (None, None, None),
            ("Salir", QKeySequence.Quit, self.close),
        ):
            if texto is None:
                m.addSeparator()
                continue
            a = QAction(texto, self)
            if atajo:
                a.setShortcut(atajo)
            a.triggered.connect(funcion)
            m.addAction(a)
        self.menu_recientes = QMenu("Proyectos recientes", m)
        m.insertMenu(m.actions()[2], self.menu_recientes)        # justo después de "Abrir"
        self.menu_recientes.aboutToShow.connect(self._llenar_recientes)
        ed = self.menuBar().addMenu("&Editar")
        self.acc_deshacer = QAction("Deshacer", self)
        self.acc_deshacer.setShortcuts([QKeySequence("Ctrl+Z")])
        self.acc_deshacer.triggered.connect(self.deshacer)
        self.acc_rehacer = QAction("Rehacer", self)
        self.acc_rehacer.setShortcuts([QKeySequence("Ctrl+Y"), QKeySequence("Ctrl+Shift+Z")])
        self.acc_rehacer.triggered.connect(self.rehacer)
        for a in (self.acc_deshacer, self.acc_rehacer):
            a.setShortcutContext(Qt.ApplicationShortcut)
            ed.addAction(a)
        ed.addSeparator()
        # Estas opciones muestran el atajo pero no lo "capturan": la tecla la
        # atiende el cuadro de texto o la tabla que tenga el foco.
        for texto, tipo in (("Cortar\tCtrl+X", "cut"), ("Copiar\tCtrl+C", "copy"),
                            ("Pegar\tCtrl+V", "paste"), ("Eliminar\tSupr", "delete"),
                            (None, None), ("Seleccionar todo\tCtrl+A", "selectAll")):
            if texto is None:
                ed.addSeparator()
                continue
            a = QAction(texto, self)
            a.triggered.connect(lambda _=False, t=tipo: self._accion_edicion(t))
            ed.addAction(a)
        ed.addSeparator()
        for texto, atajo, f in (("Buscar…", "Ctrl+F", self.abrir_buscar),
                                ("Buscar y reemplazar…", "Ctrl+H", self.abrir_buscar),
                                ("Revisar proyecto…", "F7", self.revisar_proyecto)):
            a = QAction(texto, self)
            a.setShortcut(QKeySequence(atajo))
            a.setShortcutContext(Qt.ApplicationShortcut)
            a.triggered.connect(f)
            ed.addAction(a)
        mv = self.menuBar().addMenu("&Versiones")
        a = QAction("Guardar / comparar versiones…", self)
        a.triggered.connect(self.abrir_versiones)
        mv.addAction(a)
        ayuda = self.menuBar().addMenu("A&yuda")
        a_ver = QAction("Verificar instalación", self)
        a_ver.triggered.connect(self.verificar_instalacion)
        ayuda.addAction(a_ver)
        a_at = QAction("Atajos de teclado", self)
        a_at.setShortcut(QKeySequence("F1"))
        a_at.triggered.connect(self._mostrar_atajos)
        ayuda.addAction(a_at)
        ayuda.addSeparator()
        a_bus = QAction("Buscar actualizaciones…", self)
        a_bus.triggered.connect(lambda: self._buscar_actualizacion(manual=True))
        ayuda.addAction(a_bus)
        self.a_buscar_al_abrir = QAction("Avisar de actualizaciones al abrir", self, checkable=True)
        self.a_buscar_al_abrir.setChecked(self._buscar_al_abrir())
        self.a_buscar_al_abrir.toggled.connect(
            lambda v: QSettings("SSPP", "SSPP").setValue("buscarActualizaciones", bool(v)))
        ayuda.addAction(self.a_buscar_al_abrir)
        a_vol = QAction("Volver a la versión anterior…", self)
        a_vol.triggered.connect(self._volver_version_anterior)
        ayuda.addAction(a_vol)
        ayuda.addSeparator()
        a = QAction("Acerca de SSPP", self)
        a.triggered.connect(lambda: QMessageBox.about(
            self, "Acerca de SSPP",
            f"<b>SSPP {__version__}</b><br>Sistema de Presupuesto y Especificaciones Técnicas.<br><br>"
            "Guarda en el mismo formato JSON que SIGO.<br><br>"
            f"Carpeta del programa:<br>{carpeta_programa()}"))
        ayuda.addAction(a)

    # ------------------------------------------------------- barra lateral
    def _barra_lateral(self):
        barra = QFrame()
        barra.setObjectName("barra")
        barra.setFixedWidth(256)
        v = QVBoxLayout(barra)
        v.setContentsMargins(14, 18, 14, 16)
        v.setSpacing(4)

        marca = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(QIcon(ruta_icono()).pixmap(36, 36))
        marca.addWidget(logo)
        textos = QVBoxLayout()
        textos.setSpacing(0)
        t1 = QLabel("SSPP")
        t1.setObjectName("marca")
        t2 = QLabel("Presupuesto y EETT")
        t2.setObjectName("submarca")
        textos.addWidget(t1)
        textos.addWidget(t2)
        marca.addLayout(textos)
        marca.addStretch()
        v.addLayout(marca)
        v.addSpacing(16)
        sec = QLabel("PROYECTO")
        sec.setObjectName("seccion")
        v.addWidget(sec)

        self.grupo_nav = QButtonGroup(self)
        self.grupo_nav.setExclusive(True)
        for i, texto in enumerate(("Datos y logos", "Partidas y EETT", "Presupuesto",
                                   "Especificaciones técnicas", "Carta Gantt", "Documentos", "Minuta Obs")):
            b = QPushButton("  " + texto)
            b.setObjectName("nav")
            b.setCheckable(True)
            try:                                   # íconos (Plan 03, punto 20)
                from . import iconos
                b.setIcon(iconos.icono_seccion(texto))
                b.setIconSize(iconos.tamano())
            except Exception:  # noqa: BLE001  (sin íconos, el botón funciona igual)
                pass
            b.setCursor(Qt.PointingHandCursor)
            self.grupo_nav.addButton(b, i)
            v.addWidget(b)
        self.grupo_nav.idClicked.connect(self.paginas.setCurrentIndex)
        v.addStretch()

        caja = QFrame()
        caja.setObjectName("cajaTotal")
        cv = QVBoxLayout(caja)
        cv.setContentsMargins(14, 12, 14, 12)
        cv.setSpacing(2)
        e = QLabel("Total presupuesto")
        e.setObjectName("totalEtiqueta")
        self.lbl_total = QLabel("$0")
        self.lbl_total.setObjectName("totalValor")
        self.lbl_total_uf = QLabel("")
        self.lbl_total_uf.setObjectName("totalEtiqueta")
        self.lbl_monto = QLabel("")
        self.lbl_monto.setObjectName("totalOk")
        self.lbl_monto.setWordWrap(True)
        for w in (e, self.lbl_total, self.lbl_total_uf, self.lbl_monto):
            cv.addWidget(w)
        v.addWidget(caja)
        return barra

    # ------------------------------------------------------- encabezado
    def _encabezado(self):
        enc = QFrame()
        enc.setObjectName("encabezado")
        h = QHBoxLayout(enc)
        h.setContentsMargins(24, 12, 24, 12)
        h.setSpacing(10)
        tv = QVBoxLayout()
        tv.setSpacing(0)
        e = QLabel("Proyecto")
        e.setObjectName("encProyectoEtiqueta")
        self.lbl_enc_proyecto = QLabel("Proyecto nuevo")
        self.lbl_enc_proyecto.setObjectName("encProyecto")
        self.lbl_enc_proyecto.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        tv.addWidget(e)
        tv.addWidget(self.lbl_enc_proyecto)
        h.addLayout(tv, 1)

        b_word = QToolButton()
        b_word.setText("Importar  ▾")
        b_word.setPopupMode(QToolButton.InstantPopup)
        mi = QMenu(b_word)
        mi.addAction("EETT desde Word (.docx)…", self.importar_word)
        mi.addAction("Presupuesto desde Excel (.xlsx)…", self.importar_excel)
        b_word.setMenu(mi)
        b_guardar = QPushButton("Guardar")
        b_guardar.clicked.connect(self.guardar)
        b_pdf = QToolButton()
        b_pdf.setObjectName("primario")
        b_pdf.setText("Exportar  ▾")
        b_pdf.setPopupMode(QToolButton.InstantPopup)
        menu = QMenu(b_pdf)
        for titulo, acciones in (
                ("PDF", (("Presupuesto…", "presupuesto", "pdf"), ("Especificaciones técnicas…", "eett", "pdf"),
                         ("Carta Gantt…", "gantt", "pdf"))),
                ("Word", (("Presupuesto…", "presupuesto", "docx"), ("Especificaciones técnicas…", "eett", "docx"))),
                ("Excel", (("Presupuesto (con fórmulas)…", "presupuesto", "xlsx"), ("Carta Gantt…", "gantt", "xlsx"))),
                ("Itemizado para licitación (sin precios)", (("PDF…", "itemizado", "pdf"), ("Word…", "itemizado", "docx"),
                                                             ("Excel…", "itemizado", "xlsx")))):
            sub = menu.addMenu(titulo)
            for texto, doc, fmt in acciones:
                sub.addAction(texto, lambda d=doc, f=fmt: self.exportar(d, f))
        menu.addSeparator()
        menu.addAction("Expediente ZIP (todo junto)…", self.exportar_expediente)
        b_pdf.setMenu(menu)
        b_rev = QPushButton("Revisar")
        b_rev.setToolTip("Busca errores antes de entregar (F7)")
        b_rev.clicked.connect(self.revisar_proyecto)
        for b in (b_word, b_rev, b_guardar, b_pdf):
            h.addWidget(b)
        return enc

    def _actualizar_resumen(self):
        """Nombre del proyecto en el encabezado y total en la barra lateral."""
        p = self.datos["proyecto"]
        self.lbl_enc_proyecto.setText(p.get("nombre") or "Proyecto sin nombre")
        t = modelo.totales(self.datos)
        self.lbl_total.setText(modelo.fmt_dinero(t["total"]))
        uf = modelo.total_uf(self.datos)
        self.lbl_total.setToolTip(f"UF {modelo.fmt_uf(uf)}" if uf is not None else "")
        self.lbl_total_uf.setText(f"UF {modelo.fmt_uf(uf)}" if uf is not None else "")
        self.lbl_total_uf.setVisible(uf is not None)
        monto = p.get("montoDisponible")
        if monto:
            dif = monto - t["total"]
            self.lbl_monto.setObjectName("totalOk" if dif >= 0 else "totalMal")
            self.lbl_monto.setText(("Sobran " if dif >= 0 else "Faltan ")
                                   + modelo.fmt_dinero(abs(dif)) + " del monto disponible")
        else:
            self.lbl_monto.setObjectName("totalOk")
            self.lbl_monto.setText("Sin monto disponible ingresado")
        self.lbl_monto.style().unpolish(self.lbl_monto)
        self.lbl_monto.style().polish(self.lbl_monto)

    # ------------------------------------------------------- pestaña Proyecto
    def _tab_proyecto(self):
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(20, 12, 20, 16)
        lay.setSpacing(16)

        izq = QGroupBox("Datos del proyecto")
        form = QFormLayout(izq)
        self.ed_nombre = QLineEdit()
        self.ed_mandante = QLineEdit()
        self.ed_fecha = QDateEdit()
        self.ed_fecha.setCalendarPopup(True)
        self.ed_fecha.setDisplayFormat("dd-MM-yyyy")
        self.ed_prof = QLineEdit()
        self.ed_contrato = QLineEdit()
        self.ed_region = QLineEdit()
        self.ed_region.setPlaceholderText("Ej.: De Los Lagos")
        self.ed_provincia = QLineEdit()
        self.ed_comuna = QLineEdit()
        self.ed_ubicacion = QLineEdit()
        self.ed_ubicacion.setPlaceholderText("Dirección de la obra (sale en la Carta Gantt)")
        self.ed_version = QLineEdit()
        self.sp_gg = self._spin_pct()
        self.sp_ut = self._spin_pct()
        self.sp_iva = self._spin_pct()
        self.ed_monto = QLineEdit()
        self.ed_monto.setPlaceholderText("Opcional — ej. 45.000.000")
        self.ed_uf = QLineEdit()
        self.ed_uf.setPlaceholderText("Opcional — ej. 39.485,65")
        self.ed_fecha_uf = QDateEdit()
        self.ed_fecha_uf.setCalendarPopup(True)
        self.ed_fecha_uf.setDisplayFormat("dd-MM-yyyy")
        self.chk_uf = QCheckBox("Mostrar total en UF en el presupuesto")
        self.ed_titulo_pres = QLineEdit()
        self.ed_titulo_pres.setPlaceholderText(modelo.TITULO_PRESUPUESTO)
        self.ed_titulo_pres.setToolTip("Título que aparece en la portada y en la primera hoja del presupuesto")
        self.ed_enc_eett = QLineEdit()
        self.ed_enc_eett.setPlaceholderText(modelo.ENCABEZADO_EETT)
        self.ed_enc_eett.setToolTip("Primera línea del encabezado de las EETT en Word (la segunda es el nombre del "
                                    "proyecto). Ej.: Especificaciones Técnicas Generales Estructura")
        for etiqueta, campo in (("Nombre del proyecto:", self.ed_nombre), ("Mandante:", self.ed_mandante),
                                ("Fecha:", self.ed_fecha), ("Profesional / proyectista:", self.ed_prof),
                                ("N° contrato:", self.ed_contrato), ("Región:", self.ed_region),
                                ("Provincia:", self.ed_provincia), ("Comuna:", self.ed_comuna),
                                ("Ubicación:", self.ed_ubicacion), ("Versión:", self.ed_version),
                                ("Título del presupuesto:", self.ed_titulo_pres),
                                ("Encabezado de las EETT:", self.ed_enc_eett),
                                ("Gastos generales (%):", self.sp_gg), ("Utilidades (%):", self.sp_ut),
                                ("IVA (%):", self.sp_iva), ("Monto disponible ($):", self.ed_monto),
                                ("Valor UF ($):", self.ed_uf), ("Fecha del valor UF:", self.ed_fecha_uf),
                                ("", self.chk_uf)):
            form.addRow(etiqueta, campo)
        for ed in (self.ed_nombre, self.ed_mandante, self.ed_prof, self.ed_contrato, self.ed_monto,
                   self.ed_region, self.ed_provincia, self.ed_comuna, self.ed_ubicacion, self.ed_version):
            ed.textEdited.connect(self._leer_proyecto)
        self.ed_fecha.dateChanged.connect(self._leer_proyecto)
        self.ed_uf.textEdited.connect(self._leer_proyecto)
        self.ed_titulo_pres.textEdited.connect(self._leer_proyecto)
        self.ed_enc_eett.textEdited.connect(self._leer_proyecto)
        self.ed_fecha_uf.dateChanged.connect(self._leer_proyecto)
        self.chk_uf.toggled.connect(self._fijar_uf)
        for sp in (self.sp_gg, self.sp_ut, self.sp_iva):
            sp.valueChanged.connect(self._leer_proyecto)

        der = QVBoxLayout()
        der.setSpacing(16)
        g_logos = QGroupBox("Logos  (1 logo: centrado · 2 logos: uno a cada lado)")
        gl = QHBoxLayout(g_logos)
        self.lbl_logos = []
        for k, clave in enumerate(("logo", "logo2")):
            col = QVBoxLayout()
            lbl = QLabel(f"Logo {k + 1}\n(sin imagen)")
            lbl.setFixedSize(170, 86)
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setStyleSheet("border:1px dashed #9AA8B8; border-radius:8px; background:#FAFBFC; color:#5B6B7D;")
            self.lbl_logos.append(lbl)
            fila = QHBoxLayout()
            b1 = QPushButton("Cargar…")
            b1.clicked.connect(lambda _=False, c=clave: self._cargar_logo(c))
            b2 = QPushButton("Quitar")
            b2.setObjectName("gris")
            b2.clicked.connect(lambda _=False, c=clave: self._quitar_logo(c))
            fila.addWidget(b1)
            fila.addWidget(b2)
            col.addWidget(lbl)
            col.addLayout(fila)
            gl.addLayout(col)
        gl.addStretch()
        der.addWidget(g_logos)

        g_port = QGroupBox("Portada e índice")
        gp = QHBoxLayout(g_port)
        self.chk_portada_eett = QCheckBox("Portada en las EETT")
        self.chk_portada_pres = QCheckBox("Portada en el Presupuesto")
        for chk, doc in ((self.chk_portada_eett, "eett"), (self.chk_portada_pres, "presupuesto")):
            chk.toggled.connect(lambda v, d=doc: self._fijar_portada(d, v))
            gp.addWidget(chk)
        self.chk_indice = QCheckBox("Índice en las EETT")
        self.chk_indice.toggled.connect(self._fijar_indice)
        gp.addWidget(self.chk_indice)
        gp.addStretch()
        der.addWidget(g_port)

        g_firmas = QGroupBox("Firmas")
        ld = QVBoxLayout(g_firmas)
        self.tb_firmas = QTableWidget(0, 5)
        self.tb_firmas.setHorizontalHeaderLabels(["Nombre", "Cargo", "Presupuesto", "EETT", "Gantt"])
        self.tb_firmas.verticalHeader().setVisible(False)
        h = self.tb_firmas.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.Stretch)
        h.setSectionResizeMode(1, QHeaderView.Stretch)
        self.tb_firmas.itemChanged.connect(self._leer_firmas)
        ld.addWidget(self.tb_firmas)
        fb = QHBoxLayout()
        b1 = QPushButton("+ Agregar firma")
        b1.clicked.connect(self._agregar_firma)
        b2 = QPushButton("Eliminar firma")
        b2.setObjectName("gris")
        b2.clicked.connect(self._eliminar_firma)
        fb.addWidget(b1)
        fb.addWidget(b2)
        fb.addStretch()
        ld.addLayout(fb)
        der.addWidget(g_firmas, 1)

        lay.addWidget(izq, 1)
        lay.addLayout(der, 1)
        return w

    def _fijar_uf(self, valor):
        if self._cargando:
            return
        self.datos[modelo.CLAVE_SSPP]["mostrarUF"] = bool(valor)
        self._marcar()

    def _fijar_indice(self, valor):
        if self._cargando:
            return
        self.datos[modelo.CLAVE_SSPP].setdefault("indice", {})["eett"] = bool(valor)
        self._marcar()

    def _fijar_portada(self, doc, valor):
        if self._cargando:
            return
        self.datos[modelo.CLAVE_SSPP].setdefault("portada", {})[doc] = bool(valor)
        self._marcar()

    @staticmethod
    def _spin_pct():
        s = QDoubleSpinBox()
        s.setRange(0, 100)
        s.setDecimals(2)
        s.setSuffix(" %")
        s.setButtonSymbols(QDoubleSpinBox.NoButtons)
        return s

    # ------------------------------------------------------- pestaña Partidas
    def _tab_partidas(self):
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(16)

        # --- tarjeta de la tabla
        tarjeta = QFrame()
        tarjeta.setObjectName("tarjeta")
        tv = QVBoxLayout(tarjeta)
        tv.setContentsMargins(0, 0, 0, 0)
        tv.setSpacing(0)
        barra = QFrame()
        barra.setObjectName("barraTabla")
        bl = QHBoxLayout(barra)
        bl.setContentsMargins(12, 10, 12, 10)
        bl.setSpacing(6)
        for texto, nombre, f, ayuda in (
                ("+ Partida", "suave", self._agregar_item, "Agrega una partida debajo de la seleccionada"),
                ("+ Título", "gris", self._agregar_titulo, "Agrega un título de capítulo debajo de la seleccionada"),
                ("Subir", "gris", lambda: self._mover_item(-1), "Mueve la partida hacia arriba"),
                ("Bajar", "gris", lambda: self._mover_item(1), "Mueve la partida hacia abajo"),
                ("Eliminar", "gris", self._eliminar_item, "Elimina las partidas seleccionadas (Supr). Ctrl+Z para deshacer")):
            b = QPushButton(texto)
            b.setObjectName(nombre)
            b.setToolTip(ayuda)
            b.clicked.connect(f)
            bl.addWidget(b)
        bl.addStretch()
        b_ren = QPushButton("Renumerar")
        b_ren.setObjectName("gris")
        b_ren.setToolTip("Ordena todos los códigos de arriba hacia abajo (1, 1.1, 1.2, 2…)")
        b_ren.clicked.connect(self.renumerar_todo)
        bl.addWidget(b_ren)
        b_bib = QToolButton()
        b_bib.setText("Biblioteca ▾")
        b_bib.setPopupMode(QToolButton.InstantPopup)
        mb = QMenu(b_bib)
        mb.addAction("Insertar partida desde la biblioteca…", self.insertar_desde_biblioteca)
        mb.addAction("Guardar partidas seleccionadas en la biblioteca", self.guardar_en_biblioteca)
        mb.addSeparator()
        mb.addAction("Importar biblioteca (de un compañero)…", self.importar_biblioteca)
        mb.addAction("Exportar mi biblioteca…", self.exportar_biblioteca)
        b_bib.setMenu(mb)
        bl.addWidget(b_bib)
        self.chk_autonum = QCheckBox("Numeración automática")
        self.chk_autonum.setToolTip("Al agregar, mover o eliminar partidas, los códigos se recalculan solos")
        self.chk_autonum.toggled.connect(self._fijar_autonum)
        bl.addWidget(self.chk_autonum)
        tv.addWidget(barra)

        self.tb_items = TablaPartidas(0, 6, ventana=self)
        self.tb_items.setHorizontalHeaderLabels(
            ["Ítem", "Designación", "Un.", "Cantidad", "P. Unitario", "P. Total"])
        self.tb_items.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tb_items.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.tb_items.verticalHeader().setVisible(False)
        self.tb_items.verticalHeader().setDefaultSectionSize(32)
        self.tb_items.setShowGrid(False)
        self.tb_items.setToolTip("Códigos con número (1, 1.1…) van al presupuesto. Códigos con letra "
                                 "(A, A.1…) son generalidades: solo salen en las EETT.\n"
                                 "Una fila sin cantidad o sin precio es un título de capítulo.")
        hh = self.tb_items.horizontalHeader()
        hh.setSectionResizeMode(COL_NOM, QHeaderView.Stretch)
        hh.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        for c, ancho in ((COL_COD, 70), (COL_UN, 60), (COL_CANT, 90), (COL_PU, 110), (COL_TOT, 120)):
            self.tb_items.setColumnWidth(c, ancho)
        self.tb_items.itemChanged.connect(self._item_editado)
        self.tb_items.currentCellChanged.connect(lambda *a: self._mostrar_detalle())
        tv.addWidget(self.tb_items, 1)
        lay.addWidget(tarjeta, 3)

        # --- panel derecho: partida seleccionada
        panel = QFrame()
        panel.setObjectName("tarjeta")
        panel.setMinimumWidth(300)
        panel.setMaximumWidth(400)
        lp = QVBoxLayout(panel)
        lp.setContentsMargins(16, 16, 16, 16)
        lp.setSpacing(8)
        self.lbl_sel = QLabel("Partida seleccionada")
        self.lbl_sel.setObjectName("etiquetaChica")
        self.lbl_detalle = QLabel("Selecciona una partida")
        self.lbl_detalle.setObjectName("tituloPartida")
        self.lbl_detalle.setWordWrap(True)
        lp.addWidget(self.lbl_sel)
        lp.addWidget(self.lbl_detalle)
        lp.addSpacing(4)
        from .editor_eett import EditorEETT, boton_insertar_tabla
        fila_et = QHBoxLayout()
        et = QLabel("Especificación técnica")
        et.setObjectName("etiquetaCampo")
        fila_et.addWidget(et)
        fila_et.addStretch()
        b_tabla = QToolButton()
        b_tabla.setText("Insertar tabla ▾")
        b_tabla.setToolTip("Inserta una tabla debajo de la línea donde está el cursor.\n"
                           "Clic derecho dentro de una tabla: filas, columnas, combinar, negrita, sombreado…")
        b_tabla.setPopupMode(QToolButton.InstantPopup)
        lp.addLayout(fila_et)
        fila_et.addWidget(b_tabla)
        self.ed_desc = EditorEETT()
        self.ed_desc.setPlaceholderText("Escribe aquí la especificación técnica de la partida…")
        self.ed_desc.cambiado.connect(self._desc_editada)
        boton_insertar_tabla(self.ed_desc, b_tabla)
        lp.addWidget(self.ed_desc, 3)
        ei = QLabel("Imágenes")
        ei.setObjectName("etiquetaCampo")
        lp.addWidget(ei)
        self.ls_imgs = QListWidget()
        self.ls_imgs.setViewMode(QListWidget.IconMode)
        self.ls_imgs.setIconSize(QSize(80, 60))
        self.ls_imgs.setFixedHeight(104)
        self.ls_imgs.setMovement(QListWidget.Static)
        lp.addWidget(self.ls_imgs)
        fi = QHBoxLayout()
        b_add = QPushButton("+ Agregar imagen")
        b_add.clicked.connect(self._agregar_imagen)
        b_del = QPushButton("Quitar")
        b_del.setObjectName("gris")
        b_del.clicked.connect(self._quitar_imagen)
        fi.addWidget(b_add)
        fi.addWidget(b_del)
        fi.addStretch()
        lp.addLayout(fi)
        lay.addWidget(panel, 2)
        return w

    # ---------------------------------------------------- pestaña Presupuesto
    def _tab_presupuesto(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        barra = QHBoxLayout()
        self.lbl_hoja_pres = QLabel()
        lay.setContentsMargins(20, 16, 20, 16)
        b = QPushButton("PDF del presupuesto…")
        b.setObjectName("primario")
        b.clicked.connect(lambda: self.exportar("presupuesto", "pdf"))
        bw = QPushButton("Word…")
        bw.clicked.connect(lambda: self.exportar("presupuesto", "docx"))
        bv = QPushButton("Vista previa")
        bv.setToolTip("Muestra el documento tal como saldrá en el PDF. Clic en una partida para editarla.")
        bv.clicked.connect(lambda: self.vista_previa("presupuesto"))
        barra.addWidget(QLabel("Hoja:"))
        barra.addWidget(self.lbl_hoja_pres)
        barra.addStretch()
        barra.addWidget(bv)
        barra.addWidget(bw)
        barra.addWidget(b)
        lay.addLayout(barra)
        self.vista_pres = QTextBrowser()
        lay.addWidget(self.vista_pres)
        return w

    # ----------------------------------------------------------- pestaña EETT
    def _tab_eett(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        barra = QHBoxLayout()
        self.lbl_hoja_eett = QLabel()
        lay.setContentsMargins(20, 16, 20, 16)
        b = QPushButton("PDF de las EETT…")
        b.setObjectName("primario")
        b.clicked.connect(lambda: self.exportar("eett", "pdf"))
        bw = QPushButton("Word…")
        bw.clicked.connect(lambda: self.exportar("eett", "docx"))
        bv = QPushButton("Vista previa")
        bv.setToolTip("Muestra el documento tal como saldrá en el PDF. Clic en una partida para editarla.")
        bv.clicked.connect(lambda: self.vista_previa("eett"))
        barra.addWidget(QLabel("Hoja:"))
        barra.addWidget(self.lbl_hoja_eett)
        barra.addStretch()
        barra.addWidget(bv)
        barra.addWidget(bw)
        barra.addWidget(b)
        lay.addLayout(barra)
        self.vista_eett = QTextBrowser()
        lay.addWidget(self.vista_eett)
        return w

    # ===================================================== datos <-> pantalla
    def _cargar_en_pantalla(self, fila: int | None = 0):
        self._cargando = True
        p = self.datos["proyecto"]
        self.ed_nombre.setText(p.get("nombre") or "")
        self.ed_mandante.setText(p.get("mandante") or "")
        fecha = QDate.fromString(str(p.get("fecha") or ""), "yyyy-MM-dd")
        self.ed_fecha.setDate(fecha if fecha.isValid() else QDate.currentDate())
        self.ed_prof.setText(p.get("profesional") or "")
        self.ed_contrato.setText(p.get("contrato") or "")
        self.sp_gg.setValue(float(p.get("ggPct") or 0))
        self.sp_ut.setValue(float(p.get("utPct") or 0))
        self.sp_iva.setValue(float(p.get("ivaPct") or 0))
        m = p.get("montoDisponible")
        self.ed_monto.setText("" if m is None else modelo.fmt_dinero(m).lstrip("$"))
        for clave, ed in (("region", self.ed_region), ("provincia", self.ed_provincia),
                          ("comuna", self.ed_comuna), ("ubicacion", self.ed_ubicacion),
                          ("version", self.ed_version)):
            ed.setText(p.get(clave) or "")
        self.ed_titulo_pres.setText(modelo.titulo_presupuesto(self.datos))
        self.ed_enc_eett.setText(modelo.encabezado_eett(self.datos))
        portada = self.datos[modelo.CLAVE_SSPP].get("portada", {})
        self.chk_portada_eett.setChecked(bool(portada.get("eett")))
        self.chk_portada_pres.setChecked(bool(portada.get("presupuesto")))
        self.chk_indice.setChecked(bool(self.datos[modelo.CLAVE_SSPP].get("indice", {}).get("eett", True)))
        uf = p.get("valorUF")
        self.ed_uf.setText(modelo.fmt_dinero(uf, 2).lstrip("$") if isinstance(uf, (int, float)) else "")
        fu = QDate.fromString(str(p.get("fechaUF") or ""), "yyyy-MM-dd")
        self.ed_fecha_uf.setDate(fu if fu.isValid() else QDate.currentDate())
        self.chk_uf.setChecked(bool(self.datos[modelo.CLAVE_SSPP].get("mostrarUF", True)))
        self.chk_autonum.setChecked(p.get("autoNumeracion", True) is not False)
        self._mostrar_logo()
        self._llenar_firmas()
        n = len(self.datos["items"])
        self._llenar_items(min(fila, n - 1) if (fila is not None and n) else None)
        self._cargando = False
        self._mostrar_detalle()
        self._refrescar_documentos()
        self._actualizar_titulo()
        self._actualizar_resumen()
        if self.paginas.currentIndex() == PAG_GANTT:
            self.pag_gantt.refrescar()
        elif self.paginas.currentIndex() == PAG_DOCS:
            self.pag_docs.refrescar()
        elif self.paginas.currentIndex() == PAG_OBS:
            self.pag_obs.refrescar()

    def _leer_proyecto(self, *_):
        if self._cargando:
            return
        p = self.datos["proyecto"]
        p["nombre"] = self.ed_nombre.text()
        p["mandante"] = self.ed_mandante.text()
        p["fecha"] = self.ed_fecha.date().toString("yyyy-MM-dd")
        p["profesional"] = self.ed_prof.text()
        p["contrato"] = self.ed_contrato.text()
        p["ggPct"] = self.sp_gg.value()
        p["utPct"] = self.sp_ut.value()
        p["ivaPct"] = self.sp_iva.value()
        p["montoDisponible"] = modelo.leer_numero(self.ed_monto.text())
        for clave, ed in (("region", self.ed_region), ("provincia", self.ed_provincia),
                          ("comuna", self.ed_comuna), ("ubicacion", self.ed_ubicacion),
                          ("version", self.ed_version)):
            p[clave] = ed.text()
        uf = modelo.leer_numero(self.ed_uf.text())
        p["valorUF"] = uf if uf and uf > 0 else None
        p["fechaUF"] = self.ed_fecha_uf.date().toString("yyyy-MM-dd")
        self.datos[modelo.CLAVE_SSPP]["tituloPresupuesto"] = self.ed_titulo_pres.text().strip() or modelo.TITULO_PRESUPUESTO
        self.datos[modelo.CLAVE_SSPP]["encabezadoEett"] = self.ed_enc_eett.text().strip() or modelo.ENCABEZADO_EETT
        self._marcar(agrupar=True)

    # ----- logo
    def _mostrar_logo(self):
        for k, clave in enumerate(("logo", "logo2")):
            lbl = self.lbl_logos[k]
            pm = _pixmap_desde_dataurl(self.datos["proyecto"].get(clave))
            if pm:
                lbl.setPixmap(pm.scaled(162, 78, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            else:
                lbl.setPixmap(QPixmap())
                lbl.setText(f"Logo {k + 1}\n(sin imagen)")

    def _cargar_logo(self, clave="logo"):
        ruta, _ = QFileDialog.getOpenFileName(self, "Logo", "", "Imágenes (*.png *.jpg *.jpeg *.bmp)")
        if not ruta:
            return
        data = _dataurl_desde_archivo(ruta, 800, formato="PNG")
        if data:
            p = self.datos["proyecto"]
            if clave == "logo2" and not p.get("logo"):
                clave = "logo"            # el primero siempre va en "logo" (compatible con SIGO)
            p[clave] = data
            self._mostrar_logo()
            self._marcar()

    def _quitar_logo(self, clave="logo"):
        p = self.datos["proyecto"]
        p[clave] = None
        if clave == "logo" and p.get("logo2"):
            p["logo"], p["logo2"] = p["logo2"], None
        self._mostrar_logo()
        self._marcar()

    # ----- firmas
    def _llenar_firmas(self):
        self.tb_firmas.blockSignals(True)
        firmas = self.datos["proyecto"]["firmas"]
        self.tb_firmas.setRowCount(len(firmas))
        for r, f in enumerate(firmas):
            self.tb_firmas.setItem(r, 0, QTableWidgetItem(f.get("nombre", "")))
            self.tb_firmas.setItem(r, 1, QTableWidgetItem(f.get("cargo", "")))
            for c, clave in ((2, "enPresupuesto"), (3, "enEett"), (4, "enGantt")):
                it = QTableWidgetItem()
                it.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
                it.setCheckState(Qt.Checked if f.get(clave) else Qt.Unchecked)
                self.tb_firmas.setItem(r, c, it)
        self.tb_firmas.blockSignals(False)

    def _leer_firmas(self, *_):
        firmas = self.datos["proyecto"]["firmas"]
        for r, f in enumerate(firmas):
            f["nombre"] = self.tb_firmas.item(r, 0).text() if self.tb_firmas.item(r, 0) else ""
            f["cargo"] = self.tb_firmas.item(r, 1).text() if self.tb_firmas.item(r, 1) else ""
            for c, clave in ((2, "enPresupuesto"), (3, "enEett"), (4, "enGantt")):
                it = self.tb_firmas.item(r, c)
                f[clave] = bool(it and it.checkState() == Qt.Checked)
        self._marcar()

    def _agregar_firma(self):
        self.datos["proyecto"]["firmas"].append(modelo.firma_en_blanco())
        self._llenar_firmas()
        self._marcar()

    def _eliminar_firma(self):
        r = self.tb_firmas.currentRow()
        if r >= 0:
            del self.datos["proyecto"]["firmas"][r]
            self._llenar_firmas()
            self._marcar()

    # ----- partidas
    def _llenar_items(self, seleccionar: int | None = None):
        self.tb_items.blockSignals(True)
        items = self.datos["items"]
        self.tb_items.setRowCount(len(items))
        for r, it in enumerate(items):
            self._pintar_fila(r, it)
        self.tb_items.blockSignals(False)
        if seleccionar is not None and 0 <= seleccionar < len(items):
            self.tb_items.setCurrentCell(seleccionar, COL_NOM)

    def _pintar_fila(self, r, it):
        nv = modelo.nivel(it.get("codigo"))
        valores = [it.get("codigo", ""), it.get("nombre", ""), it.get("unidad", ""),
                   modelo.fmt_cantidad(it.get("cantidad")),
                   modelo.fmt_dinero(it.get("valorUnitario")),
                   modelo.fmt_dinero(modelo.total_item(it))]
        titulo = not modelo.es_partida(it)
        fondo = None
        if titulo and str(it.get("codigo") or "").strip():
            fondo = QBrush(QColor(estilo.TITULO_N0 if nv == 0 else estilo.TITULO_N1))
        for c, v in enumerate(valores):
            celda = QTableWidgetItem(str(v))
            if c in (COL_CANT, COL_PU, COL_TOT):
                celda.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            if c == COL_TOT:
                celda.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
            if titulo:
                f = celda.font()
                f.setBold(True)
                celda.setFont(f)
            if c == COL_NOM and nv:
                celda.setText("    " * nv + str(v))
            if fondo is not None:
                celda.setBackground(fondo)
            self.tb_items.setItem(r, c, celda)

    def _item_editado(self, celda: QTableWidgetItem):
        r, c = celda.row(), celda.column()
        if r >= len(self.datos["items"]):
            return
        it = self.datos["items"][r]
        texto = celda.text()
        if c == COL_COD:
            it["codigo"] = texto.strip()
            if self._autonum():          # el código escrito define el nivel; el número lo pone el programa
                numeracion.renumerar_todo(self.datos["items"])
                self.tb_items.blockSignals(True)
                for k, otro in enumerate(self.datos["items"]):
                    self._pintar_fila(k, otro)
                self.tb_items.blockSignals(False)
        elif c == COL_NOM:
            it["nombre"] = texto.strip()
        elif c == COL_UN:
            it["unidad"] = modelo.unidad_normal(texto)
        elif c == COL_CANT:
            it["cantidad"] = modelo.leer_numero(texto)
        elif c == COL_PU:
            it["valorUnitario"] = modelo.leer_numero(texto)
        self.tb_items.blockSignals(True)
        self._pintar_fila(r, it)
        self.tb_items.blockSignals(False)
        self._mostrar_detalle()
        self._marcar()

    def _fila_actual(self) -> int:
        return self.tb_items.currentRow()

    # ----- numeración automática
    def _autonum(self) -> bool:
        return self.datos["proyecto"].get("autoNumeracion", True) is not False

    def _fijar_autonum(self, valor):
        if self._cargando:
            return
        self.datos["proyecto"]["autoNumeracion"] = bool(valor)
        if valor:
            numeracion.renumerar_todo(self.datos["items"])
            self._llenar_items(max(self._fila_actual(), 0))
        self._marcar()

    def renumerar_todo(self):
        fila = max(self._fila_actual(), 0)
        n = numeracion.renumerar_todo(self.datos["items"])
        self._llenar_items(fila)
        self._marcar()
        self.statusBar().showMessage(f"{n} código(s) actualizado(s)" if n else "Los códigos ya estaban en orden", 3000)

    def _renumerar_si_corresponde(self):
        if self._autonum():
            numeracion.renumerar_todo(self.datos["items"])

    def _agregar_debajo(self, nuevo: dict):
        """Inserta debajo de la fila seleccionada (o al final) y deja lista la designación para escribir."""
        filas = self._filas_seleccionadas()
        items = self.datos["items"]
        pos = (filas[-1] + 1) if filas else len(items)
        if self._autonum() and filas and numeracion.es_titulo(nuevo):
            pos, nuevo["codigo"] = numeracion.lugar_para_titulo(items, filas[-1])
        if self._autonum() and not nuevo.get("codigo"):
            arriba = items[pos - 1] if pos > 0 else None
            if arriba is None or numeracion.partes(arriba.get("codigo")) or not arriba.get("codigo"):
                nuevo["codigo"] = numeracion.codigo_tentativo(items, pos, numeracion.es_titulo(nuevo))
            else:
                nuevo["codigo"] = numeracion.codigo_con_letra(items, arriba, numeracion.es_titulo(nuevo))
        items.insert(pos, nuevo)
        self._renumerar_si_corresponde()
        self._llenar_items(pos)
        self._marcar()
        self.tb_items.setFocus()
        self.tb_items.editItem(self.tb_items.item(pos, COL_NOM))

    def _agregar_item(self):
        nuevo = modelo.item_en_blanco()
        nuevo["cantidad"] = 0        # con cantidad y precio queda como partida (no título)
        nuevo["valorUnitario"] = 0
        self._agregar_debajo(nuevo)

    def _agregar_titulo(self):
        self._agregar_debajo(modelo.item_en_blanco(nombre="NUEVO TÍTULO"))

    def _insertar_item(self):
        r = max(self._fila_actual(), 0)
        self.datos["items"].insert(r, modelo.item_en_blanco())
        self._llenar_items(r)
        self._marcar()

    def _eliminar_item(self):
        self.eliminar_partidas()

    # ----- copiar / cortar / pegar / eliminar filas
    def _filas_seleccionadas(self) -> list[int]:
        filas = sorted({i.row() for i in self.tb_items.selectedIndexes()})
        if not filas and self._fila_actual() >= 0:
            filas = [self._fila_actual()]
        return [f for f in filas if 0 <= f < len(self.datos["items"])]

    def copiar_partidas(self) -> int:
        filas = self._filas_seleccionadas()
        if not filas:
            return 0
        items = [self.datos["items"][f] for f in filas]
        mime = QMimeData()
        mime.setData(MIME_PARTIDAS, QByteArray(json.dumps(items, ensure_ascii=False).encode("utf-8")))
        # También como texto con tabuladores, para pegar directo en Excel
        lineas = ["\t".join([it.get("codigo", ""), it.get("nombre", ""), it.get("unidad", ""),
                             modelo.fmt_cantidad(it.get("cantidad")),
                             "" if it.get("valorUnitario") is None else str(round(it["valorUnitario"]))])
                  for it in items]
        mime.setText("\r\n".join(lineas))
        QApplication.clipboard().setMimeData(mime)
        self.statusBar().showMessage(f"{len(items)} partida(s) copiada(s)", 2500)
        return len(items)

    def cortar_partidas(self):
        if self.copiar_partidas():
            self.eliminar_partidas(mensaje="cortada(s)")

    def pegar_partidas(self):
        mime = QApplication.clipboard().mimeData()
        nuevos = []
        if mime.hasFormat(MIME_PARTIDAS):
            try:
                for it in json.loads(bytes(mime.data(MIME_PARTIDAS)).decode("utf-8")):
                    copia = copy.deepcopy(it)
                    copia["id"] = modelo.nuevo_id()
                    nuevos.append(copia)
            except (ValueError, TypeError):
                nuevos = []
        elif mime.hasText():
            nuevos = _partidas_desde_texto(mime.text())
        if not nuevos:
            self.statusBar().showMessage("No hay partidas para pegar", 2500)
            return
        filas = self._filas_seleccionadas()
        pos = (filas[-1] + 1) if filas else len(self.datos["items"])
        self.datos["items"][pos:pos] = nuevos
        self._renumerar_si_corresponde()
        self._llenar_items(pos)
        self.tb_items.clearSelection()
        self.tb_items.setRangeSelected(
            QTableWidgetSelectionRange(pos, 0, pos + len(nuevos) - 1, 5), True)
        self._marcar()
        self.statusBar().showMessage(f"{len(nuevos)} partida(s) pegada(s)", 2500)

    def eliminar_partidas(self, mensaje="eliminada(s)"):
        filas = self._filas_seleccionadas()
        if not filas:
            return
        if self._autonum():               # un título se elimina junto con sus subpartidas
            todas = set()
            for f in filas:
                todas.update(range(f, numeracion.fin_bloque(self.datos["items"], f)))
            filas = sorted(todas)
        for f in reversed(filas):
            del self.datos["items"][f]
        self._renumerar_si_corresponde()
        self._llenar_items(min(filas[0], len(self.datos["items"]) - 1))
        self._marcar()
        self.statusBar().showMessage(f"{len(filas)} partida(s) {mensaje} — Ctrl+Z para deshacer", 4000)

    # ----- biblioteca de partidas
    def insertar_desde_biblioteca(self):
        from .dialogos import DialogoBiblioteca
        lista = biblioteca.cargar()
        if not lista:
            QMessageBox.information(self, "Biblioteca vacía",
                                    "Todavía no hay partidas guardadas.\nSelecciona partidas en la tabla y usa "
                                    "Biblioteca → Guardar partidas seleccionadas.")
            return
        dlg = DialogoBiblioteca(lista, self)
        if dlg.exec() != QDialog.Accepted:
            return
        for entrada in dlg.elegidas():
            self._agregar_debajo(biblioteca.a_item(entrada))

    def guardar_en_biblioteca(self):
        filas = [f for f in self._filas_seleccionadas() if self.datos["items"][f].get("nombre")]
        if not filas:
            return
        lista = biblioteca.cargar()
        items = self.datos["items"]
        for f in filas:
            it = items[f]
            # categoría = capítulo al que pertenece
            cat = ""
            pt = numeracion.partes(it.get("codigo"))
            if pt:
                for o in items:
                    if o.get("codigo") == str(pt[0]):
                        cat = o.get("nombre", "")
                        break
            lista = biblioteca.agregar(lista, biblioteca.desde_item(it, cat))
        biblioteca.guardar(lista)
        self.statusBar().showMessage(f"{len(filas)} partida(s) guardada(s) en la biblioteca ({len(lista)} en total)", 4000)

    def importar_biblioteca(self):
        ruta, _ = QFileDialog.getOpenFileName(self, "Importar biblioteca", "", "Biblioteca SSPP (*.json)")
        if ruta:
            lista, n = biblioteca.importar(ruta, biblioteca.cargar())
            biblioteca.guardar(lista)
            self.statusBar().showMessage(f"{n} partida(s) importada(s); la biblioteca tiene {len(lista)}", 4000)

    def exportar_biblioteca(self):
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar biblioteca", "biblioteca_partidas.json", "JSON (*.json)")
        if ruta:
            biblioteca.guardar(biblioteca.cargar(), ruta)
            self.statusBar().showMessage(f"Biblioteca exportada: {ruta}", 4000)

    def _mover_item(self, paso: int):
        r = self._fila_actual()
        items = self.datos["items"]
        if r < 0:
            return
        if self._autonum():
            n = numeracion.mover_bloque(items, r, paso)
            if n is None:
                self.statusBar().showMessage("No se puede mover más allá de su capítulo", 2500)
                return
            numeracion.renumerar_todo(items)
        else:
            n = r + paso
            if not 0 <= n < len(items):
                return
            items[r], items[n] = items[n], items[r]
        self._llenar_items(n)
        self._marcar()

    def _item_actual(self):
        r = self._fila_actual()
        return self.datos["items"][r] if 0 <= r < len(self.datos["items"]) else None

    def _mostrar_detalle(self):
        it = self._item_actual()
        self._cargando = True
        if it is None:
            self.lbl_sel.setText("Partida seleccionada")
            self.lbl_detalle.setText("Selecciona una partida")
            self.ed_desc.set_contenido("", [])
            self.ed_desc.setEnabled(False)
            self.ls_imgs.clear()
        else:
            self.lbl_sel.setText(("Título" if not modelo.es_partida(it) else "Partida seleccionada")
                                 + (f" · {it['codigo']}" if it.get("codigo") else ""))
            self.lbl_detalle.setText(it.get("nombre") or "(sin designación)")
            actual = self.ed_desc.contenido()
            nuevo = (it.get("descripcion") or "", it.get("tablasFormato") or [])
            if actual[0] != nuevo[0] or (nuevo[1] and actual[1] != nuevo[1]):
                self.ed_desc.set_contenido(*nuevo)
            self.ed_desc.setEnabled(True)
            self._llenar_imagenes(it)
        self._cargando = False

    def _desc_editada(self):
        if self._cargando:
            return
        it = self._item_actual()
        if it is not None:
            desc, fmts = self.ed_desc.contenido()
            it["descripcion"] = desc
            if fmts:
                it["tablasFormato"] = fmts
            else:
                it.pop("tablasFormato", None)
            self._marcar(agrupar=True)

    def _llenar_imagenes(self, it):
        self.ls_imgs.clear()
        for i, im in enumerate(it.get("imagenes") or []):
            pm = _pixmap_desde_dataurl(im.get("dataUrl"))
            el = QListWidgetItem(im.get("caption") or f"Imagen {i + 1}")
            if pm:
                el.setIcon(QIcon(pm))
            self.ls_imgs.addItem(el)

    def _agregar_imagen(self):
        it = self._item_actual()
        if it is None:
            return
        rutas, _ = QFileDialog.getOpenFileNames(self, "Imágenes", "",
                                                "Imágenes (*.png *.jpg *.jpeg *.bmp)")
        for ruta in rutas:
            data = _dataurl_desde_archivo(ruta, 1400)
            if data:
                it.setdefault("imagenes", []).append(
                    {"id": modelo.nuevo_id("img"), "dataUrl": data, "caption": "", "sizePct": 100})
        self._llenar_imagenes(it)
        self._marcar()

    def _quitar_imagen(self):
        it = self._item_actual()
        r = self.ls_imgs.currentRow()
        if it is not None and r >= 0:
            del it["imagenes"][r]
            self._llenar_imagenes(it)
            self._marcar()

    # ----- vistas previas de documentos
    def _al_cambiar_tab(self, indice):
        b = self.grupo_nav.button(indice)
        if b is not None and not b.isChecked():
            b.setChecked(True)
        if indice in (PAG_PRESUPUESTO, PAG_EETT):
            self._refrescar_documentos()
        elif indice == PAG_GANTT:
            self.pag_gantt.refrescar()
        elif indice == PAG_DOCS:
            self.pag_docs.refrescar()
        elif indice == PAG_OBS:
            self.pag_obs.refrescar()

    def _refrescar_documentos(self):
        docs = self.datos[modelo.CLAVE_SSPP]["documentos"]
        self.lbl_hoja_pres.setText(papel.descripcion(docs["presupuesto"]))
        self.lbl_hoja_eett.setText(papel.descripcion(docs["eett"]))
        self.vista_pres.setHtml(_html_presupuesto(self.datos))
        self.vista_eett.setHtml(_html_eett(self.datos))

    # ====================================================== archivo / PDF
    def _marcar(self, agrupar: bool = False):
        """Se llama después de cada cambio. agrupar=True junta las teclas
        seguidas en un solo paso de deshacer."""
        if not self._cargando:
            self.modificado = True
            self._pendiente_autoguardar = True
            self.historial.registrar(self.datos, agrupar)
            self._actualizar_titulo()
            self._estado_deshacer()
            self._actualizar_resumen()

    def _estado_deshacer(self):
        self.acc_deshacer.setEnabled(self.historial.puede_deshacer())
        self.acc_rehacer.setEnabled(self.historial.puede_rehacer())

    def _reiniciar_historial(self):
        self.historial.reiniciar(self.datos)
        self._estado_deshacer()

    def _restaurar(self, datos):
        if datos is None:
            return
        fila = self.tb_items.currentRow()
        self.datos = datos
        self.modificado = True
        self._pendiente_autoguardar = True
        self._cargar_en_pantalla(fila if fila >= 0 else 0)
        self._estado_deshacer()

    def deshacer(self):
        self._restaurar(self.historial.deshacer())
        self.statusBar().showMessage("Deshacer", 1500)

    def rehacer(self):
        self._restaurar(self.historial.rehacer())
        self.statusBar().showMessage("Rehacer", 1500)

    def _actualizar_titulo(self):
        nombre = os.path.basename(self.ruta) if self.ruta else "Proyecto nuevo"
        self.setWindowTitle(f"SSPP — {nombre}{' *' if self.modificado else ''}")

    def _confirmar_descarte(self) -> bool:
        if not self.modificado:
            return True
        r = QMessageBox.question(self, "Cambios sin guardar",
                                 "Hay cambios sin guardar. ¿Guardar antes de continuar?",
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if r == QMessageBox.Save:
            return self.guardar()
        if r == QMessageBox.Discard:
            self._descartar_autoguardado()
            return True
        return False

    def nuevo(self):
        if self._confirmar_descarte():
            self.datos = modelo.proyecto_en_blanco()
            self.ruta = None
            self.modificado = False
            self._descartar_autoguardado()
            self._cargar_en_pantalla()
            self._reiniciar_historial()

    def abrir(self):
        if not self._confirmar_descarte():
            return
        ruta, _ = QFileDialog.getOpenFileName(self, "Abrir proyecto", "", "Proyecto (*.json)")
        if ruta:
            self._abrir_ruta(ruta)

    def _abrir_ruta(self, ruta):
        try:
            self.datos = modelo.abrir(ruta)
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo abrir", str(e))
            return
        self._descartar_autoguardado()
        self.ruta = ruta
        self.modificado = False
        self._cargar_en_pantalla()
        self._reiniciar_historial()
        agregar_reciente(ruta)
        self.statusBar().showMessage(f"Abierto: {ruta}", 5000)

    def guardar(self) -> bool:
        if not self.ruta:
            return self.guardar_como()
        bak = None
        try:
            # Respaldo .bak de la versión anterior (Plan 03, punto 2)
            bak = respaldo.crear_respaldo(self.ruta, self._n_respaldos())
        except Exception as e:  # noqa: BLE001  (un respaldo fallido no impide guardar)
            self.statusBar().showMessage(f"Aviso: no se pudo crear el respaldo .bak ({e})", 8000)
        try:
            modelo.guardar(self.datos, self.ruta)
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo guardar", str(e))
            return False
        self.modificado = False
        self._descartar_autoguardado()
        self._actualizar_titulo()
        agregar_reciente(self.ruta)
        extra = "  (versión anterior respaldada en respaldos_SSPP)" if bak else ""
        self.statusBar().showMessage(f"Guardado: {self.ruta}{extra}", 5000)
        return True

    def guardar_como(self) -> bool:
        sugerido = (self.datos["proyecto"].get("nombre") or "proyecto")[:60] + ".json"
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar proyecto", sugerido, "Proyecto (*.json)")
        if not ruta:
            return False
        self.ruta = ruta
        return self.guardar()

    def exportar_sigo(self):
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar copia para SIGO",
                                              "copia_para_SIGO.json", "JSON (*.json)")
        if ruta:
            modelo.exportar_para_sigo(self.datos, ruta)
            self.statusBar().showMessage(f"Copia para SIGO guardada: {ruta}", 6000)

    def _exportar_pdf_actual(self):
        i = self.paginas.currentIndex()
        self.exportar({PAG_EETT: "eett", PAG_GANTT: "gantt"}.get(i, "presupuesto"), "pdf")

    def _accion_edicion(self, tipo):
        w = QApplication.focusWidget()
        if w is self.tb_items or (w is not None and self.tb_items.isAncestorOf(w)
                                  and self.tb_items.state() != QAbstractItemView.EditingState):
            {"cut": self.cortar_partidas, "copy": self.copiar_partidas,
             "paste": self.pegar_partidas, "delete": self.eliminar_partidas,
             "selectAll": self.tb_items.selectAll}[tipo]()
            return
        if tipo == "delete":
            if hasattr(w, "del_"):
                w.del_()
            elif hasattr(w, "textCursor"):
                w.textCursor().removeSelectedText()
            return
        if w is not None and hasattr(w, tipo):
            getattr(w, tipo)()

    def _mostrar_atajos(self):
        filas = [
            ("<b>Archivo</b>", ""), ("Ctrl+N", "Nuevo proyecto"), ("Ctrl+O", "Abrir"),
            ("Ctrl+S", "Guardar"), ("Ctrl+Shift+S", "Guardar como"),
            ("Ctrl+P", "Exportar PDF (presupuesto o EETT según la pestaña)"),
            ("<b>Edición</b>", ""), ("Ctrl+Z", "Deshacer"), ("Ctrl+Y  /  Ctrl+Shift+Z", "Rehacer"),
            ("Ctrl+C  /  Ctrl+Insert", "Copiar"), ("Ctrl+X  /  Shift+Supr", "Cortar"),
            ("Ctrl+V  /  Shift+Insert", "Pegar"), ("Ctrl+A", "Seleccionar todo"),
            ("Supr", "Eliminar (en la tabla: las partidas seleccionadas)"),
            ("<b>Tabla de partidas</b>", ""),
            ("F2  o  doble clic", "Editar la celda"), ("Enter", "Confirmar lo escrito"),
            ("Esc", "Cancelar lo escrito en la celda"),
            ("Shift+clic / Ctrl+clic", "Seleccionar varias partidas"),
            ("Ctrl+C → Ctrl+V", "Copiar partidas (también se pegan en Excel)"),
            ("Pegar desde Excel", "Columnas: código, designación, unidad, cantidad, P.U."),
            ("<b>Ayuda</b>", ""), ("F1", "Esta lista"),
        ]
        html = "<table cellpadding=3>" + "".join(
            f"<tr><td colspan=2><br>{a}</td></tr>" if not b else
            f"<tr><td><code>{a}</code></td><td>{b}</td></tr>" for a, b in filas) + "</table>"
        QMessageBox.information(self, "Atajos de teclado — SSPP", html)

    # ----- recientes, revisión, búsqueda, ir a partida
    def _llenar_recientes(self):
        import os
        self.menu_recientes.clear()
        lista = recientes()
        if not lista:
            self.menu_recientes.addAction("(vacío)").setEnabled(False)
        for ruta in lista:
            a = self.menu_recientes.addAction(os.path.basename(ruta) + "   —   " + os.path.dirname(ruta))
            a.setEnabled(os.path.exists(ruta))
            a.triggered.connect(lambda _=False, r=ruta: self._abrir_reciente(r))

    def _abrir_reciente(self, ruta):
        if self._confirmar_descarte():
            self._abrir_ruta(ruta)

    def ir_a_partida(self, item_id):
        for k, it in enumerate(self.datos["items"]):
            if it.get("id") == item_id:
                self.paginas.setCurrentIndex(PAG_PARTIDAS)
                self.tb_items.clearSelection()
                self.tb_items.setCurrentCell(k, COL_NOM)
                self.tb_items.selectRow(k)
                self.tb_items.scrollToItem(self.tb_items.item(k, COL_NOM))
                self.activateWindow()
                self.ed_desc.setFocus()
                return True
        return False

    def verificar_instalacion(self):
        from PySide6.QtWidgets import QApplication as _QA
        from .autoprueba import ejecutar
        _QA.setOverrideCursor(Qt.WaitCursor)
        try:
            res, texto = ejecutar()
        finally:
            _QA.restoreOverrideCursor()
        bien = all(ok for ok, _ in res)
        caja = QMessageBox(self)
        caja.setWindowTitle("Verificar instalación")
        caja.setIcon(QMessageBox.Information if bien else QMessageBox.Warning)
        caja.setText(texto.split("\n")[0])
        caja.setInformativeText("Todo funciona correctamente." if bien else
                                "Hay pruebas con error. Mándale a Claude una captura del detalle.")
        caja.setDetailedText(texto)
        b_carpeta = caja.addButton("Abrir carpeta de archivos", QMessageBox.ActionRole)
        caja.addButton(QMessageBox.Close)
        caja.exec()
        if caja.clickedButton() is b_carpeta:
            import os
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(texto.split("Archivos generados en: ")[1].split("\n")[0] + "/x")))

    def abrir_versiones(self):
        from .dialogos import DialogoVersiones
        DialogoVersiones(self).exec()

    def vista_previa(self, doc: str):
        from .vista_previa import VistaPrevia
        self._vistas = getattr(self, "_vistas", {})
        vp = self._vistas.get(doc)
        if vp is None:
            vp = VistaPrevia(self, doc)
            self._vistas[doc] = vp
        vp.actualizar()
        vp.show()
        vp.raise_()

    def revisar_proyecto(self):
        from . import revision
        from .dialogos import DialogoRevision
        dlg = DialogoRevision(self, revision.revisar(self.datos))
        dlg.setModal(False)
        dlg.show()
        self._dlg_revision = dlg

    def abrir_buscar(self):
        from .dialogos import DialogoBuscar
        if getattr(self, "_dlg_buscar", None) is None:
            self._dlg_buscar = DialogoBuscar(self)
        self._dlg_buscar.show()
        self._dlg_buscar.raise_()
        self._dlg_buscar.ed_buscar.setFocus()
        self._dlg_buscar.ed_buscar.selectAll()

    def _revisar_antes_de_exportar(self) -> bool:
        """Si hay errores, los muestra y pregunta si exportar igual."""
        from . import revision
        from .dialogos import DialogoRevision
        avisos = revision.revisar(self.datos)
        errores = [a for a in avisos if a["nivel"] == revision.ERROR]
        if not errores:
            if avisos:
                self.statusBar().showMessage(f"{len(avisos)} aviso(s) pendientes — Revisar (F7) para verlos", 6000)
            return True
        dlg = DialogoRevision(self, errores, pregunta_exportar=True)
        return dlg.exec() == QDialog.Accepted

    def exportar_pdf(self, doc: str):
        self.exportar(doc, "pdf")

    def exportar(self, doc: str, formato: str):
        """doc: presupuesto | eett | gantt · formato: pdf | docx | xlsx"""
        from . import word
        from . import excel
        titulos = {"presupuesto": "Presupuesto", "eett": "Especificaciones técnicas", "gantt": "Carta Gantt",
                   "itemizado": "Itemizado"}
        if doc == "gantt" and not any(it.get("ganttSemanas") for it in self.datos["items"]):
            if QMessageBox.question(self, "Carta Gantt vacía",
                                    "Ninguna partida tiene semanas asignadas todavía. ¿Exportar igual?") \
                    != QMessageBox.Yes:
                return
        if doc != "gantt" and not self._revisar_antes_de_exportar():
            return
        docs = self.datos[modelo.CLAVE_SSPP]["documentos"]
        conf_doc = "presupuesto" if doc == "itemizado" else doc
        if formato in ("pdf", "docx"):
            dlg = DialogoHoja(docs[conf_doc], titulos[doc], self)
            if formato == "docx":
                dlg.setWindowTitle(f"Tamaño de hoja del Word — {titulos[doc]}")
                dlg.findChild(QDialogButtonBox).button(QDialogButtonBox.Ok).setText("Generar Word")
            if dlg.exec() != QDialog.Accepted:
                return
            docs[conf_doc].update(dlg.resultado())
            self._marcar()
            self._refrescar_documentos()
        base = (self.datos["proyecto"].get("nombre") or "proyecto")[:50].strip()
        base = "".join(c for c in base if c not in '<>:"/\\|?*')
        filtro = {"pdf": "PDF (*.pdf)", "docx": "Word (*.docx)", "xlsx": "Excel (*.xlsx)"}[formato]
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar", f"{titulos[doc]} - {base}.{formato}", filtro)
        if not ruta:
            return
        funciones = {
            ("presupuesto", "pdf"): pdf.generar_presupuesto, ("eett", "pdf"): pdf.generar_eett,
            ("gantt", "pdf"): gantt.generar_pdf, ("gantt", "xlsx"): gantt.generar_excel,
            ("presupuesto", "docx"): word.exportar_presupuesto, ("eett", "docx"): word.exportar_eett,
            ("presupuesto", "xlsx"): excel.exportar_presupuesto,
            ("itemizado", "pdf"): pdf.generar_itemizado, ("itemizado", "docx"): word.exportar_itemizado,
            ("itemizado", "xlsx"): excel.exportar_itemizado,
        }
        try:
            funciones[(doc, formato)](self.datos, ruta)
        except PermissionError:
            QMessageBox.critical(self, "No se pudo guardar",
                                 "El archivo está abierto en otro programa. Ciérralo e intenta de nuevo.")
            return
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "Error al exportar", str(e))
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(ruta))

    def exportar_expediente(self):
        from . import expediente
        base = "".join(c for c in (self.datos["proyecto"].get("nombre") or "proyecto")[:50] if c not in '<>:"/\\|?*')
        ruta, _ = QFileDialog.getSaveFileName(self, "Expediente ZIP", f"Expediente - {base}.zip", "ZIP (*.zip)")
        if not ruta:
            return
        try:
            faltan = expediente.crear_zip(self.datos, ruta)
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "Error al crear el expediente", str(e))
            return
        msg = f"Expediente guardado:\n{ruta}"
        if faltan:
            msg += f"\n\nNo se incluyeron {len(faltan)} archivo(s) sin contenido (vienen de SIGO)."
        QMessageBox.information(self, "Expediente listo", msg)

    def importar_excel(self):
        from . import excel
        from .dialogos import DialogoImportarExcel
        ruta, _ = QFileDialog.getOpenFileName(self, "Importar presupuesto desde Excel", "", "Excel (*.xlsx *.xlsm)")
        if not ruta:
            return
        try:
            hojas = excel.leer_hojas(ruta)
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo leer el Excel", str(e))
            return
        dlg = DialogoImportarExcel(hojas, bool(self.datos["items"]), self)
        if dlg.exec() != QDialog.Accepted or not dlg.items:
            return
        if dlg.reemplazar():
            self.datos["items"] = dlg.items
        else:
            self.datos["items"].extend(dlg.items)
        self._renumerar_si_corresponde()
        self._marcar()
        self._cargar_en_pantalla(0)
        self.paginas.setCurrentIndex(PAG_PARTIDAS)
        self.statusBar().showMessage(f"{len(dlg.items)} filas importadas desde Excel — Ctrl+Z para deshacer", 5000)

    def importar_word(self):
        from . import word
        from .dialogos import DialogoImportarWord
        ruta, _ = QFileDialog.getOpenFileName(self, "Importar EETT desde Word", "", "Word (*.docx)")
        if not ruta:
            return
        try:
            nuevos = word.importar_eett(ruta)
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo leer el Word", str(e))
            return
        if not nuevos:
            QMessageBox.information(self, "Sin partidas",
                                    "No se encontraron títulos de partida. SSPP busca títulos que empiezan con "
                                    "número o letra (1, 1.1, A…) o que usan los estilos Título 1, 2, 3 de Word.")
            return
        dlg = DialogoImportarWord(nuevos, bool(self.datos["items"]), self)
        if dlg.exec() != QDialog.Accepted:
            return
        if dlg.reemplazar():
            self.datos["items"] = nuevos
        else:
            self.datos["items"].extend(nuevos)
        self._renumerar_si_corresponde()
        self._marcar()
        self._cargar_en_pantalla(0)
        self.paginas.setCurrentIndex(PAG_PARTIDAS)
        self.statusBar().showMessage(f"{len(nuevos)} partidas importadas desde Word — Ctrl+Z para deshacer", 5000)

    # ====================================================== actualizaciones (Plan 03, punto 3)
    @staticmethod
    def _buscar_al_abrir() -> bool:
        v = QSettings("SSPP", "SSPP").value("buscarActualizaciones", True)
        return v not in (False, "false", "0", 0)

    def _buscar_actualizacion(self, manual: bool):
        from . import actualizar
        if not actualizar.disponible():
            if manual:
                QMessageBox.information(
                    self, "Buscar actualizaciones",
                    "Esta copia de SSPP no está conectada a GitHub (o falta Git), así que no puede "
                    f"actualizarse sola.\n\nCarpeta del programa: {carpeta_programa()}")
            return
        if manual:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                info = actualizar.buscar(omitir=QSettings("SSPP", "SSPP").value("omitirCommit", "") or "")
            finally:
                QApplication.restoreOverrideCursor()
            if info:
                self._ofrecer_actualizacion(info)
            else:
                QMessageBox.information(self, "Buscar actualizaciones",
                                        f"Ya tienes la última versión (SSPP {__version__}), "
                                        "o no hay conexión a internet.")
            return
        self._avisador.buscar(QSettings("SSPP", "SSPP").value("omitirCommit", "") or "")

    def _ofrecer_actualizacion(self, info: dict):
        from . import actualizar
        nueva = info.get("version") or "nueva"
        cambios = "".join(f"<li>{escape(c)}</li>" for c in info.get("cambios", [])[:12])
        caja = QMessageBox(self)
        caja.setWindowTitle("Actualización disponible")
        caja.setIcon(QMessageBox.Information)
        caja.setText(f"<b>Hay una versión nueva de SSPP: {escape(nueva)}</b> "
                     f"(tienes la {escape(__version__)}).<br><br>Qué cambió:<ul>{cambios}</ul>"
                     "Para actualizar, SSPP se cerrará y se volverá a abrir solo "
                     "(si hay cambios sin guardar, primero te preguntará).")
        b_si = caja.addButton("Actualizar ahora", QMessageBox.AcceptRole)
        caja.addButton("Después", QMessageBox.RejectRole)
        caja.exec()
        if caja.clickedButton() is not b_si:
            return
        if not self._confirmar_descarte():
            return
        ok, msg, previo = actualizar.actualizar()
        if not ok:
            QMessageBox.warning(self, "Actualización", msg)
            return
        cfg = QSettings("SSPP", "SSPP")
        cfg.setValue("commitAnterior", previo)
        cfg.setValue("omitirCommit", "")
        ruta = self.ruta
        self.modificado = False
        actualizar.reiniciar(ruta)
        self.close()

    def _volver_version_anterior(self):
        from . import actualizar
        cfg = QSettings("SSPP", "SSPP")
        previo = cfg.value("commitAnterior", "") or ""
        if not actualizar.disponible() or not previo:
            QMessageBox.information(self, "Volver a la versión anterior",
                                    "No hay una versión anterior registrada. Esta opción queda "
                                    "disponible después de actualizar desde SSPP.")
            return
        ver = actualizar.version_de(carpeta_programa(), previo) or "anterior"
        r = QMessageBox.question(
            self, "Volver a la versión anterior",
            f"¿Volver a SSPP {ver}? Tus proyectos no se tocan; solo cambia el programa.\n\n"
            "No se te volverá a ofrecer la versión actual; sí las que salgan después.\n"
            "SSPP se cerrará y se volverá a abrir.")
        if r != QMessageBox.Yes or not self._confirmar_descarte():
            return
        actual = actualizar.commit_actual(carpeta_programa())
        ok, msg = actualizar.volver_a(None, previo)
        if not ok:
            QMessageBox.warning(self, "Volver a la versión anterior", msg)
            return
        cfg.setValue("omitirCommit", actual)
        cfg.setValue("commitAnterior", "")
        ruta = self.ruta
        self.modificado = False
        actualizar.reiniciar(ruta)
        self.close()

    def closeEvent(self, ev):
        if self._confirmar_descarte():
            self.timer_autoguardado.stop()
            self._descartar_autoguardado()
            ev.accept()
        else:
            ev.ignore()

    # ====================================================== autoguardado y respaldos (Plan 03, 1 y 2)
    @staticmethod
    def _ajuste(clave, defecto):
        try:
            return int(QSettings("SSPP", "SSPP").value(clave, defecto))
        except (TypeError, ValueError):
            return defecto

    def _minutos_autoguardado(self) -> int:
        return self._ajuste("autoguardadoMin", respaldo.MINUTOS_POR_DEFECTO)

    def _n_respaldos(self) -> int:
        return self._ajuste("respaldosBak", respaldo.RESPALDOS_POR_DEFECTO)

    def _programar_autoguardado(self):
        minutos = self._minutos_autoguardado()
        if minutos > 0:
            self.timer_autoguardado.start(minutos * 60 * 1000)
        else:
            self.timer_autoguardado.stop()

    def _autoguardar(self):
        if not (self.modificado and self._pendiente_autoguardar):
            return
        try:
            self.autoguardado.guardar(self.datos, self.ruta)
            self._pendiente_autoguardar = False
            self.statusBar().showMessage("Autoguardado (copia de seguridad, el proyecto aún no está guardado)", 3000)
        except Exception as e:  # noqa: BLE001
            self.statusBar().showMessage(f"No se pudo autoguardar: {e}", 6000)

    def _descartar_autoguardado(self):
        self._pendiente_autoguardar = False
        self.autoguardado.borrar()

    def cargar_recuperado(self, info: dict) -> bool:
        """Carga un autoguardado en la ventana. El proyecto queda «sin guardar» (con *)
        para que la persona decida guardarlo."""
        try:
            datos = modelo.normalizar(respaldo.cargar(info["archivo"]))
            modelo.asegurar_documentos(datos)
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo recuperar", str(e))
            return False
        self.datos = datos
        ruta = info.get("rutaProyecto")
        self.ruta = ruta if ruta and os.path.isdir(os.path.dirname(ruta)) else None
        self.modificado = True
        self._cargar_en_pantalla()
        self._reiniciar_historial()
        # La copia recuperada pasa a ser el autoguardado de esta sesión
        self.autoguardado.guardar(self.datos, self.ruta)
        respaldo.borrar(info["archivo"])
        QMessageBox.information(
            self, "Proyecto recuperado",
            "Se recuperó el trabajo del " + info.get("fecha", "").replace("T", " a las ") + ".\n\n"
            "Revísalo y presiona Guardar (Ctrl+S) para conservarlo."
            + (f"\nSe guardará en: {self.ruta}" if self.ruta else "\nEra un proyecto nuevo: elige dónde guardarlo."))
        return True

    def recuperar_autoguardado(self):
        from .dialogos import DialogoRecuperar
        lista = respaldo.huerfanos(excluir=[self.autoguardado.ruta])
        if not lista:
            QMessageBox.information(self, "Recuperar autoguardado",
                                    "No hay trabajo pendiente de recuperar: SSPP se cerró bien la última vez.")
            return
        dlg = DialogoRecuperar(lista, self)
        if dlg.exec() and dlg.elegido and self._confirmar_descarte():
            self.cargar_recuperado(dlg.elegido)

    def restaurar_respaldo(self):
        from .dialogos import DialogoRespaldos
        if not self.ruta:
            QMessageBox.information(self, "Respaldos", "Este proyecto aún no se ha guardado, así que no tiene respaldos.\n"
                                    "Los respaldos se crean en la carpeta «respaldos_SSPP», junto al archivo del proyecto, "
                                    "cada vez que se guarda encima.")
            return
        dlg = DialogoRespaldos(self.ruta, self)
        if not dlg.exec() or not dlg.elegido:
            return
        if not self._confirmar_descarte():
            return
        try:
            datos = modelo.abrir(dlg.elegido)
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo abrir el respaldo", str(e))
            return
        self.datos = datos
        self.modificado = True
        self._pendiente_autoguardar = True
        self._cargar_en_pantalla()
        self._reiniciar_historial()
        QMessageBox.information(self, "Respaldo abierto",
                                "Se abrió el respaldo. Si lo guardas (Ctrl+S), reemplaza al proyecto actual "
                                "(la versión actual queda a su vez respaldada).\n"
                                "Si solo querías mirarlo, usa «Guardar como…» con otro nombre.")

    def opciones_respaldo(self):
        from .dialogos import DialogoOpcionesRespaldo
        dlg = DialogoOpcionesRespaldo(self._minutos_autoguardado(), self._n_respaldos(), self.ruta, self)
        if dlg.exec():
            minutos, n = dlg.valores()
            QSettings("SSPP", "SSPP").setValue("autoguardadoMin", minutos)
            QSettings("SSPP", "SSPP").setValue("respaldosBak", n)
            self._programar_autoguardado()
            self.statusBar().showMessage("Opciones guardadas", 3000)


# ===========================================================================
# Pegar partidas desde texto (por ejemplo, filas copiadas de Excel)
# ===========================================================================
def _partidas_desde_texto(texto: str) -> list[dict]:
    """Cada línea es una partida. Columnas separadas por tabulador:
    código, designación, unidad, cantidad, precio unitario (el resto se ignora).
    Si la línea no tiene tabuladores, todo el texto va a la designación."""
    nuevos = []
    for linea in texto.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if not linea.strip():
            continue
        cols = [c.strip() for c in linea.split("\t")]
        it = modelo.item_en_blanco()
        if len(cols) == 1:
            it["nombre"] = cols[0]
        else:
            cols += [""] * (5 - len(cols))
            it["codigo"], it["nombre"], it["unidad"] = cols[0], cols[1], cols[2]
            it["cantidad"] = modelo.leer_numero(cols[3])
            it["valorUnitario"] = modelo.leer_numero(cols[4])
        nuevos.append(it)
    return nuevos


# ===========================================================================
# Utilidades de imagen
# ===========================================================================
def _pixmap_desde_dataurl(data_url):
    if not data_url or "," not in str(data_url):
        return None
    try:
        crudo = base64.b64decode(str(data_url).split(",", 1)[1])
    except Exception:  # noqa: BLE001
        return None
    pm = QPixmap()
    return pm if pm.loadFromData(crudo) else None


def _dataurl_desde_archivo(ruta, lado_max, formato="JPEG"):
    img = QImage(ruta)
    if img.isNull():
        return None
    if max(img.width(), img.height()) > lado_max:
        img = img.scaled(lado_max, lado_max, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, formato, 85)
    mime = "image/png" if formato == "PNG" else "image/jpeg"
    return f"data:{mime};base64," + base64.b64encode(bytes(ba)).decode("ascii")


# ===========================================================================
# Vistas previas en pantalla (HTML simple)
# ===========================================================================
def _html_presupuesto(datos):
    items = datos["items"]
    filas = []
    for it in items:
        if not modelo.es_codigo_numerico(it.get("codigo")):
            continue
        nv = modelo.nivel(it["codigo"])
        nombre = "&nbsp;" * (nv * 4) + escape(it.get("nombre", ""))
        if modelo.es_partida(it):
            filas.append(
                f"<tr><td>{escape(it['codigo'])}</td><td>{nombre}</td>"
                f"<td>{escape(it.get('unidad', ''))}</td>"
                f"<td align=right>{modelo.fmt_cantidad(it['cantidad'])}</td>"
                f"<td align=right>{modelo.fmt_dinero(it['valorUnitario'])}</td>"
                f"<td align=right>{modelo.fmt_dinero(modelo.total_item(it))}</td></tr>")
        else:
            # Títulos sin monto (decisión del usuario: no mostrar subtotales de capítulo)
            filas.append(
                f"<tr style='background:#D9D9D9'><td><b>{escape(it['codigo'])}</b></td>"
                f"<td colspan=5><b>{nombre}</b></td></tr>")
    t = modelo.totales(datos)
    p = datos["proyecto"]
    tot = [("Valor neto", t["neto"]), (f"Gastos generales ({p.get('ggPct')}%)", t["gg"]),
           ("Subtotal + gastos generales", t["sub1"]), (f"Utilidades ({p.get('utPct')}%)", t["ut"]),
           ("Subtotal + GG + utilidades", t["sub2"]), (f"IVA ({p.get('ivaPct')}%)", t["iva"]),
           ("<b>TOTAL PRESUPUESTO</b>", t["total"])]
    filas_tot = ""
    for k, (e, v) in enumerate(tot):
        es_total = "TOTAL" in e
        borde = "border-top:2px solid #000;" if es_total else "border-bottom:1px solid #D5DCE4;"
        estilo = f"style='{borde}{'font-size:11pt;' if es_total else ''}'"
        filas_tot += (f"<tr><td colspan=2 style='border:none'></td>"
                      f"<td colspan=3 {estilo}>{e}</td>"
                      f"<td align=right {estilo}>{'<b>' if es_total else ''}{modelo.fmt_dinero(v)}"
                      f"{'</b>' if es_total else ''}</td></tr>")
    monto = p.get("montoDisponible")
    aviso = ""
    if monto:
        dif = monto - t["total"]
        color = "#15803d" if dif >= 0 else "#b91c1c"
        aviso = (f"<p style='color:{color}'><b>Monto disponible:</b> {modelo.fmt_dinero(monto)} — "
                 f"{'sobran' if dif >= 0 else 'faltan'} {modelo.fmt_dinero(abs(dif))}</p>")
    return (f"<h2>{escape(modelo.titulo_presupuesto(datos).upper())} — {escape(p.get('nombre') or '')}</h2>"
            "<table border=1 cellspacing=0 cellpadding=4 width='100%' style='border-collapse:collapse'>"
            "<tr><th>ITEM</th><th>DESCRIPCIÓN</th>"
            "<th>UNIDAD</th><th>CANT. OBRAS<br>CONTRAT.</th><th>PRECIO<br>UNITARIO ($)</th><th>TOTAL ($)</th></tr>"
            + "".join(filas) + "</table>"
            "<table cellspacing=0 cellpadding=4 width='100%'>"
            "<tr><td width='54%'></td><td width='0%'></td><td colspan=3 width='32%'></td><td width='14%'></td></tr>"
            + filas_tot + "</table>" + aviso)


def _html_descripcion(it):
    from . import tablas
    salida = []
    for sg in tablas.segmentos(it.get("descripcion") or "", it.get("tablasFormato")):
        if sg["tipo"] == "texto":
            salida.append(f"<p>{escape(sg['texto'])}</p>")
        elif sg["tipo"] == "lista":
            salida.append(f"<p style='margin-left:16px'>• {escape(sg['texto'])}</p>")
        elif sg["tipo"] == "tabla":
            fmt, tapadas = sg["fmt"], tablas.cubiertas(sg["fmt"])
            spans = {(r, c): (rs, cs) for r, c, rs, cs in fmt.get("combinadas", [])}
            filas = []
            for r, fila in enumerate(sg["celdas"]):
                celdas = []
                for c, v in enumerate(fila):
                    if (r, c) in tapadas:
                        continue
                    rs, cs = spans.get((r, c), (1, 1))
                    al = {"centro": "center", "derecha": "right"}.get(tablas.alineacion(fmt, r, c), "left")
                    bg = tablas.sombreado(fmt, r, c)
                    txt = escape(v)
                    if tablas.es_negrita(fmt, r, c):
                        txt = f"<b>{txt}</b>"
                    celdas.append(f"<td rowspan={rs} colspan={cs} align={al}"
                                  + (f" bgcolor='#{bg}'" if bg else "") + f">{txt}</td>")
                filas.append("<tr>" + "".join(celdas) + "</tr>")
            salida.append("<table border=1 cellspacing=0 cellpadding=4>" + "".join(filas) + "</table>")
    return "".join(salida)


def _html_eett(datos):
    partes = [f"<h2>Especificaciones técnicas — {escape(datos['proyecto'].get('nombre') or '')}</h2>"]
    for it in datos["items"]:
        if not (it.get("nombre") or it.get("descripcion")):
            continue
        nv = min(modelo.nivel_eett(it.get("codigo")), 2)
        tam = (4, 5, 6)[nv]
        tit = escape(f"{it.get('codigo', '')}  {it.get('nombre', '')}")
        if it.get("unidad"):
            tit += f"  ({escape(it['unidad'])})"
        partes.append(f"<h{tam}>{tit}</h{tam}>")
        if it.get("descripcion"):
            partes.append(_html_descripcion(it))
        n = len(it.get("imagenes") or [])
        if n:
            partes.append(f"<p style='color:#666'><i>[{n} imagen(es)]</i></p>")
    return "".join(partes)
