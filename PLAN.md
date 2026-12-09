# Plan de desarrollo — SSPP

Estado: ✅ hecho · 🔜 siguiente · ⏳ pendiente · ❓ por decidir · ❌ descartado

## Hecho
- ✅ Proyecto, partidas, presupuesto y EETT (v0.1.0)
- ✅ PDF con selector de hoja: Carta, Oficio Chile 216×330, Legal, A4, A3, personalizado
- ✅ Abrir / guardar JSON compatible con SIGO; exportar copia para SIGO
- ✅ Deshacer / rehacer y atajos de Windows (v0.2.0)
- ✅ Configuración para VS Code (F5) y creador de SSPP.exe (v0.2.1)
- ✅ Icono compatible con Windows; ejecutar.bat elige Python 3.13 (v0.2.2)
- ✅ Interfaz Opción A, unidades M2/M3 y presupuesto sin subtotales en títulos (v0.3.0)
- ✅ Plan completo: logos, portada, numeración automática, Word, Gantt (PDF/Excel), biblioteca,
  documentos e instalador (v1.0.0)

## Próximas etapas (en este orden)

### 0. Interfaz nueva — Opción A ✅ (v0.3.0)
Lienzo de referencia: "SSPP — 3 propuestas de interfaz" (Opción A, barra lateral).
- Barra lateral azul oscuro a la izquierda con logo SSPP y secciones:
  Datos y logos · Partidas y EETT · Presupuesto · Especificaciones técnicas · Carta Gantt.
- Recuadro fijo abajo en la barra con el total del presupuesto y la comparación con el monto disponible.
- Encabezado con el nombre del proyecto y botones Importar Word · Guardar · Exportar PDF (destacado).
- Partidas: tabla al centro (títulos con fondo gris azulado, sin montos; partidas con sangría por nivel)
  y panel derecho con la especificación técnica e imágenes de la partida seleccionada.
- Barra de herramientas de la tabla: + Partida · + Título · Subir · Bajar · casilla "Numeración automática".
- Tipografía Inter; acento verde azulado (#0E7490) y naranjo del logo.


### 1. Unidades tal como se escriben ✅ (v0.3.0)
- `m2`, `m3`, `ml`, `gl`… se muestran e imprimen exactamente como el usuario las escribe.
  Sin convertir a m² ni m³.
- Proyectos antiguos (JSON de SIGO) que traen M² / M³: al abrirlos se cambian a M2 / M3 (confirmado).

### 1b. Presupuesto sin subtotales en los títulos ✅ (v0.3.0)
- Las filas de capítulo y subcapítulo (OBRAS PRELIMINARES, MOVIMIENTO DE TIERRAS…)
  se muestran **sin monto**. Solo las partidas llevan P. Total.
- Los totales van únicamente al final (neto, GG, utilidades, IVA, total).
- Aplica a la vista en pantalla y al PDF.

### 2. Logos ✅ (v1.0.0)
- Hasta **dos logos** por proyecto (los elige el usuario).
- **1 logo → centrado. 2 logos → uno a la izquierda y otro a la derecha.**
- Se aplica en la portada y en el encabezado de la primera página.

### 3. Portada ✅ (v1.0.0)
- Opcional, para **EETT y para Presupuesto**.
- Formato de referencia: logos · título del documento con línea · "PROYECTO:" ·
  nombre en azul, mayúsculas y entre comillas · ficha (Región, Provincia, Comuna,
  Proyectista, Mandante, Versión) · mes y año.
- Campos nuevos en la pestaña Proyecto: Región, Provincia, Comuna, Versión.
- **Sin pie de página** (decidido).

### 4. Numeración automática (igual que SIGO) ✅ (v1.0.0)
- Al agregar, insertar, mover o eliminar partidas, los códigos se recalculan solos
  (1, 1.1, 1.1.1…). Las subpartidas se mueven junto con su partida.
- El primer capítulo conserva su número inicial (un presupuesto puede partir en 6);
  los subniveles parten en 1.
- Las generalidades con letra (A, A.1…) no se tocan.
- Botón "Renumerar todo" y opción para apagarla por proyecto (campo `autoNumeracion`, como SIGO).
- Las predecesoras de la Carta Gantt se actualizan con los códigos nuevos.

### 5. Importar EETT desde Word (.docx) ✅ (v1.0.0)
- Títulos numerados → partidas (código, nombre, unidad al final del título).
- Párrafos, listas y tablas → descripción. Imágenes → imágenes de la partida.
- Pantalla de revisión antes de cargar.

### 5b. Exportar a Word (.docx) ✅ (v1.0.0)
- EETT y Presupuesto, además del PDF, con el mismo contenido: portada, logos, partidas,
  descripciones, imágenes y totales.
- Respeta el tamaño de hoja elegido (Oficio Chile, Carta, A4…), para seguir editando en Word.
- La Carta Gantt no se exporta a Word (se exporta a PDF y a Excel, ver etapa 6).

### 6. Carta Gantt ✅ (v1.0.0)
Modelo: `carta_gantt_reposicion_cancha_sintetica_estadio_cent.xlsx` (Cancha Centenario).
- **PDF en A3 horizontal por defecto** (se puede cambiar con el selector de hoja).
- Encabezado: franja "CARTA GANTT" (verde claro) · OBRA · UBICACIÓN · REGIÓN · FECHA · logo(s)
  (1 logo a la derecha, como el modelo; 2 logos, uno a cada lado).
- Columnas: ITEM · DESCRIPCIÓN · UN · INICIO (sem) · DURACIÓN (sem) · FIN (sem) ·
  semanas agrupadas de a 4 bajo "MES 1, MES 2…".
- Títulos de capítulo en gris y negrita, sin barra. Partidas con barra verde
  desde la semana de inicio hasta la de fin.
- Fin = inicio + duración − 1 (se calcula solo).
- Encabezado de la tabla repetido en cada hoja; líneas más gruesas entre meses.
- En el programa: pestaña "Carta Gantt" donde se ingresa inicio y duración de cada partida,
  y el total de semanas del proyecto.
- Compatible con SIGO: se guarda también en `ganttSemanas` (semanas marcadas)
  y `proyecto.gantt.totalSemanas`.
- Campo nuevo en Proyecto: **Ubicación**.
- Las celdas amarillas del Excel (marcan dónde escribir) no se imprimen.
- **Exportar a Excel (.xlsx)** igual al modelo: hoja "Carta Gantt" A3 horizontal ajustada al ancho,
  filas de encabezado repetidas, celdas INICIO/DURACIÓN editables, FIN con fórmula
  (=INICIO+DURACIÓN−1) y barras con formato condicional, para que al cambiar
  inicio o duración en Excel la barra se mueva sola.

### 7. Base de datos de partidas ✅ (v1.0.0)
- Menú "Biblioteca" en Partidas: guardar partidas seleccionadas, insertarlas en otro proyecto,
  importar/exportar la biblioteca para compartirla. Archivo: %APPDATA%\SSPP\biblioteca_partidas.json
### 8. Documentos del proyecto ✅ (v1.0.0)
- Mismas carpetas que SIGO (Versión final / Firmados por especialidad). Los archivos quedan dentro
  del .json del proyecto. Exportar → Expediente ZIP: PDFs + carpetas de documentos.
### 9. SSPP.exe e instalador ✅ scripts listos (v1.0.0) — falta probarlos en Windows
- `crear_exe.bat` (ya existe) arma SSPP.exe con PyInstaller; falta probarlo en Windows.
- **Instalador tipo asistente** como el de SIGO: `SSPP-Setup.exe` con Inno Setup (gratuito):
  logo, carpeta de instalación, acceso en escritorio y menú Inicio, desinstalador en
  "Agregar o quitar programas". Script `crear_instalador.bat` que haga ambos pasos.
- Requiere instalar Inno Setup una vez en el PC donde se arme el instalador.

## Descartado
- ❌ Importar PDF
- ❌ Pestaña APU
- ❌ Pie de página institucional

## Pendiente de verificar en Windows
- Aspecto general de la interfaz (probada en Linux).
- crear_exe.bat y crear_instalador.bat (Inno Setup solo funciona en Windows).
- Importar Word con EETT reales del usuario (formatos variados).

---

# Plan 02 — Mejoras

### Idea 1. Crear tablas ⏳ (por confirmar el detalle)
- Botón **"Insertar tabla"** en el panel de la especificación técnica de cada partida:
  se elige filas y columnas, se llena en una grilla tipo Excel y se puede volver a editar.
- Primera fila como encabezado (negrita, fondo gris); bordes en todas las celdas.
- La tabla sale **como tabla de verdad** en la vista previa, en el PDF y en el Word
  (hoy las tablas que vienen de Word se guardan como texto con tabuladores y se imprimen como texto).
- Compatible con SIGO: se guarda igual que SIGO, una fila por línea con las celdas separadas por tabulador.
- Al importar desde Word, las tablas del documento quedan como tablas editables.

---

# Plan 02 — Mejoras

### 2.1 Tablas dentro de la especificación técnica ✅ (v1.2.0)
Ejemplo: partida 2.2.1 BASE ESTABILIZADA, tabla de granulometría (Tamiz mm · Tamiz ASTM · % que pasa).
Hoy la tabla se guarda como filas separadas por tabulador (igual que SIGO) y en pantalla y en el PDF
se ve desalineada.

**Insertar tabla**
- Botón **"Insertar tabla"** en el panel de especificación: se elige la matriz (filas × columnas)
  en una cuadrícula como la de Word, y la tabla se inserta **donde está el cursor** dentro del texto.
- Editar una tabla existente: escribir en celdas, agregar/quitar filas y columnas, combinar celdas,
  primera fila como encabezado.

**Tablas que vienen de Word**
- Al importar un Word, cada tabla se detecta y **conserva su formato**: celdas combinadas,
  negrita, alineación, sombreado de celdas y ancho de columnas.

**Cómo se ve y se exporta**
- Las tablas se muestran como tabla real en la pantalla, en el PDF y en el Word.
- Las tablas antiguas (filas con tabulador, de SIGO) se reconocen solas como tablas.

**Compatibilidad con SIGO**
- El formato de la tabla se guarda en un campo propio de SSPP. Al "Exportar copia para SIGO"
  la tabla se pasa a filas con tabulador (como la guarda SIGO): en SIGO se ve el contenido,
  pero sin el formato (combinadas, colores, anchos).

### 2.2 Firmas alineadas y con espacio para firmar ✅ (v1.1.0)
Aplica a todos los documentos exportados: Presupuesto, EETT y Carta Gantt, en PDF y en Word.
- Las firmas se ordenan en una grilla pareja: hasta 3 por fila. Con 1 firma, centrada;
  con 2, una a cada lado; con 3, en una fila; con 4 o más, en 2 o 3 filas.
- Todas las líneas de firma tienen el mismo largo y quedan a la misma altura en cada fila.
  Nombre y cargo van centrados bajo la línea.
- Espacio cómodo para firmar a mano: unos 25 mm libres sobre cada línea y separación
  clara entre filas.
- El bloque de firmas nunca queda cortado entre dos hojas: si no cabe, pasa entero a la hoja siguiente.

### 2.3 Vista previa del documento final, con clic para editar ✅ (v1.4.0)
- Botón **"Vista previa"** en Presupuesto, EETT y Carta Gantt: muestra el documento **exactamente como
  saldrá en el PDF** (mismas hojas, portada, logos, tablas, firmas y tamaño de hoja), página por página,
  con zoom y desplazamiento.
- **Clic sobre una partida en la vista previa → salta a "Partidas y EETT" con esa partida
  seleccionada** y el cursor en su especificación técnica, lista para editar.
- Al volver a la vista previa, se actualiza con los cambios.
- Nota técnica: SSPP guarda dónde quedó cada partida al armar el PDF (hoja y posición) para saber
  cuál se pinchó. Para dibujar las hojas se agrega una librería pequeña (pypdfium2).

### 2.4 Revisar proyecto antes de exportar ✅ (v1.1.0)
- Botón "Revisar proyecto" con una lista de avisos; clic en un aviso → lleva a la partida.
- Revisa: partidas sin cantidad o sin precio · partidas del presupuesto sin especificación técnica ·
  códigos repetidos · unidades escritas distinto (M2 / m2 / M²) · total mayor al monto disponible ·
  datos de portada incompletos (región, comuna, versión…).
- Al exportar Presupuesto o EETT: si hay **errores** se muestran y se pregunta si exportar igual;
  los avisos menores solo se mencionan abajo en la barra de estado.

### 2.5 Itemizado para licitación (sin precios) ✅ (v1.3.0)
- Exportar el presupuesto con las columnas P. Unitario y P. Total en blanco, como formulario de
  oferta económica (Mercado Público). En PDF, Word y Excel.
- Con espacio para nombre del oferente, RUT, firma y fecha.

### 2.6 Versiones del proyecto (REV01, REV02…) ✅ (v1.4.0)
- Guardar una versión del proyecto con nombre (REV01, REV02…) y fecha.
- Comparar dos versiones: partidas agregadas/eliminadas, cambios de cantidad, precio, unidad y
  texto de EETT, y diferencia del total.
- Exportar la comparación a PDF o Excel (sirve de respaldo para responder observaciones).
- Las versiones se guardan dentro del mismo .json (sin logos, imágenes ni documentos, para no agrandarlo).
- Menú Versiones → Guardar / comparar versiones.

### 2.7 Buscar y reemplazar ✅ (v1.1.0)
- Ctrl+F buscar y Ctrl+H reemplazar en designaciones y EETT de todo el proyecto,
  con vista de cada coincidencia antes de reemplazar. Se puede deshacer con Ctrl+Z.

### 2.8 Índice de contenidos en las EETT ✅ (v1.2.0)
- Índice con capítulos y partidas y su número de página, después de la portada.
  En PDF y en Word (en Word, como tabla de contenido: Word pide "actualizar campos" al abrir).
- Casilla "Índice en las EETT" en Datos y logos.

### 2.9 Presupuesto a Excel, con fórmulas y formato igual al programa ✅ (v1.3.0)
- Mismas columnas y colores que en SSPP (encabezado azul, títulos con fondo gris azulado y sin monto).
- Fórmulas reales: P. Total = Cantidad × P. Unitario; neto, GG, utilidades, IVA y total con fórmulas,
  para poder cambiar valores en Excel y que todo se recalcule.
- Configurado para imprimir en la hoja elegida (Oficio = "Folio" en Excel, Carta…), con encabezado repetido.

### 2.10 Importar presupuesto desde Excel ✅ (v1.3.0)
- Leer un itemizado en Excel: SSPP detecta las columnas (ítem, designación, unidad, cantidad,
  P. unitario) y muestra una pantalla de revisión para confirmar o corregir qué columna es cuál.
- Agregar al proyecto o reemplazar las partidas.

### 2.11 Montos en UF además de pesos ✅ (v1.3.0)
- Campo "Valor UF" y su fecha en Datos del proyecto (se escribe a mano).
- Mostrar el total en UF en la barra lateral y, si se elige, una columna o línea en UF en el
  presupuesto exportado.

### 2.12 Corrector ortográfico en español ✅ (v1.2.0)
- Subrayado de palabras mal escritas en la especificación técnica, con sugerencias (clic derecho).
- Opción "Agregar al diccionario" para términos técnicos (C.B.R., NCh, granulometría…).
- Diccionario es_CL (RLA-ES, licencia MPL) incluido en sspp/recursos/diccionario; librería spylls
  (se instala con ejecutar.bat). Además trae una lista de términos de construcción.

### 2.13 Proyectos recientes ✅ (v1.1.0)
- Lista de los últimos proyectos abiertos al iniciar SSPP y en Archivo → Proyectos recientes.

## Auditoría (v1.4.1)
- Revisión de código sin errores (pyflakes) y 20 pruebas automáticas correctas.
- Instalación limpia desde requirements.txt probada; .exe de prueba con PyInstaller funcionando.
- Proyecto vacío: todas las exportaciones funcionan. JSON de SIGO: se conservan appearance,
  leyesSociales, APU y ganttSemanas al volver a exportar para SIGO.
- Corregido: Ctrl+Z en diálogos (Buscar, etc.) ahora deshace dentro del cuadro.
- Corregido: una partida nueva bajo un título con letra (A, GENERALIDADES) quedaba sin código;
  ahora recibe A.n.
- Nuevo: Ayuda → Verificar instalación.

## Ajustes v1.4.2 (pedidos sobre la v1.4.1)
- Presupuesto: el cuadro de totales va pegado bajo la tabla, alineado con las columnas de precios,
  y nunca queda solo en una hoja (se lleva consigo las últimas partidas). PDF, Word y vista del programa.
- Presupuesto: la hoja del título lleva los logos también cuando hay portada.
- Título por defecto "Presupuesto estimativo de obra", editable en Datos y logos → Título del presupuesto.
- Carta Gantt (PDF y Excel): termina en la semana en que termina la última actividad (el último mes
  puede quedar incompleto).

## Ajustes v1.4.3
- Presupuesto con el formato municipal: logo | título en cursiva + ficha (PROYECTO, UBICACIÓN,
  COMUNA, PROVINCIA, REGIÓN) | logo. Tabla con bordes negros, encabezado ITEM / DESCRIPCIÓN /
  UNIDAD / CANT. OBRAS CONTRAT. / PRECIO UNITARIO ($) / TOTAL ($) y títulos en gris.
  En PDF, Word, Excel y la vista del programa.

---

# Plan 03 — Ideas para una próxima actualización (pendiente de priorizar)

Anotado el 08-12-2026. Richard eligió partir con 1, 2 y 19 (hechos en v1.5.0, ver abajo).

## Antes de agregar funciones
- [ ] Probar la v1.4.3 en Windows con un proyecto real y corregir lo que aparezca.

## Seguridad del trabajo
1. [x] ✅ Autoguardado y recuperación tras un corte o cierre inesperado. (v1.5.0)
2. [x] ✅ Respaldos automáticos `.bak` de las últimas versiones guardadas. (v1.5.0)
3. [x] ✅ (v1.5.7) Buscar actualización desde GitHub: aviso al abrir + Ayuda → Buscar actualizaciones / Volver a la versión anterior.

## Presupuesto y cantidades
4. [ ] ⏸ Memoria de cubicación por partida (largo × ancho × alto × n°), exportable como anexo. (Medio)
   En pausa: a Richard no le convence por ahora (08-12-2026). No implementar hasta que lo pida.
5. [ ] Reajuste de precios por % o por variación de UF entre fechas. (Bajo)
6. [ ] Historial de precios unitarios en la biblioteca (último y promedio por proyecto/fecha). (Medio)
7. [ ] Plantillas de proyecto (sede social, pavimentación, posta, cancha). (Bajo)

18. [ ] Motor / base de precios de materiales de obra gruesa (precios MINVU, proveedores).
    Primero se valida en una planilla Excel y después se integra a SSPP. (Alto)

## Carta Gantt
8. [ ] Programación financiera mensual / curva S para postulaciones FNDR/GORE. (Medio — recomendado)
9. [ ] Predecesoras editables y ruta crítica. (Alto — dejar para el final)
10. [ ] Mover y alargar barras con el mouse. (Medio)

## Documentos
11. [ ] Marca de agua "BORRADOR" opcional al exportar. (Bajo)
12. [ ] Imagen de firma escaneada sobre la línea de cada firmante. (Bajo)
13. [ ] Bloque de EETT administrativas tipo (generalidades municipales). (Bajo)
14. [ ] Guardar adjuntos pesados en una carpeta junto al proyecto, fuera del `.json`. (Medio)

## Observaciones de entidades (GORE / FNDR / MDSF)
19. [x] ✅ (v1.5.0, ajustado en v1.5.1 con la ficha real del GORE) Módulo "Observaciones": cargar la minuta/ficha de observaciones (Word o PDF con texto),
    separar automáticamente cada observación (1., 2.… con a), b)…), responder cada una dentro de
    SSPP, vincularla a partidas o documentos, marcar estado (pendiente / respondida) y exportar
    la respuesta en el "formato 02" (Word con logos, título subrayado centrado con fecha,
    proyecto y código; "N. Respecto a…" y "Respuesta:" en negrita). Las respuestas las redacta
    Richard. Varias rondas por proyecto (1ª, 2ª observación…). (Medio-alto)
    Falta: una minuta real de ejemplo para ajustar la lectura.

## Interfaz
15. [ ] Arrastrar y soltar partidas en la tabla. (Medio)
16. [ ] Vista previa en vivo en un panel lateral. (Medio)
17. [ ] Tamaño de letra / modo oscuro. (Bajo)
20. [x] ✅ (v1.5.2) Íconos en la barra lateral, uno a la izquierda de cada sección (pedido el 08-12-2026).
    Modelo: "sspp_barra_lateral_iconos.html" (íconos de línea Tabler, 20 px, mismo color del texto):
    Datos y logos → ficha (id) · Partidas y EETT → lista con detalle (list-details) ·
    Presupuesto → calculadora (calculator) · Especificaciones técnicas → documento (file-text) ·
    Carta Gantt → barras horizontales (chart-bar girado) · Documentos → carpetas (folders) ·
    Observaciones → por elegir (ej. globo con check, message-check).
    Los íconos (licencia MIT) se guardan dentro de SSPP como archivos SVG, sin depender de internet.
    Opcional después: los mismos íconos en botones como Guardar, Exportar e Importar. (Bajo)

## Detalles pendientes de la v1.4.3
- [x] ✅ (v1.5.5) Título predeterminado: "Presupuesto oficial estimativo" (el nombre real). Los proyectos que tenían el
  título antiguo por defecto se cambian solos al abrirlos; un título escrito a mano no se toca.
- [ ] Excel: separar la ficha (PROYECTO : …) en columnas para que los dos puntos queden alineados.

## Herramientas de trabajo
- [x] GitHub conectado a Claude (08-12-2026). Repositorio privado richardingcivil1-maker/SSPP,
  rama `main`, desde v1.5.5. Forma de trabajo desde ahora:
  1. Claude hace los cambios en el repositorio (cada versión queda como un commit con su descripción).
  2. Richard, en VS Code, presiona "Sincronizar cambios" (o Pull) para bajar la versión nueva.
  3. Se siguen entregando zips solo si Richard los pide.
  Las carpetas antiguas con zips quedan como respaldo.

## En pausa
- Conexión con IA (API de Claude o modelo local): descartada por ahora para no generar gasto.
  Se trabaja en forma manual: subir el `.json` al chat y recibir uno corregido con otro nombre.


---

# v1.5.0 — Plan 03, puntos 1, 2 y 19 (08-12-2026)

### 1. Autoguardado y recuperación ✅
- Cada 3 minutos, si hay cambios sin guardar, se escribe una copia de emergencia en
  `%APPDATA%\SSPP\autoguardado\` (nunca toca el .json del proyecto).
- Al guardar o al cerrar SSPP normalmente, la copia se borra. Si SSPP se cierra de golpe, al abrirlo
  aparece "SSPP se cerró sin guardar los últimos cambios" con **Recuperar / Descartar copia / Decidir después**.
  Avisa si el proyecto se guardó después de la copia (entonces no hace falta recuperarla).
- Lo recuperado se abre como "sin guardar" (con *): la persona decide guardarlo.
- Si hay dos ventanas de SSPP abiertas, cada una tiene su copia y no se confunden.
- Archivo → Recuperar autoguardado… y Archivo → Autoguardado y respaldos: opciones… (minutos; 0 = apagado).
- Guardado seguro: se escribe un archivo temporal y luego reemplaza al original, así un corte de luz
  al guardar no deja el .json cortado.

### 2. Respaldos .bak ✅
- Al guardar encima de un proyecto, la versión anterior se copia a `respaldos_SSPP\` junto al proyecto:
  `<nombre>.<AAAA-MM-DD_HHMMSS>.json.bak` (fecha en que se guardó esa versión).
- Se conservan las últimas 10 (configurable, 0 = sin respaldos); si no hubo cambios, no se duplica.
- Archivo → Restaurar un respaldo (.bak)…: lista con fecha, n° de partidas, total y tamaño; se abre como
  "sin guardar". Botón para abrir la carpeta.

### 19. Observaciones ✅ (primera versión)
- Sección nueva "Observaciones" en la barra lateral. Varias rondas por proyecto (1ª ronda, 2ª ronda…),
  cada una con entidad, código (BIP), título, fecha de la minuta y fecha de respuesta.
- Cargar minuta: Word (.docx, incluidas listas automáticas y tablas con columna "Observación"),
  PDF con texto, o pegar el texto. Un PDF escaneado (imagen) no se puede leer: se avisa.
- Lector tolerante: 1. / 1) / 1.- / N° 1 / Observación 1; letras a) b) y 1.1 quedan dentro de su
  observación; secciones en MAYÚSCULAS (ARQUITECTURA, ESTRUCTURAS…) que reinician en 1; junta las líneas
  cortadas del PDF y quita "Página 1 de 3" y encabezados repetidos; lo de antes de la 1ª observación queda
  como encabezado y la despedida ("Atentamente…") se ignora. Adivina entidad, código BIP y fecha.
- Pantalla de revisión antes de cargar. Después: "Dividir aquí", "Unir con la anterior", subir/bajar,
  renumerar, ver el texto original.
- Por observación: N°, "Respecto a…" (se detecta solo), sección, texto, respuesta (con corrector
  ortográfico), estado Pendiente / Respondida (lo marca la persona), vínculos a partidas y documentos
  (doble clic → ir a la partida o abrir el documento).
- Exportar respuesta (Word, formato 02): logos, título subrayado y centrado, fecha, PROYECTO, CÓDIGO,
  referencia a la minuta; "N. Respecto a…:" y "Respuesta:" en negrita. Opciones: copiar el texto de la
  observación, agregar "Ver partida…", firmas. Hoja: la misma de las EETT.
- Revisar proyecto (F7) avisa las observaciones sin responder de la última ronda.
- Compatible con SIGO: todo va en `sspp.observaciones`; la copia para SIGO no lo lleva.
- (Ajustado en v1.5.1 con una ficha real, ver abajo.)

### Pruebas
- 25 pruebas automáticas (4 nuevas) y Verificar instalación con 20 pasos (2 nuevos), todo correcto en Linux.
- pyflakes sin avisos.

# v1.5.1 — Observaciones ajustadas con la ficha real del GORE (08-12-2026)
Probado con la "Ficha de evaluación iniciativas menor a 5.000 UTM" (IDI 40079076-0, Reposición Cancha
Sintética Estadio Centenario) y con la minuta de respuesta que Richard hizo a mano.

**Problema en v1.5.0:** el título "TTR y,o EETT" (no está todo en mayúsculas) no se reconocía como sección,
así que sus observaciones quedaban pegadas a la anterior; los ANEXOS (d), j), k), r) con viñetas) tampoco
se separaban; el pie "Este documento ha sido firmado electrónicamente…" y "Evaluado por…" se mezclaban.

**Corregido:**
- Un título corto (GENERALES, PRESUPUESTO, TTR y,o EETT, PLANOS E INGENIERÍA…) seguido de "1." abre sección.
- Secciones con letras (ANEXOS): cada letra es un subtítulo y cada viñeta "- …" es una observación con su
  respuesta; una letra sin viñetas es una observación.
- Se quitan el pie de firma electrónica, el link de validación y lo que sigue a "Evaluado por".
- Se leen solos: CODIGO IDI, fecha de término de evaluación (va en el título) y nombre del proyecto.
- Resultado con la ficha real: 6 secciones y 21 observaciones, igual a la minuta hecha a mano.

**Minuta de respuesta (igual a la de Richard):** hoja Carta, márgenes 3 cm a los lados y 2,5 cm arriba/abajo,
letra Aptos 12 (desde v1.5.3: Arial 10, la de las EETT), logos arriba; 3 líneas centradas y subrayadas: "MINUTA DE RESPUESTA OBSERVACIONES dd-mm-aaaa",
nombre del proyecto, "CODIGO IDI: …"; luego "N. Respecto a …:" (uno por sección), "a) observación" y
"Respuesta: …" con sangría de 12,5 mm ("Respuesta:" en negrita; opción de toda la respuesta en negrita).
El "Respecto a" de cada sección se propone solo (observaciones generales, al presupuesto, a TTR y/o EETT,
a anexos…) y se puede cambiar.
- **Nuevo: exportar también a PDF** con el mismo contenido y formato (Exportar respuesta ▾ → Word / PDF).
- Campos nuevos en Datos de la ronda: etiqueta del código (CODIGO IDI / CÓDIGO BIP) y nombre en la minuta.
- Pruebas: 26 automáticas (incluye una con el texto de la ficha real), Verificar instalación 20 de 20.

# v1.5.2 — Íconos en la barra lateral (08-12-2026)
- Cada sección lleva su ícono de línea (Tabler Icons, licencia MIT), como el modelo
  "sspp_barra_lateral_iconos.html": Datos y logos (ficha), Partidas y EETT (lista), Presupuesto (calculadora),
  Especificaciones técnicas (documento), Carta Gantt (barras acostadas), Documentos (carpetas),
  Observaciones (globo con check).
- Gris azulado como el texto; blancos en la sección activa. Se guardan como SVG en sspp/recursos/iconos
  (funcionan sin internet y entran solos al .exe, porque crear_exe.bat ya copia la carpeta recursos).
- Barra lateral un poco más ancha (256 px) para que "Especificaciones técnicas" no se corte.
- Pendiente opcional: los mismos íconos en botones (Guardar, Exportar, Importar).
- Pruebas: 27 automáticas (1 nueva: los 7 íconos se cargan), Verificar instalación 20 de 20.

# v1.5.3 — Minuta de respuesta: vista previa, letra de las EETT e importar (08-12-2026)
- **Letra:** la minuta de respuesta (Word y PDF) usa la misma letra de las EETT: Arial 10.
- **Vista previa:** botón "Vista previa" en Observaciones. Muestra la minuta tal como saldrá, hoja por hoja,
  con zoom; se actualiza sola al volver a la ventana. Clic sobre una observación → salta a ella para responderla.
  Usa las mismas opciones de la última exportación (copiar observación, negrita, vínculos, firmas).
- **Importar minuta de respuesta ya resuelta (Word):** Nueva ronda ▾ → "Importar minuta de respuesta ya
  resuelta (Word)…". Lee el encabezado (título y fecha, proyecto, código), "N. Respecto a …:", "a) …",
  subtítulos con viñetas (anexos) y cada "Respuesta: …" ("...." cuenta como pendiente). Dos opciones:
  - Pasar las respuestas a la ronda actual: busca cada observación por su texto (tolera pequeñas diferencias)
    y no borra respuestas ya escritas en SSPP; avisa las que no encontró.
  - Crear una ronda nueva con todo lo leído.
  Probado con la minuta real de Cancha Centenario: 21 observaciones, 17 respuestas pasadas, 4 pendientes.
- Pruebas: 28 automáticas (1 nueva: exportar → importar → pasar respuestas), Verificar instalación 20 de 20.

# v1.5.4 — Firma al pie de la minuta de respuesta (08-12-2026)
- La minuta de respuesta (Word, PDF y vista previa) lleva una sola firma al pie, centrada, con 25 mm para
  firmar: por defecto el proyectista (el «Profesional» de Datos y logos) con el cargo "Proyectista".
- Se puede cambiar nombre y cargo en Datos de la ronda → Firma. Activada por defecto; se puede quitar al exportar.
- Pruebas: 29 automáticas (1 nueva), Verificar instalación 20 de 20.

# v1.5.5 — Título del presupuesto (08-12-2026)
- Título por defecto: "Presupuesto oficial estimativo" (decidido por Richard: es el nombre real).
- Proyectos guardados con el título antiguo por defecto ("Presupuesto estimativo de obra") pasan solos al nuevo
  al abrirlos. Si se escribió otro título a mano en Datos y logos, se respeta.

# v1.5.6 — Saber qué copia está abierta (08-12-2026)
- Primera versión entregada por GitHub (Sincronizar en VS Code).
- Ayuda → Acerca de SSPP ahora muestra la carpeta desde donde se abrió el programa
  (C:\SSPP-git = copia de GitHub; otra carpeta = copia antigua).

# v1.5.7 — Aviso de actualizaciones (08-12-2026)
- Al abrir, SSPP revisa en segundo plano (sin demorar la apertura) si hay una versión nueva en GitHub.
  Si la hay, muestra qué cambió y pregunta "Actualizar ahora" o "Después". Nunca actualiza sin permiso.
- Al actualizar: pide guardar si hay cambios, baja la versión, y SSPP se cierra y vuelve a abrir solo
  (con ejecutar.bat, que instala librerías nuevas si hacen falta) con el mismo proyecto abierto.
- Ayuda → Buscar actualizaciones… (a mano), Avisar de actualizaciones al abrir (se puede apagar) y
  Volver a la versión anterior… (si una versión sale mala; esa versión no se vuelve a ofrecer, las siguientes sí).
- Sin internet o sin Git, no pasa nada: abre la versión que hay.
- Pruebas: 30 automáticas (1 nueva, con repositorios git de prueba).

# v1.5.8 — Nombre en la barra lateral (08-12-2026)
- "Observaciones" pasa a llamarse "Minuta Obs" en la barra lateral (pedido de Richard).
- Primera versión que llega con el aviso de actualización.

# v1.5.9 — Carta Gantt en doble carta (09-12-2026)
- Nuevo tamaño de hoja "Doble carta (27,9 × 43,2 cm)", disponible en todos los documentos.
- La Carta Gantt sale por defecto en doble carta horizontal (PDF y Excel; en Excel = Tabloide 11 × 17).
- Proyectos que tenían la Gantt en A3 pasan solos a doble carta al abrirlos (una sola vez; si después
  se elige A3 a mano, se respeta).
- Pruebas: 31 automáticas (1 nueva).

# v1.6.0 — Encabezado de las EETT en Word (09-12-2026)
- Pedido de Richard (modelo de ejemplo de una consultora): encabezado de página en todas las hojas
  (menos la portada): a la izquierda, en negrita cursiva y centrado, el título del documento y el
  nombre del proyecto; una línea vertical gris; a la derecha el logo cargado en Datos y logos (el 1°).
- Nuevo campo en Datos y logos: "Encabezado de las EETT" (por defecto "Especificaciones Técnicas
  Generales"; ej. "... Generales Estructura").
- La fila de logos de arriba de la primera hoja se quita (el logo ya va en el encabezado). La portada no cambia.
- Pruebas: 32 automáticas (1 nueva).

# v1.6.1 — PDF y Word con el mismo formato (09-12-2026)
- Pedido de Richard: que el PDF y el Word salgan iguales.
- EETT: el PDF ahora lleva el mismo encabezado de página que el Word (título + proyecto | línea gris | logo)
  y ya no pone el logo arriba de la primera hoja. Ambos usan Arial: títulos 11 (azul) / 10 / 10 cursiva,
  texto 10 justificado, mismo interlineado, misma línea azul bajo el título y la ficha del proyecto en columna.
- El Word lleva ahora el mismo pie de página que el PDF ("EETT — proyecto" y "Página N").
- Presupuesto: el Word tiene el mismo aire en las filas que el PDF, el mismo tamaño de logo y el mismo pie.

# v1.6.2 — Portada del Word igual a la del PDF (09-12-2026)
- El logo de la portada no salía en el Word: el interlineado "exacto" lo recortaba. Ahora es "múltiple"
  (también evita que se recorten las imágenes dentro de las EETT).
- La portada del Word se arma con las mismas medidas que la del PDF (espacios según el alto de la hoja,
  líneas al 85 % del ancho, ficha centrada en letra 10, mismos tamaños de letra). Vale para EETT y presupuesto.
