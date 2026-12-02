# Referencia manual de las pasadas en cinta

El [CSV de anotaciones](anotacion_manual_6_videos.csv) documenta 143 ejemplares observados por Victoria Fernández en las grabaciones del montaje de Tomás Chacana. Los videos provienen del [release v1.0.0 de TomasChac/AGROVISION](https://github.com/TomasChac/AGROVISION/releases/tag/v1.0.0). Las copias del release y las incorporadas a `dataset/videos/` tienen el mismo SHA-256 para los seis archivos.

| Pasada | Video original en el repositorio | Cuadros | Ejemplares anotados |
| --- | --- | ---: | ---: |
| P01 | [SET1-CEBOLLAS-TOMATES.mp4](../dataset/videos/SET1-CEBOLLAS-TOMATES.mp4) | 485 | 16 |
| P02 | [SET1-SOLO-TOMATES-2.mp4](../dataset/videos/SET1-SOLO-TOMATES-2.mp4) | 372 | 10 |
| P03 | [SET1-SOLO-TOMATES.mp4](../dataset/videos/SET1-SOLO-TOMATES.mp4) | 339 | 10 |
| P04 | [SET2-CEBOLLAS-LIMONES-TOMATES.mp4](../dataset/videos/SET2-CEBOLLAS-LIMONES-TOMATES.mp4) | 3.008 | 62 |
| P05 | [SET2-CEBOLLAS-TOMATES-2.mp4](../dataset/videos/SET2-CEBOLLAS-TOMATES-2.mp4) | 511 | 15 |
| P06 | [SET2-CEBOLLAS-TOMATES.mp4](../dataset/videos/SET2-CEBOLLAS-TOMATES.mp4) | 799 | 30 |
| **Total** | | **5.514** | **143** |

Cada fila identifica un ejemplar por `pasada` e `id_manual`. Los cuadros se numeran desde 1 y los extremos son inclusivos. La entrada y la salida corresponden al primer y último cuadro en que se distingue alguna parte del fruto. La columna `oclusion_duda` consigna contactos, oclusiones o dudas observadas en el video original. La referencia registra identidades físicas, clases e intervalos de visibilidad.

La referencia manual se usó para el [cotejo de la escena mixta P04](../docs/comparacion_p04_hito3.md) y el [cotejo por ejemplar en P02 y P03](../docs/evidencia_tracking/h3_08/p02_p03/README.md). P02 y P03 quedaron fuera del entrenamiento de YOLO v3. Las pasadas P01, P04, P05 y P06 aportaron cuadros al entrenamiento y sus comparaciones con v3 describen pruebas de desarrollo. El [registro de entrenamiento](../docs/documentacion_trabajo_oe4.md#65-independencia-de-las-pasadas-de-evaluación-por-video) detalla la partición.
