#import "@preview/cetz:0.4.2"
#let r = json("../resultados/resumen.json")
#let k = r.construccion

#let miles(n) = {
  let s = str(calc.abs(n))
  let grupos = ()
  while s.len() > 3 { grupos.insert(0, s.slice(-3)); s = s.slice(0, -3) }
  grupos.insert(0, s)
  (if n < 0 { "−" } else { "" }) + grupos.join(".")
}
#let dec(x, d: 1) = {
  let s = str(calc.round(float(x), digits: d))
  if d > 0 and not s.contains(".") { s += "." + "0" * d }
  s.replace(".", ",").replace("-", "−")
}
#let pct(a, b, d: 1) = dec(100 * a / b, d: d) + "\u{a0}%"
#let mill(n) = dec(n / 1e6) + "\u{a0}millones"
#let anual(a) = r.por_año.find(f => f.año == a)
#let version = toml("../pyproject.toml").project.version
#let causa(i) = r.causas.find(f => f.IdCausa == i)
#let precision(p) = r.causas.filter(c => c.precision_semantica == p)
#let aten(cs) = cs.map(c => c.atenciones).sum()
#let filas = k.por_año.map(f => f.filas).sum()
#let sin-comuna = k.por_año.map(f => f.sin_comuna).sum()
#let copias = k.por_año.map(f => f.copias).sum()
#let unidas = filas - copias - r.registros
#let sin-datos = r.comunas_sin_datos.map(f => f.comuna.len()).sum()
#let comunas = r.por_region.map(f => f.comunas).sum()
#let tipo(a, t) = r.por_tipo.filter(f => f.año == a and f.tipo == t).map(f => f.codigos).sum(default: 0)
#let ceros(t) = r.por_tipo.filter(f => f.tipo == t).map(f => f.dias_en_cero).sum()
#let lineas(año) = r.formulario.filter(f => f.desde <= año).len()
#let dif = r.diferencias
#let extremo = r.alertas.valores_extremos.mayor
#let comparables = csv("../deis-cie11/causas.csv", row-type: dictionary).filter(f => (
  f.origen == "Manual" and f.es_total == "false" and int(f.categorias) > 0
))
#let fecha(f) = {
  let meses = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")
  let (_, m, d) = f.split("-").map(int)
  [#d de #meses.at(m - 1)]
}
#let mes(m) = r.por_mes.find(f => f.mes == m)
#let columna = r.formulario.map(f => f.total).sum()

#let oscuro = luma(40)
#let medio = luma(115)
#let claro = luma(225)

#set document(title: "Atenciones de urgencia DEIS 2019–2025", author: "Augusto Plaza")
#set page(
  paper: "a4",
  margin: 2.5cm,
  header: context if counter(page).get().first() > 1 {
    set text(9pt, fill: medio)
    [Atenciones de urgencia DEIS 2019–2025 #h(1fr) #counter(page).display()]
  },
)
#set text(font: "Libertinus Serif", size: 10.5pt, fill: oscuro, lang: "es", region: "cl")
#set par(justify: true, leading: 0.78em, spacing: 1.3em)
#set heading(numbering: "1.1")
#show heading: set par(justify: false)
#show heading.where(level: 1): set text(14pt)
#show heading.where(level: 1): set block(above: 2.2em, below: 1.1em)
#show heading.where(level: 2): set text(11pt)
#show heading.where(level: 2): set block(above: 1.8em, below: 1.1em)
#show raw: set text(size: 0.92em)
#show link: set text(fill: medio)
#show figure: set block(above: 2.2em, below: 2.2em, breakable: false)
#show figure.where(kind: table): set figure.caption(position: top)
#show figure.caption: it => align(left, text(9.5pt)[*#it.supplement #context it.counter.display(it.numbering).* #it.body])
#set table(stroke: none, inset: (x: 5pt, y: 3.6pt))
#show table: set text(9.2pt, number-width: "tabular")
#show table: set par(justify: false)

#let tabla(columnas, alineacion, encabezado, cuerpo, total: ()) = table(
  columns: columnas,
  align: alineacion,
  table.hline(),
  table.header(..encabezado.map(c => strong(c))),
  table.hline(stroke: 0.5pt),
  ..cuerpo.flatten(),
  ..if total.len() > 0 { (table.hline(stroke: 0.5pt), ..total.map(c => strong(c))) },
  table.hline(),
)

#page(header: none)[
  #set align(center)
  #v(5cm)
  #set par(justify: false)
  #text(21pt, weight: "bold")[Atenciones de urgencia del sistema público chileno, 2019–2025]

  #text(13pt, style: "italic")[Construcción de la base a partir de los archivos del DEIS]
  #v(2.2cm)
  #text(13pt)[Augusto Plaza] \
  #link("https://github.com/xspark21")
  #v(2.2cm)
  #grid(
    columns: 2, align: left, column-gutter: 1em, row-gutter: 0.9em,
    [_Repositorio principal_], link("https://github.com/xspark21/emergency-care"),
    [_Clasificación CIE-11_], link("https://github.com/xspark21/deis-cie11"),
    [_Versión_], [#version, diciembre de 2026],
  )
  #v(1fr)
  #text(9.5pt, style: "italic")[La base se elaboró con registros públicos del DEIS y no es una fuente oficial del Ministerio de Salud.]
]

#heading(outlined: false, numbering: none)[Resumen]

El DEIS publica cada año un archivo con las atenciones de urgencia del sistema público, pero los siete que van de 2019 a 2025 no se pueden leer directamente como una sola serie. Este informe explica cómo se reunieron en una base con una fila por establecimiento, día y causa, y con región y comuna en todos los años. En total son #mill(r.atenciones) de atenciones, registradas en #r.establecimientos códigos de establecimiento.

La dificultad está en cuatro características de los archivos de origen: un formulario que reúne en la misma columna causas, subtotales y hospitalizaciones; la falta de geografía antes de 2023; establecimientos que cambian de código o de nombre; y causas sin un código clínico. Como cada una admite más de una solución, y de la elegida depende lo que después se puede estudiar, el informe se detiene tanto en los motivos de cada decisión como en su resultado.

Está escrito para quien vaya a usar la base desde la clínica o la epidemiología y también para quien quiera revisar el código o rehacerla. El análisis de las atenciones se desarrolla en otro repositorio.

Para citarlo: Plaza, A. (2026). _Atenciones de urgencia del sistema público chileno, 2019–2025_ (versión #version). GitHub. #link("https://github.com/xspark21/emergency-care")

#{
  show outline.entry: set block(spacing: 0.4em)
  set par(leading: 0.55em)
  outline(depth: 2, indent: auto)
}

#heading(outlined: false, numbering: none)[Siglas]
#grid(
  columns: 2, column-gutter: 1.2em, row-gutter: 0.35em,
  [*CESFAM*], [Centro de Salud Familiar],
  [*CIE*], [Clasificación Internacional de Enfermedades (OMS), en sus revisiones 10 y 11],
  [*DAU*], [Ficha que se llena por cada atención de urgencia],
  [*DEIS*], [Departamento de Estadísticas e Información de Salud (MINSAL)],
  [*SADU*], [Sistema de Atención de Urgencia, de donde salen los archivos],
  [*SAPU*], [Servicio de Atención Primaria de Urgencia],
  [*SAR*], [Servicio de Atención Primaria de Urgencia de Alta Resolutividad],
  [*SUR*], [Servicio de Urgencia Rural],
)

#pagebreak()
= Planteamiento del problema

Cuando una persona llega a un SAPU o a la urgencia de un hospital, su atención queda registrada en una ficha, el DAU. A partir de esas fichas cada establecimiento informa cuántas atenciones tuvo en el día, separadas por causa y por grupo de edad, y el DEIS reúne esos conteos en un archivo anual de acceso público. Para saber cuántas atenciones tuvo un hospital durante 2022 basta con abrir el archivo de ese año.

Las dificultades empiezan cuando se quiere cruzar años y territorios, por ejemplo para seguir las consultas respiratorias de una comuna desde antes de la pandemia. La comuna de cada establecimiento no figura en el archivo de 2019 y, aunque sí está en el de 2023, los códigos a veces son distintos para un mismo lugar. A ello se suma que las filas de interés están mezcladas con subtotales que ya las incluyen, y que cada causa es un texto que hay que llevar a una clasificación clínica.

Quien conoce los archivos puede resolver estos problemas sobre la marcha, pero entonces cada análisis los resuelve a su manera, y dos personas con la misma pregunta pueden llegar a cifras distintas sin saber en qué punto se separaron. Con esta base busco que se resuelvan una sola vez y de forma explícita, para que las cifras de distintos análisis se puedan comparar.

= Archivos de origen

== Unidad de registro

Cada fila es el número de atenciones de un establecimiento, en una fecha y por una causa. La columna `Total` contiene el conteo y otras cinco lo separan por edad: menores de 1 año, 1 a 4, 5 a 14, 15 a 64, y 65 o más. Como el DEIS publica el dato ya agrupado, una persona que consulta dos veces en la semana se cuenta como dos atenciones y no hay manera de saber que es la misma. Por eso la base no sirve para estudiar reingresos, trayectorias ni incidencia individual.

El dato es diario, lo que permite estudiar feriados o días de la semana. Para los análisis semanales está la columna `semana`, con el número de la semana estadística, que empieza en domingo y no siempre coincide con el año calendario. El 1 de enero de 2022, por ejemplo, corresponde a la semana 52 del año anterior, por lo que agrupar solo por año y semana juntaría ese día con los últimos de diciembre de 2022.

== Estructura del formulario

La columna `GlosaCausa` se entiende mejor si se piensa en el formulario que la origina. Primero viene el total de atenciones, luego un subtotal por cada grupo de causas con su detalle debajo, y más adelante otra sección con las hospitalizaciones, que repite los mismos grupos. Al pasar ese formulario a una tabla, cada línea se convirtió en una fila más y se perdió la jerarquía. Una persona atendida por neumonía queda contada en "Neumonía", en "Total causas sistema respiratorio" y en "Total atenciones de urgencia", y si además se hospitaliza vuelve a aparecer en la segunda sección. Quien sume la columna completa obtiene #mill(columna), #dec(columna / r.atenciones) veces las atenciones que hubo.

El formulario, además, creció con los años. De las #lineas(2019) categorías diarias de 2019 se pasó a #lineas(2020) en 2020, al agregarse sobre todo COVID-19 y salud mental, y en 2025 se sumó una más para quemaduras. A ese crecimiento se debe buena parte de que el archivo de 2021 tenga casi el doble de filas que el de 2019, y conviene tenerlo presente al encontrar datos faltantes: si en 2019 no hay registros de ideación suicida, es porque la categoría aún no existía.

== Cambio de columnas en 2023

Hasta 2022 los archivos tienen 15 columnas y desde 2023 tienen 21. Las seis que se agregaron son las que ubican al establecimiento: región, comuna y servicio de salud, cada una con código y nombre (@esquema). Quedan así #miles(sin-comuna) filas sin comuna, el #pct(sin-comuna, filas) del total, entre ellas todas las de los años de la pandemia.

#let campo(t, fondo: luma(247), tinta: black, borde: luma(170)) = box(
  width: 100%, inset: 2.2pt, fill: fondo, stroke: 0.4pt + borde,
  align(center, text(7pt, fill: tinta, t)),
)
#let comunes = ("IdEstablecimiento", "NEstablecimiento", "IdCausa", "GlosaCausa", "Total", "5 grupos de edad", "fecha", "semana", "GLOSATIPOESTABLECIMIENTO", "GLOSATIPOATENCION", "GlosaTipoCampana")
#let geograficas = ("CodigoRegion", "NombreRegion", "CodigoComuna", "NombreComuna", "CodigoDependencia", "NombreDependencia")
#let titulo(t) = box(width: 100%, inset: 3.5pt, fill: luma(70), align(center, text(9pt, fill: white, weight: "bold", t)))
#figure(
  grid(
    columns: (5cm, 2.6cm, 5cm), align: center + horizon,
    titulo[2019 – 2022], [], titulo[2023 – 2025],
    ..comunes.map(c => (campo(c), [], campo(c))).flatten(),
    ..geograficas.enumerate().map(((i, c)) => (
      campo(c, fondo: white, tinta: luma(165), borde: luma(215)),
      if i == 2 { text(8pt, fill: luma(90))[ausentes en] } else if i == 3 { text(8pt, fill: luma(90))[2019–2022] },
      campo(c, fondo: luma(215), borde: luma(120)),
    )).flatten(),
    v(5pt) + text(8.5pt)[15 columnas], [], v(5pt) + text(8.5pt)[21 columnas],
  ),
  kind: image,
  caption: [Columnas publicadas por el DEIS en cada período.],
) <esquema>

= Construcción de la base

La @proceso resume el recorrido de los datos, desde los archivos del DEIS y las tablas de referencia, que entran por separado, hasta `fdb`, donde se juntan y de donde salen las bases de uso. Cada paso se explica en las secciones siguientes.

#let nodo(pos, nombre, titulo, detalle: none, ancho: 3, tono: white, trazo: (paint: luma(90), thickness: 0.5pt)) = {
  import cetz.draw: *
  let (x, y) = pos
  rect((x - ancho / 2, y - 0.48), (x + ancho / 2, y + 0.48), name: nombre, fill: tono, stroke: trazo, radius: 0.06)
  content((x, y), box(width: ancho * 1cm - 4pt, align(center, {
    set par(leading: 0.4em, justify: false)
    text(8pt, weight: "bold", titulo)
    if detalle != none { linebreak(); text(7.5pt, detalle) }
  })))
}
#let fuente = (paint: luma(90), thickness: 0.5pt, dash: "dashed")
#let salida = luma(222)
#figure(
  cetz.canvas({
    import cetz.draw: *
    set-style(mark: (end: ">", fill: luma(70), scale: 0.6), stroke: 0.6pt + luma(70))
    nodo((4.4, 0), "csv", [7 archivos del DEIS], detalle: [#miles(filas) filas], ancho: 4.2, trazo: fuente)
    nodo((10.4, 0), "base", [Base de Estable-\ cimientos 2025], ancho: 2.9, trazo: fuente)
    nodo((13.7, 0), "maestro", [Maestro de comunas], ancho: 2.9, trazo: fuente)
    nodo((4.4, -1.7), "copias", [Lectura sin copias], detalle: [−#miles(copias) filas], ancho: 4.2)
    nodo((12.05, -1.7), "catalogo", [Catálogo], detalle: [nombre, comuna, región, servicio], ancho: 4.8)
    nodo((1.35, -3.5), "antiguo", [Código antiguo], detalle: [#k.vias.antiguo.codigos códigos], ancho: 2.7)
    nodo((4.4, -3.5), "vigente", [Código vigente], detalle: [#k.vias.vigente.codigos códigos], ancho: 2.7)
    nodo((7.45, -3.5), "manual", [Fuera de catálogo], detalle: [#k.vias.manual.codigos códigos, a mano], ancho: 2.7)
    nodo((10.9, -3.7), "glosas", [Causas a CIE-11], detalle: [`deis-cie11`], ancho: 2.6, trazo: fuente)
    nodo((13.75, -3.7), "secciones", [Secciones], detalle: [según `IdCausa`], ancho: 2.5, trazo: fuente)
    nodo((4.4, -5.3), "unico", [Código único y ubicación], detalle: [#r.establecimientos códigos, #unidas filas unidas], ancho: 4.6)
    nodo((12.3, -5.3), "causas", [Causas clasificadas], detalle: [#r.formulario.len() líneas del formulario], ancho: 4.2)
    nodo((8.1, -7), "fdb", [`fdb`, base completa], detalle: [#miles(r.registros) filas], ancho: 4.4, tono: salida)
    nodo((1.5, -8.7), "origen", [`codigos_origen`], ancho: 3, tono: salida)
    nodo((5.9, -8.7), "bdc", [`bdc`, clínica], detalle: [#miles(r.filas_bdc) filas], ancho: 3.6, tono: salida)
    nodo((10.3, -8.7), "bdo", [`bdo`, operacional], detalle: [#miles(r.filas_bdo) filas], ancho: 3.6, tono: salida)
    nodo((14.3, -8.7), "est", [`establecimientos`], ancho: 3.2, tono: salida)
    line("csv", "copias")
    line("base.south", (10.9, -1.22))
    line("maestro.south", (13.2, -1.22))
    line("copias.south", "antiguo.north")
    line("copias.south", "vigente.north")
    line("copias.south", "manual.north")
    line("antiguo.south", (3.2, -4.82))
    line("vigente.south", "unico.north")
    line("manual.south", (5.6, -4.82))
    line("catalogo.west", (9.15, -1.7), (9.15, -5.3), "unico.east")
    line("glosas.south", (11.5, -4.82))
    line("secciones.south", (13.1, -4.82))
    line("unico.south", (7.2, -6.52))
    line("causas.south", (9.0, -6.52))
    line((2.6, -5.78), (1.5, -8.22))
    line("fdb.south", "bdc.north")
    line("fdb.south", "bdo.north")
    line("catalogo.east", (15.6, -1.7), (15.6, -8.22))
  }),
  kind: image,
  caption: [Proceso de construcción. Línea segmentada: fuentes; gris: archivos de salida. `bdc` y `bdo` comparten la línea 21, por lo que juntas suman más filas que `fdb`.],
) <proceso>

== Lectura de los archivos

Los archivos vienen en latin-1, una codificación antigua en la que las tildes y las eñes se ven mal al abrirla como UTF-8, por lo que antes de cualquier otro paso se reescriben en este último formato. De cada uno se toman las 15 columnas que existen en los siete años. Si bien las seis columnas geográficas de 2023 en adelante podrían aprovecharse, la base tendría entonces dos fuentes de ubicación según el año, y una diferencia entre ellas se confundiría con un cambio en los datos. Por ese motivo se dejan fuera.

En conjunto son #miles(filas) filas, demasiadas para cargarlas a la vez en la memoria de un computador personal, de modo que se procesan de a un año. Tanto la copia de los archivos como el resultado se guardan en Parquet, un formato que conserva el tipo de cada columna y permite leer solo las que se necesitan desde R, Python o SQL.

== Filas duplicadas

En los archivos hay #miles(copias) filas iguales a otra en código, fecha, causa y en los seis conteos. Casi todas, #miles(k.por_año.at(0).copias), son del código `13-823`, que en 2019 se publicó dos veces durante todo el año, una con el nombre de SAR Haydee López y otra con el de SAPU Laura Vicuña. Como los números son idénticos día por día, sumar ambas series contaría dos veces a las mismas personas, por lo que se conserva solo una, con el nombre de SAR Haydee López, que es el del catálogo.

Para no perder información, una fila se elimina solo cuando hay otra igual con el mismo código. Este criterio deja dentro de la base algunos días en que dos códigos distintos tienen números idénticos, ya que, aunque una de las dos series probablemente sobre, con los archivos no es posible saber cuál de los establecimientos hizo las atenciones. Esos casos se describen en la @identicos.

== Identificación y ubicación de los establecimientos

Para ubicar las #miles(sin-comuna) filas sin comuna hay que saber primero a qué establecimiento pertenece cada una. El nombre no basta, porque un mismo lugar aparece como "SAR Haydee López" y "SAR Haydee Lopez", mientras que hay un SAR Alemania en Angol y otro en Calama. El código es más estable, si bien en los archivos conviven dos sistemas: uno antiguo, como `13-823`, y otro vigente de seis cifras, como `201018`.

Una forma de completar los años antiguos es usar la comuna que cada establecimiento informa desde 2023. El inconveniente es que #k.nunca_con_comuna.codigos códigos, con #miles(k.nunca_con_comuna.filas) filas, no tienen comuna en ningún año y habría que ubicarlos uno por uno. Con tantos casos asignados a mano es fácil equivocar un código de comuna, y un error así puede pasar inadvertido hasta que las atenciones se cruzan con la población de otro lugar.

Por esa razón se prefirió la Base de Establecimientos 2025 del DEIS como única fuente para los siete años, que incluye también los establecimientos cerrados y tiene, para cada uno, el código antiguo junto al vigente. De los #k.vias.values().map(v => v.codigos).sum() códigos que aparecen en los archivos, #k.vias.antiguo.codigos son antiguos y se traducen con esa tabla, #k.vias.vigente.codigos ya son vigentes y #k.vias.manual.codigos no están en el catálogo. Con el código vigente se obtienen el nombre, la comuna y el servicio de salud de todas las filas.

Los tres códigos ausentes se asignaron por nombre y comuna. `04-821` corresponde al SAPU Dr. Bernardo Mellibovsky, de Copiapó, y `04-801` al SAPU Rosario Corvalán, de Caldera, que hoy es SAR. El tercero, `10-852`, es el SAPU Dr. Gustavo Molina, de Pudahuel. Aunque existe un CESFAM del mismo nombre, se trata de otro establecimiento, por lo que se asignó al SAPU, que desde 2020 aparece como `10-906`.

El caso contrario es el del SUR San Pedro de Atacama, que tiene dos códigos, `03-931` y `200910`, y durante tres días de 2023 informó con ambos. Al traducirlos quedan #unidas filas repetidas, que se suman en una sola. Como las del segundo código están en cero, ningún conteo cambia.

Aunque la comuna de los archivos de 2023 en adelante no se usa en la base, permite comparar el catálogo con otra fuente. Ambas coinciden en todos los códigos salvo cuatro: el SAR Emilio Schaffhauser figura en Coquimbo en los archivos y en La Serena en el catálogo; el Hospital Félix Bulnes, en Quinta Normal y en Cerro Navia; y el SAPU Padre Esteban Gumucio y el SUR Navidad difieren en el servicio de salud. En los cuatro se mantuvo el dato del catálogo, para no mezclar fuentes. La comparación alcanza a #k.contraste.codigos códigos. Los otros #(r.establecimientos - k.contraste.codigos) no tienen comuna en los archivos, casi siempre porque dejaron de informar antes de 2023, de modo que su ubicación depende únicamente del catálogo. Reúnen el #pct(k.contraste.atenciones_sin_contraste, r.atenciones) de las atenciones.

== Separación de causas, totales y hospitalizaciones

El texto de la glosa no basta para separar las causas de los subtotales y las hospitalizaciones. Las de COVID-19, por ejemplo, se diferencian entre una sección y otra solo por un guion y las mayúsculas. En cambio, `IdCausa`, el número de línea del formulario, no deja dudas: 30 y 31 son atenciones, mientras que 32 y 33 son personas hospitalizadas. La sección se asigna entonces por ese número, según la @secciones.

#let ids(s) = r.formulario.filter(f => f.seccion == s).map(f => str(f.IdCausa)).join(", ")
#figure(
  tabla(
    (auto, 1fr, auto), (left, left, left),
    ([Sección], [`IdCausa`], [Base]),
    (
      ([Atenciones, causas], r.causas.map(c => c.IdCausa).sorted().map(str).join(", "), [`bdc`]),
      ([Atenciones, totales], r.formulario.filter(f => f.seccion == "atenciones" and f.es_total).map(f => str(f.IdCausa)).join(", "), [`bdo`]),
      ([Hospitalizaciones], ids("hospitalizaciones"), [`bdo`]),
      ([Espera de cama], ids("espera"), [`bdo`]),
      ([Cirugías y demanda], ids("otros"), [`bdo`]),
    ),
  ),
  caption: [Secciones del formulario y base en que queda cada una.],
) <secciones>

Una sola base con columnas que marcaran los subtotales habría sido más simple de construir, pero obligaría a filtrar antes de cada suma, y quien olvidara el filtro obtendría una cifra más grande sin ningún aviso. Para evitarlo hay dos bases. La clínica, `bdc`, contiene únicamente causas de atención y se puede sumar directamente. La operacional, `bdo`, reúne los totales, las hospitalizaciones y las cirugías, útiles para estudiar la carga de la red, además de la espera de cama, que no trae datos (@ceros), y se consulta eligiendo la línea del formulario. La excepción es la línea 21, "Total demás causas", que está en ambas, por lo que no se debe sumar una base con la otra: si bien es un subtotal, su detalle no existe en el formulario, y sin ella faltaría en la base clínica más de la mitad de las atenciones.

== Asignación de códigos CIE-11

Para comparar las causas con otras fuentes, a cada una se le asignó un código de la CIE-11, la revisión vigente de la OMS, a partir de la glosa y del rango de la CIE-10 que muchas traen entre paréntesis, como "IRA Alta (J00-J06)". El motivo de cada elección se explica en un proyecto aparte, `deis-cie11`, ya que es un trabajo clínico distinto del de ordenar los archivos y puede servir a quien use el formulario sin esta base. Ambos se unen por `IdCausa`, porque la redacción de algunas glosas cambia entre un año y otro, mientras que el número de la línea significa lo mismo en los siete.

La equivalencia es aproximada, dado que una línea puede reunir varios diagnósticos y la CIE-11 pide a veces un detalle que el formulario no informa. "Trastornos del humor", por ejemplo, quedó en `6A8Z`, que abarca tanto los depresivos como los bipolares, porque elegir uno de los dos le atribuiría las atenciones del otro. Hay causas en que el código resulta más amplio que la línea, como "Crisis obstructiva bronquial", que quedó en `CA2Z`, al que pertenecen también las bronquiectasias, aunque el formulario las cuenta en "Otra causa respiratoria". Las atenciones de un código son entonces las de su línea, y no el total de la enfermedad que nombra.

Ambas situaciones se distinguen en la columna `precision_semantica`. Es _exacta_ la asignación en que el código nombra lo mismo que la glosa, aunque falte un detalle, y _proxy_ aquella en que nombra algo más amplio o más estrecho. De las #(precision("Exacta").len() + precision("Proxy").len()) causas de atención, #precision("Exacta").len() son exactas y reúnen el #pct(aten(precision("Exacta")), aten(precision("Exacta")) + aten(precision("Proxy"))) de las atenciones con detalle. En las #comparables.len() elegidas a mano que tienen un rango de la CIE-10, el capítulo coincide con aquel en que la OMS ubica la mayor parte de ese rango, pero como la revisión clínica sigue pendiente, recomiendo identificar las causas por `IdCausa`, que es el dato original, y reservar la CIE-11 para agrupar.

Al agrupar por capítulo, el accidente vascular encefálico queda en el sistema nervioso y la influenza entre las infecciosas, mientras que en la CIE-10 y en los subtotales del formulario son circulatorio y respiratoria. Si bien el criterio es el mismo en los siete años, y por lo tanto no altera la serie, al compararla con una en CIE-10 aparecería una baja cardiovascular que se debe solo a la clasificación. Los grupos del formulario se pueden reconstruir por `IdCausa`, con las líneas 3 a 6, 10 y 11 para las respiratorias y 13 a 17 para las circulatorias.

== Decisiones y alternativas

La @decisiones reúne las decisiones de esta sección, con la alternativa que se consideró en cada caso y el archivo del código que le corresponde.

#figure(
  tabla(
    (1fr, 1fr, 1.25fr, auto), (left, left, left, left),
    ([Decisión], [Alternativa], [Motivo], [Archivo]),
    (
      ([Ubicar todos los años con el catálogo de 2025], [Usar la comuna de los archivos desde 2023], [Una sola fuente; #k.nunca_con_comuna.codigos códigos nunca tienen comuna], [`establecimientos.py`]),
      ([Asignar a mano tres códigos], [Dejarlos sin ubicación], [Nombre y comuna permiten reconocerlos], [`config.py`]),
      ([Eliminar solo copias con el mismo código], [Eliminar también días idénticos entre códigos], [No se sabe cuál de los dos es el correcto], [`bases.py`]),
      ([Mantener separados los códigos de 2019 y 2020], [Unir los #r.alertas.codigos_2019.cambios.map(f => f.pares).sum() pares probables], [Falta confirmación del DEIS], [`alertas.py`]),
      ([Clasificar por `IdCausa`], [Clasificar por el texto], [Hay glosas casi iguales en secciones distintas], [`config.py`]),
      ([Separar `bdc` y `bdo`], [Una base con columnas de filtro], [Al olvidar el filtro se duplicarían atenciones], [`bases.py`]),
      ([Conservar valores extremos], [Corregirlos o borrarlos], [El valor de reemplazo sería inventado], [`alertas.py`]),
    ),
  ),
  caption: [Decisiones de la construcción y alternativas consideradas.],
) <decisiones>

= Estructura de la base

La base se distribuye en cinco archivos. El principal es `fdb`, que contiene todas las filas con todas sus columnas, y del que se obtienen `bdc` y `bdo`, pensadas para el uso diario. Los otros dos son de consulta: `establecimientos` es el catálogo de los #r.establecimientos códigos con sus coordenadas, y `codigos_origen` contiene el código y el nombre que venían en cada archivo del DEIS junto al código asignado, de modo que se pueda revisar una asignación sin volver a los CSV.

Cuál conviene abrir depende de la pregunta. Para las consultas por influenza en una comuna durante el invierno se usa `bdc`, filtrando `IdCausa` 4 y la comuna, y se suma `Total`, mientras que para las hospitalizaciones por causas respiratorias se usa `bdo` con `IdCausa` 7. La proporción de atenciones que terminó en hospitalización se puede aproximar dividiendo las líneas 25 y 1 de `bdo`, aunque son dos conteos del mismo día y no el seguimiento de las mismas personas. Para unir la base con el censo u otra fuente comunal está `CodigoComuna`, que es el código oficial. Las columnas se describen en la @variables.

#let vars(..n) = n.pos().map(raw).join(", ")
#figure(
  tabla(
    (6.2cm, 1fr), (left, left),
    ([Variable], [Contenido]),
    (
      (vars("IdEstablecimiento"), [Código vigente; une con `establecimientos`]),
      (vars("NEstablecimiento"), [Nombre según el catálogo]),
      (vars("CodigoRegion", "NombreRegion"), [Región]),
      (vars("CodigoComuna", "NombreComuna"), [Comuna; el código une con fuentes externas como el censo]),
      (vars("CodigoDependencia", "NombreDependencia"), [Servicio de salud]),
      (vars("IdCausa"), [Código de la causa en el formulario]),
      (vars("seccion"), [Sección del formulario (`fdb` y `bdo`)]),
      (vars("glosa_original"), [Nombre de la causa según `deis-cie11` (`fdb` y `bdo`)]),
      (vars("CausaCIE11"), [Código CIE-11 (`fdb` y `bdc`). `OP00`, en datos de gestión, y `NC`, en las demás causas, son propios]),
      (vars("DescripcionCIE11"), [Título del código, en inglés (`fdb` y `bdc`)]),
      (vars("nombre_capitulo"), [Capítulo CIE-11, o "-" en subtotales y datos de gestión (`fdb` y `bdc`)]),
      (vars("precision_semantica"), [Exacta, Proxy o, en subtotales, Agregada (`fdb` y `bdc`)]),
      (vars("es_total"), [Verdadero en los subtotales (`fdb` y `bdo`)]),
      (vars("es_residual"), [Verdadero en las categorías del tipo "otras causas" (en las tres bases)]),
      ([`GLOSATIPOESTABLECIMIENTO`, \ `GLOSATIPOATENCION`, \ `GlosaTipoCampana`], [Tipo de establecimiento, modalidad de atención y campaña (`fdb` y `bdo`)]),
      ([`Total`, `Menores_1` … `De_65_y_mas`], [Conteo del día y su desglose en cinco grupos de edad]),
      (vars("fecha", "semana"), [Día de la atención y semana estadística]),
    ),
  ),
  caption: [Variables de las bases.],
) <variables>

Las dos causas ligadas a la conducta suicida están en capítulos distintos, las lesiones autoinfligidas entre las causas externas y la ideación entre los síntomas y signos, por lo que un estudio que filtre por uno de ellos perdería la otra y conviene pedirlas por `IdCausa`, 35 y 37.

= Organización del proyecto

El código está ordenado igual que este informe, con un archivo para cada problema, de modo que quien quiera revisar una decisión sepa dónde buscarla (@arbol).

#figure(
  block(width: 100%, inset: 10pt, stroke: 0.4pt + luma(170), fill: luma(250), align(left, text(7.8pt)[
```
emergency-care/
├── build.py                 construye las bases, de principio a fin
├── Makefile                 comandos y dependencias entre pasos
├── src/
│   ├── config.py            rutas, excepciones y secciones del formulario
│   ├── io.py                codificación y lectura de los CSV
│   ├── establecimientos.py  catálogo y traducción de códigos
│   ├── causas.py            sección y código CIE-11 de cada causa
│   └── bases.py             copias, uniones y separación en bdc y bdo
├── scripts/
│   ├── validar.py           compara las bases con los CSV
│   ├── alertas.py           lista los casos por revisar
│   └── resumen.py           calcula las cifras de este informe
├── tests/                   casos pequeños de cada regla
├── deis-cie11/              submódulo: código CIE-11 de cada causa
├── resultados/              resumen de cifras y huellas de los archivos
├── docs/                    este informe
└── data/                    fuera del repositorio
    ├── raw/                 CSV del DEIS
    ├── reference/           catálogo de establecimientos y comunas
    ├── parquet/             los mismos CSV, en Parquet
    └── final/               las cinco salidas
```
  ])),
  kind: image,
  caption: [Estructura del proyecto.],
) <arbol>

Si bien la mayor parte del proceso es automática, hay decisiones que dependen de un criterio y que otra persona podría tomar de otra forma, como los tres códigos asignados a mano o la sección de cada línea del formulario. Para que se puedan revisar y corregir sin saber programar, están escritas como listas en `config.py`, separadas del código que las aplica. El resto de `src/` corresponde a los pasos de la sección 3, que se ejecutan en orden desde `build.py`.

Una comprobación hecha con el mismo código que construye la base podría repetir sus errores. Por eso `validar.py` está aparte, en `scripts/`, y los conteos se hacen ahí desde cero a partir de los CSV. Como esa revisión necesita la base ya construida, los `tests/` la complementan con unas pocas filas inventadas que permiten probar cada regla en un segundo, por ejemplo que el COVID-19 hospitalizado no quede en la base clínica.

La carpeta `data/` no se publica, porque son varios gigabytes que el DEIS ya distribuye y a partir de los cuales se puede generar todo lo demás con `make todo`. Para que aun así las cifras se puedan consultar sin construir la base, en `resultados/` hay un resumen liviano, que es también el origen de casi todas las de este documento. Como el DEIS puede volver a publicar un archivo con cambios, ahí están además las huellas SHA-256 de los que se usaron, y con `make origen` se comprueba si los descargados son los mismos. Las versiones de los paquetes están fijadas en `uv.lock`.

Es posible que en los archivos de los próximos años aparezcan establecimientos que no estén en el catálogo o causas nuevas en el formulario. Dejar esas celdas vacías permitiría terminar la construcción, pero el vacío podría pasar inadvertido, por lo que en esos casos el proceso se interrumpe con un mensaje que indica qué código falta. Agregar 2026 consiste entonces en copiar su archivo y resolver los casos que aparezcan.

= Validación

Como los datos pasan por varias transformaciones, hay que comprobar que los conteos de la base sigan siendo los del DEIS. Para ello se suman los CSV por año, causa y grupo de edad, descontadas las copias, y se comparan con `fdb`, con la que coinciden en todas las combinaciones. El número de filas también cuadra, ya que la diferencia con el origen corresponde exactamente a las copias y las filas unidas (@integridad).

#figure(
  tabla(
    (auto, 1fr, 1fr, 1fr, 1fr, 1fr), (left, right, right, right, right, right),
    ([Año], [Filas en CSV], [Copias], [Unidas], [Filas en la base], [Establecimientos]),
    k.por_año.map(f => {
      let b = anual(f.año).registros
      (str(f.año), miles(f.filas), miles(f.copias), miles(f.filas - f.copias - b), miles(b), str(anual(f.año).establecimientos))
    }),
    total: ([Total], miles(filas), miles(copias), miles(unidas), miles(r.registros), str(r.establecimientos)),
  ),
  caption: [Filas y establecimientos por año. El total de establecimientos cuenta los distintos del período.],
) <integridad>

El propio formulario permite una segunda comprobación. Si la separación entre causas y subtotales es correcta, la suma de `bdc` debe ser igual al total de atenciones que cada establecimiento informó en la línea 1, y así ocurre en seis de los siete años. La excepción es 2020, en que las causas superan al total en #miles(r.atenciones - r.total_formulario) atenciones, un #pct(r.atenciones - r.total_formulario, anual(2020).total_formulario, d: 2), todas entre el #fecha(dif.atenciones.desde) y el #fecha(dif.atenciones.hasta). En #miles(dif.atenciones.iguales_a_covid) de los #miles(dif.atenciones.dias) días con diferencia, esta equivale justo a las atenciones por COVID-19 de ese día, por lo que es probable que la categoría se haya agregado al detalle antes que al total. Como no cuento con un documento del DEIS que lo confirme, los valores se mantienen como fueron publicados.

En las hospitalizaciones, la suma por causa también es igual al total de la línea 25, salvo en #dif.hospitalizaciones.dias días de #dif.hospitalizaciones.años.map(str).join(", ") que difieren en #dif.hospitalizaciones.casos casos. La línea 8, "Las demás causas", es por lo tanto el resto que no está en otra línea.

Se revisa además que no haya celdas vacías en `fdb`, que exista una sola fila por establecimiento, fecha y causa, y que cada código de establecimiento, comuna, región y servicio de salud tenga un único nombre, y que las etiquetas de cada causa sean las de `deis-cie11`, condiciones que se cumplen en toda la base. Aun así, estas pruebas cubren la construcción y no la calidad del registro original, de modo que si un servicio informó mal un día, el error se mantiene.

= Cobertura en el tiempo

Los establecimientos con registros, es decir, los que tienen al menos una fila en el período, no son los mismos todos los años, y hay que tenerlo en cuenta antes de comparar volúmenes. Contados por su código, pasan de #anual(2019).establecimientos en 2019 a #anual(2025).establecimientos en 2025, y el cambio varía según el tipo (@tipos). El principal es la aparición de los SUR, que no existen como categoría en 2019 y son #tipo(2020, "SUR") en 2020, aunque no todos son servicios nuevos, porque #r.alertas.codigos_2019.pares_hacia_sur de ellos tienen un posible antecesor en 2019 informado con otro código y otro tipo. Los SAR suben de #tipo(2019, "SAR") a #tipo(2025, "SAR"), mientras que los CEAR, de atención respiratoria, aparecen en 2020 y se reducen a #tipo(2025, "CEAR") en 2025.

#figure(
  tabla(
    (1fr, ..(auto,) * 7), (left, ..(right,) * 7),
    ([Tipo informado], ..r.por_año.map(f => str(f.año))),
    (("HOSPITAL", "Hospital"), ("SAPU", "SAPU"), ("SAR", "SAR"), ("SUR", "SUR"), ("CEAR", "CEAR")).map(((t, n)) => (
      n, ..r.por_año.map(f => { let c = tipo(f.año, t); if c == 0 { [–] } else { str(c) } }),
    )),
    total: ([Total], ..r.por_año.map(f => str(f.establecimientos))),
  ),
  caption: [Establecimientos con registros, por tipo y año.],
) <tipos>

En el detalle por mes (@meses) se ve que los establecimientos aumentan sobre todo durante 2020 y se estabilizan desde 2021 en torno a 620, mientras que las atenciones evolucionan de otra forma. En abril de 2020 bajan a #miles(mes("2020-04").atenciones), menos de la mitad de las #miles(mes("2020-01").atenciones) de enero, a pesar de que ese mes hay más establecimientos con registros, por lo que la baja no se explica por la ausencia de algunos. El panel inferior separa los días sin registro de los días en cero, que tienen orígenes distintos. Los primeros llegan al #dec(mes("2020-05").pct_sin_registro) % en mayo de 2020, sobre todo por establecimientos que recién empezaban a informar, y después vuelven a su nivel habitual, en torno al 2 %. Los segundos, en cambio, aumentan durante ese año y se mantienen desde entonces cerca del 3,5 %, lo que se debe a la incorporación de los SUR (@ceros).

#let posicion(m) = r.por_mes.position(f => f.mes == m)
#let panel(series, maximo, pasos, formato, alto, titulo, notas: (), eje: false) = {
  let ancho = 14.2
  let n = r.por_mes.len()
  let x(i) = ancho * i / n
  let y(v) = alto * v / maximo
  block(below: 9pt, above: 0pt, width: 100%, {
    align(left, text(8.5pt, weight: "bold", titulo))
    v(-5pt)
    cetz.canvas({
      import cetz.draw: *
      rect((x(posicion("2020-03")), 0), (x(posicion("2020-06")), alto), fill: luma(238), stroke: none)
      for p in pasos {
        line((0, y(p)), (ancho, y(p)), stroke: 0.4pt + luma(if p == 0 { 120 } else { 220 }))
        content((-0.15, y(p)), anchor: "east", box(width: 0.7cm, align(right, text(7.5pt, fill: luma(80), formato(p)))))
      }
      for a in range(1, 7) { line((x(12 * a), 0), (x(12 * a), alto), stroke: 0.4pt + luma(205)) }
      for (campo, trazo) in series {
        line(..r.por_mes.enumerate().map(((i, m)) => (x(i + 0.5), y(m.at(campo)))), stroke: trazo)
      }
      for (m, campo, dx, dy, ancla, color, texto) in notas {
        let punto = (x(posicion(m) + 0.5), y(r.por_mes.at(posicion(m)).at(campo)))
        if color != none { circle(punto, radius: 0.065, fill: color, stroke: 0.8pt + white) }
        content((punto.at(0) + dx, punto.at(1) + dy), anchor: ancla, text(7.5pt, fill: luma(50), texto))
      }
      if eje { for a in range(7) { content((x(12 * a + 6), -0.3), text(8pt, fill: luma(80), str(2019 + a))) } }
    })
  })
}
#let millones(m) = [#dec(mes(m).atenciones / 1e6, d: 2)]
#figure(
  {
    panel(
      (("atenciones", 1.4pt + oscuro),), 2000000, (0, 500000, 1000000, 1500000, 2000000), p => dec(p / 1e6), 2.7,
      [Atenciones por mes, en millones],
      notas: (
        ("2020-01", "atenciones", 0.1, 0.12, "south-west", oscuro, [enero: #millones("2020-01")]),
        ("2020-04", "atenciones", -0.12, -0.1, "north-east", oscuro, [abril: #millones("2020-04")]),
      ),
    )
    panel(
      (("codigos", 1.2pt + oscuro),), 800, (0, 200, 400, 600, 800), p => str(p), 1.7,
      [Establecimientos con registros],
      notas: (
        ("2020-01", "codigos", -0.05, 0.1, "south", oscuro, [#mes("2020-01").codigos]),
        ("2020-04", "codigos", 0.1, -0.1, "north-west", oscuro, [#mes("2020-04").codigos]),
        ("2025-12", "codigos", 0, 0.1, "south-east", oscuro, [#mes("2025-12").codigos]),
      ),
    )
    panel(
      (("pct_sin_registro", (paint: luma(150), thickness: 1.2pt)), ("pct_en_cero", 1.2pt + oscuro)),
      8, (0, 4, 8), p => str(p), 1.9,
      [Días en cero y días sin registro, en % de los días esperados],
      notas: (
        ("2022-03", "pct_en_cero", 0, 0.14, "south", none, [en cero]),
        ("2022-07", "pct_sin_registro", 0, -0.08, "north", none, [sin registro]),
        ("2020-05", "pct_sin_registro", 0.12, 0, "west", luma(150), [mayo: #dec(mes("2020-05").pct_sin_registro)]),
      ),
      eje: true,
    )
  },
  kind: image,
  caption: [Volumen y cobertura por mes, 2019–2025. La franja gris va de marzo a mayo de 2020.],
) <meses>

= Limitaciones

== Cambios de código entre 2019 y 2020

Parte del aumento de #anual(2019).establecimientos a #anual(2020).establecimientos establecimientos entre 2019 y 2020 podría no corresponder a servicios nuevos. Hay #r.alertas.codigos_2019.codigos códigos que dejan de informar en diciembre de 2019, mientras que en enero de 2020 empieza a hacerlo otro de la misma comuna con un nombre igual o parecido. Son #r.alertas.codigos_2019.cambios.map(f => f.pares).sum() pares, porque uno de los códigos tiene dos posibles sucesores, y en #r.alertas.codigos_2019.volumen_similar de ellos las atenciones diarias de enero y febrero varían 25 % o menos de un año al otro. En la @cambios están agrupados por tipo, con las atenciones diarias de esos meses en un ejemplo de cada uno.

#figure(
  tabla(
    (auto, auto, auto, 1fr, auto, auto), (left, left, right, left, right, right),
    ([Código de 2019], [Código de 2020], [Pares], [Ejemplo], [2019], [2020]),
    r.alertas.codigos_2019.cambios.map(f => (
      f.antes, f.despues, str(f.pares), [#f.nombre_posterior (#f.comuna)], str(f.diario_2019), str(f.diario_2020),
    )),
    total: ([Total], [], str(r.alertas.codigos_2019.cambios.map(f => f.pares).sum()), [], [], []),
  ),
  caption: [Posibles cambios de código, con atenciones diarias del ejemplo en enero y febrero.],
) <cambios>

De esos códigos, #r.alertas.codigos_2019.codigo_de_cesfam son de un CESFAM según el catálogo, a pesar de que #r.alertas.codigos_2019.informados_como_sapu figuran con el tipo SAPU en los archivos de 2019. Lo más probable es que el servicio de urgencia informara con el código del consultorio donde funciona y que en 2020 recibiera uno propio, sin dejar de ser el mismo servicio.

Aunque unirlos daría series más largas, la relación se deduce del nombre, la comuna y las fechas, sin confirmación del DEIS, por lo que se mantienen separados y los pares se pueden obtener con `make alertas` para revisarlos. Los análisis por comuna, región o causa no se ven afectados, porque las atenciones siguen en el mismo lugar con cualquiera de los dos códigos. En cambio, al comparar establecimientos entre 2019 y los años siguientes aparecerían cierres y aperturas que probablemente no existieron.

== Días idénticos y valores extremos <identicos>

Hay #r.alertas.dias_identicos.dias casos en que dos códigos distintos informan el mismo día exactamente los mismos números, en todas las causas y edades, con al menos 20 atenciones. Si bien es difícil que sea casualidad, no hay cómo saber a cuál de los dos pertenecen. Otros #r.alertas.valores_extremos.dias días tienen más de 200 atenciones y superan seis veces la mediana anual del establecimiento, como el #fecha(extremo.fecha) de #extremo.fecha.slice(0, 4) en el #extremo.nombre, que registra unas #extremo.mediana atenciones diarias y ese día figura con #miles(extremo.atenciones).

Los umbrales responden a un criterio práctico, y con otros las listas serían algo distintas. Las coincidencias suman el #pct(r.alertas.dias_identicos.atenciones, r.atenciones, d: 2) de las atenciones, muy poco para alterar una cifra regional, aunque suficiente para deformar la serie de un servicio pequeño. Como cualquier valor de reemplazo sería inventado, los datos se conservan tal como se publicaron y los casos se pueden listar con `make alertas`, para excluirlos o revisarlos según el estudio.

== Días en cero y días sin registro <ceros>

Entre el primer y el último registro anual de cada establecimiento falta el #pct(r.dias_faltantes, r.dias + r.dias_faltantes) de los días, y otro #pct(r.dias_en_cero, r.dias) de los días informados tiene cero atenciones. Un cero puede corresponder a un día sin consultas o a uno que no se cargó, y aunque no hay otro dato con qué saberlo, el tipo de establecimiento orienta. El #pct(ceros("SUR"), r.dias_en_cero, d: 0) de los días en cero es de los SUR, que atienden a pocas personas y donde un día sin consultas es verosímil, mientras que en los hospitales son apenas el #pct(ceros("HOSPITAL"), r.por_tipo.filter(f => f.tipo == "HOSPITAL").map(f => f.dias).sum()) de sus días y conviene revisarlos. Distinto es el caso de los pacientes en espera de cama, líneas 27 y 28, que vienen en cero durante los siete años y no tienen información utilizable.

== Detalle diagnóstico

En el formulario solo se detallan algunos grupos de causas y las demás se suman en "Total demás causas", línea que reúne el #pct(causa(21).atenciones, r.atenciones) de las atenciones. Incluso en las causas detalladas hay que considerar que no todas se registran en las mismas condiciones, ya que una neumonía en un servicio rural y otra en un hospital de alta complejidad pueden responder a criterios distintos. Tampoco hay información sobre el desenlace de cada atención.

== Ubicación y cobertura territorial

La comuna corresponde a donde está el servicio y no a donde vive la persona, por lo que en una comuna con hospital una tasa por habitante incluiría a quienes llegan desde las vecinas. La ubicación es, además, la del catálogo de 2025 para todos los años. Con ello se evitan cambios de comuna a mitad de la serie, a costa de que un establecimiento como el Hospital Félix Bulnes figure en Cerro Navia en todo el período, aunque en los archivos esté en Quinta Normal. Faltan las coordenadas de #r.sin_coordenadas códigos, todos de establecimientos cerrados.

La base cubre #(comunas - sin-datos) de las #comunas comunas. Las otras #sin-datos no tienen un establecimiento que informe en estos archivos, aunque sus habitantes pueden estar atendiéndose en otra parte, por lo que la falta de registros no equivale a falta de consultas. Se concentran en La Araucanía, Magallanes y Aysén (@sin-registro).

#figure(
  tabla(
    (auto, auto, 1fr), (left, right, left),
    ([Región], [Con registro], [Comunas sin registro]),
    r.comunas_sin_datos.map(f => {
      let g = r.por_region.find(x => x.region == f.region)
      (f.region, [#g.comunas_con_datos de #g.comunas], f.comuna.join(", "))
    }),
  ),
  caption: [Regiones con comunas sin registro. En las demás regiones están todas.],
) <sin-registro>

= Conclusiones

Con los siete archivos en una sola estructura es posible seguir las urgencias por día, comuna, causa y edad entre 2019 y 2025, incluidos los años que no tenían geografía. Los conteos son los que publicó el DEIS, sin las #miles(copias) filas repetidas.

Dos decisiones influyen especialmente en el uso de la base. Al ubicar todos los años con un mismo catálogo, ninguna diferencia territorial se debe a un cambio de fuente, y al dividir el formulario en dos, la base clínica se puede sumar sin contar dos veces una misma atención.

Quedan pendientes dos tareas que requieren a otras personas. Si el DEIS confirmara los cambios de código entre 2019 y 2020, se podrían seguir esos servicios durante los siete años, y con la revisión de un clínico los códigos CIE-11 serían más confiables, en especial los de causas que agrupan varios diagnósticos. Hasta entonces, conviene iniciar en 2020 el análisis por establecimiento e identificar las causas por `IdCausa`.

#heading(outlined: false, numbering: none)[Referencias]
#set par(hanging-indent: 1.5em, justify: false, leading: 0.65em, spacing: 0.9em)
#set text(9.5pt)

- Departamento de Estadísticas e Información de Salud (DEIS). (s.f.). _Atenciones de urgencia: datos abiertos_ y _Diccionario de atenciones de urgencia_. Ministerio de Salud de Chile. #link("https://deis.minsal.cl/#datosabiertos")

- Departamento de Estadísticas e Información de Salud (DEIS). (2025). _Base de Establecimientos 2025_. Ministerio de Salud de Chile. #link("https://deis.minsal.cl/sistemas/")

- Observatorio Logístico. (s.f.). _Maestro de comunas, provincias y regiones con su respectivo código_. #link("https://www.observatoriologistico.cl/datos/maestro-de-comunas-provincias-y-regiones-con-su-respectivo-codigo")

- Organización Mundial de la Salud. (2026). _CIE-11 para estadísticas de mortalidad y morbilidad_ y tablas de equivalencia con la CIE-10, versión 2026-01. #link("https://icd.who.int/browse/2026-01/mms")

- Plaza, A. (2026a). _emergency-care_ [Software]. GitHub. #link("https://github.com/xspark21/emergency-care")

- Plaza, A. (2026b). _deis-cie11_ [Software]. GitHub. #link("https://github.com/xspark21/deis-cie11")

#pagebreak()
#heading(outlined: true, numbering: none)[Anexo: líneas del formulario y códigos CIE-11]
#set par(hanging-indent: 0pt, spacing: 1.1em)
#show table: set text(8pt)
#set table(inset: (x: 4pt, y: 2.6pt))

La glosa es la que publica el DEIS, con su rango CIE-10 cuando lo trae. La descripción CIE-11 se muestra en inglés, como está en el archivo de la OMS. Las líneas con un guion son totales o datos de gestión. Entre las hospitalizaciones solo las de COVID-19, 32 y 33, tienen un código, ya que las demás se publican como subtotales de cada grupo.

#tabla(
  (auto, 1.25fr, auto, auto, 1fr), (right, left, left, left, left),
  ([Id], [Glosa del DEIS], [Desde], [CIE-11], [Descripción del código]),
  r.formulario.map(f => {
    let sin-codigo = f.es_total or f.CausaCIE11 == "OP00"
    (
      str(f.IdCausa), f.glosa_deis, str(f.desde),
      if sin-codigo { [–] } else { f.CausaCIE11 },
      if sin-codigo { [–] } else { f.DescripcionCIE11 },
    )
  }),
)
