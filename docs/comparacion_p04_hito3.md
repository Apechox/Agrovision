# H3-08 · Comparación del seguimiento en P04

**Actividad A2.4 / A5.3. Responsable Victoria Fernández.** Se comparó el seguimiento de la escena mixta de tomates, cebollas y limones con dos flujos de AgroVision. Los dos procesaron los **3.008 cuadros** del video con los mismos parámetros de Kalman. El cotejo abarca los **62 objetos** de la referencia manual. Se obtuvieron posiciones evaluables para 60 dentro de la banda y se revisaron visualmente los dos tomates que estaban entrando al terminar el video.

## Fuente y configuración

Se usó `SET2-CEBOLLAS-LIMONES-TOMATES.mp4`, de 640 × 360 px y 59,994 fps, del [release v1.0.0](https://github.com/TomasChac/AGROVISION/releases/tag/v1.0.0). La [referencia manual](../Anotaciones/anotacion_manual_6_videos.csv) aporta el ID físico, la clase y los cuadros de primera y última visibilidad de cada objeto. P04 contiene 33 tomates, 14 cebollas y 15 limones.

| Componente | Configuración |
| --- | --- |
| PDI clásica | `ClassicSegmenter` de AgroVision, HSV (0, 70, 50) a (179, 255, 255), con los demás valores por defecto. |
| YOLO | `YoloSegmenter`, pesos `especies_v3_best.pt`, confianza mínima 0,25, tamaño de inferencia 640 y lotes de cuatro cuadros en CPU. |
| Seguimiento en ambos | `KalmanCentroidTracker`, distancia máxima 80 px, tolerancia de 10 cuadros ausentes y margen de ambigüedad 2 px. El tracker recibió un cuadro a la vez en orden. |
| Entorno | Python 3.13.13, OpenCV 5.1.0, SciPy 1.18.1, Ultralytics 8.4.225 y PyTorch 2.15.0 CPU para la inferencia de YOLO. Código base `3fdd8f0`. |

Las salidas se tomaron justo después del tracker, antes de aplicar el confirmador de especie y los filtros del registro. El [resumen de ejecución](evidencia_tracking/h3_08/p04_comparacion_resumen.json) conserva los hashes del video y los pesos, la configuración y los avisos. P04 aportó 91 cuadros al entrenamiento de YOLO v3. La corrida se considera **prueba de desarrollo** según la [documentación de OE4](documentacion_trabajo_oe4.md#65-independencia-de-las-pasadas-de-evaluación-por-video).

## Criterio del cotejo

1. Ubicar cada ID manual en el video original con su intervalo, clase y orden de paso. Se propusieron posiciones a partir de regiones de color y continuidad en los píxeles del original. Se inspeccionó una muestra de cada trayectoria dentro de la cinta y los casos de contacto, salida lateral y corte. En los contactos, se buscaron los centros por separado dentro de la región visible de cada fruto. Los puntos y sus métodos de obtención están en la [referencia espacial](evidencia_tracking/h3_08/p04_posiciones_referencia.csv) y en las muestras visuales [1](evidencia_tracking/h3_08/p04_muestras_referencia_1.jpg) y [2](evidencia_tracking/h3_08/p04_muestras_referencia_2.jpg).
2. Usar los mismos puntos y cuadros en ambos flujos. Cada observación corresponde a **un objeto en un cuadro**. Se usa la posición cuando puede ubicarse dentro de la zona de cotejo (x de 42 a 595 px, y de 100 a 263 px). Los intervalos con posición dudosa o que quedan fuera de esa zona conservan el límite manual y se pueden consultar en el video. Los dos ejemplares al corte se revisaron aparte.
3. Cruzar el punto con el contorno emitido. Un **ID individual** corresponde a un contorno con ID que cubre un único punto inequívoco y cumple el criterio geométrico del cotejo. Una **fusión entre frutos** significa que un mismo contorno cubre al menos dos puntos manuales en un cuadro. El estado **contorno extenso** señala una posible unión con otra región. Se marca cuando el área de la caja supera 3.400 px² y 2,45 veces el área de la caja de referencia, y la intersección cubre menos del 48 % de la caja del detector. Cuando ningún contorno cubre el punto, se registra `sin_contorno`. En los cuadros con varios contornos sobre el mismo punto, se registran como superpuestos.
4. Agrupar observaciones consecutivas con el mismo ID y estado. Un cambio consecutivo se cuenta cuando dos cuadros vecinos con ID individual sobre el mismo fruto tienen IDs distintos. Una reasignación tras interrupción se registra cuando el próximo ID individual es distinto dentro del mismo tramo de referencia continua. Los cambios que pasan por un contorno fusionado o extenso se interpretan con los cuadros vecinos. Los avisos de Kalman se informan por separado porque también pueden corresponder a mano, cinta, borde o a un objeto que ya salió.

La [secuencia anotada](evidencia_tracking/h3_08/p04_secuencia_cotejada.csv) registra el flujo, ID manual, intervalo de cuadros, ID o IDs del tracker, estado y posiciones de referencia en los extremos. El [resumen por objeto](evidencia_tracking/h3_08/p04_cotejo_por_objeto.csv) conserva los 62 IDs en cada flujo e indica el alcance de la observación. Se usaron **13.034 posiciones comunes en 2.979 cuadros**. El recuento se basa en centros revisados por muestreo y tramos asistidos por geometría y color. Sus resultados describen la cobertura del cotejo en esta escena. Las capturas permiten comprobar visualmente las incidencias destacadas.

## Resultado comparativo

| Observación | PDI clásica + Kalman | YOLO v3 + Kalman |
| --- | ---: | ---: |
| Cuadros procesados | 3.008 | 3.008 |
| Posiciones de referencia comunes | 13.034 | 13.034 |
| Posiciones con ID individual | 9.761 (74,89 %) | 10.173 (78,05 %) |
| Posiciones en un contorno compartido por dos o más frutos | 2.101 | 546 |
| Posiciones en contorno extenso | 511 | 0 |
| Posiciones sin contorno en el centro de referencia | 618 | 2.071 |
| Posiciones en contornos superpuestos | 0 | 216 |
| Posiciones con máscara recortada por el borde | 39 | 8 |
| Posiciones con contorno válido sin ID | 4 | 20 |
| Cambios entre IDs individuales en cuadros consecutivos | 3 | 1 |
| ID individual distinto tras una interrupción | 12 | 30 |
| IDs emitidos en todo el video | 234 | 122 |

Los estados por posición son excluyentes. Una fusión que cubra dos frutos cuenta dos posiciones. Un contorno extenso es un indicio geométrico. Los IDs emitidos incluyen regiones ajenas a los objetos anotados y reasignaciones, por lo que no se pueden usar como conteo físico.

| Clase manual | Posiciones | ID individual con PDI | ID individual con YOLO |
| --- | ---: | ---: | ---: |
| Tomate | 6.529 | 5.655 (86,61 %) | 6.512 (99,74 %) |
| Cebolla | 3.209 | 2.014 (62,76 %) | 2.375 (74,01 %) |
| Limón | 3.296 | 2.092 (63,47 %) | 1.286 (39,02 %) |

YOLO cubrió individualmente más posiciones de tomates y cebollas, y produjo menos posiciones en contornos compartidos. En los limones cubrió menos posiciones con un contorno e ID individual. También mostró más reasignaciones tras una interrupción entre observaciones individuales. La clase de esta tabla proviene de la revisión física del objeto. El nombre de clase que emite YOLO está en la secuencia y puede diferir, como ocurre con un limón que aparece como `tomate` en el cuadro 1120.

## Incidencias verificadas en la escena

| Cuadros | Referencia física | PDI clásica + Kalman | YOLO v3 + Kalman |
| --- | --- | --- | --- |
| 360, 361 y 373 | T04 avanza por la parte alta de la banda. | En 360 el ID 16 rodea T04. En 361 y 373 el tomate está dentro del contorno 25 junto con una región de la cinta. | El contorno del ID 4 sigue cubriendo T04 en los tres cuadros. El limón L01 cercano permanece visible y no tiene contorno en estos cuadros. |
| 550 | C02 y L04 pasan juntos. | El contorno 40 cubre los dos centros. | El contorno 19, etiquetado `no_reconocido`, cubre los dos centros. |
| 1120 | L06 y L07 viajan en contacto. | Los dos puntos quedan dentro del contorno 85. | El ID 44 cubre L07 y lo etiqueta `tomate`. L06 permanece visible sin contorno sobre su posición. |
| 1549 | T20 llega abajo y luego rueda fuera de la banda. | T20 queda en el contorno 125, unido al borde de la banda. | El contorno del ID 61 separa T20 en ese cuadro. |
| 2223 | C10 y T24 avanzan en contacto con los dos centros distinguibles. | El ID 166 cubre los dos. | El ID 77 cubre T24. C10 sigue visible sin contorno sobre su posición. |
| 3008 | T32 y T33 quedan parcialmente tapados por la mano al corte del video. | Los dos están dentro de una máscara unida a la mano y al borde. El tracker no emite ID para esa máscara. | Se distinguen dos contornos. T32 corresponde al ID 122 y T33 al ID 121. La continuidad después de este cuadro queda indeterminada. |

Evidencia visual del [cambio de contorno de T04](evidencia_tracking/h3_08/p04_comparacion_t04.jpg), los [pares en contacto](evidencia_tracking/h3_08/p04_comparacion_pares.jpg) y la [salida lateral y el corte](evidencia_tracking/h3_08/p04_salida_y_corte.jpg). Los [puntos de los casos seleccionados](evidencia_tracking/h3_08/p04_puntos_y_ids_en_casos.csv) muestran la correspondencia cuadro a cuadro. En el original, los casos asistidos y las dudas de oclusión pueden revisarse usando el CSV de referencia.

En T20 y T30 se registra la salida física por un costado. El resto de su visibilidad fuera de la banda queda fuera del recuento de seguimiento dentro de ella. Para los objetos aún visibles en el cuadro 3008, los resultados cubren únicamente lo observado hasta el corte. La [corrida piloto](cotejo_tracking_hito3.md) queda como antecedente. Usó OpenCV 5.0.0 y su numeración de IDs corresponde a esa ejecución. Para la comparación se volvieron a generar ambas corridas con OpenCV 5.1.0.
