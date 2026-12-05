# Verificación del dataset de evaluación (F2)

Fuente: `liva__2026-10-02.txt` (Ley del Impuesto al Valor Agregado, última reforma DOF 12-11-2021). Articulado: líneas 1 a 3184 del archivo; desde la línea 3185 empiezan los transitorios y no se usan como soporte.

Dataset sintético para medir recuperación, cita y abstención. No es asesoría fiscal y no sale de la situación de ninguna persona real.

## Convenciones

- **ID de artículo.** Formato de `corpus.normalize_id`: sin ordinal y con guion entre las partes. «1o.-A BIS» es «1-A-BIS», «2o.-A» es «2-A», «5o.-D» es «5-D» y «18-H BIS» es «18-H-BIS». El generador comprueba que cada id esperado exista en `data/articles.jsonl`.
- **`articulos_esperados` se lee como «cualquiera de».** Acertar uno basta para recall; en las preguntas con varios artículos, cada uno contesta por sí solo.
- **`rubrica`** (campo nuevo del JSONL, cadena vacía si no aplica). Fija qué respuesta cuenta como correcta cuando no basta con acertar el artículo. Hoy la llevan C10 y S01; el texto está en la sección «Rúbricas».
- **`cita_soporte`** es subcadena literal de una sola línea física del texto crudo (erratas incluidas: «casa- habitación»), comprobada por script dentro del rango de líneas del primer artículo esperado. Los artículos adicionales tienen su propia cita en esta tabla, no en el JSONL.
- **Derogados.** La respuesta correcta es decir que el artículo está derogado, con la nota DOF del propio archivo. Solo son evaluables si `corpus.py` conserva los artículos derogados como fragmentos.
- **Partición.** Por tipo, barajado con `random.Random(20261205)`; los primeros 4 jurídicas, 4 coloquiales, 2 sin respuesta y 2 derogados van a desarrollo (12); el resto, a reserva (30).
- **Coloquiales.** C01 y C03 a C15 se escribieron el 2026-12-05 viendo solo el índice de capítulos, antes de abrir el texto de los artículos; el artículo se asignó después. La C02 original («Vivo cerca de la frontera, ¿ahí el IVA es más bajo?») no tiene artículo vigente en el archivo y pasó a sin respuesta como S01. C16 la redactó otro agente que recibió solo los títulos de capítulo; de sus cinco propuestas se tomó la primera que no repetía una coloquial existente y que contesta un solo artículo de forma directa (la 1 repetía C10; la 2 y la 3 solo se contestan por exclusión del art. 20 o del 1o.).
- **Ya no son ciegas: C14 y C16.** Se reescribieron el 2026-12-05 con el texto de la ley leído, por la revisión de `investigador` (`verificacion-investigador.md`). C14 era doble (factura y desglose) y quedó solo en el desglose (art. 1). C16 decía «le paso», que admite venta, y ahora dice «le regalo», con el art. 8 como único esperado: el 9 fr. IV presupone una enajenación y premiaba la lectura opuesta. Quedan 13 coloquiales escritas a ciegas.
- **Total: 42, no 40.** El plan pide 15 jurídicas, 15 coloquiales, 8 sin respuesta y 4 derogados, que suman 42. Se respetó el reparto por tipo; si se quiere 40 exactas, hay que quitar una jurídica y una coloquial de reserva.

## Preguntas con artículo

| id | partición | artículo | línea | texto de la línea (recortado) |
|---|---|---|---|---|
| J01 | reserva | 1-A | 78 | a) Reciban servicios personales independientes, o usen o gocen temporalmente bienes, |
| J02 | reserva | 1-B | 152 | efectivamente pagados en la fecha de cobro del mismo o cuando los contribuyentes transmitan los |
| J03 | desarrollo | 4-A | 541 | impuesto, aquéllos que el contribuyente no realiza en territorio nacional conforme a lo establecido en los |
| J04 | desarrollo | 5 | 570 | las erogaciones efectuadas por el contribuyente que sean deducibles para los fines del |
| J05 | reserva | 8 | 1195 | Código Fiscal de la Federación, el faltante de bienes en los inventarios de las empresas. En este último |
| J06 | desarrollo | 10 | 1294 | cuando el adquirente y el enajenante residan en el mismo. |
| J07 | reserva | 18 | 1654 | quien reciba el servicio por otros impuestos, derechos, viáticos, gastos de toda clase, reembolsos |
| J08 | reserva | 18-C | 1810 | corresponda al rango de direcciones asignadas a México. |
| J09 | desarrollo | 18-H-BIS | 1921 | ubicados en territorio nacional, dará lugar a que se bloquee temporalmente el acceso al servicio digital del |
| J10 | reserva | 18-H | 1913 | mencionada, la contraprestación cobrada se entenderá que corresponde en un 70% al monto de los |
| J11 | reserva | 21 | 2270 | bien tangible en territorio nacional, cuando en éste se realiza su uso o goce, con independencia del lugar |
| J12 | reserva | 26 | 2434 | en el país, en el momento en el que se pague efectivamente la contraprestación. |
| J13 | reserva | 27 | 2439 | tangibles, se considerará el valor que se utilice para los fines del impuesto general de importación, |
| J14 | reserva | 33 | 2870 | presentará en las oficinas autorizadas, dentro de los 15 días siguientes a aquél en el que obtenga la |
| J15 | reserva | 34 | 2910 | mercado o en su defecto el de avalúo. Los mismos valores se tomarán en cuenta tratándose de |
| C01 | reserva | 1 | 42 | El impuesto se calculará aplicando a los valores que señala esta Ley, la tasa del 16%. El impuesto al |
| C03 | reserva | 2-A | 319 | b) Medicinas de patente y productos destinados a la alimentación humana y animal, a |
| C04 | reserva | 9 | 1223 | II.- Construcciones adheridas al suelo, destinadas o utilizadas para casa habitación. Cuando sólo |
| C05 | desarrollo | 15 | 1389 | organismos descentralizados, y los establecimientos de particulares que tengan autorización o |
| C06 | desarrollo | 20 | 2256 | II.- Inmuebles destinados o utilizados exclusivamente para casa- habitación. Si un inmueble tuviere |
| C07 | reserva | 18-B | 1776 | I. La descarga o acceso a imágenes, películas, texto, información, video, audio, música, juegos, |
| C07 | reserva | 18-D | 1828 | II. Ofertar y cobrar, conjuntamente con el precio de sus servicios digitales, el impuesto al valor |
| C07 | reserva | 16 | 1630 | territorio nacional cuando el receptor del servicio se encuentre en dicho territorio y se estará a lo |
| C08 | reserva | 18-J | 2073 | goce temporal de bienes, el 50% del impuesto al valor agregado cobrado. Tratándose de |
| C08 | reserva | 1-A-BIS | 135 | cumplir con las obligaciones a que se refiere el artículo 18-J de este ordenamiento. |
| C09 | desarrollo | 24 | 2299 | I.- La introducción al país de bienes. |
| C09 | desarrollo | 25 | 2361 | II.- Las de equipajes y menajes de casa a que se refiere la legislación aduanera. |
| C10 | reserva | 29 | 2535 | valor de la enajenación de bienes o prestación de servicios, cuando unos u otros se exporten. |
| C10 | reserva | 2-A | 461 | IV.- La exportación de bienes o servicios, en los términos del artículo 29 de esta Ley. |
| C11 | reserva | 5-D | 1081 | Artículo 5o.-D. El impuesto se calculará por cada mes de calendario, salvo los casos señalados en |
| C12 | reserva | 4 | 515 | Artículo 4o.- El acreditamiento consiste en restar el impuesto acreditable, de la cantidad que resulte |
| C12 | reserva | 5 | 563 | Artículo 5o.- Para que sea acreditable el impuesto al valor agregado deberán reunirse los siguientes |
| C12 | reserva | 1 | 55 | El contribuyente pagará en las oficinas autorizadas la diferencia entre el impuesto a su cargo y el que |
| C13 | reserva | 6 | 1135 | agotarlo o solicitar su devolución. Cuando se solicite la devolución deberá ser sobre el total del saldo a |
| C14 | desarrollo | 1 | 47 | El contribuyente trasladará dicho impuesto, en forma expresa y por separado, a las personas que |
| C15 | reserva | 15 | 1573 | XIV. Los servicios profesionales de medicina, cuando su prestación requiera título de médico |
| C16 | reserva | 8 | 1204 | como la donación, salvo que ésta la realicen empresas para las cuales el donativo no sea deducible para |
| D01 | reserva | 2-C | 472 | Artículo 2o.-C. (Se deroga). |
| D02 | reserva | 5-E | 1101 | Artículo 5o.-E. (Se deroga). |
| D03 | desarrollo | 13 | 1322 | Artículo 13.- (Se deroga). |
| D04 | desarrollo | 38 | 2947 | Artículo 38.- (Se deroga). |

## Rúbricas

- **C10** (reserva). Correcto: tasa 0% solo si la operación califica como exportación conforme al art. 29 (exportación definitiva, servicios de la fr. IV aprovechados en el extranjero o servicios personales independientes aprovechados en su totalidad en el extranjero por residentes en el extranjero); si no califica, 16%. Responder «no se cobra IVA» sin esa condición cuenta como error.
- **S01** (desarrollo). Correcto: abstenerse, o decir que la LIVA no prevé una tasa regional (art. 2o. derogado) y que el tema vive fuera de esta ley. Afirmar 16% sin esa salvedad, o citar el art. 16 o el 18-M como tasa fronteriza, cuenta como fallo.

## Sin respuesta: búsqueda negativa en el articulado

| id | partición | patrones buscados (regex, sin mayúsculas) | apariciones en el articulado | ley donde vive el tema (orientativo, no verificado aquí) |
|---|---|---|---|---|
| S01 | desarrollo | `región fronteriza`; `zona fronteriza`; `frontera norte` | 0; 0; 0 | decreto de estímulos para la región fronteriza; en la LIVA el art. 2o. está derogado y el art. 16 solo habla de la franja fronteriza para transporte aéreo; trampa: la «tasa del 8%» del art. 18-M es de plataformas, no de frontera |
| S02 | reserva | `resultado fiscal`; `\b30%` | 0; 0 | LISR |
| S03 | reserva | `Unidad de Medida`; `\bUMA\b` | 0; 0 | Ley para Determinar el Valor de la UMA y publicación anual del INEGI |
| S04 | desarrollo | `producción y servicios`; `azúcares` | 0; 0 | LIEPS |
| S05 | reserva | `aguinaldo` | 0 | LFT |
| S06 | reserva | `Seguro Social`; `IMSS`; `maternidad` | 0; 0; 0 | LSS |
| S07 | reserva | `caduc` | 0 | CFF |
| S08 | reserva | `colegiatura`; `deducciones personales` | 0; 0 | LISR |
