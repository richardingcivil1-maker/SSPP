"""Diálogos: biblioteca de partidas y revisión al importar Word."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QRadioButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout)

from . import estilo, modelo


class DialogoBiblioteca(QDialog):
    def __init__(self, lista: list[dict], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Insertar desde la biblioteca de partidas")
        self.resize(820, 520)
        self.lista = lista
        lay = QVBoxLayout(self)
        self.buscar = QLineEdit()
        self.buscar.setPlaceholderText("Buscar por designación o capítulo…")
        self.buscar.textChanged.connect(self._filtrar)
        lay.addWidget(self.buscar)
        self.tabla = QTableWidget(0, 4)
        self.tabla.setHorizontalHeaderLabels(["Capítulo", "Designación", "Un.", "P. Unitario"])
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabla.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.tabla.doubleClicked.connect(self.accept)
        lay.addWidget(self.tabla)
        ayuda = QLabel("Selecciona una o varias (Ctrl+clic) y presiona Insertar. Se agregan debajo de la "
                       "partida seleccionada, con cantidad 0 para que la completes.")
        ayuda.setObjectName("ayuda")
        ayuda.setWordWrap(True)
        lay.addWidget(ayuda)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Insertar")
        bb.button(QDialogButtonBox.Cancel).setText("Cancelar")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._visibles: list[dict] = []
        self._filtrar("")

    def _filtrar(self, texto):
        t = (texto or "").strip().upper()
        self._visibles = [p for p in self.lista
                          if not t or t in p["nombre"].upper() or t in (p.get("categoria") or "").upper()]
        self.tabla.setRowCount(len(self._visibles))
        for r, p in enumerate(self._visibles):
            for c, v in enumerate((p.get("categoria") or "", p["nombre"], p.get("unidad") or "",
                                   modelo.fmt_dinero(p.get("valorUnitario")))):
                it = QTableWidgetItem(v)
                if c == 3:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                it.setToolTip(p.get("descripcion", "")[:500])
                self.tabla.setItem(r, c, it)

    def elegidas(self) -> list[dict]:
        filas = sorted({i.row() for i in self.tabla.selectedIndexes()})
        return [self._visibles[f] for f in filas]


class DialogoImportarWord(QDialog):
    """Muestra lo que se leyó del Word para revisarlo antes de cargarlo."""

    def __init__(self, items: list[dict], hay_partidas: bool, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Revisar lo importado desde Word")
        self.resize(900, 600)
        lay = QVBoxLayout(self)
        n_img = sum(len(i.get("imagenes") or []) for i in items)
        info = QLabel(f"Se encontraron <b>{len(items)}</b> partidas/títulos y <b>{n_img}</b> imágenes. "
                      "Revisa que los códigos, nombres y unidades estén bien. Lo que esté mal se puede "
                      "corregir después en la tabla.")
        info.setWordWrap(True)
        lay.addWidget(info)
        t = QTableWidget(len(items), 5)
        t.setHorizontalHeaderLabels(["Código", "Designación", "Un.", "Descripción (inicio)", "Imágenes"])
        t.verticalHeader().setVisible(False)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        t.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        from PySide6.QtGui import QBrush, QColor
        for r, it in enumerate(items):
            desc = " ".join(str(it.get("descripcion") or "").split())
            for c, v in enumerate((it["codigo"], it["nombre"], it.get("unidad") or "",
                                   desc[:120] + ("…" if len(desc) > 120 else ""),
                                   str(len(it.get("imagenes") or [])) or "")):
                celda = QTableWidgetItem(v)
                if not desc and c == 3:
                    celda.setText("(sin descripción)")
                if modelo.es_partida(it) is False and not it.get("unidad"):
                    celda.setBackground(QBrush(QColor(estilo.TITULO_N0)))
                t.setItem(r, c, celda)
        lay.addWidget(t, 1)
        fila = QHBoxLayout()
        self.rb_reemplazar = QRadioButton("Reemplazar todas las partidas del proyecto")
        self.rb_agregar = QRadioButton("Agregar al final de las partidas actuales")
        (self.rb_agregar if hay_partidas else self.rb_reemplazar).setChecked(True)
        fila.addWidget(self.rb_reemplazar)
        fila.addWidget(self.rb_agregar)
        fila.addStretch()
        lay.addLayout(fila)
        nota = QLabel("Las cantidades y precios quedan vacíos: complétalos en la tabla de partidas. "
                      "Se puede deshacer con Ctrl+Z.")
        nota.setObjectName("ayuda")
        lay.addWidget(nota)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Importar")
        bb.button(QDialogButtonBox.Cancel).setText("Cancelar")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def reemplazar(self) -> bool:
        return self.rb_reemplazar.isChecked()


# ===========================================================================
# Revisión del proyecto
# ===========================================================================
class DialogoRevision(QDialog):
    def __init__(self, ventana, avisos: list[dict], pregunta_exportar: bool = False):
        super().__init__(ventana)
        from PySide6.QtGui import QBrush, QColor
        self.v = ventana
        self.avisos = avisos
        self.setWindowTitle("Revisión del proyecto")
        self.resize(780, 460)
        lay = QVBoxLayout(self)
        n_err = sum(1 for a in avisos if a["nivel"] == "error")
        n_av = len(avisos) - n_err
        if not avisos:
            txt = "<b>Todo en orden.</b> No se encontraron problemas."
        else:
            txt = f"<b>{n_err}</b> error(es) y <b>{n_av}</b> aviso(s). Doble clic en una fila para ir a la partida."
        cab = QLabel(txt)
        cab.setWordWrap(True)
        lay.addWidget(cab)
        self.tabla = QTableWidget(len(avisos), 2)
        self.tabla.setHorizontalHeaderLabels(["Tipo", "Detalle"])
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.tabla.setWordWrap(True)
        for r, a in enumerate(avisos):
            t = QTableWidgetItem("Error" if a["nivel"] == "error" else "Aviso")
            t.setForeground(QBrush(QColor("#B42318" if a["nivel"] == "error" else "#B54708")))
            self.tabla.setItem(r, 0, t)
            self.tabla.setItem(r, 1, QTableWidgetItem(a["mensaje"]))
        self.tabla.resizeRowsToContents()
        self.tabla.doubleClicked.connect(self._ir)
        lay.addWidget(self.tabla, 1)
        bb = QDialogButtonBox()
        if pregunta_exportar:
            self.b_exp = bb.addButton("Exportar igual", QDialogButtonBox.AcceptRole)
            bb.addButton("Volver a corregir", QDialogButtonBox.RejectRole)
        else:
            bb.addButton("Cerrar", QDialogButtonBox.RejectRole)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def showEvent(self, ev):
        super().showEvent(ev)
        self.tabla.resizeRowsToContents()

    def _ir(self, indice):
        a = self.avisos[indice.row()]
        if a.get("item_id"):
            self.v.ir_a_partida(a["item_id"])
            if not self.isModal():
                self.raise_()
        elif "Datos y logos" in a["mensaje"]:
            self.v.paginas.setCurrentIndex(0)
        elif a["mensaje"].startswith("Observaciones:"):
            self.v.paginas.setCurrentIndex(6)          # página Observaciones


# ===========================================================================
# Buscar y reemplazar
# ===========================================================================
class DialogoBuscar(QDialog):
    def __init__(self, ventana):
        super().__init__(ventana)
        from PySide6.QtWidgets import QCheckBox, QGridLayout, QPushButton
        self.v = ventana
        self.setWindowTitle("Buscar y reemplazar")
        self.resize(760, 480)
        lay = QVBoxLayout(self)
        g = QGridLayout()
        g.addWidget(QLabel("Buscar:"), 0, 0)
        self.ed_buscar = QLineEdit()
        self.ed_buscar.returnPressed.connect(self.buscar)
        g.addWidget(self.ed_buscar, 0, 1)
        g.addWidget(QLabel("Reemplazar por:"), 1, 0)
        self.ed_reemp = QLineEdit()
        g.addWidget(self.ed_reemp, 1, 1)
        lay.addLayout(g)
        opc = QHBoxLayout()
        self.chk_may = QCheckBox("Distinguir mayúsculas")
        self.chk_pal = QCheckBox("Solo palabras completas")
        self.chk_nom = QCheckBox("Designaciones")
        self.chk_desc = QCheckBox("Especificaciones (EETT)")
        self.chk_nom.setChecked(True)
        self.chk_desc.setChecked(True)
        for c in (self.chk_may, self.chk_pal, self.chk_nom, self.chk_desc):
            opc.addWidget(c)
        opc.addStretch()
        lay.addLayout(opc)
        self.tabla = QTableWidget(0, 4)
        self.tabla.setHorizontalHeaderLabels(["Código", "Dónde", "Veces", "Texto"])
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.tabla.doubleClicked.connect(self._ir)
        lay.addWidget(self.tabla, 1)
        self.lbl = QLabel("")
        self.lbl.setObjectName("ayuda")
        lay.addWidget(self.lbl)
        bot = QHBoxLayout()
        for texto, f in (("Buscar", self.buscar), ("Reemplazar en seleccionadas", self.reemplazar_sel),
                         ("Reemplazar todo", self.reemplazar_todo), ("Cerrar", self.close)):
            b = QPushButton(texto)
            b.clicked.connect(f)
            bot.addWidget(b)
        bot.insertStretch(1)
        lay.addLayout(bot)
        self.resultados: list[tuple] = []

    def _patron(self):
        import re
        t = self.ed_buscar.text()
        if not t:
            return None
        p = re.escape(t)
        if self.chk_pal.isChecked():
            p = r"(?<!\w)" + p + r"(?!\w)"
        return re.compile(p, 0 if self.chk_may.isChecked() else re.IGNORECASE)

    def buscar(self):
        pat = self._patron()
        self.resultados = []
        if pat is None:
            self.tabla.setRowCount(0)
            return
        campos = [("nombre", "Designación")] * self.chk_nom.isChecked() + \
                 [("descripcion", "EETT")] * self.chk_desc.isChecked()
        for it in self.v.datos["items"]:
            for campo, etiqueta in campos:
                texto = str(it.get(campo) or "")
                encontrados = list(pat.finditer(texto))
                if encontrados:
                    m = encontrados[0]
                    ini, fin = max(0, m.start() - 40), min(len(texto), m.end() + 40)
                    contexto = ("…" if ini else "") + " ".join(texto[ini:fin].split()) + ("…" if fin < len(texto) else "")
                    self.resultados.append((it, campo, etiqueta, len(encontrados), contexto))
        self.tabla.setRowCount(len(self.resultados))
        for r, (it, campo, etq, n, ctx) in enumerate(self.resultados):
            for c, v in enumerate((it.get("codigo", ""), etq, str(n), ctx)):
                self.tabla.setItem(r, c, QTableWidgetItem(v))
        total = sum(x[3] for x in self.resultados)
        self.lbl.setText(f"{total} coincidencia(s) en {len(self.resultados)} lugar(es)." if total
                         else "Sin coincidencias.")

    def _reemplazar(self, filas):
        pat = self._patron()
        if pat is None or not filas:
            return
        nuevo = self.ed_reemp.text()
        n = 0
        for r in filas:
            it, campo = self.resultados[r][0], self.resultados[r][1]
            texto, k = pat.subn(lambda m: nuevo, str(it.get(campo) or ""))
            it[campo] = texto
            n += k
        if n:
            self.v._marcar()
            self.v._cargar_en_pantalla(max(self.v.tb_items.currentRow(), 0))
        self.buscar()
        self.lbl.setText(f"{n} reemplazo(s) hechos. Ctrl+Z en la ventana principal para deshacer.")

    def reemplazar_sel(self):
        self._reemplazar(sorted({i.row() for i in self.tabla.selectedIndexes()}))

    def reemplazar_todo(self):
        self._reemplazar(list(range(len(self.resultados))))

    def _ir(self, indice):
        it = self.resultados[indice.row()][0]
        self.v.ir_a_partida(it["id"])


# ===========================================================================
# Inicio: proyectos recientes
# ===========================================================================
class DialogoInicio(QDialog):
    def __init__(self, recientes: list[str], parent=None):
        super().__init__(parent)
        import os
        from PySide6.QtWidgets import QListWidget, QListWidgetItem, QPushButton
        self.setWindowTitle("SSPP — Proyectos recientes")
        self.resize(640, 420)
        self.elegido: str | None = None
        self.accion = "nuevo"
        lay = QVBoxLayout(self)
        t = QLabel("Proyectos recientes")
        t.setObjectName("tituloPagina")
        lay.addWidget(t)
        self.lista = QListWidget()
        for ruta in recientes:
            el = QListWidgetItem(f"{os.path.basename(ruta)}\n{os.path.dirname(ruta)}")
            el.setData(Qt.UserRole, ruta)
            if not os.path.exists(ruta):
                el.setText(el.text() + "   (no encontrado)")
                el.setFlags(Qt.NoItemFlags)
            self.lista.addItem(el)
        self.lista.itemDoubleClicked.connect(self._abrir)
        lay.addWidget(self.lista, 1)
        fila = QHBoxLayout()
        b_n = QPushButton("Proyecto nuevo")
        b_n.clicked.connect(self._nuevo)
        b_o = QPushButton("Abrir otro…")
        b_o.clicked.connect(self._otro)
        b_a = QPushButton("Abrir seleccionado")
        b_a.setObjectName("primario")
        b_a.clicked.connect(lambda: self._abrir(self.lista.currentItem()))
        fila.addWidget(b_n)
        fila.addWidget(b_o)
        fila.addStretch()
        fila.addWidget(b_a)
        lay.addLayout(fila)
        if self.lista.count():
            self.lista.setCurrentRow(0)

    def _abrir(self, el):
        if el is None or not (el.flags() & Qt.ItemIsEnabled):
            return
        self.elegido = el.data(Qt.UserRole)
        self.accion = "abrir"
        self.accept()

    def _nuevo(self):
        self.accion = "nuevo"
        self.accept()

    def _otro(self):
        self.accion = "otro"
        self.accept()


# ===========================================================================
# Importar presupuesto desde Excel
# ===========================================================================
class DialogoImportarExcel(QDialog):
    def __init__(self, hojas: dict, hay_partidas: bool, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QComboBox, QFormLayout, QSpinBox
        from openpyxl.utils import get_column_letter
        from . import excel
        self._excel = excel
        self._letra = get_column_letter
        self.hojas = hojas
        self.setWindowTitle("Importar presupuesto desde Excel")
        self.resize(980, 640)
        lay = QVBoxLayout(self)
        info = QLabel("Revisa qué columna del Excel corresponde a cada dato. SSPP lo adivina por los "
                      "encabezados; si no acierta, corrígelo aquí. Las filas de totales se saltan solas.")
        info.setWordWrap(True)
        lay.addWidget(info)
        form = QFormLayout()
        self.cb_hoja = QComboBox()
        self.cb_hoja.addItems(list(hojas))
        form.addRow("Hoja:", self.cb_hoja)
        self.sp_fila = QSpinBox()
        self.sp_fila.setRange(1, 3000)
        form.addRow("Fila de encabezados:", self.sp_fila)
        self.combos = {}
        fila_c = QHBoxLayout()
        for campo, etiqueta in excel.CAMPOS:
            col = QVBoxLayout()
            col.addWidget(QLabel(etiqueta))
            cb = QComboBox()
            cb.currentIndexChanged.connect(self._vista)
            self.combos[campo] = cb
            col.addWidget(cb)
            fila_c.addLayout(col)
        lay.addLayout(form)
        lay.addLayout(fila_c)
        self.tabla = QTableWidget(0, 5)
        self.tabla.setHorizontalHeaderLabels(["Código", "Designación", "Un.", "Cantidad", "P. Unitario"])
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabla.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        lay.addWidget(self.tabla, 1)
        self.lbl = QLabel("")
        self.lbl.setObjectName("ayuda")
        lay.addWidget(self.lbl)
        fila = QHBoxLayout()
        self.rb_reemplazar = QRadioButton("Reemplazar las partidas del proyecto")
        self.rb_agregar = QRadioButton("Agregar al final")
        (self.rb_agregar if hay_partidas else self.rb_reemplazar).setChecked(True)
        fila.addWidget(self.rb_reemplazar)
        fila.addWidget(self.rb_agregar)
        fila.addStretch()
        lay.addLayout(fila)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Importar")
        bb.button(QDialogButtonBox.Cancel).setText("Cancelar")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.items: list[dict] = []
        self._cargando = False
        self.cb_hoja.currentIndexChanged.connect(self._cambio_hoja)
        self.sp_fila.valueChanged.connect(self._cambio_fila)
        self._cambio_hoja()

    def _filas(self):
        return self.hojas[self.cb_hoja.currentText()]

    def _cambio_hoja(self, *_):
        filas = self._filas()
        i, mapa = self._excel.detectar_columnas(filas)
        self._cargando = True
        self.sp_fila.setValue(max(1, i + 1))
        self._llenar_combos(mapa)
        self._cargando = False
        self._vista()

    def _cambio_fila(self, *_):
        if self._cargando:
            return
        self._cargando = True
        self._llenar_combos({c: cb.currentData() for c, cb in self.combos.items()})
        self._cargando = False
        self._vista()

    def _llenar_combos(self, mapa):
        filas = self._filas()
        enc = filas[self.sp_fila.value() - 1] if 0 < self.sp_fila.value() <= len(filas) else []
        ncols = max((len(f) for f in filas[:60]), default=0)
        for campo, cb in self.combos.items():
            cb.blockSignals(True)
            cb.clear()
            cb.addItem("(no usar)", None)
            for j in range(ncols):
                t = str(enc[j]).strip() if j < len(enc) and enc[j] is not None else ""
                cb.addItem(f"{self._letra(j + 1)}" + (f" — {t[:25]}" if t else ""), j)
            k = cb.findData(mapa.get(campo))
            cb.setCurrentIndex(k if k >= 0 else 0)
            cb.blockSignals(False)

    def _vista(self, *_):
        if self._cargando:
            return
        mapa = {c: cb.currentData() for c, cb in self.combos.items() if cb.currentData() is not None}
        if "nombre" not in mapa:
            self.items = []
            self.lbl.setText("Elige al menos la columna de Designación.")
        else:
            self.items = self._excel.convertir(self._filas(), self.sp_fila.value() - 1, mapa)
            n_part = sum(1 for i in self.items if modelo.es_partida(i))
            self.lbl.setText(f"{len(self.items)} filas: {n_part} partidas con cantidad y precio, "
                             f"{len(self.items) - n_part} títulos o filas incompletas.")
        self.tabla.setRowCount(min(len(self.items), 300))
        for r, it in enumerate(self.items[:300]):
            for c, v in enumerate((it["codigo"], it["nombre"], it["unidad"], modelo.fmt_cantidad(it["cantidad"]),
                                   modelo.fmt_dinero(it["valorUnitario"]))):
                self.tabla.setItem(r, c, QTableWidgetItem(v))

    def reemplazar(self) -> bool:
        return self.rb_reemplazar.isChecked()


# ===========================================================================
# Versiones del proyecto
# ===========================================================================
class DialogoVersiones(QDialog):
    ACTUAL = "__actual__"

    def __init__(self, ventana):
        super().__init__(ventana)
        from PySide6.QtWidgets import QCheckBox, QComboBox, QGridLayout, QGroupBox, QPushButton
        from . import versiones
        self.v = ventana
        self.ver = versiones
        self.resultado = None
        self.setWindowTitle("Versiones del proyecto")
        self.resize(1000, 700)
        lay = QVBoxLayout(self)

        g1 = QGroupBox("Guardar la versión actual")
        l1 = QGridLayout(g1)
        l1.addWidget(QLabel("Nombre:"), 0, 0)
        self.ed_nombre = QLineEdit(versiones.siguiente_nombre(ventana.datos))
        l1.addWidget(self.ed_nombre, 0, 1)
        l1.addWidget(QLabel("Nota:"), 0, 2)
        self.ed_nota = QLineEdit()
        self.ed_nota.setPlaceholderText("Ej.: responde observaciones GORE del 08-12")
        l1.addWidget(self.ed_nota, 0, 3)
        self.chk_portada = QCheckBox("Usar este nombre como 'Versión' de la portada")
        self.chk_portada.setChecked(True)
        l1.addWidget(self.chk_portada, 1, 1, 1, 2)
        b_guardar = QPushButton("Guardar versión")
        b_guardar.setObjectName("primario")
        b_guardar.clicked.connect(self.guardar)
        l1.addWidget(b_guardar, 1, 3, Qt.AlignRight)
        lay.addWidget(g1)

        g2 = QGroupBox("Versiones guardadas")
        l2 = QVBoxLayout(g2)
        self.t_vers = QTableWidget(0, 4)
        self.t_vers.setHorizontalHeaderLabels(["Nombre", "Fecha", "Total", "Nota"])
        self.t_vers.verticalHeader().setVisible(False)
        self.t_vers.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.t_vers.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.t_vers.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.t_vers.setMaximumHeight(150)
        l2.addWidget(self.t_vers)
        b_del = QPushButton("Eliminar versión seleccionada")
        b_del.setObjectName("gris")
        b_del.clicked.connect(self.eliminar)
        l2.addWidget(b_del, 0, Qt.AlignLeft)
        lay.addWidget(g2)

        g3 = QGroupBox("Comparar")
        l3 = QVBoxLayout(g3)
        fila = QHBoxLayout()
        fila.addWidget(QLabel("Antes:"))
        self.cb_a = QComboBox()
        fila.addWidget(self.cb_a, 1)
        fila.addWidget(QLabel("Después:"))
        self.cb_b = QComboBox()
        fila.addWidget(self.cb_b, 1)
        b_cmp = QPushButton("Comparar")
        b_cmp.clicked.connect(self.comparar)
        fila.addWidget(b_cmp)
        l3.addLayout(fila)
        self.lbl_tot = QLabel("")
        self.lbl_tot.setWordWrap(True)
        l3.addWidget(self.lbl_tot)
        self.t_cmp = QTableWidget(0, 6)
        self.t_cmp.setHorizontalHeaderLabels(["Cambio", "Ítem", "Designación", "Campo", "Antes", "Después"])
        self.t_cmp.verticalHeader().setVisible(False)
        self.t_cmp.setEditTriggers(QAbstractItemView.NoEditTriggers)
        h = self.t_cmp.horizontalHeader()
        for c in (2, 4, 5):
            h.setSectionResizeMode(c, QHeaderView.Stretch)
        l3.addWidget(self.t_cmp, 1)
        fila2 = QHBoxLayout()
        fila2.addStretch()
        for texto, fmt in (("Exportar comparación a PDF…", "pdf"), ("Exportar a Excel…", "xlsx")):
            b = QPushButton(texto)
            b.clicked.connect(lambda _=False, f=fmt: self.exportar(f))
            fila2.addWidget(b)
        l3.addLayout(fila2)
        lay.addWidget(g3, 1)
        self._llenar()

    def _estado(self, clave):
        if clave == self.ACTUAL:
            return self.ver.foto(self.v.datos), "Actual"
        for x in self.ver.lista(self.v.datos):
            if x["id"] == clave:
                return x, x["nombre"]
        return None, ""

    def _llenar(self):
        vers = self.ver.lista(self.v.datos)
        self.t_vers.setRowCount(len(vers))
        for r, x in enumerate(vers):
            total = modelo.totales({"proyecto": x["proyecto"], "items": x["items"]})["total"]
            for c, val in enumerate((x["nombre"], x["fecha"].replace("T", " "), modelo.fmt_dinero(total), x.get("nota", ""))):
                self.t_vers.setItem(r, c, QTableWidgetItem(val))
        for cb, incluir_actual in ((self.cb_a, False), (self.cb_b, True)):
            cb.clear()
            for x in vers:
                cb.addItem(f"{x['nombre']}  ({x['fecha'][:10]})", x["id"])
            if incluir_actual:
                cb.addItem("Actual (sin guardar como versión)", self.ACTUAL)
        if vers:
            self.cb_a.setCurrentIndex(len(vers) - 1)
            self.cb_b.setCurrentIndex(self.cb_b.count() - 1)

    def guardar(self):
        nombre = self.ed_nombre.text().strip() or self.ver.siguiente_nombre(self.v.datos)
        if any(x["nombre"].upper() == nombre.upper() for x in self.ver.lista(self.v.datos)):
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(self, "Nombre repetido", f"Ya existe una versión llamada {nombre}.")
            return
        if self.chk_portada.isChecked():
            self.v.datos["proyecto"]["version"] = nombre
        self.ver.guardar_version(self.v.datos, nombre, self.ed_nota.text())
        self.v._marcar()
        self.v._cargar_en_pantalla(max(self.v.tb_items.currentRow(), 0))
        self.ed_nombre.setText(self.ver.siguiente_nombre(self.v.datos))
        self.ed_nota.clear()
        self._llenar()
        self.v.statusBar().showMessage(f"Versión {nombre} guardada. Recuerda guardar el proyecto (Ctrl+S).", 5000)

    def eliminar(self):
        r = self.t_vers.currentRow()
        vers = self.ver.lista(self.v.datos)
        if 0 <= r < len(vers):
            self.ver.eliminar_version(self.v.datos, vers[r]["id"])
            self.v._marcar()
            self._llenar()

    def comparar(self):
        a, na = self._estado(self.cb_a.currentData())
        b, nb = self._estado(self.cb_b.currentData())
        if a is None or b is None:
            return
        self.resultado = (self.ver.comparar(a, b), na, nb)
        res = self.resultado[0]
        dif = res["total_b"] - res["total_a"]
        self.lbl_tot.setText(f"<b>{len(res['cambios'])}</b> cambio(s). Total {na}: <b>{modelo.fmt_dinero(res['total_a'])}</b> · "
                             f"Total {nb}: <b>{modelo.fmt_dinero(res['total_b'])}</b> · Diferencia: "
                             f"<b>{'+' if dif >= 0 else '−'}{modelo.fmt_dinero(abs(dif))}</b>")
        self.t_cmp.setRowCount(len(res["cambios"]))
        for r, c in enumerate(res["cambios"]):
            for k, campo in enumerate(("tipo", "codigo", "nombre", "campo", "antes", "despues")):
                self.t_cmp.setItem(r, k, QTableWidgetItem(str(c[campo])))

    def exportar(self, formato):
        from PySide6.QtWidgets import QFileDialog
        if self.resultado is None:
            self.comparar()
        if self.resultado is None:
            return
        res, na, nb = self.resultado
        filtro = "PDF (*.pdf)" if formato == "pdf" else "Excel (*.xlsx)"
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar comparación", f"Comparación {na} - {nb}.{formato}", filtro)
        if not ruta:
            return
        if formato == "pdf":
            self.ver.exportar_pdf(res, na, nb, self.v.datos, ruta)
        else:
            self.ver.exportar_excel(res, na, nb, ruta)
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(ruta))


# ===========================================================================
# Autoguardado y respaldos (Plan 03, puntos 1 y 2)
# ===========================================================================
class DialogoRecuperar(QDialog):
    """Se muestra al abrir SSPP si la vez anterior se cerró sin guardar."""

    def __init__(self, lista: list[dict], parent=None, al_iniciar: bool = False):
        super().__init__(parent)
        import os
        from PySide6.QtWidgets import QListWidget, QListWidgetItem, QPushButton
        from . import respaldo
        self.lista_info = lista
        self.elegido: dict | None = None
        self.setWindowTitle("SSPP — Recuperar trabajo sin guardar")
        self.resize(680, 380)
        lay = QVBoxLayout(self)
        t = QLabel("SSPP se cerró sin guardar los últimos cambios" if al_iniciar else "Trabajo sin guardar")
        t.setObjectName("tituloPagina")
        lay.addWidget(t)
        a = QLabel("Se encontró una copia automática del trabajo (autoguardado). Puedes recuperarla: se abrirá "
                   "como proyecto «sin guardar» y tú decides si la guardas. El archivo original no se toca.")
        a.setWordWrap(True)
        lay.addWidget(a)
        self.lst = QListWidget()
        for info in lista:
            nombre = info.get("nombre") or "(proyecto sin nombre)"
            ruta = info.get("rutaProyecto") or "proyecto nuevo, nunca guardado"
            fecha = (info.get("fecha") or "").replace("T", "  ")
            el = QListWidgetItem(f"{nombre}\n{fecha}  ·  {respaldo.resumen(info['archivo'])}  ·  "
                                 f"{respaldo.fmt_bytes(info.get('bytes', 0))}\n{ruta}")
            if info.get("rutaProyecto") and os.path.exists(info["rutaProyecto"]):
                guardado = os.path.getmtime(info["rutaProyecto"])
                from datetime import datetime
                try:
                    if datetime.fromtimestamp(guardado) > datetime.fromisoformat(info.get("fecha", "")):
                        el.setText(el.text() + "\n⚠ El proyecto se guardó DESPUÉS de esta copia: "
                                   "probablemente no necesitas recuperarla.")
                except ValueError:
                    pass
            self.lst.addItem(el)
        self.lst.setCurrentRow(0)
        self.lst.itemDoubleClicked.connect(lambda *_: self._recuperar())
        lay.addWidget(self.lst, 1)
        fila = QHBoxLayout()
        b_desc = QPushButton("Descartar copia")
        b_desc.setToolTip("Borra la copia automática seleccionada (no toca el proyecto guardado)")
        b_desc.clicked.connect(self._descartar)
        b_luego = QPushButton("Decidir después")
        b_luego.setToolTip("No hace nada ahora; la copia se vuelve a ofrecer la próxima vez (Archivo → Recuperar)")
        b_luego.clicked.connect(self.reject)
        b_rec = QPushButton("Recuperar")
        b_rec.setObjectName("primario")
        b_rec.clicked.connect(self._recuperar)
        fila.addWidget(b_desc)
        fila.addStretch()
        fila.addWidget(b_luego)
        fila.addWidget(b_rec)
        lay.addLayout(fila)

    def _recuperar(self):
        k = self.lst.currentRow()
        if 0 <= k < len(self.lista_info):
            self.elegido = self.lista_info[k]
            self.accept()

    def _descartar(self):
        from PySide6.QtWidgets import QMessageBox
        from . import respaldo
        k = self.lst.currentRow()
        if not (0 <= k < len(self.lista_info)):
            return
        if QMessageBox.question(self, "Descartar", "¿Borrar esta copia automática? Se perderán los cambios que "
                                "no alcanzaste a guardar.") != QMessageBox.Yes:
            return
        respaldo.borrar(self.lista_info[k]["archivo"])
        del self.lista_info[k]
        self.lst.takeItem(k)
        if not self.lista_info:
            self.reject()


class DialogoRespaldos(QDialog):
    def __init__(self, ruta_proyecto: str, parent=None):
        super().__init__(parent)
        import os
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtWidgets import QPushButton
        from . import respaldo
        self.elegido: str | None = None
        self.setWindowTitle("Restaurar un respaldo")
        self.resize(720, 420)
        lay = QVBoxLayout(self)
        carpeta = respaldo.carpeta_respaldos(ruta_proyecto)
        a = QLabel(f"Versiones anteriores de <b>{os.path.basename(ruta_proyecto)}</b> (se crean al guardar encima).<br>"
                   f"<span style='color:#5B6B7D'>Carpeta: {carpeta}</span>")
        a.setWordWrap(True)
        lay.addWidget(a)
        self.lista = respaldo.respaldos(ruta_proyecto)
        self.t = QTableWidget(len(self.lista), 3)
        self.t.setHorizontalHeaderLabels(["Guardado el", "Contenido", "Tamaño"])
        self.t.verticalHeader().setVisible(False)
        self.t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.t.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.t.setSelectionMode(QAbstractItemView.SingleSelection)
        self.t.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        for r, x in enumerate(self.lista):
            for c, val in enumerate((x["fecha"].strftime("%d-%m-%Y  %H:%M:%S"), respaldo.resumen(x["ruta"]),
                                     respaldo.fmt_bytes(x["bytes"]))):
                self.t.setItem(r, c, QTableWidgetItem(val))
        if self.lista:
            self.t.selectRow(0)
        self.t.doubleClicked.connect(lambda *_: self._abrir())
        lay.addWidget(self.t, 1)
        if not self.lista:
            lay.addWidget(QLabel("Todavía no hay respaldos: se crean la próxima vez que guardes encima de este proyecto."))
        fila = QHBoxLayout()
        b_carp = QPushButton("Abrir carpeta")
        b_carp.clicked.connect(lambda: (os.makedirs(carpeta, exist_ok=True),
                                        QDesktopServices.openUrl(QUrl.fromLocalFile(carpeta))))
        b_cerrar = QPushButton("Cerrar")
        b_cerrar.clicked.connect(self.reject)
        b_ab = QPushButton("Abrir este respaldo")
        b_ab.setObjectName("primario")
        b_ab.setEnabled(bool(self.lista))
        b_ab.clicked.connect(self._abrir)
        fila.addWidget(b_carp)
        fila.addStretch()
        fila.addWidget(b_cerrar)
        fila.addWidget(b_ab)
        lay.addLayout(fila)

    def _abrir(self):
        r = self.t.currentRow()
        if 0 <= r < len(self.lista):
            self.elegido = self.lista[r]["ruta"]
            self.accept()


class DialogoOpcionesRespaldo(QDialog):
    def __init__(self, minutos: int, n_bak: int, ruta_proyecto: str | None, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QFormLayout, QSpinBox
        from . import respaldo
        self.setWindowTitle("Autoguardado y respaldos")
        f = QFormLayout(self)
        self.sp_min = QSpinBox()
        self.sp_min.setRange(0, 60)
        self.sp_min.setSuffix(" min")
        self.sp_min.setSpecialValueText("Apagado")
        self.sp_min.setValue(minutos)
        self.sp_bak = QSpinBox()
        self.sp_bak.setRange(0, 100)
        self.sp_bak.setSpecialValueText("Sin respaldos")
        self.sp_bak.setValue(n_bak)
        f.addRow("Autoguardar cada:", self.sp_min)
        f.addRow("Respaldos .bak a conservar:", self.sp_bak)
        ayuda = QLabel(
            "• El autoguardado es una copia de emergencia en "
            f"{respaldo.carpeta_autoguardado()}. Se borra sola al guardar o cerrar bien SSPP; "
            "si SSPP se cierra de golpe, al abrirlo se ofrece recuperarla.\n"
            "• Los respaldos .bak son las versiones anteriores del proyecto, en la carpeta «respaldos_SSPP» "
            "junto al archivo. Se borran solos los más antiguos.")
        ayuda.setObjectName("ayuda")
        ayuda.setWordWrap(True)
        f.addRow(ayuda)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def valores(self) -> tuple[int, int]:
        return self.sp_min.value(), self.sp_bak.value()
