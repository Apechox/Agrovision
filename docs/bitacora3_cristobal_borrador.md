# Bitácora 3 — Borrador de Cristóbal Fuentes

**Borrador.** Para pasar al Excel de la bitácora del equipo.
Las columnas son una propuesta: hay que igualarlas a las del Excel real (la versión que tengo es del 06/11).
Una fila por tarea y por persona, y solo con lo que figura a nombre de Cristóbal Fuentes (o su parte en las compartidas).

**Fechas:** "Plazo del plan" es la fecha original del Excel. "Fecha real" es cuándo se hizo de verdad.
Donde el trabajo se hizo después del plazo, se dice así; no se maquilla.

**Links:** los commits ya están en `main`; se abren con `https://github.com/Apechox/Agrovision/commit/<código>`.

> Antes de entregar: revisar la política de la asignatura sobre el uso de herramientas de IA y declararlo si corresponde.
> El trabajo de esta bitácora se hizo con apoyo de un asistente (Claude Code) bajo dirección de Cristóbal.

## Tareas realizadas

| Plazo del plan | Fecha real | Actividad | Tarea realizada | Evidencia | Resultado | Estado |
|---|---|---|---|---|---|---|
| 08/11 | 01/12/2026 | T3.6.2 | Prueba de punta a punta de controles y avisos de la interfaz web: 13 casos (archivo corrupto, inexistente y truncado, cámara inexistente, pausa, detener, repetir, cola con un archivo malo, CSV tras una interrupción). | `85f2fb2`; `test/web/casos_controles_t362.py` | Se encontraron 2 fallos y se corrigieron: un video cortado a la mitad terminaba como "Listo" sin aviso (RF11), y la incidencia de una imagen ilegible mostraba el nombre temporal del archivo. Resultado final: 15 de 15 verificaciones OK. | Hecho, con atraso. Pendiente: cámara real |
| 08/11 | 01/12/2026 | A3.6 | Tablas con Tipo y Peso, y Madurez y Manchas en el registro. Guardar y cargar configuración (umbrales HSV y zona de medición, RF10) sin tocar la calibración. Textos de las etapas actualizados (madurez, manchas y registro ya estaban integrados). | `17d5543`; `test/web/casos_config_a36.py` | 8 de 8 verificaciones OK y revisión en el navegador. La carga avisa si la zona se guardó con otra resolución. | Hecho, con atraso. Pendiente: probar a mano el arrastre de la zona y el dashboard |
| 08/11 | 01/12/2026 | T3.7.2 | Demo clásica de extremo a extremo con 2 videos reales del dataset (769 cuadros). Se exportaron los dos CSV (operador y técnico) y las incidencias. | CSV y capturas de la corrida (aún sin publicar: la demo se va a repetir con el código actual) | 35 filas confirmadas y 4 incidencias. 4 filas con ancho de 107 a 121 mm resultaron ser dos tomates pegados dentro de un solo contorno (se comprobó mirando los cuadros). Medidas en mm siguen "estimadas": la calibración no está validada. | Parcial: falta el video de la demo |
| 01/11 | 01/12/2026 | H2 | Verificación del cumplimiento de OE2 contra la evidencia exigida. | `docs/verificacion_h2_oe2.md` | El hito **no** se cumple todavía: la calibración no tiene error medido con pie de metro, el conteo sin duplicados no se puede comprobar sin anotaciones de referencia (T1.4.1) y la cámara real no se probó. Además `test_tracking_kalman.py` no se puede ejecutar. | Verificado: no cumplido |
| 22/11 | 01/12/2026 | PR2 | Inventario del prototipo (código, entorno, calibración, perfiles, modelo, interfaz y CSV) y `requirements.txt` general. | `560abc6`; `docs/pr2_prototipo_clasico.md` | El entorno quedó descrito. Dudas abiertas: el README pide Python 3.14 y se probó con 3.13.3; el modelo de especie solo corre por línea de comandos. | Parcial |
| 29/11 | 01/12/2026 | AD2 | Versionado y respaldo: rama local `Hito3-CFDC` con 4 commits, tag local y copia de seguridad del repositorio. | `85f2fb2`, `17d5543`, `0382fa4`, `560abc6` | Respaldo verificado con `git bundle verify`. | En curso: falta subir la rama |
| — | 01/12/2026 | A3.6 (calidad del código) | Comentarios explicativos en `web/motor.py`, `web/server.py`, `web/static/app.js` e `interfaz/dashboard.py`. Se corrigieron textos que citaban módulos inexistentes. | `0382fa4` | Solo cambiaron comentarios y textos de documentación; el código es idéntico (verificado). | Hecho. Faltan `interfaz/app.py`, `interfaz/pipeline.py` y `web/static/dashboard.js` |

## Tareas no realizadas o pendientes (a nombre de Cristóbal)

| Plazo del plan | Actividad | Tarea | Motivo / qué falta | Depende de |
|---|---|---|---|---|
| 29/11 | RS8 | Reunión de seguimiento de la semana 8 y su acta | Requiere una reunión real del equipo; no se puede cumplir sin ella. | El equipo |
| 25/10 | T1.4.1 (con Fernando y Tomás) | Anotar máscaras y trayectorias | La parte de Cristóbal no se realizó. El 01/12 Victoria publicó anotaciones manuales de 6 videos (`Anotaciones/anotacion_manual_6_videos.csv`, 143 filas de tomate, cebolla y limón); son de otros videos, no de los `tomates_sabana_gris` usados en la demo, y falta contrastarlas con el seguidor. | Reparto entre los tres |
| 26/11 | T5.5.1 (con Fernando y Tomás) | Video de respaldo | No realizado. | Demo cerrada |
| 08/11 | T3.7.2 | Video de la demo | Se hace al final, cuando estén las otras piezas. | Cierre de las otras tareas |
| 01/11 | H2 | Cerrar la verificación de OE2 | Depende de T1.4.1 y de T2.5.2 (calibración física, de Tomás). | T1.4.1, T2.5.2 |

## Observaciones para el equipo (no son tareas mías)

- `test/tracking/test_tracking_kalman.py` importa `funciones.seg`, que ahora está en `funciones/segmentación/seg.py`.
- El README y la sección 7.2 del documento v1.1 citan 32,47 mm para la foto de ejemplo, pero con la calibración actual da "Fuera de rango".
- Tomates pegados siguen en un solo contorno (módulo de segmentación).
