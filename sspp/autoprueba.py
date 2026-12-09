"""Verificación de la instalación: genera todos los documentos con un proyecto de prueba
y los vuelve a leer. Se usa desde Ayuda → Verificar instalación, o con:
    python -m sspp --autoprueba
"""

from __future__ import annotations

import os
import tempfile
import time
import traceback


def _proyecto_prueba():
    from . import gantt, modelo
    d = modelo.proyecto_en_blanco()
    p = d["proyecto"]
    p.update(nombre="PROYECTO DE PRUEBA SSPP", mandante="Ilustre Municipalidad de Purranque",
             profesional="Profesional de prueba", region="De Los Lagos", provincia="Osorno", comuna="Purranque",
             ubicacion="Calle de prueba 123", version="REV01", montoDisponible=50_000_000, valorUF=39_000,
             fechaUF=p["fecha"])
    f = modelo.firma_en_blanco()
    f.update(nombre="NOMBRE DE PRUEBA", cargo="CARGO DE PRUEBA", enPresupuesto=True, enEett=True, enGantt=True)
    p["firmas"] = [f]

    def it(cod, nom, un="", cant=None, pu=None, desc=""):
        x = modelo.item_en_blanco(cod, nom)
        x.update(unidad=un, cantidad=cant, valorUnitario=pu, descripcion=desc)
        return x
    d["items"] = [
        it("A", "GENERALIDADES", desc="Texto de generalidades.\n-\tNCh433 y DS61\n-\tNCh1198"),
        it("1", "OBRAS PRELIMINARES"),
        it("1.1", "Instalación de faenas", "GL", 1, 1_500_000, "Bodega y servicios higiénicos."),
        it("1.2", "Base estabilizada", "M3", 120.5, 18_000,
           "Granulometría (símbolos: ≥ ≤ ± Ø m² m³):\nTamiz (mm)\tTamiz ASTM\t% que pasa\n25\t1\"\t100\n"
           "20\t3/4\"\t75 – 100\nNota\t\t\n\nC.B.R. ≥ 60%."),
        it("2", "OBRA GRUESA"),
        it("2.1", "Excavaciones", "M3", 35, 12_500, "Hasta sello de fundación."),
    ]
    d["items"][3]["tablasFormato"] = [{"filas": 4, "cols": 3, "encabezado": True, "combinadas": [[3, 0, 1, 3]],
                                       "negrita": [], "alineacion": {}, "sombreado": {"3,0": "D9D9D9"}, "anchos": []}]
    for k, x in enumerate(d["items"]):
        if modelo.es_partida(x):
            gantt.fijar_rango(x, 1 + 2 * k, 3)
    modelo.asegurar_documentos(d)
    return d


def ejecutar(carpeta: str | None = None) -> tuple[list[tuple[bool, str]], str]:
    carpeta = carpeta or tempfile.mkdtemp(prefix="sspp_autoprueba_")
    os.makedirs(carpeta, exist_ok=True)
    res: list[tuple[bool, str]] = []

    def paso(nombre, funcion):
        t = time.time()
        try:
            detalle = funcion()
            res.append((True, f"{nombre}: OK{(' — ' + detalle) if detalle else ''} ({time.time() - t:.1f} s)"))
        except Exception as e:  # noqa: BLE001
            res.append((False, f"{nombre}: ERROR — {e}\n{traceback.format_exc(limit=3)}"))

    def libs():
        import importlib
        salida = []
        for m in ("PySide6", "reportlab", "docx", "openpyxl", "spylls", "pypdfium2"):
            mod = importlib.import_module(m)
            salida.append(f"{m} {getattr(mod, '__version__', '')}".strip())
        return ", ".join(salida)
    paso("Librerías", libs)

    from . import excel, expediente, fuentes, gantt, modelo, pdf, versiones, word
    paso("Letra de los PDF", lambda: fuentes.f() + (" (los símbolos ≥ ≤ ± podrían no verse)"
                                                    if fuentes.f() == "Helvetica" else ""))
    d = _proyecto_prueba()
    r = lambda n: os.path.join(carpeta, n)  # noqa: E731

    paso("Guardar y abrir proyecto", lambda: (modelo.guardar(d, r("prueba.json")),
                                               f"{len(modelo.abrir(r('prueba.json'))['items'])} partidas")[1])
    paso("Copia para SIGO", lambda: modelo.exportar_para_sigo(d, r("prueba_SIGO.json")))
    paso("PDF Presupuesto", lambda: pdf.generar_presupuesto(d, r("Presupuesto.pdf")))
    paso("PDF EETT (portada, índice, tabla)", lambda: pdf.generar_eett(d, r("EETT.pdf")))
    paso("PDF Carta Gantt (doble carta)", lambda: gantt.generar_pdf(d, r("Carta Gantt.pdf")))
    paso("PDF Itemizado", lambda: pdf.generar_itemizado(d, r("Itemizado.pdf")))
    paso("Word Presupuesto", lambda: word.exportar_presupuesto(d, r("Presupuesto.docx")))
    paso("Word EETT", lambda: word.exportar_eett(d, r("EETT.docx")))
    paso("Excel Presupuesto", lambda: excel.exportar_presupuesto(d, r("Presupuesto.xlsx")))
    paso("Excel Carta Gantt", lambda: gantt.generar_excel(d, r("Carta Gantt.xlsx")))
    paso("Expediente ZIP", lambda: (expediente.crear_zip(d, r("Expediente.zip")), "")[1])

    def reimportar_word():
        items = word.importar_eett(r("EETT.docx"))
        con_tabla = sum(1 for x in items if x.get("tablasFormato"))
        return f"{len(items)} partidas leídas, {con_tabla} con tabla"
    paso("Importar el Word generado", reimportar_word)

    def reimportar_excel():
        filas = list(excel.leer_hojas(r("Presupuesto.xlsx")).values())[0]
        i, mapa = excel.detectar_columnas(filas)
        return f"{len(excel.convertir(filas, i, mapa))} filas leídas"
    paso("Importar el Excel generado", reimportar_excel)

    def vista():
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(r("EETT.pdf"))
        n = len(doc)
        img = doc[0].render(scale=0.5).to_pil()
        doc.close()
        return f"{n} hojas, primera hoja {img.width}×{img.height} px"
    paso("Vista previa (dibujar hojas)", vista)

    def corrector():
        from .ortografia import Corrector
        c = Corrector.obtener()
        if not c.disponible:
            raise RuntimeError("diccionario no disponible")
        return f"'hormigon' → {', '.join(c.sugerencias('hormigon')[:3])}"
    paso("Corrector ortográfico", corrector)

    def vers():
        versiones.guardar_version(d, "REV01")
        d["items"][2]["cantidad"] = 2
        return f"{len(versiones.comparar(versiones.lista(d)[0], versiones.foto(d))['cambios'])} cambio(s) detectados"
    paso("Versiones", vers)

    def autoguardado_y_bak():
        from . import respaldo
        base = os.path.join(carpeta, "usuario")
        ag = respaldo.Autoguardado(base)
        ag.guardar(d, r("prueba.json"))
        ok_ag = respaldo.leer_info(ag.ruta) is not None
        ag.borrar()
        modelo.guardar(d, r("prueba.json"))
        bak = respaldo.crear_respaldo(r("prueba.json"))
        if not (ok_ag and bak and os.path.exists(bak)):
            raise RuntimeError("no se creó el autoguardado o el .bak")
        modelo.abrir(bak)
        return f"autoguardado OK, respaldo {os.path.basename(bak)}"
    paso("Autoguardado y respaldo .bak", autoguardado_y_bak)

    def observaciones_paso():
        from . import observaciones as ob
        minuta = ("GOBIERNO REGIONAL\nMINUTA DE OBSERVACIONES\nCódigo BIP 40012345-0\n"
                  "1. Respecto al presupuesto: desglosar la partida 1.2.\n2. EETT: Se solicita:\n"
                  "a) incluir pintura.\nb) corregir unidad.\n3.- Adjuntar plano.\n")
        import docx as _docx
        w = _docx.Document()
        for ln in minuta.strip().split("\n"):
            w.add_paragraph(ln)
        w.save(r("Minuta de prueba.docx"))
        ronda, _ = ob.ronda_desde_texto(d, ob.texto_de_archivo(r("Minuta de prueba.docx")), "Minuta de prueba.docx")
        if len(ronda["observaciones"]) != 3:
            raise RuntimeError(f"se esperaban 3 observaciones y se leyeron {len(ronda['observaciones'])}")
        ronda["observaciones"][0]["respuesta"] = "Se desglosa."
        ob.exportar_word(d, ronda, r("Respuesta observaciones.docx"))
        return "3 observaciones leídas y respuesta en Word"
    paso("Observaciones (leer minuta y exportar)", observaciones_paso)

    bien = sum(1 for ok, _ in res if ok)
    texto = (f"Verificación de SSPP — {bien} de {len(res)} pruebas correctas\n"
             f"Archivos generados en: {carpeta}\n\n" + "\n".join(("✔ " if ok else "✘ ") + m for ok, m in res))
    with open(r("autoprueba.txt"), "w", encoding="utf-8") as f:
        f.write(texto)
    return res, texto
