"""Editor de la especificación técnica: texto + tablas reales + corrector ortográfico."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QAction, QBrush, QColor, QFont, QPainter, QTextBlockFormat, QTextCharFormat,
                           QTextCursor, QTextLength, QTextTableFormat)
from PySide6.QtWidgets import QMenu, QTextEdit, QWidget, QWidgetAction

from . import tablas
from .ortografia import Corrector, ResaltadorOrtografia, palabra_en

PROP_ENCABEZADO = QTextTableFormat.UserProperty + 1
COLOR_BORDE = "#9AA8B8"
GRIS_SOMBRA = "D9D9D9"


# ===========================================================================
# Cuadrícula para elegir filas × columnas (como Word)
# ===========================================================================
class CuadriculaTabla(QWidget):
    elegido = Signal(int, int)
    FILAS, COLS, LADO = 10, 8, 20

    def __init__(self):
        super().__init__()
        self.sel = (0, 0)
        self.setMouseTracking(True)
        self.setFixedSize(self.COLS * self.LADO + 12, self.FILAS * self.LADO + 34)

    def _celda(self, pos: QPoint):
        c = (pos.x() - 6) // self.LADO + 1
        r = (pos.y() - 6) // self.LADO + 1
        if 1 <= r <= self.FILAS and 1 <= c <= self.COLS:
            return r, c
        return None

    def mouseMoveEvent(self, ev):
        rc = self._celda(ev.position().toPoint())
        if rc and rc != self.sel:
            self.sel = rc
            self.update()

    def mouseReleaseEvent(self, ev):
        rc = self._celda(ev.position().toPoint())
        if rc:
            r, c = rc
            self.elegido.emit(r, max(2, c))

    def paintEvent(self, ev):
        p = QPainter(self)
        r_sel, c_sel = self.sel
        for r in range(self.FILAS):
            for c in range(self.COLS):
                rect = QRect(6 + c * self.LADO, 6 + r * self.LADO, self.LADO - 3, self.LADO - 3)
                activa = r < r_sel and c < c_sel
                p.fillRect(rect, QColor("#CFE6EC" if activa else "#FFFFFF"))
                p.setPen(QColor("#0E7490" if activa else "#B8C2CC"))
                p.drawRect(rect)
        p.setPen(QColor("#1B2430"))
        txt = f"{r_sel} × {max(2, c_sel)}  (filas × columnas)" if r_sel else "Elige el tamaño de la tabla"
        p.drawText(QRect(6, self.FILAS * self.LADO + 8, self.width() - 12, 22), Qt.AlignLeft | Qt.AlignVCenter, txt)


# ===========================================================================
# Editor
# ===========================================================================
class EditorEETT(QTextEdit):
    cambiado = Signal()

    def __init__(self):
        super().__init__()
        self._cargando = False
        self.setAcceptRichText(True)
        self.setTabChangesFocus(False)
        self.document().setDocumentMargin(8)
        self.setTabStopDistance(28)
        self.resaltador = ResaltadorOrtografia(self.document())
        self.textChanged.connect(self._al_cambiar)

    # ------------------------------------------------------------------ datos
    def _al_cambiar(self):
        if not self._cargando:
            self.cambiado.emit()

    def set_contenido(self, descripcion: str, formatos: list | None = None):
        self._cargando = True
        self.document().clear()
        cur = QTextCursor(self.document())
        normal = QTextCharFormat()
        bloque_libre = True          # el documento parte con un bloque vacío
        for s in tablas.segmentos(descripcion, formatos):
            if s["tipo"] == "tabla":
                cur.movePosition(QTextCursor.End)
                self._dibujar_tabla(cur, s["celdas"], s["fmt"])
                bloque_libre = True
            else:
                texto = s["texto"] if s["tipo"] != "lista" else f"{s.get('marca', '-')}\t{s['texto']}"
                if not bloque_libre:
                    cur.insertBlock(QTextBlockFormat(), normal)
                cur.setBlockFormat(QTextBlockFormat())
                cur.insertText(texto, normal)
                bloque_libre = False
        self.document().clearUndoRedoStacks()
        self._cargando = False

    def _dibujar_tabla(self, cur: QTextCursor, celdas, fmt):
        filas, cols = len(celdas), max(len(f) for f in celdas)
        tf = QTextTableFormat()
        tf.setBorder(1)
        tf.setBorderBrush(QBrush(QColor(COLOR_BORDE)))
        tf.setBorderStyle(QTextTableFormat.BorderStyle_Solid)
        tf.setBorderCollapse(True)
        tf.setCellPadding(4)
        tf.setCellSpacing(0)
        tf.setWidth(QTextLength(QTextLength.PercentageLength, 100))
        tf.setColumnWidthConstraints([QTextLength(QTextLength.PercentageLength, a * 100)
                                      for a in tablas.anchos(fmt, cols)])
        tf.setProperty(PROP_ENCABEZADO, bool(fmt.get("encabezado")))
        tabla = cur.insertTable(filas, cols, tf)
        for r, c, rs, cs in fmt.get("combinadas", []):
            if r + rs <= filas and c + cs <= cols:
                tabla.mergeCells(r, c, rs, cs)
        tapadas = tablas.cubiertas(fmt)
        for r in range(filas):
            for c in range(cols):
                if (r, c) in tapadas:
                    continue
                celda = tabla.cellAt(r, c)
                sombra = tablas.sombreado(fmt, r, c)
                if sombra:
                    cf = celda.format().toTableCellFormat()
                    cf.setBackground(QColor("#" + sombra))
                    celda.setFormat(cf)
                cc = celda.firstCursorPosition()
                bf = QTextBlockFormat()
                bf.setAlignment({"centro": Qt.AlignHCenter, "derecha": Qt.AlignRight}.get(
                    tablas.alineacion(fmt, r, c), Qt.AlignLeft))
                cc.setBlockFormat(bf)
                ch = QTextCharFormat()
                ch.setFontWeight(QFont.Bold if tablas.es_negrita(fmt, r, c) else QFont.Normal)
                cc.insertText(celdas[r][c], ch)
        cur.setPosition(tabla.lastPosition() + 1)

    def contenido(self) -> tuple[str, list]:
        doc = self.document()
        segs: list[dict] = []
        vistas = set()
        b = doc.begin()
        while b.isValid():
            tabla = QTextCursor(b).currentTable()
            if tabla is not None:
                clave = tabla.firstPosition()
                if clave not in vistas:
                    vistas.add(clave)
                    segs.append(self._leer_tabla(tabla))
                b = doc.findBlock(tabla.lastPosition() + 1)
                if b.isValid() and QTextCursor(b).currentTable() is tabla:
                    b = b.next()
                continue
            texto = b.text()
            if not texto.strip():
                segs.append({"tipo": "vacio", "texto": ""})
            else:
                segs.append({"tipo": "texto", "texto": texto.replace(" ", " ")})
            b = b.next()
        while segs and segs[-1]["tipo"] == "vacio":
            segs.pop()
        while segs and segs[0]["tipo"] == "vacio":
            segs.pop(0)
        # una línea con tabulador escrita a mano se trata como texto normal dentro del editor
        for s in segs:
            if s["tipo"] == "texto" and tablas.es_linea_tabla(s["texto"]):
                s["texto"] = s["texto"].replace("\t", "    ")
        return tablas.unir(segs)

    def _leer_tabla(self, tabla) -> dict:
        filas, cols = tabla.rows(), tabla.columns()
        fmt = tablas.formato_normal(filas, cols)
        fmt["encabezado"] = bool(tabla.format().property(PROP_ENCABEZADO))
        celdas = [["" for _ in range(cols)] for _ in range(filas)]
        for r in range(filas):
            for c in range(cols):
                celda = tabla.cellAt(r, c)
                if celda.row() != r or celda.column() != c:
                    continue                                    # tapada por una combinación
                if celda.rowSpan() > 1 or celda.columnSpan() > 1:
                    fmt["combinadas"].append([r, c, celda.rowSpan(), celda.columnSpan()])
                textos, negrita, alin = [], True, None
                hay_texto = False
                bloque = celda.firstCursorPosition().block()
                fin = celda.lastCursorPosition().position()
                while bloque.isValid() and bloque.position() <= fin:
                    if alin is None:
                        a = bloque.blockFormat().alignment()
                        alin = "centro" if a & Qt.AlignHCenter else "derecha" if a & Qt.AlignRight else "izquierda"
                    textos.append(bloque.text())
                    it = bloque.begin()
                    while not it.atEnd():
                        frag = it.fragment()
                        if frag.isValid() and frag.text().strip():
                            hay_texto = True
                            if frag.charFormat().fontWeight() < QFont.DemiBold:
                                negrita = False
                        it += 1
                    bloque = bloque.next()
                celdas[r][c] = " ".join(t.strip() for t in textos if t.strip())
                es_enc = fmt["encabezado"] and r == 0
                if hay_texto and negrita and not es_enc:
                    fmt["negrita"].append([r, c])
                normal_alin = "centro" if es_enc else "izquierda"
                if alin and alin != normal_alin:
                    fmt["alineacion"][f"{r},{c}"] = alin
                fondo = celda.format().background()
                if fondo.style() != Qt.NoBrush:
                    hexa = fondo.color().name()[1:].upper()
                    if not (es_enc and hexa == "E8EDF4") and hexa != "FFFFFF":
                        fmt["sombreado"][f"{r},{c}"] = hexa
        anchos = [x.rawValue() for x in tabla.format().columnWidthConstraints()
                  if x.type() == QTextLength.PercentageLength]
        if len(anchos) == cols:
            fmt["anchos"] = [round(a, 2) for a in anchos]
        return {"tipo": "tabla", "celdas": celdas, "fmt": fmt}

    # ------------------------------------------------------------------ tablas
    def insertar_tabla(self, filas: int, cols: int):
        cur = self.textCursor()
        if cur.currentTable() is not None:
            cur.setPosition(cur.currentTable().lastPosition() + 1)
        cur.movePosition(QTextCursor.EndOfBlock)          # la tabla va debajo de la línea del cursor
        fmt = tablas.formato_normal(filas, cols)
        self._dibujar_tabla(cur, [[""] * cols for _ in range(filas)], fmt)
        tabla = cur.currentTable() or self._tabla_antes(cur.position())
        if tabla is not None:
            self.setTextCursor(tabla.cellAt(0, 0).firstCursorPosition())
        self.cambiado.emit()

    def _tabla_antes(self, pos):
        c = QTextCursor(self.document())
        c.setPosition(max(0, pos - 1))
        return c.currentTable()

    def _indice_tabla(self, tabla) -> int:
        k, vistas = 0, set()
        b = self.document().begin()
        while b.isValid():
            t = QTextCursor(b).currentTable()
            if t is not None and t.firstPosition() not in vistas:
                if t.firstPosition() == tabla.firstPosition():
                    return k
                vistas.add(t.firstPosition())
                k += 1
            b = b.next()
        return -1

    def _renormalizar(self, cambio_formato=None):
        """Vuelve a dibujar todo desde los datos (deja estilos parejos) y conserva el cursor."""
        pos = self.textCursor().position()
        desc, fmts = self.contenido()
        if cambio_formato is not None:
            cambio_formato(fmts)
        self.set_contenido(desc, fmts)
        c = self.textCursor()
        c.setPosition(min(pos, self.document().characterCount() - 1))
        self.setTextCursor(c)
        self.cambiado.emit()

    def _celdas_sel(self, cur):
        if cur.hasComplexSelection():
            r0, nr, c0, nc = cur.selectedTableCells()
            return [(r, c) for r in range(r0, r0 + nr) for c in range(c0, c0 + nc)]
        celda = cur.currentTable().cellAt(cur)
        return [(celda.row(), celda.column())]

    def _op_formato(self, cur, funcion):
        tabla = cur.currentTable()
        k = self._indice_tabla(tabla)
        celdas = self._celdas_sel(cur)

        def aplicar(fmts):
            if 0 <= k < len(fmts):
                funcion(fmts[k], celdas)
        self._renormalizar(aplicar)

    def _menu_tabla(self, menu: QMenu, cur: QTextCursor):
        tabla = cur.currentTable()
        celda = tabla.cellAt(cur)
        r, c = celda.row(), celda.column()
        m = menu.addMenu("Tabla")

        def op(texto, f):
            a = QAction(texto, m)
            a.triggered.connect(f)
            m.addAction(a)

        def estructura(f):
            def hacer():
                f()
                self._renormalizar()
            return hacer
        op("Insertar fila arriba", estructura(lambda: tabla.insertRows(r, 1)))
        op("Insertar fila abajo", estructura(lambda: tabla.insertRows(r + celda.rowSpan(), 1)))
        op("Insertar columna a la izquierda", estructura(lambda: tabla.insertColumns(c, 1)))
        op("Insertar columna a la derecha", estructura(lambda: tabla.insertColumns(c + celda.columnSpan(), 1)))
        m.addSeparator()
        op("Eliminar fila", estructura(lambda: tabla.removeRows(r, 1) if tabla.rows() > 1 else None))
        op("Eliminar columna", estructura(lambda: tabla.removeColumns(c, 1) if tabla.columns() > 2 else None))
        m.addSeparator()
        if cur.hasComplexSelection():
            op("Combinar celdas seleccionadas", estructura(lambda: tabla.mergeCells(cur)))
        if celda.rowSpan() > 1 or celda.columnSpan() > 1:
            op("Separar celdas", estructura(lambda: tabla.splitCell(r, c, 1, 1)))
        m.addSeparator()

        def negrita(fmt, sel):
            todas = all([x, y] in fmt["negrita"] for x, y in sel)
            fmt["negrita"] = [p for p in fmt["negrita"] if tuple(p) not in sel]
            if not todas:
                fmt["negrita"] += [[x, y] for x, y in sel]
        op("Negrita en celdas", lambda: self._op_formato(cur, negrita))

        def sombra(fmt, sel):
            claves = [f"{x},{y}" for x, y in sel]
            todas = all(fmt["sombreado"].get(k) for k in claves)
            for k in claves:
                if todas:
                    fmt["sombreado"].pop(k, None)
                else:
                    fmt["sombreado"][k] = GRIS_SOMBRA
        op("Sombrear celdas (gris)", lambda: self._op_formato(cur, sombra))
        alin = m.addMenu("Alinear celdas")
        for texto, valor in (("Izquierda", "izquierda"), ("Centro", "centro"), ("Derecha", "derecha")):
            a = QAction(texto, alin)
            a.triggered.connect(lambda _=False, v=valor: self._op_formato(
                cur, lambda fmt, sel, v=v: fmt["alineacion"].update({f"{x},{y}": v for x, y in sel})))
            alin.addAction(a)

        def encabezado(fmt, sel):
            fmt["encabezado"] = not fmt.get("encabezado")
        op(("Quitar" if tabla.format().property(PROP_ENCABEZADO) else "Usar") + " primera fila como encabezado",
           lambda: self._op_formato(cur, encabezado))
        m.addSeparator()

        def borrar():
            cc = QTextCursor(self.document())
            cc.setPosition(tabla.firstPosition() - 1)
            cc.setPosition(tabla.lastPosition() + 1, QTextCursor.KeepAnchor)
            cc.removeSelectedText()
            self._renormalizar()
        op("Eliminar tabla", borrar)

    # ------------------------------------------------------------------ menú contextual
    def contextMenuEvent(self, ev):
        menu = self.createStandardContextMenu()
        cur = self.cursorForPosition(ev.pos())
        primero = menu.actions()[0] if menu.actions() else None
        corrector = Corrector.obtener()
        # Ortografía
        datos = palabra_en(cur.block().text(), cur.positionInBlock())
        if datos and corrector.disponible and not corrector.correcta(datos[2]):
            ini, fin, palabra = datos
            base = cur.block().position()
            sugeridas = corrector.sugerencias(palabra)
            for s in sugeridas:
                a = QAction(s, menu)
                f = a.font()
                f.setBold(True)
                a.setFont(f)
                a.triggered.connect(lambda _=False, s=s, i=base + ini, j=base + fin: self._reemplazar(i, j, s))
                menu.insertAction(primero, a)
            if not sugeridas:
                a = QAction("(sin sugerencias)", menu)
                a.setEnabled(False)
                menu.insertAction(primero, a)
            a = QAction(f"Agregar «{palabra}» al diccionario", menu)
            a.triggered.connect(lambda _=False, p=palabra: self._agregar_dic(p))
            menu.insertAction(primero, a)
            menu.insertSeparator(primero)
        # Tabla
        actual = self.textCursor()
        if actual.currentTable() is None or cur.currentTable() is not None:
            actual = cur if not actual.hasComplexSelection() else actual
        if actual.currentTable() is not None:
            menu.addSeparator()
            self._menu_tabla(menu, actual)
        menu.exec(ev.globalPos())

    def _reemplazar(self, i, j, texto):
        c = QTextCursor(self.document())
        c.setPosition(i)
        c.setPosition(j, QTextCursor.KeepAnchor)
        c.insertText(texto, c.charFormat())

    def _agregar_dic(self, palabra):
        Corrector.obtener().agregar(palabra)
        self.resaltador.rehighlight()

    # ------------------------------------------------------------------ pegar
    def insertFromMimeData(self, origen):
        html = origen.html() if origen.hasHtml() else ""
        if "<table" in html.lower():
            super().insertFromMimeData(origen)          # tabla desde Word/Excel: se conserva
            QTimer.singleShot(0, self._renormalizar)
        elif origen.hasText():
            self.textCursor().insertText(origen.text(), QTextCharFormat())
        else:
            super().insertFromMimeData(origen)

    def canInsertFromMimeData(self, origen):
        return origen.hasText() or origen.hasHtml() or super().canInsertFromMimeData(origen)


def boton_insertar_tabla(editor: EditorEETT, boton):
    """Configura un QToolButton con el menú de cuadrícula."""
    menu = QMenu(boton)
    accion = QWidgetAction(menu)
    grid = CuadriculaTabla()

    def elegido(f, c):
        menu.close()
        editor.setFocus()
        editor.insertar_tabla(f, c)
    grid.elegido.connect(elegido)
    accion.setDefaultWidget(grid)
    menu.addAction(accion)
    boton.setMenu(menu)
    return grid


__all__ = ["EditorEETT", "CuadriculaTabla", "boton_insertar_tabla", "QSize"]
