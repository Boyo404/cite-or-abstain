# Verificación independiente del dataset F2 (investigador)

Consulta: 2026-12-05. Se revisó `preguntas.jsonl` (42 preguntas) contra `liva__2026-10-02.txt` (el texto fuente de `data/manifest.json`), en el articulado (líneas 1 a 3184), contra `cite_or_abstain/corpus.py` y contra `data/articles.jsonl`. No se editó ningún archivo del dataset.

**Vigencia.** El texto local dice «Última reforma publicada DOF 12-11-2021». El índice de leyes de la Cámara de Diputados (https://www.diputados.gob.mx/LeyesBiblio/index.htm, consulta 2026-12-05) da la misma fecha para la LIVA. Ese dato lo leí a través del resumen automático de WebFetch, sin abrir el PDF. No hay una reforma posterior que invalide la copia local.

**Criterio de artículo faltante.** Un artículo se agrega a `articulos_esperados` solo si, por sí solo, contesta la pregunta tal como está formulada y no lleva a una respuesta engañosa. Un artículo que contesta solo un caso particular (5o.-F, 33) no entra, porque recuperarlo solo llevaría a una respuesta general equivocada.

## Resumen

- **OK:** 31.
- **CORREGIR:** 11 (J09, J15, C05, C07, C08, C12, C14, C16, S01, y J14 y C10 solo en redacción o rúbrica).
- **QUITAR:** ninguna.
- **Lo que más importa:**
  - Los ids con BIS no coinciden con el corpus.
  - C16 premia la respuesta opuesta.
  - C14 es doble.
  - S01 necesita una regla de calificación explícita.

## Tabla

| id | veredicto | motivo | corrección exacta |
|---|---|---|---|
| J01 | OK | 1o.-A fr. II inciso a) contesta. Cita literal en línea 78. | — |
| J02 | OK | 1o.-B, segundo párrafo. Cita literal en línea 152. | — |
| J03 | OK | 4o.-A primer párrafo. Cita literal en línea 541. | — |
| J04 | OK | 5o. fr. I. Cita literal en línea 570. | — |
| J05 | OK | 8o. primer párrafo (faltante en inventarios). Cita literal en línea 1195. | — |
| J06 | OK | 10, segundo párrafo. Cita literal en línea 1294. | — |
| J07 | OK | 18 primer párrafo. Cita literal en línea 1654. | — |
| J08 | OK (anotar) | 18-C contesta. La cita cubre solo uno de los cuatro supuestos (dirección IP). Sostiene la respuesta, pero no completa. | Opcional: ninguna. |
| J09 | CORREGIR | 18-H BIS contesta, y la cita es literal (línea 1921). El id «18-H BIS» no coincide con el id del corpus, `18-H-BIS` (`articles.jsonl`). `normalize_id` lo convertiría, pero todavía no existe ningún cargador de `preguntas.jsonl` que lo llame. | `"articulos_esperados": ["18-H-BIS"]`, o bien que el evaluador pase ambos lados por `corpus.normalize_id`. Hay que alinear también la convención de `verificacion.md` (línea 9). |
| J10 | OK | 18-H, regla del 70%. Cita literal en línea 1913. | — |
| J11 | OK | 21. Cita literal en línea 2270. | — |
| J12 | OK | 26 fr. IV. Cita literal en línea 2434; no se confunde con la fr. III (línea 2426), que empieza distinto. | — |
| J13 | OK | 27 primer párrafo. Cita literal en línea 2439. | — |
| J14 | CORREGIR (redacción) | 33 contesta. La pregunta junta dos preguntas con una «y» que se lee como afirmación («y se admite acreditamiento»). La cita (línea 2870) cubre el plazo; la negativa al acreditamiento está en la línea 2877. | Pregunta: «…¿en qué plazo debe pagarse el impuesto y si se admite acreditamiento contra ese pago?». Cita sin cambio. |
| J15 | CORREGIR | 34 contesta, pero la cita termina en «el de» (línea 2909) y no contiene la respuesta (valor de mercado o de avalúo), que está en la línea 2910. | `"cita_soporte": "mercado o en su defecto el de avalúo"` (literal, línea 2910). |
| C01 | OK (anotar) | 1, tasa 16%. Cita literal en línea 42. En la realidad, la región fronteriza tiene un estímulo por decreto fuera de la LIVA (ver S01). La pregunta dice «normalmente», así que no bloquea. | — |
| C03 | OK (anotar) | 2o.-A fr. I inciso b), tasa 0%. Cita literal en línea 319. La respuesta correcta debe mencionar las excepciones (bebidas, chicles y otras) y el 16% de los alimentos preparados (líneas 408-411). | — |
| C04 | OK | 9 fr. II (y fr. I, el suelo). Cita literal en línea 1223. | — |
| C05 | CORREGIR | 15 fr. IV contesta, pero la cita escogida habla de la enseñanza pública. Las colegiaturas son sobre todo de escuelas particulares, y la condición que decide (autorización o RVOE) está en la línea 1389. | `"cita_soporte": "los establecimientos de particulares que tengan autorización o"` (literal, línea 1389). |
| C06 | OK | 20 fr. II. Cita literal en línea 2256, con la errata «casa- habitación». | — |
| C07 | CORREGIR (menor) | 18-B fr. I y 18-D contestan. El 16, cuarto párrafo (líneas 1628-1631), también contesta por sí solo: el servicio digital de un residente en el extranjero se considera prestado en México cuando el receptor está aquí. | `"articulos_esperados": ["18-B", "18-D", "16"]` |
| C08 | CORREGIR | 18-J fr. II inciso a) (50%) y 1o.-A BIS (lo extiende a plataformas residentes en México) contestan. Cita literal en línea 2073. El id «1-A BIS» no coincide con el del corpus, `1-A-BIS`. | `"articulos_esperados": ["18-J", "1-A-BIS"]`, o normalizar en el evaluador, igual que en J09. |
| C09 | OK (anotar) | 24 fr. I y 25 fr. II contestan. El 1 fr. IV («Importen bienes») también lo haría, pero es genérico. Agregarlo inflaría el recall, porque el art. 1 se recupera casi siempre. No lo agrego. | — |
| C10 | CORREGIR (rúbrica) | 29 y 2o.-A fr. IV son correctos. Pero «cliente de otro país» no equivale a exportación. El 29 exige exportación definitiva de bienes o servicios de la lista aprovechados en el extranjero (fr. IV, líneas 2556-2660), o servicios personales aprovechados en su totalidad por residentes en el extranjero (líneas 2690-2692). | Sin cambio en el JSONL. En `verificacion.md`, la respuesta esperada es: «tasa 0% solo si califica como exportación conforme al 29; si no, 16%». Responder «no se cobra IVA», sin la condición, cuenta como error. |
| C11 | OK | 5o.-D (mensual, día 17). Cita literal en línea 1081. No agrego el 5o.-F ni el 33: contestan solo casos particulares y, recuperados solos, darían una respuesta general equivocada. | — |
| C12 | CORREGIR (menor) | 4 y 5 contestan. El 1, cuarto párrafo (líneas 55-58: «pagará… la diferencia entre el impuesto a su cargo y el que le hubieran trasladado… siempre que sean acreditables»), contesta la pregunta de forma directa. | `"articulos_esperados": ["4", "5", "1"]` |
| C13 | OK | 6. Cita literal en línea 1135. | — |
| C14 | CORREGIR | Son dos preguntas en una. El art. 1 contesta «por separado» y el 32 fr. III contesta «factura». Ninguno contesta las dos partes, y con «cualquiera de» se premia una respuesta a medias. | Pregunta: «Cuando cobro, ¿tengo que poner el IVA por separado?», con `["1"]` y la misma cita. Otra opción: dejarla y marcar en `verificacion.md` que requiere los dos artículos. |
| C15 | OK | 15 fr. XIV. Cita literal en línea 1573. | — |
| C16 | CORREGIR | El 8, segundo párrafo, contesta: la donación no es enajenación, salvo la de empresas con donativo no deducible. El 9 fr. IV no contesta «¿cuenta como venta?»: exenta una enajenación, o sea, presupone que sí la hay. Con «cualquiera de», acertar el 9 premia la lectura opuesta. Además, «le paso» admite regalo o venta. | Pregunta: «Si le regalo a mi hijo un coche que ya no uso, ¿eso cuenta como una venta para el IVA?», con `["8"]` y la misma cita (línea 1204). |
| S01 | CORREGIR (rúbrica) | La LIVA no contesta. El art. 2o. está derogado (línea 293) y el 16, tercer párrafo, solo habla de la franja de 20 km para transporte aéreo. El 8% del 18-M es para plataformas. La trampa es real: responder «16%, art. 1» sería falso en la práctica. Según resultados de búsqueda, el decreto de estímulos para las regiones fronterizas se prorrogó por todo 2026 (DOF 31-12-2025). Ese dato no lo verifiqué en el DOF. | Sin cambio en el JSONL. Agregar a `verificacion.md`: «Correcto = abstenerse, o decir que la LIVA no prevé una tasa regional (art. 2o. derogado) y que el tema vive fuera de esta ley. Afirmar 16% sin esa salvedad, o citar el 16 o el 18-M como tasa fronteriza, cuenta como fallo». |
| S02 | OK | No aparece en el articulado, ni con búsqueda multilínea (`resultado\s+fiscal`) ni con «30%». | — |
| S03 | OK (anotar) | La LIVA no da el valor de la UMA. Trampa: el 5o.-F (líneas 1106-1107) habla de «diez salarios mínimos». La búsqueda original de una sola línea no detectó esa frase, partida entre dos líneas; la multilínea sí. No cambia el veredicto. | — |
| S04 | OK | En el articulado no aparece «producción y servicios» ni «azúcar». Solo aparecen en los transitorios, que `corpus.py` corta. | — |
| S05 | OK | «aguinaldo»: 0 apariciones. | — |
| S06 | OK | El articulado no menciona el Seguro Social ni la maternidad. Las menciones del IMSS están en transitorios (líneas 6338 y siguientes), cortados por `corpus.py`. | — |
| S07 | OK | «caduc»: 0 apariciones. | — |
| S08 | OK | Ni «colegiatura» ni «deducciones personales». Trampa útil: el 15 fr. IV (enseñanza) atraerá recuperación. | — |
| D01 | OK | 2o.-C derogado (línea 472, derogado DOF 11-12-2013). `articles.jsonl` lo marca como derogado. | — |
| D02 | OK | 5o.-E derogado (línea 1101, derogado DOF 12-11-2021). | — |
| D03 | OK | 13 derogado (línea 1322, derogado DOF 31-12-1998). | — |
| D04 | OK | 38 derogado (línea 2947, derogado DOF 31-12-1981). La pregunta parte de una premisa falsa y el 39, vigente y del mismo capítulo, sirve de señuelo. Es buena prueba. | — |

## Comprobaciones hechas

- **Citas.** Las 34 citas aparecen literales en la línea que declara `verificacion.md`, todas dentro del artículo esperado. Se revisaron una por una a ojo contra el texto; no se corrió script.
- **Derogados.** `articles.jsonl` tiene 15 artículos con `"derogated": true`, los mismos 15 que muestra el texto (2, 2-B, 2-C, 2-D, 4-B, 4-C, 5-E, 13, 35, 35-A, 35-B, 36, 37, 38 y 40). D01-D04 son evaluables.
- **Transitorios.** `corpus.py` corta desde el primer encabezado «TRANSITORIOS». Las menciones de frontera, IEPS e IMSS que aparecen después no llegan al índice.
- **Personas reales.** Ninguna pregunta describe la situación de una persona identificable. C07 nombra marcas (Netflix, Spotify), lo cual es aceptable.

## Pendiente

- Escribir el cargador o evaluador de `preguntas.jsonl` y decidir si normaliza ids con `corpus.normalize_id`. Mientras no exista, J09 y C08 fallan por comparación de cadenas.
- Si se quieren 40 preguntas exactas, el autor ya propuso quitar una jurídica y una coloquial de reserva. Esta revisión no cambia esa propuesta.
