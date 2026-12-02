# H3-08 · Cotejo del seguimiento en la escena mixta

La [comparación de P04 en ambos flujos](comparacion_p04_hito3.md) amplía este piloto y registra los resultados del Hito 3. Los casos de abajo corresponden a la corrida exploratoria original.

Este piloto vincula los IDs de una corrida de PDI clásica con Kalman con los objetos identificados manualmente en la pasada P04. La muestra cubre siete objetos dentro de los cuadros 1–460 del video de tomates, cebollas y limones. Se procesó el clip completo. El cotejo visual del resto del clip y del flujo con YOLO queda pendiente.

## Fuentes y configuración

- Video `SET2-CEBOLLAS-LIMONES-TOMATES.mp4` del [release v1.0.0](https://github.com/TomasChac/AGROVISION/releases/tag/v1.0.0). La fuente y la salida numerada se decodificaron con 3.008 cuadros. Huella SHA-256 de la fuente `d0a1af9995e60c81e8a82079442f554c489e9f28cd904a9f55d5a9f3a77b6338`.
- [Referencia visual original](../Anotaciones/anotacion_manual_6_videos.csv), con los cuadros desde 1, los IDs manuales y las dudas de oclusión. En la escena mixta se usó el intervalo de cada objeto para ubicarlo en el video.
- Código de la corrida `56823c893bf8ee17e2cb6a62286ac93f811ec9fb`. Se usaron `ClassicSegmenter` y `KalmanCentroidTracker` del repositorio con sus parámetros por defecto. HSV de (0, 70, 50) a (179, 255, 255), distancia máxima de 80 px, hasta 10 cuadros de ausencia y margen de ambigüedad de 2 px. OpenCV 5.0.0.
- La corrida usó la salida de segmentación y seguimiento antes de la confirmación de especie y de la exportación de atributos. Los IDs pueden corresponder también a regiones de la cinta. Si se usa YOLO v3 en P04, el resultado corresponde a una prueba de desarrollo porque se usaron cuadros del mismo clip para entrenar esa versión.

## Cómo se cruzan los IDs

1. Buscar el `id_manual` y su intervalo en el CSV. Abrir el video original y ubicar el fruto por su color, posición, orden de paso y continuidad entre cuadros.
2. Abrir el mismo cuadro en la salida. Leer el ID asociado al contorno que cubre el fruto. La traza entrega la caja y el centroide en coordenadas de la imagen original. Cuando un contorno incluye cinta o un segundo fruto, revisar su forma y los cuadros vecinos, porque el centroide puede quedar fuera del fruto.
3. Registrar un intervalo por asociación observada. Si el mismo fruto pasa de un ID del tracker a otro, registrar ambos intervalos con el mismo `id_manual`. Si sigue visible pero el contorno y el ID dejan de aparecer sobre él, registrar el cuadro sin ID. Al llegar al borde, indicar que la máscara parcial puede afectar la emisión.
4. Describir lo observable. Un objeto tapado en el original es una posible oclusión física. Un solo contorno que abarca fruto y cinta es una fusión de segmentación con el fondo. La pérdida temporal o caducidad que informa Kalman se interpreta al cotejarla con la imagen. Si dos objetos se superponen y la continuidad queda ambigua, dejar la correspondencia como dudosa.

La [tabla del piloto](evidencia_tracking/h3_08/p04_cotejo_piloto.csv) indica el tipo de hallazgo y si la fila corresponde a una secuencia o a un cuadro puntual. Las columnas `centro_x_px` y `centro_y_px` del [extracto de la traza](evidencia_tracking/h3_08/p04_traza_355_405.csv) pertenecen al tracker. Las posiciones de la referencia física se comprobaron sobre el video.

## Caso comprobado · P04, tomate T04

T04 es el tomate rojo que avanza por la parte alta de la banda en la [secuencia anotada](evidencia_tracking/h3_08/p04_t04_cambio_id.jpg). El tomate anaranjado más a la derecha al principio es T03, un objeto distinto.

| Cuadro | T04 en la salida | Qué se observa |
| --- | --- | --- |
| 360 | ID 20 | El contorno 20 rodea el tomate. El ID 29 está sobre una región de la cinta por debajo. |
| 361 | ID 29 en un contorno fusionado | El tomate sigue hacia la derecha. Ahora forma parte del contorno 29 junto con una región de la cinta. El ID 20 aparece sobre una región vecina del fondo. |
| 373 | ID 37 | El tomate vuelve a aparecer con un contorno separado y recibe el ID 37. El ID 29 queda sobre el fondo en este cuadro. |
| 389 | Sin ID sobre T04 | El tomate sigue visible al acercarse al borde derecho. El ID 37 deja de emitirse y el aviso de Kalman registra su primera ausencia. |

El mismo objeto físico aparece en las observaciones como **20 → 29 asociado a una fusión con el fondo → 37**. Esa secuencia muestra por qué los IDs emitidos por el tracker y el conteo físico deben cotejarse por posición. En otros cuadros de esa zona la máscara se vuelve a unir con el fondo.

También se constató que T01, T02, T03 y T05 aún se ven en el cuadro siguiente al último ID observado sobre cada tomate, cerca de la salida. En L01 la traza registra ausencia del ID 23 en el cuadro 369 y recuperación en el 374. El limón sigue visible en ambos cuadros. Estos casos permiten distinguir pérdidas al borde, pérdidas por segmentación y reasignaciones de ID.

## Cómo continuar el cotejo

Continuar por orden de entrada de los objetos de P04 y revisar las ventanas que la referencia manual marca como dudosas. Registrar una fila por correspondencia e incidencia. Después se puede repetir el formato para YOLO con una columna de flujo independiente. Los recuentos de fusiones, pérdidas y cambios de ID del video completo requieren terminar ese cruce.

Para reabrir la misma escena con el flujo clásico de la aplicación, ejecutar desde la raíz del repositorio y sustituir `RUTA_AL_VIDEO` por el original del release. El cotejo usa los números de cuadro y la posición, de modo que la velocidad de reproducción de la salida no afecta la comparación.

```powershell
python main_test.py "RUTA_AL_VIDEO" --segmentador clasico --tracker kalman --sin-ventanas --modo interfaz --salida-video salidas/p04_clasico_kalman.mp4
```
