"""Página «Observaciones» de la barra lateral (Plan 03, punto 19) y sus cuadros de diálogo."""

from __future__ import annotations

import os

from PySide6.QtCore import QDate, Qt, QUrl
from PySide6.QtGui import QAction, QBrush, QColor, QDesktopServices, QTextCursor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox,
                               QFileDialog, QFormLayout, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton,
                               QSplitter, QTableWidget, QTableWidgetItem, QToolButton, QMenu, QVBoxLayout, QWidget)

from . import modelo
from . import observaciones as ob

C_NUM, C_TEMA, C_EST, C_VINC = range(4)
COLOR_ESTADO = {ob.PENDIENTE: "#B45309", ob.RESPONDIDA: "#047857"}
FONDO_ESTADO = {ob.PENDIENTE: "#FEF3C7", ob.RESPONDIDA: "#D1FAE5"}


# ===========================================================================
# Cuadro de texto con corrector ortográfico
# ===========================================================================
class TextoConCorrector(QPlainTextEdit):
    def __init__(self, placeholder=""):
        super().__init__()
        self.setPlaceholderText(placeholder)
        self.setTabChangesFocus(True)
        try:
            from .ortografia import ResaltadorOrtografia
            self.resaltador = ResaltadorOrtografia(self.document())
        except Exception:  # noqa: BLE001  (sin diccionario: funciona igual, sin subrayado)
            self.resaltador = None

    def set_texto(self, texto):
        self.blockSignals(True)
        self.setPlainText(texto or "")
        self.blockSignals(False)

    def contextMenuEvent(self, ev):
        menu = self.createStandardContextMenu()
        try:
            from .ortografia import Corrector, palabra_en
            cur = self.cursorForPosition(ev.pos())
            corr = Corrector.obtener()
            datos = palabra_en(cur.block().text(), cur.positionInBlock())
            primero = menu.actions()[0] if menu.actions() else None
            if datos and corr.disponible and not corr.correcta(datos[2]):
                ini, fin, palabra = datos
                base = cur.block().position()
                for s in corr.sugerencias(palabra) or []:
                    a = QAction(s, menu)
                    f = a.font()
                    f.setBold(True)
                    a.setFont(f)
                    a.triggered.connect(lambda _=False, s=s, i=base + ini, j=base + fin: self._reemplazar(i, j, s))
                    menu.insertAction(primero, a)
                a = QAction(f"Agregar «{palabra}» al diccionario", menu)
                a.triggered.connect(lambda _=False, p=palabra: self._agregar(p))
                menu.insertAction(primero, a)
                menu.insertSeparator(primero)
        except Exception:  # noqa: BLE001
            pass
        menu.exec(ev.globalPos())

    def _reemplazar(self, i, j, texto):
        c = QTextCursor(self.document())
        c.setPosition(i)
        c.setPosition(j, QTextCursor.KeepAnchor)
        c.insertText(texto)

    def _agregar(self, palabra):
        from .ortografia import Corrector
        Corrector.obtener().agregar(palabra)
        if self.resaltador:
            self.resaltador.rehighlight()


# ===========================================================================
# Página
# ===========================================================================
class PaginaObservaciones(QWidget):
    def __init__(self, ventana):
        super().__init__()
        self.v = ventana
        self._cargando = False
        self._ronda_id = None
        self._obs_id = None
        # Opciones de la última exportación (la vista previa usa las mismas)
        self.opciones_export = {"incluir_observacion": True, "incluir_vinculos": False, "firmas": True,
                                "respuesta_negrita": False}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(10)

        # --- barra superior: ronda
        barra = QHBoxLayout()
        barra.addWidget(QLabel("Ronda:"))
        self.cb_ronda = QComboBox()
        self.cb_ronda.setMinimumWidth(380)
        self.cb_ronda.currentIndexChanged.connect(self._cambio_ronda)
        barra.addWidget(self.cb_ronda)
        b_cargar = QToolButton()
        b_cargar.setText("Nueva ronda  ▾")
        b_cargar.setPopupMode(QToolButton.InstantPopup)
        m = QMenu(b_cargar)
        m.addAction("Cargar minuta (Word o PDF)…", self.cargar_minuta)
        m.addAction("Pegar el texto de la minuta…", self.pegar_texto)
        m.addAction("Ronda vacía (escribir a mano)", self.ronda_vacia)
        m.addSeparator()
        m.addAction("Importar minuta de respuesta ya resuelta (Word)…", self.importar_respuesta)
        b_cargar.setMenu(m)
        barra.addWidget(b_cargar)
        b_datos = QPushButton("Datos de la ronda…")
        b_datos.clicked.connect(self.editar_ronda)
        barra.addWidget(b_datos)
        b_mas = QToolButton()
        b_mas.setText("Más  ▾")
        b_mas.setPopupMode(QToolButton.InstantPopup)
        m2 = QMenu(b_mas)
        m2.addAction("Ver texto original de la minuta…", self.ver_original)
        m2.addAction("Renumerar observaciones (1, 2, 3…)", self.renumerar)
        m2.addSeparator()
        m2.addAction("Eliminar esta ronda…", self.eliminar_ronda)
        b_mas.setMenu(m2)
        barra.addWidget(b_mas)
        barra.addStretch()
        self.lbl_conteo = QLabel("")          # el conteo se ve en el selector de ronda
        self.lbl_conteo.setObjectName("ayuda")
        b_vp = QPushButton("Vista previa")
        b_vp.setToolTip("Muestra la minuta de respuesta tal como saldrá (se actualiza sola)")
        b_vp.clicked.connect(self.vista_previa)
        barra.addWidget(b_vp)
        b_exp = QToolButton()
        b_exp.setText("Exportar respuesta  ▾")
        b_exp.setObjectName("primario")
        b_exp.setPopupMode(QToolButton.InstantPopup)
        me = QMenu(b_exp)
        me.addAction("Word (.docx)…", lambda: self.exportar("docx"))
        me.addAction("PDF…", lambda: self.exportar("pdf"))
        b_exp.setMenu(me)
        barra.addWidget(b_exp)
        lay.addLayout(barra)

        div = QSplitter(Qt.Horizontal)
        # --- izquierda: lista de observaciones
        tarjeta = QFrame()
        tarjeta.setObjectName("tarjeta")
        tv = QVBoxLayout(tarjeta)
        tv.setContentsMargins(0, 0, 0, 0)
        tv.setSpacing(0)
        bt = QFrame()
        bt.setObjectName("barraTabla")
        bl = QHBoxLayout(bt)
        bl.setContentsMargins(10, 8, 10, 8)
        bl.setSpacing(6)
        for texto, nombre, f, ayuda in (
                ("+ Observación", "suave", self.agregar, "Agrega una observación debajo de la seleccionada"),
                ("Subir", "gris", lambda: self.mover(-1), ""), ("Bajar", "gris", lambda: self.mover(1), ""),
                ("Unir con la anterior", "gris", self.unir, "Junta esta observación con la de arriba "
                 "(cuando SSPP separó de más)"),
                ("Eliminar", "gris", self.eliminar, "")):
            b = QPushButton(texto)
            b.setObjectName(nombre)
            if ayuda:
                b.setToolTip(ayuda)
            b.clicked.connect(f)
            bl.addWidget(b)
        bl.addStretch()
        tv.addWidget(bt)
        self.tabla = QTableWidget(0, 4)
        self.tabla.setHorizontalHeaderLabels(["N°", "Respecto a… / inicio del texto", "Estado", "Vínc."])
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.SingleSelection)
        hh = self.tabla.horizontalHeader()
        hh.setSectionResizeMode(C_TEMA, QHeaderView.Stretch)
        for c, w in ((C_NUM, 54), (C_EST, 96), (C_VINC, 50)):
            self.tabla.setColumnWidth(c, w)
        self.tabla.currentCellChanged.connect(lambda *a: self._mostrar())
        tv.addWidget(self.tabla)
        div.addWidget(tarjeta)

        # --- derecha: detalle
        det = QFrame()
        det.setObjectName("tarjeta")
        dv = QVBoxLayout(det)
        dv.setContentsMargins(14, 12, 14, 12)
        dv.setSpacing(6)
        fila = QHBoxLayout()
        fila.addWidget(self._etq("N°"))
        self.ed_num = QLineEdit()
        self.ed_num.setFixedWidth(60)
        self.ed_num.textEdited.connect(self._leer)
        fila.addWidget(self.ed_num)
        fila.addWidget(self._etq("Respecto a"))
        self.ed_tema = QLineEdit()
        self.ed_tema.setPlaceholderText("Ej.: el presupuesto, las EETT, anexos… (si hay sección, vale para toda la sección)")
        self.ed_tema.textEdited.connect(self._leer)
        fila.addWidget(self.ed_tema, 1)
        fila.addWidget(self._etq("Estado"))
        self.cb_estado = QComboBox()
        for k, t in ob.ESTADOS.items():
            self.cb_estado.addItem(t, k)
        self.cb_estado.currentIndexChanged.connect(self._leer)
        fila.addWidget(self.cb_estado)
        dv.addLayout(fila)
        fila_sec = QHBoxLayout()
        fila_sec.addWidget(self._etq("Sección"))
        self.ed_sec = QLineEdit()
        self.ed_sec.setPlaceholderText("(opcional) GENERALES, PRESUPUESTO, ANEXOS…")
        self.ed_sec.setToolTip("Las observaciones de una misma sección salen juntas bajo «N. Respecto a …:» "
                               "como a), b), c)…")
        self.ed_sec.textEdited.connect(self._leer)
        fila_sec.addWidget(self.ed_sec, 1)
        fila_sec.addWidget(self._etq("Subtítulo"))
        self.ed_grupo = QLineEdit()
        self.ed_grupo.setPlaceholderText("(opcional) ej. d) Informe Técnico de Emplazamiento")
        self.ed_grupo.setToolTip("Para anexos: las observaciones con el mismo subtítulo salen como viñetas «- …» "
                                 "debajo de él")
        self.ed_grupo.textEdited.connect(self._leer)
        fila_sec.addWidget(self.ed_grupo, 1)
        dv.addLayout(fila_sec)

        fila_obs = QHBoxLayout()
        fila_obs.addWidget(self._etq("Observación de la entidad"))
        fila_obs.addStretch()
        b_div = QPushButton("Dividir aquí")
        b_div.setObjectName("gris")
        b_div.setToolTip("Pon el cursor donde empieza la siguiente observación y presiona aquí")
        b_div.clicked.connect(self.dividir)
        fila_obs.addWidget(b_div)
        dv.addLayout(fila_obs)
        self.ed_texto = TextoConCorrector("Texto de la observación (tal como viene en la minuta)")
        self.ed_texto.textChanged.connect(self._leer)
        dv.addWidget(self.ed_texto, 2)

        dv.addWidget(self._etq("Respuesta (la escribes tú)"))
        self.ed_resp = TextoConCorrector("Escribe aquí la respuesta…")
        self.ed_resp.textChanged.connect(self._leer)
        dv.addWidget(self.ed_resp, 3)

        fila_v = QHBoxLayout()
        fila_v.addWidget(self._etq("Vinculada a"))
        fila_v.addStretch()
        for texto, f in (("+ Partidas…", self.vincular_partidas), ("+ Documento…", self.vincular_documento),
                         ("Ir", self.ir_vinculo), ("Quitar", self.quitar_vinculo)):
            b = QPushButton(texto)
            b.setObjectName("gris")
            b.clicked.connect(f)
            fila_v.addWidget(b)
        dv.addLayout(fila_v)
        self.lst_vinc = QListWidget()
        self.lst_vinc.setMaximumHeight(90)
        self.lst_vinc.itemDoubleClicked.connect(lambda *_: self.ir_vinculo())
        dv.addWidget(self.lst_vinc)
        self.detalle = det
        div.addWidget(det)
        div.setSizes([420, 700])
        lay.addWidget(div, 1)

        self.lbl_vacio = QLabel("Aún no hay observaciones. Usa «Nueva ronda ▾ → Cargar minuta» para leer la ficha "
                                "de evaluación de la entidad (GORE, FNDR, MDSF…), o crea una ronda vacía y escríbelas "
                                "a mano.")
        self.lbl_vacio.setObjectName("ayuda")
        self.lbl_vacio.setWordWrap(True)
        lay.addWidget(self.lbl_vacio)

    @staticmethod
    def _etq(texto):
        e = QLabel(texto)
        e.setObjectName("etiquetaCampo")
        return e

    # ------------------------------------------------------------------ datos
    def _ronda(self) -> dict | None:
        for r in ob.rondas(self.v.datos):
            if r["id"] == self._ronda_id:
                return r
        return None

    def _obs(self) -> dict | None:
        r = self._ronda()
        fila = self.tabla.currentRow()
        if r is None or not (0 <= fila < len(r["observaciones"])):
            return None
        return r["observaciones"][fila]

    def refrescar(self):
        """Vuelve a dibujar todo (al entrar a la página, al abrir, deshacer…)."""
        self._cargando = True
        rs = ob.rondas(self.v.datos)
        if self._ronda_id not in {r["id"] for r in rs}:
            self._ronda_id = rs[-1]["id"] if rs else None
        self.cb_ronda.blockSignals(True)
        self.cb_ronda.clear()
        for r in rs:
            resp, tot = ob.conteo(r)
            ent = f" — {r['entidad']}" if r.get("entidad") else ""
            self.cb_ronda.addItem(f"{r['nombre']}{ent}  ({resp}/{tot} respondidas)", r["id"])
        k = self.cb_ronda.findData(self._ronda_id)
        self.cb_ronda.setCurrentIndex(k)
        self.cb_ronda.blockSignals(False)
        self._llenar_tabla()
        self._cargando = False
        self._mostrar()

    def _llenar_tabla(self):
        r = self._ronda()
        obs = r["observaciones"] if r else []
        self.tabla.blockSignals(True)
        self.tabla.setRowCount(len(obs))
        fila_sel = 0
        for i, o in enumerate(obs):
            self._pintar_fila(i, o)
            if o["id"] == self._obs_id:
                fila_sel = i
        self.tabla.blockSignals(False)
        if obs:
            self.tabla.setCurrentCell(fila_sel, C_TEMA)
        self.lbl_vacio.setVisible(not ob.rondas(self.v.datos))
        self._actualizar_conteo()

    def _pintar_fila(self, i, o):
        tema = ob.respecto(self._ronda() or {}, o) if not o.get("seccion") else ""
        inicio = (o.get("texto") or "").replace("\n", " ")
        etiqueta = (f"{tema} — " if tema else "") + inicio
        sec = f"[{o['seccion']}] " if o.get("seccion") else ""
        if o.get("grupo"):
            sec += f"{o['grupo'].split(')')[0]}) · "
        valores = (o.get("numero", ""), sec + etiqueta[:160], ob.ESTADOS.get(o.get("estado"), ""),
                   str(len(o.get("vinculos") or [])) if o.get("vinculos") else "")
        for c, val in enumerate(valores):
            celda = QTableWidgetItem(val)
            if c == C_EST:
                celda.setForeground(QBrush(QColor(COLOR_ESTADO.get(o.get("estado"), "#000"))))
                celda.setBackground(QBrush(QColor(FONDO_ESTADO.get(o.get("estado"), "#FFF"))))
                celda.setTextAlignment(Qt.AlignCenter)
            if c in (C_NUM, C_VINC):
                celda.setTextAlignment(Qt.AlignCenter)
            celda.setToolTip(o.get("texto", "")[:600])
            self.tabla.setItem(i, c, celda)

    def _actualizar_conteo(self):
        r = self._ronda()
        if r is None:
            self.lbl_conteo.setText("")
            return
        resp, tot = ob.conteo(r)
        self.lbl_conteo.setText(f"{resp} de {tot} respondidas")
        k = self.cb_ronda.currentIndex()
        if k >= 0:
            ent = f" — {r['entidad']}" if r.get("entidad") else ""
            self.cb_ronda.setItemText(k, f"{r['nombre']}{ent}  ({resp}/{tot} respondidas)")

    def _mostrar(self):
        o = self._obs()
        self._cargando = True
        self.detalle.setEnabled(o is not None)
        self._obs_id = o["id"] if o else None
        self.ed_num.setText(o.get("numero", "") if o else "")
        self.ed_tema.setText(ob.respecto(self._ronda(), o) if o else "")
        self.ed_sec.setText(o.get("seccion", "") if o else "")
        self.ed_grupo.setText(o.get("grupo", "") if o else "")
        self.cb_estado.setCurrentIndex(max(0, self.cb_estado.findData(o.get("estado") if o else ob.PENDIENTE)))
        self.ed_texto.set_texto(o.get("texto", "") if o else "")
        self.ed_resp.set_texto(o.get("respuesta", "") if o else "")
        self._llenar_vinculos(o)
        self._cargando = False

    def _llenar_vinculos(self, o):
        self.lst_vinc.clear()
        if not o:
            return
        items = {it.get("id"): it for it in self.v.datos.get("items", [])}
        archivos = {a.get("id"): a for a in (self.v.datos.get("documentos") or {}).get("archivos", [])}
        for v in o.get("vinculos", []):
            if v.get("tipo") == "partida":
                it = items.get(v.get("id"))
                texto = f"Partida {it.get('codigo', '')}  {it.get('nombre', '')}" if it else "Partida (ya no existe)"
            else:
                a = archivos.get(v.get("id"))
                texto = f"Documento: {a.get('nombre', '')}" if a else "Documento (ya no existe)"
            el = QListWidgetItem(texto)
            el.setData(Qt.UserRole, v)
            self.lst_vinc.addItem(el)

    def _leer(self, *_):
        if self._cargando:
            return
        o = self._obs()
        if o is None:
            return
        o["numero"] = self.ed_num.text().strip()
        o["seccion"] = self.ed_sec.text().strip()
        o["grupo"] = self.ed_grupo.text().strip()
        ob.fijar_respecto(self._ronda(), o, self.ed_tema.text().strip())
        o["texto"] = self.ed_texto.toPlainText()
        nueva_resp = self.ed_resp.toPlainText()
        estado = self.cb_estado.currentData()
        # Al empezar a escribir la respuesta de una pendiente no se cambia el estado solo:
        # lo marca la persona (así una respuesta a medias no queda como «respondida»).
        o["respuesta"] = nueva_resp
        o["estado"] = estado
        self.v._marcar(agrupar=True)
        self._pintar_fila(self.tabla.currentRow(), o)
        self._actualizar_conteo()

    def _cambio_ronda(self, k):
        if self._cargando:
            return
        self._ronda_id = self.cb_ronda.itemData(k)
        self._obs_id = None
        self._cargando = True
        self._llenar_tabla()
        self._cargando = False
        self._mostrar()

    def _cambio_estructura(self, seleccionar_id=None):
        """Después de agregar / quitar / mover observaciones."""
        if seleccionar_id is not None:
            self._obs_id = seleccionar_id
        self.v._marcar()
        self.refrescar()

    # ------------------------------------------------------------------ rondas
    def _crear_ronda_desde_texto(self, texto, archivo=""):
        r, avisos = ob.ronda_desde_texto(self.v.datos, texto, archivo)
        dlg = DialogoRevisarMinuta(self, r, avisos)
        if not dlg.exec():
            ob.rondas(self.v.datos).remove(r)
            return
        dlg.aplicar()
        self._ronda_id = r["id"]
        self._obs_id = None
        self._cambio_estructura()
        self.v.statusBar().showMessage(f"{len(r['observaciones'])} observaciones cargadas — Ctrl+Z para deshacer", 6000)

    def cargar_minuta(self):
        ruta, _ = QFileDialog.getOpenFileName(self, "Cargar minuta de observaciones", "",
                                              "Minuta (*.docx *.pdf *.txt);;Word (*.docx);;PDF (*.pdf)")
        if not ruta:
            return
        try:
            texto = ob.texto_de_archivo(ruta)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "No se pudo leer la minuta", str(e))
            return
        self._crear_ronda_desde_texto(texto, os.path.basename(ruta))

    def pegar_texto(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Pegar el texto de la minuta")
        dlg.resize(760, 560)
        v = QVBoxLayout(dlg)
        v.addWidget(QLabel("Copia el texto de la minuta (desde el correo, Word o PDF) y pégalo aquí con Ctrl+V:"))
        ed = QPlainTextEdit()
        v.addWidget(ed, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Separar observaciones")
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        v.addWidget(bb)
        if dlg.exec() and ed.toPlainText().strip():
            self._crear_ronda_desde_texto(ed.toPlainText(), "(texto pegado)")

    def ronda_vacia(self):
        r = ob.nueva_ronda(self.v.datos)
        r["observaciones"].append(ob.nueva_obs("1"))
        self._ronda_id = r["id"]
        self._cambio_estructura(r["observaciones"][0]["id"])
        self.editar_ronda()

    def editar_ronda(self):
        r = self._ronda()
        if r is None:
            QMessageBox.information(self, "Observaciones", "Primero crea una ronda (botón «Nueva ronda»).")
            return
        dlg = DialogoDatosRonda(self, r)
        if dlg.exec():
            dlg.aplicar()
            self._cambio_estructura()

    def eliminar_ronda(self):
        r = self._ronda()
        if r is None:
            return
        if QMessageBox.question(self, "Eliminar ronda",
                                f"¿Eliminar «{r['nombre']}» con sus {len(r['observaciones'])} observaciones y "
                                "respuestas?\n(Se puede deshacer con Ctrl+Z)") != QMessageBox.Yes:
            return
        ob.rondas(self.v.datos).remove(r)
        self._ronda_id = None
        self._cambio_estructura()

    def ver_original(self):
        r = self._ronda()
        if r is None:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Texto original — {r.get('archivoOrigen') or r['nombre']}")
        dlg.resize(760, 620)
        v = QVBoxLayout(dlg)
        ed = QPlainTextEdit((r.get("textoOriginal") or "(no hay texto original guardado)").replace("\f", ""))
        ed.setReadOnly(True)
        v.addWidget(ed)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(dlg.reject)
        v.addWidget(bb)
        dlg.exec()

    def renumerar(self):
        r = self._ronda()
        if r:
            ob.renumerar(r)
            self._cambio_estructura()

    # ------------------------------------------------------------------ observaciones
    def agregar(self):
        r = self._ronda()
        if r is None:
            self.ronda_vacia()
            return
        fila = self.tabla.currentRow()
        actual = r["observaciones"][fila] if 0 <= fila < len(r["observaciones"]) else None
        nueva = ob.nueva_obs(ob._siguiente_numero(actual["numero"]) if actual else "1",
                             seccion=actual.get("seccion", "") if actual else "",
                             grupo=actual.get("grupo", "") if actual else "")
        r["observaciones"].insert(fila + 1 if actual else len(r["observaciones"]), nueva)
        self._cambio_estructura(nueva["id"])
        self.ed_texto.setFocus()

    def eliminar(self):
        r, o = self._ronda(), self._obs()
        if not o:
            return
        if (o.get("respuesta") or "").strip() and QMessageBox.question(
                self, "Eliminar", "Esta observación ya tiene respuesta. ¿Eliminarla igual?") != QMessageBox.Yes:
            return
        i = r["observaciones"].index(o)
        r["observaciones"].remove(o)
        sig = r["observaciones"][min(i, len(r["observaciones"]) - 1)]["id"] if r["observaciones"] else None
        self._cambio_estructura(sig)

    def mover(self, paso):
        r, o = self._ronda(), self._obs()
        if not o:
            return
        lst = r["observaciones"]
        i = lst.index(o)
        j = i + paso
        if 0 <= j < len(lst):
            lst[i], lst[j] = lst[j], lst[i]
            self._cambio_estructura(o["id"])

    def unir(self):
        r, o = self._ronda(), self._obs()
        if not o:
            return
        i = r["observaciones"].index(o)
        if i == 0:
            return
        anterior = r["observaciones"][i - 1]["id"]
        ob.unir_con_anterior(r, i)
        self._cambio_estructura(anterior)

    def dividir(self):
        r, o = self._ronda(), self._obs()
        if not o:
            return
        pos = self.ed_texto.textCursor().position()
        nueva = ob.dividir(r, r["observaciones"].index(o), pos)
        if nueva is None:
            QMessageBox.information(self, "Dividir", "Pon el cursor dentro del texto de la observación, justo donde "
                                    "empieza la siguiente, y vuelve a presionar «Dividir aquí».")
            return
        self._cambio_estructura(nueva["id"])

    # ------------------------------------------------------------------ vínculos
    def vincular_partidas(self):
        o = self._obs()
        if not o:
            return
        dlg = DialogoElegirPartidas(self, self.v.datos, {v["id"] for v in o["vinculos"] if v["tipo"] == "partida"})
        if dlg.exec():
            otras = [v for v in o["vinculos"] if v["tipo"] != "partida"]
            o["vinculos"] = [{"tipo": "partida", "id": i} for i in dlg.elegidas()] + otras
            self.v._marcar()
            self._mostrar()
            self._pintar_fila(self.tabla.currentRow(), o)

    def vincular_documento(self):
        o = self._obs()
        if not o:
            return
        archivos = (self.v.datos.get("documentos") or {}).get("archivos", [])
        if not archivos:
            QMessageBox.information(self, "Documentos", "El proyecto no tiene documentos. Agrégalos primero en la "
                                    "sección «Documentos» de la barra lateral.")
            return
        carpetas = {c["id"]: c["nombre"] for c in (self.v.datos.get("documentos") or {}).get("carpetas", [])}
        dlg = QDialog(self)
        dlg.setWindowTitle("Vincular documento")
        dlg.resize(560, 420)
        v = QVBoxLayout(dlg)
        lst = QListWidget()
        lst.setSelectionMode(QAbstractItemView.ExtendedSelection)
        ya = {x["id"] for x in o["vinculos"] if x["tipo"] == "documento"}
        for a in archivos:
            el = QListWidgetItem(f"{a.get('nombre', '')}   —   {carpetas.get(a.get('carpetaId'), '')}")
            el.setData(Qt.UserRole, a.get("id"))
            lst.addItem(el)
            el.setSelected(a.get("id") in ya)
        v.addWidget(lst)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        v.addWidget(bb)
        if dlg.exec():
            elegidos = [el.data(Qt.UserRole) for el in lst.selectedItems()]
            o["vinculos"] = [x for x in o["vinculos"] if x["tipo"] != "documento"] + \
                [{"tipo": "documento", "id": i} for i in elegidos]
            self.v._marcar()
            self._mostrar()
            self._pintar_fila(self.tabla.currentRow(), o)

    def quitar_vinculo(self):
        o = self._obs()
        el = self.lst_vinc.currentItem()
        if not o or el is None:
            return
        v = el.data(Qt.UserRole)
        o["vinculos"] = [x for x in o["vinculos"] if x != v]
        self.v._marcar()
        self._mostrar()
        self._pintar_fila(self.tabla.currentRow(), o)

    def ir_vinculo(self):
        el = self.lst_vinc.currentItem()
        if el is None:
            return
        v = el.data(Qt.UserRole)
        if v.get("tipo") == "partida":
            if not self.v.ir_a_partida(v.get("id")):
                QMessageBox.information(self, "Partida", "Esa partida ya no existe en el proyecto.")
        else:
            from . import expediente
            a = next((x for x in (self.v.datos.get("documentos") or {}).get("archivos", [])
                      if x.get("id") == v.get("id")), None)
            ruta = expediente.abrir_temporal(a) if a else None
            if ruta:
                QDesktopServices.openUrl(QUrl.fromLocalFile(ruta))
            else:
                QMessageBox.information(self, "Documento", "No se puede abrir ese documento.")

    # ------------------------------------------------------------------ vista previa
    def vista_previa(self):
        r = self._ronda()
        if r is None or not r["observaciones"]:
            QMessageBox.information(self, "Vista previa", "No hay observaciones para mostrar.")
            return
        self.v.vista_previa("observaciones")

    def ir_a_observacion(self, obs_id) -> bool:
        for r in ob.rondas(self.v.datos):
            for i, o in enumerate(r["observaciones"]):
                if o["id"] == obs_id:
                    from .ventana import PAG_OBS
                    self.v.paginas.setCurrentIndex(PAG_OBS)
                    if r["id"] != self._ronda_id:
                        self._ronda_id = r["id"]
                    self._obs_id = obs_id
                    self.refrescar()
                    self.tabla.setCurrentCell(i, C_TEMA)
                    self.ed_resp.setFocus()
                    return True
        return False

    # ------------------------------------------------------------------ importar respuesta ya resuelta
    def importar_respuesta(self):
        ruta, _ = QFileDialog.getOpenFileName(self, "Importar minuta de respuesta (Word)", "", "Word (*.docx)")
        if not ruta:
            return
        try:
            leida = ob.leer_minuta_respuesta(ruta)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "No se pudo leer la minuta de respuesta", str(e))
            return
        n = len(leida["observaciones"])
        con_resp = sum(1 for o in leida["observaciones"] if o["respuesta"])
        if not n:
            QMessageBox.warning(self, "Importar minuta de respuesta",
                                "No se encontraron observaciones. La minuta debe tener «1. Respecto a …:», "
                                "luego «a) …» y «Respuesta: …».")
            return
        r = self._ronda()
        caja = QMessageBox(self)
        caja.setWindowTitle("Importar minuta de respuesta")
        caja.setText(f"Se leyeron {n} observaciones, {con_resp} con respuesta.")
        b_pasar = b_nueva = None
        if r is not None and r["observaciones"]:
            caja.setInformativeText(f"¿Pasar las respuestas a «{r['nombre']}» (se buscan las observaciones por su "
                                    "texto; no se borran respuestas que ya escribiste) o crear una ronda nueva "
                                    "con esta minuta?")
            b_pasar = caja.addButton(f"Pasar respuestas a «{r['nombre']}»", QMessageBox.AcceptRole)
        b_nueva = caja.addButton("Crear ronda nueva", QMessageBox.ActionRole)
        caja.addButton(QMessageBox.Cancel)
        caja.exec()
        elegido = caja.clickedButton()
        if elegido is b_pasar and b_pasar is not None:
            aplicadas, sin_par = ob.aplicar_respuestas(r, leida)
            self._cambio_estructura()
            msg = f"Se pasaron {aplicadas} respuestas a «{r['nombre']}»."
            if sin_par:
                msg += (f"\n\n{len(sin_par)} observación(es) de la minuta no se encontraron en la ronda "
                        "(el texto es muy distinto):\n- " + "\n- ".join(o["texto"][:90] for o in sin_par[:8]))
            QMessageBox.information(self, "Importar minuta de respuesta", msg)
        elif elegido is b_nueva:
            nueva = ob.ronda_desde_respuesta(self.v.datos, leida, os.path.basename(ruta))
            self._ronda_id = nueva["id"]
            self._obs_id = None
            self._cambio_estructura()
            self.v.statusBar().showMessage(f"Ronda nueva con {n} observaciones — Ctrl+Z para deshacer", 6000)

    # ------------------------------------------------------------------ exportar
    def exportar(self, formato="docx"):
        r = self._ronda()
        if r is None or not r["observaciones"]:
            QMessageBox.information(self, "Exportar", "No hay observaciones para exportar.")
            return
        resp, tot = ob.conteo(r)
        dlg = DialogoExportarObs(self, r, tot - resp, self.opciones_export)
        if not dlg.exec():
            return
        self.opciones_export = dlg.opciones()
        nombre = ob.nombre_archivo(self.v.datos, r)
        if formato == "pdf":
            nombre = nombre[:-5] + ".pdf"
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar respuesta", nombre,
                                              "PDF (*.pdf)" if formato == "pdf" else "Word (*.docx)")
        if not ruta:
            return
        try:
            (ob.exportar_pdf if formato == "pdf" else ob.exportar_word)(self.v.datos, r, ruta, **dlg.opciones())
        except PermissionError:
            QMessageBox.warning(self, "No se pudo guardar", "El archivo está abierto (en Word o en el lector de PDF). "
                                "Ciérralo e intenta de nuevo.")
            return
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo exportar", str(e))
            return
        self.v.statusBar().showMessage(f"Respuesta guardada: {ruta}", 6000)
        QDesktopServices.openUrl(QUrl.fromLocalFile(ruta))


# ===========================================================================
# Diálogos
# ===========================================================================
class DialogoDatosRonda(QDialog):
    def __init__(self, parent, ronda: dict):
        super().__init__(parent)
        self.r = ronda
        self.setWindowTitle("Datos de la ronda de observaciones")
        self.resize(560, 300)
        f = QFormLayout(self)
        self.ed_nombre = QLineEdit(ronda.get("nombre", ""))
        self.ed_entidad = QLineEdit(ronda.get("entidad", ""))
        self.ed_entidad.setPlaceholderText("GORE, FNDR, MDSF…")
        self.ed_codigo = QLineEdit(ronda.get("codigo", ""))
        self.ed_codigo.setPlaceholderText("40079076-0")
        self.ed_etq_cod = QLineEdit(ronda.get("etiquetaCodigo") or "CÓDIGO")
        self.ed_etq_cod.setPlaceholderText("CODIGO IDI, CÓDIGO BIP…")
        self.ed_nom_proy = QLineEdit(ronda.get("nombreProyecto", ""))
        self.ed_nom_proy.setPlaceholderText("Solo se usa si el proyecto no tiene nombre en «Datos y logos»")
        prof = ""
        try:
            prof = parent.v.datos["proyecto"].get("profesional") or ""
        except AttributeError:
            pass
        self.ed_firma = QLineEdit(ronda.get("firmaNombre", ""))
        self.ed_firma.setPlaceholderText(prof or "Nombre de quien firma (por defecto el proyectista)")
        self.ed_cargo = QLineEdit(ronda.get("firmaCargo", ""))
        self.ed_cargo.setPlaceholderText(ob.CARGO_FIRMA)
        self.ed_titulo = QLineEdit(ronda.get("titulo") or ob.TITULO_POR_DEFECTO)
        self.f_minuta = self._fecha(ronda.get("fechaMinuta"))
        self.f_resp = self._fecha(ronda.get("fechaRespuesta"))
        self.chk_sin_fecha = QCheckBox("La minuta no tiene fecha")
        self.chk_sin_fecha.setChecked(not ronda.get("fechaMinuta"))
        self.chk_sin_fecha.toggled.connect(lambda x: self.f_minuta.setEnabled(not x))
        self.f_minuta.setEnabled(bool(ronda.get("fechaMinuta")))
        f.addRow("Nombre de la ronda:", self.ed_nombre)
        f.addRow("Entidad que observa:", self.ed_entidad)
        fc = QHBoxLayout()
        fc.addWidget(self.ed_etq_cod)
        fc.addWidget(QLabel(":"))
        fc.addWidget(self.ed_codigo, 1)
        f.addRow("Código (3ª línea):", fc)
        f.addRow("Nombre en la minuta:", self.ed_nom_proy)
        ff = QHBoxLayout()
        ff.addWidget(self.ed_firma, 2)
        ff.addWidget(self.ed_cargo, 1)
        f.addRow("Firma (nombre, cargo):", ff)
        f.addRow("Título del documento:", self.ed_titulo)
        fm = QHBoxLayout()
        fm.addWidget(self.f_minuta)
        fm.addWidget(self.chk_sin_fecha)
        f.addRow("Fecha de la minuta\n(va en el título):", fm)
        f.addRow("Fecha de la respuesta:", self.f_resp)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    @staticmethod
    def _fecha(iso):
        d = QDateEdit()
        d.setCalendarPopup(True)
        d.setDisplayFormat("dd-MM-yyyy")
        q = QDate.fromString(str(iso or ""), "yyyy-MM-dd")
        d.setDate(q if q.isValid() else QDate.currentDate())
        return d

    def aplicar(self):
        self.r["nombre"] = self.ed_nombre.text().strip() or self.r["nombre"]
        self.r["entidad"] = self.ed_entidad.text().strip()
        self.r["codigo"] = self.ed_codigo.text().strip()
        self.r["etiquetaCodigo"] = self.ed_etq_cod.text().strip() or "CÓDIGO"
        self.r["nombreProyecto"] = self.ed_nom_proy.text().strip()
        self.r["firmaNombre"] = self.ed_firma.text().strip()
        self.r["firmaCargo"] = self.ed_cargo.text().strip()
        self.r["titulo"] = self.ed_titulo.text().strip() or ob.TITULO_POR_DEFECTO
        self.r["fechaMinuta"] = "" if self.chk_sin_fecha.isChecked() else self.f_minuta.date().toString("yyyy-MM-dd")
        self.r["fechaRespuesta"] = self.f_resp.date().toString("yyyy-MM-dd")


class DialogoRevisarMinuta(DialogoDatosRonda):
    """Muestra lo que SSPP entendió de la minuta antes de cargarlo."""

    def __init__(self, parent, ronda: dict, avisos: list[str]):
        super().__init__(parent, ronda)
        self.setWindowTitle("Revisar la minuta leída")
        self.resize(900, 680)
        f: QFormLayout = self.layout()
        bb = f.itemAt(f.rowCount() - 1, QFormLayout.SpanningRole).widget()
        n = len(ronda["observaciones"])
        txt = f"<b>Se encontraron {n} observaciones.</b>"
        if avisos:
            txt += "<br>" + "<br>".join(avisos)
        txt += ("<br><span style='color:#5B6B7D'>Si algo quedó mal separado, después puedes usar «Dividir aquí» "
                "y «Unir con la anterior». Puedes revisar los datos de arriba (se leyeron de la minuta).</span>")
        lbl = QLabel(txt)
        lbl.setWordWrap(True)
        t = QTableWidget(n, 3)
        t.setHorizontalHeaderLabels(["Sección", "N°", "Texto"])
        t.setColumnWidth(0, 170)
        t.verticalHeader().setVisible(False)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        t.setWordWrap(True)
        for i, o in enumerate(ronda["observaciones"]):
            texto = (o["grupo"] + "\n- " if o.get("grupo") else "") + o.get("texto", "")
            for c, val in enumerate((o.get("seccion", ""), o.get("numero", ""), texto)):
                t.setItem(i, c, QTableWidgetItem(val))
        t.resizeRowsToContents()
        f.insertRow(f.rowCount() - 1, lbl)
        f.insertRow(f.rowCount() - 1, t)
        if ronda.get("preambulo"):
            pre = QPlainTextEdit(ronda["preambulo"])
            pre.setReadOnly(True)
            pre.setMaximumHeight(90)
            f.insertRow(f.rowCount() - 1, "Encabezado de la minuta\n(no es observación):", pre)
        bb.button(QDialogButtonBox.Ok).setText("Cargar observaciones")
        bb.button(QDialogButtonBox.Ok).setEnabled(True)


class DialogoElegirPartidas(QDialog):
    def __init__(self, parent, datos, ya: set):
        super().__init__(parent)
        self.setWindowTitle("Vincular a partidas")
        self.resize(620, 560)
        v = QVBoxLayout(self)
        self.filtro = QLineEdit()
        self.filtro.setPlaceholderText("Buscar por código o designación…")
        self.filtro.textChanged.connect(self._filtrar)
        v.addWidget(self.filtro)
        self.lst = QListWidget()
        for it in datos.get("items", []):
            el = QListWidgetItem(f"{it.get('codigo', '')}   {it.get('nombre', '')}")
            el.setData(Qt.UserRole, it.get("id"))
            el.setFlags(el.flags() | Qt.ItemIsUserCheckable)
            el.setCheckState(Qt.Checked if it.get("id") in ya else Qt.Unchecked)
            self.lst.addItem(el)
        v.addWidget(self.lst, 1)
        v.addWidget(QLabel("Marca una o varias partidas."))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _filtrar(self, texto):
        t = texto.lower().strip()
        for i in range(self.lst.count()):
            el = self.lst.item(i)
            el.setHidden(bool(t) and t not in el.text().lower())

    def elegidas(self) -> list[str]:
        return [self.lst.item(i).data(Qt.UserRole) for i in range(self.lst.count())
                if self.lst.item(i).checkState() == Qt.Checked]


class DialogoExportarObs(QDialog):
    def __init__(self, parent, ronda, pendientes: int, previas: dict | None = None):
        super().__init__(parent)
        self.setWindowTitle("Exportar respuesta a observaciones")
        v = QVBoxLayout(self)
        if pendientes:
            a = QLabel(f"⚠ Hay {pendientes} observación(es) pendiente(s). Saldrán con «Respuesta: [pendiente]».")
            a.setStyleSheet("color:#B45309; font-weight:600")
            a.setWordWrap(True)
            v.addWidget(a)
        self.chk_obs = QCheckBox("Copiar el texto de cada observación antes de la respuesta")
        self.chk_obs.setChecked(True)
        self.chk_vinc = QCheckBox("Agregar «Ver partida…» con las partidas y documentos vinculados")
        self.chk_negrita = QCheckBox("Toda la respuesta en negrita (si no, solo «Respuesta:»)")
        f = ob.firmante(parent.v.datos, ronda)
        self.chk_firmas = QCheckBox(f"Firma al pie: {f['nombre']} — {f['cargo']}" if f else
                                    "Firma al pie (falta el nombre: ponlo en «Datos de la ronda» o en "
                                    "Datos y logos → Profesional)")
        previas = previas or {}
        self.chk_obs.setChecked(previas.get("incluir_observacion", True))
        self.chk_negrita.setChecked(previas.get("respuesta_negrita", False))
        self.chk_vinc.setChecked(previas.get("incluir_vinculos", False))
        self.chk_firmas.setChecked(previas.get("firmas", True))
        for c in (self.chk_obs, self.chk_negrita, self.chk_vinc, self.chk_firmas):
            v.addWidget(c)
        v.addWidget(QLabel("Formato de tu minuta de respuesta: hoja Carta, letra Arial 10 (la de las EETT),\nlogos arriba, 3 líneas centradas y\n"
                           "subrayadas (título con fecha, proyecto, código), «N. Respecto a …:», a), b)…\n"
                           "y «Respuesta:» en negrita con sangría."))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Exportar…")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def opciones(self) -> dict:
        return {"incluir_observacion": self.chk_obs.isChecked(), "incluir_vinculos": self.chk_vinc.isChecked(),
                "firmas": self.chk_firmas.isChecked(), "respuesta_negrita": self.chk_negrita.isChecked()}


__all__ = ["PaginaObservaciones", "modelo"]
