# Cotejo de seguimiento por ejemplar en P02 y P03

Se cotejaron los 20 tomates de [las anotaciones de Victoria Fernández](../../../../Anotaciones/anotacion_manual_6_videos.csv) con los IDs de AgroVision. La [tabla principal](cotejo_p02_p03_por_ejemplar.csv) contiene una fila por tomate y pasada, con los IDs individuales de ambos flujos, su estado, los cambios y la observación del video original. La clave es `pasada` e `id_manual`.

## Fuente y método

- P02 corresponde a `SET1-SOLO-TOMATES-2.mp4` (372 cuadros) y P03 a `SET1-SOLO-TOMATES.mp4` (339 cuadros), ambos del [montaje publicado](https://github.com/TomasChac/AGROVISION/releases/tag/v1.0.0). Los dos videos quedaron fuera del entrenamiento de YOLO v3 según el [registro del modelo](../../../documentacion_trabajo_oe4.md#65-independencia-de-las-pasadas-de-evaluación-por-video).
- Se reprodujeron las cuatro corridas sobre el commit `dbb512b` con el mismo ajuste que en el [cotejo de P04](../../../comparacion_p04_hito3.md). Kalman usó 80 px de distancia máxima, 10 cuadros de tolerancia y 2 px de margen de ambigüedad. PDI clásica usó HSV de `(0, 70, 50)` a `(179, 255, 255)`. YOLO usó los pesos `especies_v3_best.pt`, `imgsz=640`, confianza mínima 0,25 y lotes de cuatro cuadros en CPU. Se inició un tracker nuevo por video y flujo. Los hashes, versiones y recuentos están en la [configuración de las corridas](configuracion_corridas.json).
- Los centros se propusieron desde el video original por color y continuidad. Se comprobó visualmente una muestra de seis cuadros por ejemplar y se revisaron los intervalos con fusiones o cambios de ID. En P02 se marcaron los centros separados de T05 y T06 entre los cuadros 167 y 181. El cruce usa las mismas [posiciones de referencia](p02_p03_posiciones_referencia.csv) en ambos flujos, dentro de la zona de cotejo de P04 (`42 ≤ x ≤ 595` y `100 ≤ y ≤ 263`). Se conservan por separado la entrada y salida físicas. Una posición corresponde a un tomate en un cuadro.
- Se asignó un ID individual cuando un contorno válido de la salida del tracker contiene un solo centro de referencia y cumple el control geométrico de P04. Los contornos con dos centros se registran como fusiones. La [secuencia cotejada](p02_p03_secuencia_cotejada.csv) conserva los intervalos de cada estado e ID.

## Lectura del estado por ejemplar

`único` indica un solo ID individual observado, con o sin interrupciones. `cambiado` indica dos o más IDs individuales en distintos cuadros. `omitido` indica ausencia total de un ID individual en la zona cotejada. `duplicado` indica más de un ID individual simultáneo sobre el mismo centro de referencia. Los IDs de un contorno compartido se conservan en una columna aparte. El alcance del cotejo llega hasta la salida del tracker, antes del confirmador de especie y del registro definitivo. Por eso la continuidad de los IDs y los registros finales del operador se verifican en pruebas distintas.

## Resultados

| Pasada | Tomates físicos | Posiciones de referencia | PDI clásica con ID individual | YOLO v3 con ID individual | Tomates con cambio de ID en PDI / YOLO |
| --- | ---: | ---: | ---: | ---: | ---: |
| P02 | 10 | 837 | 749 (89,49 %) | 837 (100 %) | 1 / 0 |
| P03 | 10 | 856 | 796 (92,99 %) | 856 (100 %) | 2 / 0 |
| Total | 20 | 1.693 | 1.545 (91,26 %) | 1.693 (100 %) | 3 / 0 |

En el flujo clásico, 17 tomates tuvieron estado `único`. Tres de ellos recuperaron el mismo ID individual después de una fusión. Con YOLO v3 los 20 conservaron un ID individual en todas sus posiciones cotejadas. En ambos flujos hubo 0 omisiones completas y 0 duplicaciones simultáneas observadas con el criterio anterior. Estas cifras describen estos dos videos de tomates y la zona evaluada.

- **P02, T05 y T06.** Los tomates son distinguibles en el original. El contorno clásico los une en los cuadros 160–187 y T05 pasa del ID 5 al 8 al volver a separarse en el 188. YOLO conserva los IDs 5 y 6. En el cuadro 295, T09 y T10 se ven separados aunque el contorno clásico los conecte. [Cuadros originales y salidas de P02](P02_cotejo_visual.jpg)
- **P03, T06 y T07.** Los tomates se ven separados. El contorno clásico los une en los cuadros 177–206. En el cuadro 207, T06 pasa de 6 a 10 y T07 pasa de 7 a 6. Así se observa la transferencia de un ID de un tomate a otro. YOLO conserva los IDs 6 y 7. [Cuadros originales y salidas de P03](P03_cotejo_visual.jpg)
