# SSPP — Sistema de Presupuesto y Especificaciones Técnicas

Programa de escritorio (Windows) para armar el **presupuesto** y las **especificaciones
técnicas (EETT)** de un proyecto, y exportarlos a PDF **eligiendo el tamaño de hoja**
(Carta, Oficio Chile 21,6 × 33 cm, Legal, A4, A3 o personalizado).

Guarda los proyectos en el mismo formato `.json` que el respaldo de SIGO, así que se
puede abrir una copia de SIGO en SSPP y viceversa (menú *Archivo → Exportar copia para SIGO*).

**Versión 1.6.2** — Plan 01 y Plan 02 completos + Plan 03 (1, 2 y 19): autoguardado, respaldos .bak y Observaciones

| Sección (barra lateral) | Qué hace |
|---|---|
| Datos y logos | Región, provincia, comuna, ubicación, versión, 2 logos, portada, nombre, mandante, fecha, profesional, contrato, % GG / utilidades / IVA, monto disponible, logo y firmas |
| Partidas y EETT | Lista de partidas (código, designación, unidad, cantidad, precio unitario), descripción técnica e imágenes de cada partida |
| Presupuesto | Vista (títulos sin monto), totales y UF; vista previa del documento final; PDF / Word / Excel con fórmulas |
| Especificaciones técnicas | EETT con tablas, índice y portada; vista previa con clic → ir a la partida; PDF / Word |
| Carta Gantt | Inicio y duración por partida; PDF A3 horizontal y Excel con fórmulas |
| Documentos | Archivos del proyecto por carpeta (como SIGO); expediente ZIP |
| Observaciones | Cargar la minuta de la entidad (Word/PDF), responder cada observación, vincularla a partidas o documentos y exportar la respuesta en Word (formato 02) |

---

## Cómo abrir el programa (Windows)

**Requisito:** tener Python 3.13 instalado. Con el administrador de python.org: `py install 3.13` (comandos en minúsculas).

- **Doble clic en `ejecutar.bat`.**
  La primera vez demora 1–3 minutos porque instala lo necesario (PySide6 y ReportLab)
  en una carpeta `.venv` dentro del proyecto. Las siguientes veces abre de inmediato.

### Desde Visual Studio Code

1. *Archivo → Abrir carpeta* → carpeta `SSPP`.
2. Si VS Code ofrece instalar las extensiones recomendadas (Python), acepta.
3. Presiona **F5** (o *Ejecutar → Iniciar depuración*) y elige **Abrir SSPP**.
   **Ctrl+F5** lo abre sin depurador (más rápido).

La primera vez debe existir la carpeta `.venv` (se crea con `ejecutar.bat` o con
los comandos de abajo). VS Code la usa automáticamente.

Desde la terminal de VS Code también se puede:

```
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m sspp
```

## Exportar
Botón **Exportar ▾**: PDF (Presupuesto, EETT, Carta Gantt A3), Word (Presupuesto, EETT),
Excel (Presupuesto con fórmulas, Carta Gantt), **Itemizado sin precios** (PDF/Word/Excel)
y **Expediente ZIP** (todo junto + documentos). Antes de exportar se revisa el proyecto (F7).

## Otras herramientas (Plan 02)
- **Insertar tabla** en la especificación (elige filas × columnas; clic derecho para combinar,
  negrita, sombreado, agregar/quitar filas). Las tablas de Word importadas conservan su formato.
- **Firmas** alineadas (hasta 3 por fila) con 25 mm para firmar.
- **Revisar proyecto** (F7), **Buscar / Reemplazar** (Ctrl+F / Ctrl+H), **corrector ortográfico**.
- **Versiones** REV01, REV02… con comparación (exportable a PDF/Excel).
- **Importar presupuesto desde Excel**, **proyectos recientes**, **montos en UF**.
- **Ayuda → Verificar instalación**: genera todos los documentos de prueba y dice si algo falla.
  (También: `python -m sspp --autoprueba`.)

## Seguridad del trabajo (v1.5.0)
- **Autoguardado:** cada 3 minutos (si hay cambios) se guarda una copia de emergencia en
  `%APPDATA%\SSPP\autoguardado`. Si SSPP se cierra de golpe, al abrirlo ofrece **Recuperar**.
  También: *Archivo → Recuperar autoguardado…*. No toca el archivo del proyecto.
- **Respaldos .bak:** al guardar encima de un proyecto, la versión anterior se copia a la carpeta
  `respaldos_SSPP` junto al archivo (se conservan las últimas 10). *Archivo → Restaurar un respaldo (.bak)…*
- Los minutos y la cantidad de respaldos se cambian en *Archivo → Autoguardado y respaldos: opciones…*.
- Además, el guardado es "seguro": si se corta la luz justo al guardar, el archivo anterior queda intacto.

## Observaciones (GORE / FNDR / MDSF) (v1.5.0)
Barra lateral → **Observaciones** → *Nueva ronda ▾ → Cargar minuta (Word o PDF)* o *Pegar el texto*.
SSPP separa las observaciones (1., 2.… con a), b)…; también secciones como ARQUITECTURA / ESTRUCTURAS
y tablas con columna "Observación"). Se revisa lo leído, y luego en cada observación se escribe la
**Respuesta**, se marca el **Estado** y se vincula a partidas o documentos. Si algo quedó mal separado:
*Dividir aquí* / *Unir con la anterior*. *Exportar respuesta (Word)* arma el formato 02.
*Vista previa* muestra la minuta como saldrá (clic en una observación → ir a responderla).
*Nueva ronda ▾ → Importar minuta de respuesta ya resuelta (Word)* lee una minuta hecha a mano y pasa
sus respuestas a la ronda actual, o crea una ronda nueva.
*Exportar respuesta ▾* → Word o PDF (letra Arial 10, como las EETT; una firma al pie, por defecto el proyectista), con el formato de la minuta de respuesta (hoja Carta, 3 líneas
centradas y subrayadas, «N. Respecto a …:», a) b) c)… y «Respuesta:» en negrita con sangría).
Ajustado con la ficha de evaluación real del GORE (IDI 40079076-0, Cancha Centenario).
Los datos van en la parte propia de SSPP del .json: la copia para SIGO no los lleva.

## Importar EETT desde Word
Botón **Importar Word**: los títulos que empiezan con número o letra (1, 1.1, A…) o con estilo
Título 1/2/3 pasan a ser partidas; la unidad al final del título se reconoce (M2, M3, ML, UN, GL…).
Antes de cargar se muestra una pantalla de revisión.

## Instalador (como SIGO)
1. Instalar Inno Setup una vez: `winget install -e --id JRSoftware.InnoSetup`
2. Doble clic en **`crear_instalador.bat`** → `instalador\SSPP-Setup-<versión>.exe`
   (asistente con acceso directo, menú Inicio y desinstalador; se instala sin pedir administrador).

## Instalar en otro computador (sin Python)

Doble clic en **`crear_exe.bat`** (en el PC donde ya funciona SSPP). Crea:
- `dist\SSPP\SSPP.exe` — el programa listo, con su icono.
- `SSPP-portable.zip` — esa misma carpeta comprimida.

En el otro PC: copiar el zip, descomprimirlo (por ejemplo en `C:\Programas\SSPP`)
y abrir `SSPP.exe`. No necesita Python ni la carpeta `.venv`.

## Atajos de teclado (F1 dentro del programa)

| Atajo | Acción |
|---|---|
| Ctrl+N / Ctrl+O / Ctrl+S / Ctrl+Shift+S | Nuevo / Abrir / Guardar / Guardar como |
| Ctrl+P | Exportar PDF (presupuesto o EETT según la pestaña) |
| Ctrl+Z | Deshacer (hasta 100 pasos; lo escrito seguido cuenta como un paso) |
| Ctrl+Y o Ctrl+Shift+Z | Rehacer |
| Ctrl+C o Ctrl+Insert | Copiar (en la tabla: copia las partidas seleccionadas) |
| Ctrl+X o Shift+Supr | Cortar |
| Ctrl+V o Shift+Insert | Pegar (en la tabla: pega partidas debajo de la selección) |
| Ctrl+A | Seleccionar todo |
| Supr | Eliminar (en la tabla: las partidas seleccionadas) |
| F2 / Enter / Esc | Editar celda / confirmar / cancelar |

Las partidas copiadas también se pueden pegar en Excel, y se pueden pegar filas
copiadas desde Excel con columnas: código, designación, unidad, cantidad, P.U.

## Reglas de cálculo (iguales a SIGO)

- Solo los códigos numéricos (`1`, `1.1`, `1.1.1`…) entran al presupuesto.
  Los códigos con letra (`A`, `A.1`…) son generalidades y solo salen en las EETT.
  Los códigos en números romanos (`IV`, `IV.1`…) con cantidad y precio sí suman al presupuesto (vienen así a veces desde SIGO).
- Una fila sin cantidad o sin precio unitario es un título de capítulo.
- Valor neto = Σ (cantidad × P.U.)
- Gastos generales = neto × %GG · Utilidades = neto × %Util.
- IVA = (neto + GG + utilidades) × %IVA · Total = neto + GG + utilidades + IVA.

## Estructura del proyecto

```
SSPP/
├── ejecutar.bat          ← abre el programa con doble clic
├── crear_exe.bat         ← crea SSPP.exe para otros PC
├── crear_instalador.bat  ← crea el instalador SSPP-Setup.exe (Inno Setup)
├── SSPP.iss              ← configuración del instalador
├── lanzador.py           ← usado por crear_exe.bat
├── requirements.txt      ← librerías que usa
├── sspp/
│   ├── __main__.py       ← arranca la aplicación
│   ├── ventana.py        ← ventanas, pestañas y botones
│   ├── historial.py      ← deshacer / rehacer
│   ├── numeracion.py     ← numeración automática (como SIGO)
│   ├── gantt.py          ← Carta Gantt (PDF A3 y Excel)
│   ├── word.py           ← importar / exportar Word
│   ├── biblioteca.py     ← base de datos de partidas
│   ├── expediente.py     ← documentos y ZIP
│   ├── paginas.py        ← páginas Carta Gantt y Documentos
│   ├── dialogos.py       ← biblioteca, importar, revisión, buscar, versiones
│   ├── editor_eett.py    ← editor de la especificación con tablas
│   ├── tablas.py         ← formato de tablas (guardar/leer)
│   ├── firmas.py         ← bloque de firmas PDF/Word
│   ├── excel.py          ← exportar/importar Excel
│   ├── ortografia.py     ← corrector (diccionario es_CL)
│   ├── revision.py       ← revisar proyecto
│   ├── versiones.py      ← versiones y comparación
│   ├── vista_previa.py   ← vista previa del documento final
│   ├── fuentes.py        ← letra de los PDF (Arial)
│   ├── iconos.py         ← íconos de la barra lateral (recursos/iconos, Tabler MIT)
│   ├── respaldo.py       ← autoguardado, recuperación y respaldos .bak
│   ├── observaciones.py  ← observaciones: leer minuta, separar, exportar Word
│   ├── pagina_observaciones.py ← página Observaciones
│   ├── autoprueba.py     ← Verificar instalación
│   ├── estilo.py         ← colores y estilo de la interfaz
│   ├── modelo.py         ← datos del proyecto, abrir/guardar JSON, cálculos
│   ├── papel.py          ← tamaños de hoja
│   ├── pdf.py            ← genera los PDF
│   └── recursos/         ← icono y diccionario español
├── ejemplos/proyecto_ejemplo.json
└── pruebas/test_modelo.py  ← pruebas automáticas (python -m pytest)
```

## Estado
Plan 01, Plan 02 y Plan 03 puntos 1, 2 y 19 implementados (ver PLAN.md). 29 pruebas automáticas +
verificación de instalación (20 pasos) correctas en Linux. El lector de minutas se ajustará con minutas reales. Falta confirmar en Windows: aspecto de la ventana,
.exe e instalador, e importación de EETT Word reales.
