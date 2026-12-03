# Estabilidad y rendimiento del prototipo

Ensayo del 2 de diciembre de 2026 con el motor de la interfaz web, los pesos YOLO
v3 y la pasada P01 de SET1. El equipo usa videos grabados de la cinta. La captura
en vivo con webcam, cámara externa o USB y el retiro físico del cable figuran como
**NO APLICA** para la entrega.

## T5.2.1 · Latencia, FPS y continuidad

La corrida procesó **485 de 485 cuadros consecutivos**, a **18,00 FPS** efectivos,
en 26,952 s. El motor terminó en estado «Listo» y produjo 13 registros. El
video mide 640 × 360 px y OpenCV reportó 29,94 FPS de origen. La reproducción
medida en CPU fue más lenta que el video de origen.

| Intervalo medido en el motor web | Mediana (ms) | Percentil 95 (ms) |
| --- | ---: | ---: |
| Procesamiento del cuadro por el pipeline YOLO | 54,564 | 65,961 |
| Desde antes de leer el cuadro hasta completar su registro | 54,912 | 66,557 |

Equipo de prueba: AMD Ryzen 7 7735HS con Fedora 45 y PyTorch para CPU. Se contó
cada cuadro de la sesión, después de la vista previa normal de la interfaz. El
tiempo total incluye el ritmo de reproducción del motor. Los intervalos por
cuadro se midieron con reloj monotónico y terminan en el servidor. La meta de
100 ms en GPU queda sin evaluar en este equipo. [Mediciones cuadro a cuadro](latencia_p01.csv).

## T5.2.2 · Interrupción, reinicio y exportación fallida

| Prueba | Resultado observado |
| --- | --- |
| Pérdida simulada de señal durante la lectura | Una fuente de prueba entregó al motor 200 cuadros reales de P01 y falló en la siguiente lectura. El motor informó «Se perdió la señal de la fuente», cerró la sesión como «Interrumpido» y conservó cinco registros. |
| Fallo de escritura en disco | Un directorio temporal ocupó el nombre de destino del CSV técnico. La exportación devolvió fallo, registró la incidencia y mantuvo intactos los cinco registros pendientes de guardar. |
| Reintento de exportación | Al liberar el destino se recuperaron las cinco filas. Se comprobaron ID, cuadro, sesión y estado para cada una. |
| Reinicio con la fuente disponible | La acción «Repetir» abrió una sesión distinta que procesó diez cuadros y se detuvo por orden del ensayo. El CSV de la sesión anterior permaneció idéntico byte a byte. |

La simulación reemplaza el dispositivo de entrada de OpenCV. Se utilizan el
motor, el procesamiento YOLO, el registro de sesión y el exportador del proyecto.
Las dos pruebas verifican comportamiento del software con archivos y fallos
controlados. [Resultados de ejecución, versiones y huellas SHA-256](resultado.json).

## Reproducir

Desde la raíz del proyecto y con el entorno activado:

```bash
python -m test.pruebas_a52 salidas/verificacion_a52
```

El ensayo escribe el CSV de tiempos y el resumen JSON en el directorio indicado.
Devuelve un error ante pérdida o repetición de índices, alteración de los registros
durante el fallo, divergencias en el CSV exportado o fallo del reinicio.
