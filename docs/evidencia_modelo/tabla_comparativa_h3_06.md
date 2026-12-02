# H3-06 — Tabla comparativa por pasada

**Video:** SET1-CEBOLLAS-TOMATES.mp4 · **Versión de main:** `56823c8` (fusión PDI+YOLO) ·
**Referencia:** `Anotaciones/anotacion_manual_6_videos.csv` (Victoria Fernández, commit `db871e9`), pasada P01:
10 tomates reales (T01–T10), 6 cebollas reales (C01–C06).

## Resultado por pasada

| Pasada | Comando | Registros exportados | Tomates reales cubiertos | Falsos positivos cebolla→tomate |
|---|---|---:|---:|---:|
| Clásico (HSV) | `main_test.py ... --sin-ventanas` | 8 | 10/10 | 0 |
| YOLO v3, confianza 0.60 (base, video) | `main_test.py ... --segmentador yolo --modelo-yolo especies_v3_best.pt --confianza-tomate 0.60` | 13 | 10/10 | 0 |
| YOLO v3, confianza 0.80 (ensayo) | `main_test.py ... --segmentador yolo --modelo-yolo especies_v3_best.pt --confianza-tomate 0.80` | 12 | 10/10 | 0 |

**Método:** por cada registro exportado se verificó si su cuadro cae dentro del tramo
`cuadro_entrada`–`cuadro_salida` de algún tomate real (cobertura) o de alguna cebolla real sin
tomate simultáneo (falso positivo). No es IoU estricto a nivel de instancia; es un cruce por
presencia en el cuadro, documentado así para que Victoria lo valide si se requiere mayor rigor.

## Cuadros documentados

**Cuadro 122 — error de segmentación (clásico):**
- Clásico (HSV): fusiona tomate + cebolla en un solo contorno (ID 4), clasificado "No interés"
  (antes del fix habría salido "Tomate"; ahora el error es un falso negativo, no un falso
  positivo).
- YOLO v3 (0.60 y 0.80): separa ambos objetos; el tomate real queda "Tomate" confirmado, la
  cebolla no recibe etiqueta de tomate.

**Cuadro 292 — caso original reportado por la guía (cebolla confirmada como tomate):**
- Clásico, YOLO 0.60 y YOLO 0.80: la cebolla queda "Pendiente (tomate 0.48)" en los tres casos.
  0.48 está por debajo de ambos umbrales, así que en este cuadro puntual 0.60 y 0.80 no generan
  diferencia de resultado. El caso que motivó la revisión (confirmación errónea) ya no ocurre.

## Clasificación de errores observados

| Tipo de error | Caso | Pasada afectada |
|---|---|---|
| Segmentación | Fusión tomate+cebolla, cuadro 122 | Clásico (HSV) |
| Reconocimiento clásico (a investigar) | Tomate real etiquetado "No interés", cuadro 122 (ID 3) | Clásico (HSV) |
| Registro/integración | Cebolla confirmada como tomate, cuadro 292 | **Resuelto** (ya no se observa en ninguna pasada) |
| Seguimiento | No observado en esta pasada | — |
