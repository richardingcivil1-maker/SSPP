"""Pruebas automáticas. Ejecutar con:  python -m pytest"""

from sspp import modelo
from sspp.papel import medidas_mm


def _item(codigo, cant=None, pu=None):
    it = modelo.item_en_blanco(codigo, "x")
    it.update(cantidad=cant, valorUnitario=pu)
    return it


def test_totales_igual_que_sigo():
    d = modelo.proyecto_en_blanco()
    d["items"] = [_item("A"), _item("A.1", 5, 1000),   # letra: no entra al presupuesto
                  _item("1"), _item("1.1", 2, 1000), _item("1.2", 1, 500)]
    t = modelo.totales(d)
    assert t["neto"] == 2500
    assert t["gg"] == 250          # 10 % del neto
    assert t["ut"] == 375          # 15 % del neto
    assert round(t["iva"]) == round((2500 + 250 + 375) * 0.19)
    assert round(t["total"]) == round(3125 * 1.19)


def test_leer_numero_formato_chileno():
    assert modelo.leer_numero("1.234.567") == 1234567
    assert modelo.leer_numero("12,5") == 12.5
    assert modelo.leer_numero("$45.000") == 45000
    assert modelo.leer_numero("") is None


def test_oficio_chile_exacto():
    assert medidas_mm({"papel": "oficio"}) == (215.9, 330.2)
    assert medidas_mm({"papel": "oficio", "orientacion": "horizontal"}) == (330.2, 215.9)


def test_conserva_campos_de_sigo(tmp_path):
    d = modelo.proyecto_en_blanco()
    d["proyecto"]["gantt"] = {"inicioObra": "2026-01-05", "totalSemanas": 20}
    d["documentos"] = {"carpetas": [], "archivos": []}
    ruta = tmp_path / "p.json"
    modelo.guardar(d, ruta)
    r = modelo.abrir(ruta)
    assert r["proyecto"]["gantt"]["totalSemanas"] == 20
    assert "documentos" in r
    modelo.exportar_para_sigo(r, tmp_path / "s.json")
    assert "sspp" not in modelo.json.load(open(tmp_path / "s.json", encoding="utf-8"))


def test_deshacer_rehacer():
    from sspp.historial import Historial
    h = Historial(agrupar_seg=0)
    d = {"x": 1}
    h.reiniciar(d)
    d["x"] = 2; h.registrar(d)
    d["x"] = 3; h.registrar(d)
    assert h.deshacer() == {"x": 2}
    assert h.deshacer() == {"x": 1}
    assert h.deshacer() is None
    assert h.rehacer() == {"x": 2}
    assert h.rehacer() == {"x": 3}
    assert h.rehacer() is None


def _it(c, titulo=False):
    it = modelo.item_en_blanco(c, c)
    if not titulo:
        it.update(cantidad=1, valorUnitario=1)
    return it


def test_renumerar_como_sigo():
    from sspp import numeracion as n
    items = [_it("A", True), _it("6", True), _it("6.1"), _it("6.5"), _it("8", True), _it("8.3", True), _it("8.3.9")]
    items[3]["ganttPred"] = "6.1"
    n.renumerar_todo(items)
    assert [i["codigo"] for i in items] == ["A", "6", "6.1", "6.2", "7", "7.1", "7.1.1"]


def test_mover_bloque_con_subpartidas():
    from sspp import numeracion as n
    items = [_it("1", True), _it("1.1"), _it("2", True), _it("2.1"), _it("2.2")]
    k = n.mover_bloque(items, 2, -1)
    n.renumerar_todo(items)
    assert k == 0
    assert [(i["codigo"], i["nombre"]) for i in items] == [("1", "2"), ("1.1", "2.1"), ("1.2", "2.2"), ("2", "1"), ("2.1", "1.1")]
    assert n.mover_bloque(items, 1, -1) is None     # primera partida del capítulo no sube


def test_codigo_tentativo():
    from sspp import numeracion as n
    items = [_it("1", True), _it("1.1"), _it("1.2")]
    assert n.codigo_tentativo(items, 1, titulo=False).count(".") == 1   # bajo título → dentro
    assert n.codigo_tentativo(items, 3, titulo=False).count(".") == 1   # bajo partida → mismo nivel
    assert n.codigo_tentativo(items, 3, titulo=True).count(".") == 0    # título bajo partida → capítulo


def test_titulo_nuevo_no_roba_partidas():
    from sspp import numeracion as n
    items = [_it("1", True), _it("1.1"), _it("1.2"), _it("2", True), _it("2.1")]
    pos, cod = n.lugar_para_titulo(items, 0)           # sobre el capítulo 1
    assert pos == 3 and cod.count(".") == 0
    pos, cod = n.lugar_para_titulo(items, 1)           # sobre la partida 1.1
    assert pos == 3 and cod.count(".") == 0


def test_firmas_filas():
    from sspp.firmas import filas
    assert [filas(n) for n in range(1, 8)] == [[1], [2], [3], [2, 2], [3, 2], [3, 3], [3, 3, 1]]


def test_revision_detecta_problemas():
    from sspp import revision
    d = modelo.proyecto_en_blanco()
    d["proyecto"]["nombre"] = "X"
    d["proyecto"]["montoDisponible"] = 100
    a = _it("1", True); b = _it("1.1"); b["unidad"] = "M2"; b["valorUnitario"] = 500
    c = _it("1.1"); c["unidad"] = "m²"; c["cantidad"] = 3; c["valorUnitario"] = None
    d["items"] = [a, b, c]
    msgs = " | ".join(x["mensaje"] for x in revision.revisar(d))
    assert "repetido" in msgs and "le falta precio" in msgs and "supera el monto" in msgs
    assert "especificación técnica" in msgs and "escrita de 2 formas" in msgs


def test_tablas_ida_y_vuelta():
    from sspp import tablas
    desc = "Texto antes\n-\tpunto de lista\nTamiz\tASTM\t% pasa\n25\t1\"\t100\n20\t3/4\"\t75 – 100\n\nTexto después"
    fmt = [{"filas": 3, "cols": 3, "encabezado": True, "combinadas": [[1, 0, 1, 2]], "negrita": [],
            "alineacion": {"1,2": "derecha"}, "sombreado": {}, "anchos": [2, 1, 1]}]
    segs = tablas.segmentos(desc, fmt)
    tipos = [s["tipo"] for s in segs]
    assert tipos == ["texto", "lista", "tabla", "vacio", "texto"]
    t = segs[2]
    assert t["celdas"][2] == ["20", '3/4"', "75 – 100"] and t["fmt"]["combinadas"] == [[1, 0, 1, 2]]
    desc2, fmt2 = tablas.unir(segs)
    assert desc2 == desc and fmt2[0]["combinadas"] == [[1, 0, 1, 2]]
    # si la tabla cambia de tamaño fuera de SSPP, el formato guardado se ignora
    segs3 = tablas.segmentos(desc + "\n1\t2\t3\n4\t5\t6", fmt)
    assert segs3[2]["fmt"]["combinadas"] == [[1, 0, 1, 2]] and segs3[-1]["fmt"]["combinadas"] == []


def test_word_tabla_con_formato(tmp_path):
    import docx
    from sspp import word
    d = docx.Document()
    p = d.add_paragraph()
    p.add_run("1.1 Base estabilizada M3").bold = True
    t = d.add_table(rows=3, cols=3)
    for c, h in enumerate(["Tamiz", "ASTM", "% pasa"]):
        t.cell(0, c).paragraphs[0].add_run(h).bold = True
    t.cell(1, 0).text, t.cell(1, 1).text, t.cell(1, 2).text = "25", '1"', "100"
    t.cell(2, 0).merge(t.cell(2, 2))
    t.cell(2, 0).text = "Nota"
    ruta = tmp_path / "t.docx"
    d.save(ruta)
    it = word.importar_eett(str(ruta))[0]
    assert it["codigo"] == "1.1" and it["unidad"] == "M3"
    fmt = it["tablasFormato"][0]
    assert fmt["encabezado"] is True and fmt["combinadas"] == [[2, 0, 1, 3]]
    assert "25\t1\"\t100" in it["descripcion"]


def test_editor_ida_y_vuelta():
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from sspp.editor_eett import EditorEETT
    e = EditorEETT()
    for d in ["Antes\n-\tlista\nA\tB\tC\n1\t2\t3\n\nDespués", "a\tb\nc\td", "Solo texto"]:
        e.set_contenido(d, [])
        assert e.contenido()[0] == d
    assert app is not None


def test_exportar_sigo_quita_campos_sspp(tmp_path):
    import json
    d = modelo.proyecto_en_blanco()
    d["proyecto"]["logo2"] = "x"
    it = _it("1.1")
    it["tablasFormato"] = [{}]
    d["items"] = [it]
    modelo.exportar_para_sigo(d, tmp_path / "s.json")
    s = json.load(open(tmp_path / "s.json", encoding="utf-8"))
    assert "logo2" not in s["proyecto"] and "tablasFormato" not in s["items"][0] and "sspp" not in s


def test_excel_ida_y_vuelta(tmp_path):
    from sspp import excel
    d = modelo.proyecto_en_blanco()
    d["items"] = [_it("1", True), _it("1.1"), _it("1.2")]
    d["items"][1].update(unidad="M2", cantidad=12.5, valorUnitario=3000)
    excel.exportar_presupuesto(d, tmp_path / "p.xlsx")
    filas = list(excel.leer_hojas(str(tmp_path / "p.xlsx")).values())[0]
    i, mapa = excel.detectar_columnas(filas)
    assert set(mapa) == {"codigo", "nombre", "unidad", "cantidad", "valorUnitario"}
    items = excel.convertir(filas, i, mapa)
    assert [x["codigo"] for x in items] == ["1", "1.1", "1.2"]
    assert items[1]["cantidad"] == 12.5 and items[1]["valorUnitario"] == 3000 and items[1]["unidad"] == "M2"


def test_total_en_uf():
    d = modelo.proyecto_en_blanco()
    d["items"] = [_it("1.1")]
    d["items"][0].update(cantidad=1, valorUnitario=1000)
    d["proyecto"].update(ggPct=0, utPct=0, ivaPct=0)
    assert modelo.total_uf(d) is None
    d["proyecto"]["valorUF"] = 40000
    assert modelo.fmt_uf(modelo.total_uf(d)) == "0,03"


def test_vista_previa_busca_partida():
    from sspp.vista_previa import buscar_partida
    reg = {"a": {"pagina": 1, "y0": 700, "y1": 712}, "b": {"pagina": 1, "y0": 500, "y1": 512},
           "c": {"pagina": 2, "y0": 760, "y1": 772}}
    assert buscar_partida(reg, 1, 706) == "a"          # sobre el título
    assert buscar_partida(reg, 1, 600) == "a"          # en el texto bajo "a"
    assert buscar_partida(reg, 1, 300) == "b"
    assert buscar_partida(reg, 2, 790) == "b"          # arriba de la hoja 2, antes de "c"
    assert buscar_partida(reg, 2, 100) == "c"


def test_versiones_comparar():
    from sspp import versiones
    d = modelo.proyecto_en_blanco()
    a, b = _it("1.1"), _it("1.2")
    a.update(cantidad=2, valorUnitario=100)
    d["items"] = [a, b]
    versiones.guardar_version(d, "REV01")
    a["cantidad"] = 3
    d["items"].append(_it("1.3"))
    d["items"].remove(b)
    r = versiones.comparar(versiones.lista(d)[0], versiones.foto(d))
    tipos = sorted({c["tipo"] for c in r["cambios"]})
    assert tipos == ["agregada", "eliminada", "modificada"]
    assert versiones.siguiente_nombre(d) == "REV02"


def test_partida_bajo_titulo_con_letra():
    from sspp import modelo, numeracion
    A = modelo.item_en_blanco("A", "GENERALIDADES")
    A1 = modelo.item_en_blanco("A.1", "Alcance")
    A1.update(cantidad=1, valorUnitario=0)
    nueva = modelo.item_en_blanco()
    nueva.update(cantidad=0, valorUnitario=0)
    assert numeracion.codigo_con_letra([A, A1], A, False) == "A.2"
    assert numeracion.codigo_con_letra([A, A1], A1, False) == "A.2"


def test_gantt_termina_en_ultima_actividad_y_titulo_presupuesto():
    from sspp import gantt, modelo
    d = modelo.proyecto_en_blanco()
    x = modelo.item_en_blanco("1.1", "Partida")
    x.update(cantidad=1, valorUnitario=1)
    gantt.fijar_rango(x, 3, 19)          # semanas 3 a 21
    d["items"] = [modelo.item_en_blanco("1", "TÍTULO"), x]
    assert gantt.semanas_documento(d) == 21
    assert gantt.total_semanas(d) == 24
    assert modelo.titulo_presupuesto(d) == "Presupuesto oficial estimativo"
    d[modelo.CLAVE_SSPP]["tituloPresupuesto"] = "Presupuesto estimativo de obra"     # proyecto de v1.5.4 o antes
    assert modelo.titulo_presupuesto(modelo.normalizar(d)) == "Presupuesto oficial estimativo"


# ---------------------------------------------------------------- v1.5.0 (Plan 03: 1, 2 y 19)
def test_autoguardado_y_recuperacion(tmp_path):
    from sspp import respaldo
    d = modelo.proyecto_en_blanco()
    d["proyecto"]["nombre"] = "PRUEBA"
    ag = respaldo.Autoguardado(str(tmp_path))
    ag.guardar(d, str(tmp_path / "p.json"))
    # La misma sesión (este proceso) no se ofrece si se excluye; uno de un proceso muerto sí
    assert respaldo.huerfanos(str(tmp_path), excluir=[ag.ruta]) == []
    env = modelo.json.load(open(ag.ruta, encoding="utf-8"))
    env["_autoguardadoSSPP"]["pid"] = 999999999          # proceso que ya no existe (se cayó)
    modelo.json.dump(env, open(ag.ruta, "w", encoding="utf-8"))
    h = respaldo.huerfanos(str(tmp_path))
    assert len(h) == 1 and h[0]["nombre"] == "PRUEBA"
    assert respaldo.cargar(h[0]["archivo"])["proyecto"]["nombre"] == "PRUEBA"
    ag.borrar()
    assert respaldo.huerfanos(str(tmp_path)) == []


def test_respaldos_bak_rotan(tmp_path):
    import os
    import time
    from sspp import respaldo
    ruta = str(tmp_path / "Mi proyecto.json")
    d = modelo.proyecto_en_blanco()
    assert respaldo.crear_respaldo(ruta) is None            # aún no existe: nada que respaldar
    for k in range(5):
        d["proyecto"]["nombre"] = f"v{k}"
        respaldo.crear_respaldo(ruta, conservar=3)
        modelo.guardar(d, ruta)
        t = time.time() - 100 * (5 - k)
        os.utime(ruta, (t, t))                               # fechas distintas
    lista = respaldo.respaldos(ruta)
    assert len(lista) == 3                                   # solo los últimos 3
    assert modelo.abrir(lista[0]["ruta"])["proyecto"]["nombre"] == "v3"
    # guardar sin cambios no duplica el respaldo
    respaldo.crear_respaldo(ruta, conservar=3)
    respaldo.crear_respaldo(ruta, conservar=3)
    assert len(respaldo.respaldos(ruta)) == 3
    assert not os.path.exists(ruta + ".tmp")


MINUTA = """GOBIERNO REGIONAL DE LOS LAGOS
MINUTA DE OBSERVACIONES
Proyecto: CONSTRUCCIÓN SEDE SOCIAL
Código BIP 40012345-0
Puerto Montt, 3 de diciembre de 2026

ARQUITECTURA
1. Respecto al presupuesto: se debe
desglosar la partida 3.2 de radier, indicando espesor y tipo de hor-
migón.
2. EETT: Se solicita:
a) Incluir especificación de pintura.
b) Corregir unidad de la partida 4.1.
3.- Adjuntar plano de emplazamiento.
Página 1 de 2
ESTRUCTURAS
1) Presentar memoria de cálculo firmada.
2) Respecto a las fundaciones, indicar tensión admisible del suelo (1.5 kg/cm2).
"""


def test_observaciones_separar_minuta():
    from sspp import observaciones as ob
    r = ob.separar(MINUTA)
    obs = r["observaciones"]
    assert [(o["seccion"], o["numero"]) for o in obs] == [
        ("ARQUITECTURA", "1"), ("ARQUITECTURA", "2"), ("ARQUITECTURA", "3"),
        ("ESTRUCTURAS", "1"), ("ESTRUCTURAS", "2")]
    assert "tipo de hormigón." in obs[0]["texto"]                 # líneas y guion del PDF unidos
    assert ob.tema_de(obs[0]["texto"]) == "el presupuesto"
    assert obs[1]["texto"].split("\n")[1].startswith("a)")       # letras en su propia línea
    assert obs[2]["texto"] == "Adjuntar plano de emplazamiento."
    assert "Página" not in " ".join(o["texto"] for o in obs)
    datos_minuta = ob.adivinar_datos(MINUTA)
    assert (datos_minuta["entidad"], datos_minuta["codigo"], datos_minuta["fechaMinuta"]) == \
        ("GORE", "40012345-0", "2026-12-03")
    sin_seccion = ob.nueva_obs("1", "Respecto al presupuesto: falta desglose.")
    assert ob._etiqueta_obs(sin_seccion) == "1. Respecto al presupuesto:"


def test_observaciones_word_pdf_y_sigo(tmp_path):
    from docx import Document
    from sspp import observaciones as ob
    d = modelo.proyecto_en_blanco()
    d["proyecto"]["nombre"] = "Sede social"
    r, _ = ob.ronda_desde_texto(d, MINUTA, "minuta.txt")
    r["observaciones"][0]["respuesta"] = "Se desglosa la partida 3.2."
    r["observaciones"][0]["estado"] = ob.RESPONDIDA
    ob.unir_con_anterior(r, 4)
    assert len(r["observaciones"]) == 4
    nueva = ob.dividir(r, 3, r["observaciones"][3]["texto"].index("2)"))
    assert nueva and nueva["numero"] == "2"
    ruta = tmp_path / "resp.docx"
    ob.exportar_word(d, r, str(ruta))
    doc = Document(str(ruta))
    pars = [p for p in doc.paragraphs if p.text]
    assert pars[0].text == "MINUTA DE RESPUESTA OBSERVACIONES 03-12-2026"
    assert pars[0].runs[0].underline and pars[0].alignment == 1
    assert pars[1].text == "SEDE SOCIAL" and pars[2].text == "CODIGO BIP: 40012345-0"
    textos = [p.text for p in pars]
    assert "1. Respecto a la arquitectura:" in textos
    assert any(t.startswith("a) Respecto al presupuesto: se debe desglosar") for t in textos)
    resp = next(p for p in pars if p.text.startswith("Respuesta: Se desglosa"))
    assert resp.runs[0].bold and not resp.runs[1].bold and resp.paragraph_format.left_indent.mm > 12
    assert "2. Respecto a estructuras:" in textos
    ob.exportar_pdf(d, r, str(tmp_path / "resp.pdf"))
    assert "MINUTA DE RESPUESTA" in ob.texto_de_pdf(str(tmp_path / "resp.pdf"))
    # Lectura de un Word con la tabla de observaciones
    w = Document()
    w.add_paragraph("FICHA DE OBSERVACIONES - FNDR")
    t = w.add_table(rows=3, cols=3)
    for c, x in enumerate(("N°", "Observación", "Respuesta")):
        t.cell(0, c).text = x
    t.cell(1, 0).text, t.cell(1, 1).text = "1", "Falta el plano de cierre."
    t.cell(2, 0).text, t.cell(2, 1).text = "2", "Corregir cubicación de radier."
    w.save(str(tmp_path / "ficha.docx"))
    sep = ob.separar(ob.texto_de_archivo(str(tmp_path / "ficha.docx")))
    assert [o["texto"] for o in sep["observaciones"]] == ["Falta el plano de cierre.", "Corregir cubicación de radier."]
    # Copia para SIGO: no lleva observaciones
    modelo.exportar_para_sigo(d, tmp_path / "s.json")
    assert "observaciones" not in (tmp_path / "s.json").read_text(encoding="utf-8")


# Texto como lo entrega la ficha de evaluación del GORE (PDF), con secciones sin mayúsculas
# completas («TTR y,o EETT»), anexos con letras y viñetas, y pie de firma electrónica.
FICHA_GORE = """FICHA DE EVALUACIÓN INICIATIVAS MENOR A 5.000 UTM
CODIGO IDI 40079076-0
NOMBRE REPOSICION CANCHA SINTETICA ESTADIO CENTENARIO,
PURRANQUE
EVALUACIÓN:
GENERALES
1. Adjuntar una minuta de respuesta a las observaciones formuladas.
2. Presupuesto excede monto máximo de financiamiento para iniciativas menores a
5000 UTM.
PRESUPUESTO
1. Adjuntar Carta Gantt.
TTR y,o EETT
1. En 0.1 Descripción de las obras, EETT menciona "reparaciones menores en
cierros", sin embargo, en presupuesto no incluye partidas relacionadas.
2. 3.5 Espejo (pág. 15): Señala dos dimensiones distintas en el mismo párrafo:
primero 0,50 × 0,60 m y luego 60 × 90 cm.
Este documento ha sido firmado electrónicamente de acuerdo con la ley N° 19.799.
\f
ANEXOS
d) Informe Técnico de Emplazamiento
- Se debe incorporar un diagnóstico integral.
- Indicar deslindes y rol de la propiedad.
j) Propiedad del Terreno:
- Certificado de hipotecas y gravámenes.
Evaluado por : Nombre Apellido.
Fecha de ingreso a evaluación : 24-11-2026
Fecha de término de evaluación : 26-11-2026
Este documento ha sido firmado electrónicamente de acuerdo con la ley N° 19.799.
"""


def test_ficha_gore_real():
    from sspp import observaciones as ob
    d = modelo.proyecto_en_blanco()
    r, _ = ob.ronda_desde_texto(d, FICHA_GORE)
    obs = r["observaciones"]
    assert [(o["seccion"], o["numero"]) for o in obs] == [
        ("GENERALES", "1"), ("GENERALES", "2"), ("PRESUPUESTO", "1"), ("TTR y,o EETT", "1"),
        ("TTR y,o EETT", "2"), ("ANEXOS", "d"), ("ANEXOS", "-"), ("ANEXOS", "j")]
    assert obs[3]["texto"].endswith("partidas relacionadas.")          # no se une con la siguiente
    assert "\n" not in obs[4]["texto"]                                  # «párrafo: primero…» es una línea
    assert obs[5]["grupo"] == "d) Informe Técnico de Emplazamiento"
    assert obs[6]["texto"] == "Indicar deslindes y rol de la propiedad."
    assert "firmado" not in " ".join(o["texto"] for o in obs)
    assert "Evaluado" not in obs[-1]["texto"]
    assert (r["codigo"], r["etiquetaCodigo"], r["fechaMinuta"]) == ("40079076-0", "CODIGO IDI", "2026-11-26")
    assert r["nombreProyecto"] == "REPOSICION CANCHA SINTETICA ESTADIO CENTENARIO, PURRANQUE"
    assert r["respecto"] == {"GENERALES": "observaciones generales", "PRESUPUESTO": "el presupuesto",
                             "TTR y,o EETT": "TTR y/o EETT", "ANEXOS": "anexos"}
    textos = [p["runs"][0][0] for p in ob.contenido(d, r) if p["runs"]]
    assert "1. Respecto a observaciones generales:" in textos and "2. Respecto al presupuesto:" in textos
    assert "3. Respecto a TTR y/o EETT:" in textos and "4. Respecto a anexos:" in textos
    assert "d) Informe Técnico de Emplazamiento:" in textos and "- Indicar deslindes y rol de la propiedad." in textos


def test_iconos_barra_lateral():
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from sspp import iconos
    for texto in iconos.SECCIONES:
        assert not iconos.icono_seccion(texto).isNull(), texto


def test_importar_minuta_respuesta_ida_y_vuelta(tmp_path):
    """Exportar la respuesta a Word, volver a leerla y pasar las respuestas a otra ronda (v1.5.3)."""
    from sspp import observaciones as ob
    d = modelo.proyecto_en_blanco()
    d["proyecto"]["nombre"] = "Cancha"
    r, _ = ob.ronda_desde_texto(d, FICHA_GORE)
    r["observaciones"][0]["respuesta"] = "Se adjunta."
    r["observaciones"][6]["respuesta"] = "Se indican deslindes y rol."
    ob.exportar_word(d, r, str(tmp_path / "resp.docx"))
    leida = ob.leer_minuta_respuesta(str(tmp_path / "resp.docx"))
    assert len(leida["observaciones"]) == len(r["observaciones"])
    assert (leida["codigo"], leida["etiquetaCodigo"], leida["fechaMinuta"]) == ("40079076-0", "CODIGO IDI", "2026-11-26")
    assert leida["observaciones"][6]["grupo"].startswith("d) Informe")
    otra, _ = ob.ronda_desde_texto(d, FICHA_GORE)
    aplicadas, sin_par = ob.aplicar_respuestas(otra, leida)
    assert aplicadas == 2 and not sin_par
    assert otra["observaciones"][6]["respuesta"] == "Se indican deslindes y rol."
    assert otra["observaciones"][6]["estado"] == ob.RESPONDIDA
    # La vista previa anota dónde quedó cada observación
    registro = {}
    ob.exportar_pdf(d, r, str(tmp_path / "resp.pdf"), registro=registro)
    assert len(registro) == len(r["observaciones"])


def test_firma_minuta_respuesta(tmp_path):
    """Una sola firma al pie, por defecto el proyectista (v1.5.4)."""
    from docx import Document
    from sspp import observaciones as ob
    d = modelo.proyecto_en_blanco()
    d["proyecto"]["profesional"] = "RICHARD AGUILAR H."
    r, _ = ob.ronda_desde_texto(d, FICHA_GORE)
    assert ob.firmante(d, r) == {"nombre": "RICHARD AGUILAR H.", "cargo": "Proyectista"}
    ob.exportar_word(d, r, str(tmp_path / "f.docx"))
    celdas = [c.text for t in Document(str(tmp_path / "f.docx")).tables for f in t.rows for c in f.cells]
    assert "RICHARD AGUILAR H." in celdas and "Proyectista" in celdas
    r["firmaNombre"], r["firmaCargo"] = "OTRA PERSONA", "Director SECPLAN"
    assert ob.firmante(d, r)["cargo"] == "Director SECPLAN"
    ob.exportar_pdf(d, r, str(tmp_path / "f.pdf"))
    assert "OTRA PERSONA" in ob.texto_de_pdf(str(tmp_path / "f.pdf"))


def test_actualizar_desde_github(tmp_path):
    """Plan 03, punto 3: detectar versión nueva, actualizar y volver a la anterior."""
    import shutil
    import subprocess
    import pytest
    from sspp import actualizar
    if shutil.which("git") is None:
        pytest.skip("git no está instalado")

    def git(carpeta, *a):
        subprocess.run(["git", "-C", str(carpeta), "-c", "user.name=t", "-c", "user.email=t@t",
                        *a], check=True, capture_output=True)

    remoto = tmp_path / "remoto.git"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(remoto)], check=True, capture_output=True)
    dev = tmp_path / "dev"
    subprocess.run(["git", "clone", str(remoto), str(dev)], check=True, capture_output=True)
    (dev / "sspp").mkdir()
    (dev / "sspp" / "__init__.py").write_text('__version__ = "1.0.0"\n')
    git(dev, "checkout", "-b", "main")
    git(dev, "add", "-A")
    git(dev, "commit", "-m", "v1.0.0")
    git(dev, "push", "origin", "main")
    prog = tmp_path / "prog"
    subprocess.run(["git", "clone", str(remoto), str(prog)], check=True, capture_output=True)

    assert actualizar.disponible(str(prog))
    assert actualizar.buscar(str(prog)) is None          # al día
    v1 = actualizar.commit_actual(str(prog))

    (dev / "sspp" / "__init__.py").write_text('__version__ = "1.1.0"\n')
    git(dev, "commit", "-am", "v1.1.0: botón nuevo")
    git(dev, "push", "origin", "main")

    info = actualizar.buscar(str(prog))
    assert info and info["version"] == "1.1.0" and info["version_actual"] == "1.0.0"
    assert info["cambios"] == ["v1.1.0: botón nuevo"]
    ok, msg, previo = actualizar.actualizar(str(prog))
    assert ok and previo == v1
    assert '1.1.0' in (prog / "sspp" / "__init__.py").read_text()
    assert actualizar.buscar(str(prog)) is None

    # Volver a la anterior y no volver a ofrecer la versión rechazada
    nuevo = actualizar.commit_actual(str(prog))
    ok, msg = actualizar.volver_a(str(prog), previo)
    assert ok and '1.0.0' in (prog / "sspp" / "__init__.py").read_text()
    assert actualizar.buscar(str(prog), omitir=nuevo) is None
    assert actualizar.buscar(str(prog))["version"] == "1.1.0"
    assert not actualizar.disponible(str(tmp_path))


def test_gantt_doble_carta(tmp_path):
    """v1.5.9: la Carta Gantt sale en doble carta (27,9 × 43,2 cm) horizontal."""
    import copy
    from sspp import gantt, modelo, papel
    d = modelo.proyecto_en_blanco()
    conf = d[modelo.CLAVE_SSPP]["documentos"]["gantt"]
    assert papel.medidas_mm(conf) == (431.8, 279.4)
    # Proyecto antiguo con A3 por defecto pasa a doble carta, una sola vez
    viejo = copy.deepcopy(d)
    viejo[modelo.CLAVE_SSPP]["documentos"]["gantt"]["papel"] = "a3"
    viejo[modelo.CLAVE_SSPP].pop("ganttDobleCarta", None)
    modelo.normalizar(viejo)
    assert viejo[modelo.CLAVE_SSPP]["documentos"]["gantt"]["papel"] == "doble_carta"
    viejo[modelo.CLAVE_SSPP]["documentos"]["gantt"]["papel"] = "a3"   # elegido a mano
    modelo.normalizar(viejo)
    assert viejo[modelo.CLAVE_SSPP]["documentos"]["gantt"]["papel"] == "a3"
    import openpyxl
    gantt.generar_excel(d, str(tmp_path / "g.xlsx"))
    assert openpyxl.load_workbook(tmp_path / "g.xlsx").active.page_setup.paperSize == 3


def test_eett_word_encabezado(tmp_path):
    """v1.6.0: EETT en Word con encabezado de página (título + proyecto | línea | logo)."""
    import docx
    from sspp import modelo, word
    d = modelo.proyecto_en_blanco()
    d["proyecto"]["nombre"] = "Cancha Centenario"
    d[modelo.CLAVE_SSPP]["encabezadoEett"] = "Especificaciones Técnicas Generales Estructura"
    d["items"] = [{"codigo": "1", "nombre": "OBRAS PRELIMINARES", "descripcion": "x"}]
    ruta = tmp_path / "e.docx"
    word.exportar_eett(d, str(ruta))
    enc = docx.Document(str(ruta)).sections[0].header
    texto = enc.tables[0].cell(0, 0).text
    assert "Especificaciones Técnicas Generales Estructura." in texto and "Cancha Centenario." in texto
    assert modelo.encabezado_eett(modelo.proyecto_en_blanco()) == modelo.ENCABEZADO_EETT


def test_partida_con_codigo_romano_suma():
    """Desde SIGO puede venir 'IV Recepción de obras' con precio: debe sumar y verse."""
    d = modelo.proyecto_en_blanco()
    d["proyecto"].update(ggPct=0, utPct=0, ivaPct=0)
    a = modelo.item_en_blanco("1", "Obras")
    b = modelo.item_en_blanco("1.1", "Excavación"); b.update(cantidad=2, valorUnitario=1000)
    c = modelo.item_en_blanco("IV", "RECEPCIÓN DE OBRAS"); c.update(unidad="UN", cantidad=1, valorUnitario=450000)
    g = modelo.item_en_blanco("A", "Generalidades")
    d["items"] = [g, a, b, c]
    assert modelo.totales(d)["neto"] == 452000
    assert c in modelo.items_presupuesto(d["items"])
    assert g not in modelo.items_presupuesto(d["items"])
