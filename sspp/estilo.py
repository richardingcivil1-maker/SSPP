"""Colores y hoja de estilo (QSS) de la interfaz — Opción A, barra lateral."""

AZUL_BARRA = "#3D1214"        # rojo oscuro (barra lateral)
AZUL_BARRA_ACTIVO = "#6B1F22"
AZUL_CAJA = "#521A1D"
ACENTO = "#B91C1C"        # rojo (botón principal)
ACENTO_SUAVE = "#FBEAEA"
NARANJO = "#F59E0B"
FONDO = "#F7F4F4"
BORDE = "#E6DCDC"
TEXTO = "#1B2430"
TEXTO_SUAVE = "#5B6B7D"
TITULO_N0 = "#F8ECEC"     # fila de capítulo
TITULO_N1 = "#FBF6F6"     # fila de subcapítulo
SELECCION = "#FFF2D6"     # fila seleccionada (naranjo muy claro)

QSS = f"""
* {{ font-family: "Segoe UI", "Inter", sans-serif; font-size: 10pt; color: {TEXTO}; }}
QMainWindow, #contenido {{ background: {FONDO}; }}
QMenuBar {{ background: #FFFFFF; border-bottom: 1px solid {BORDE}; }}
QMenuBar::item:selected {{ background: {ACENTO_SUAVE}; }}
QStatusBar {{ background: #FFFFFF; border-top: 1px solid {BORDE}; color: {TEXTO_SUAVE}; }}

/* ---------- barra lateral ---------- */
#barra {{ background: {AZUL_BARRA}; }}
#barra QLabel {{ color: #E8CFCF; background: transparent; }}
#marca {{ color: #FFFFFF; font-size: 13pt; font-weight: 700; }}
#submarca {{ color: #C9A0A0; font-size: 8.5pt; }}
#seccion {{ color: #B98E8E; font-size: 8pt; letter-spacing: 1px; }}
QPushButton#nav {{
    color: #E8CFCF; background: transparent; border: 0; border-radius: 8px;
    padding: 10px 12px; text-align: left; font-size: 10pt;
}}
QPushButton#nav:hover {{ background: #561A1D; color: #FFFFFF; }}
QPushButton#nav:checked {{ background: {AZUL_BARRA_ACTIVO}; color: #FFFFFF; font-weight: 600; }}
#cajaTotal {{ background: {AZUL_CAJA}; border-radius: 10px; }}
#cajaTotal QLabel#totalEtiqueta {{ color: #C9A0A0; font-size: 8.5pt; }}
#cajaTotal QLabel#totalValor {{ color: #FFFFFF; font-size: 14pt; font-weight: 700; }}
#cajaTotal QLabel#totalOk {{ color: #7DD3A8; font-size: 8.5pt; }}
#cajaTotal QLabel#totalMal {{ color: #FCA5A5; font-size: 8.5pt; }}

/* ---------- encabezado ---------- */
#encabezado {{ background: #FFFFFF; border-bottom: 1px solid {BORDE}; }}
#encProyectoEtiqueta {{ color: {TEXTO_SUAVE}; font-size: 8.5pt; }}
#encProyecto {{ font-size: 12pt; font-weight: 600; }}

/* ---------- botones ---------- */
QPushButton, QToolButton {{
    background: #FFFFFF; border: 1px solid #C9D2DC; border-radius: 7px;
    padding: 6px 14px; min-height: 22px;
}}
QPushButton:hover, QToolButton:hover {{ background: #F3F6F9; }}
QPushButton:disabled, QToolButton:disabled {{ color: #9AA6B2; background: #F4F6F8; border-color: #E1E6EC; }}
QPushButton#primario, QToolButton#primario {{
    background: {ACENTO}; color: #FFFFFF; border: 0; font-weight: 600; padding: 7px 16px;
}}
QPushButton#primario:hover, QToolButton#primario:hover {{ background: #991B1B; }}
QToolButton::menu-indicator {{ image: none; width: 0; }}
QPushButton#suave {{ background: {ACENTO_SUAVE}; color: #8B1A1A; border: 0; font-weight: 600; }}
QPushButton#gris {{ background: #F1F3F6; border: 0; }}
QPushButton#gris:hover {{ background: #E6EAEF; }}

/* ---------- tarjetas ---------- */
#tarjeta {{ background: #FFFFFF; border: 1px solid {BORDE}; border-radius: 12px; }}
#tarjeta QLabel {{ background: transparent; }}
#barraTabla {{ border-bottom: 1px solid #E7EBF0; }}
#etiquetaChica {{ color: {TEXTO_SUAVE}; font-size: 8.5pt; }}
#tituloPartida {{ font-size: 11.5pt; font-weight: 600; }}
#etiquetaCampo {{ color: #3A4756; font-weight: 600; font-size: 9pt; }}
#ayuda {{ color: {TEXTO_SUAVE}; font-size: 8.5pt; }}
#tituloPagina {{ font-size: 14pt; font-weight: 600; }}

QGroupBox {{ background: #FFFFFF; border: 1px solid {BORDE}; border-radius: 12px;
            margin-top: 14px; padding: 16px 14px 12px 14px; font-weight: 600; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 14px; padding: 0 4px; color: {TEXTO}; }}

QLineEdit, QPlainTextEdit, QDateEdit, QDoubleSpinBox, QComboBox, QTextBrowser, QListWidget {{
    background: #FFFFFF; border: 1px solid #C9D2DC; border-radius: 7px; padding: 5px 8px;
    selection-background-color: {ACENTO};
}}
QLineEdit:focus, QPlainTextEdit:focus, QDateEdit:focus, QDoubleSpinBox:focus {{ border: 1px solid {ACENTO}; }}

/* ---------- tablas ---------- */
QTableWidget {{
    background: #FFFFFF; border: 0; gridline-color: #EEF1F4;
    selection-background-color: {SELECCION}; selection-color: {TEXTO};
}}
QHeaderView::section {{
    background: #F7F9FB; color: {TEXTO_SUAVE}; border: 0; border-bottom: 1px solid #E7EBF0;
    padding: 7px 8px; font-weight: 600; font-size: 9pt;
}}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: #C9D2DC; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
"""
