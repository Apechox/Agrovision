# Verificación del hito H2 (cumplimiento de OE2)

Verificado el 01/12/2026 por Claude a petición de Cristóbal Fuentes,
sobre el repositorio local (rama `Hito3-CFDC`). Regla del plan: "Registrar 100 % solo tras comprobar entregables".

## Resultado: H2 NO puede declararse cumplido

Evidencia que exige OE2: *módulos ejecutables de adquisición desde cámara y video, segmentación simultánea de
múltiples instancias, calibración px/mm con su error frente al pie de metro, y algoritmo de tracking (ID único
y conteo sin duplicados)*.

| Entregable | Qué se comprobó | Estado |
|---|---|---|
| Adquisición desde cámara y video | `funciones/acq.py` lee video y cámara con índice, sesión y marca temporal. Casos de la interfaz (15/15): archivo corrupto, inexistente, truncado y cámara inexistente se informan bien. | **Parcial.** No se probó cámara real ni desconexión física (T2.2.2). |
| Segmentación de múltiples instancias | `funciones/segmentación/seg.py` (HSV, fondo, morfología, watershed). La demo detecta varios tomates por cuadro en dos videos reales. | **Parcial.** Tomates pegados siguen en un solo contorno (`docs/segmentacion.md`); **confirmado a simple vista** en 4 cuadros de la demo (evidencia de la demo, aún sin publicar). |
| Calibración px/mm con error frente al pie de metro | `config/calib.json` tiene `px_per_mm = 0,98` medido sobre 540 mm, pero sin `validated` y sin tabla de error. | **No cumple.** Falta T2.5.2 (de Tomás). |
| Tracking con ID único y conteo sin duplicados | `test/tracking/test_tracking_baseline.py`: 11 pasan, 1 fallo esperado. La demo asigna 17 y 18 IDs por video. | **No verificado.** No hay anotación de referencia de los videos de la demo para contar duplicados. Victoria publicó el 01/12 anotaciones manuales de otros 6 videos (T1.4.1), que aún no se contrastaron con el seguidor. |

## Problemas encontrados al verificar

- **`test/tracking/test_tracking_kalman.py` no se puede ejecutar:** importa `funciones.seg`, que se movió a
  `funciones/segmentación/seg.py` (`ModuleNotFoundError`). No lo corregí porque es de otro integrante.
- El plan declara H2 al 0 % y OE2 al 70 %; con esta verificación, 70 % parece generoso para el estado real de
  calibración y conteo sin duplicados.

## Qué haría falta para cerrarlo

1. T1.4.1: contrastar las anotaciones manuales de Victoria (`Anotaciones/anotacion_manual_6_videos.csv`) con la salida del seguidor, o anotar los videos de la demo (duplicados y pérdidas).
2. T2.5.2: medir con pie de metro, calcular el error y marcar `validated` si corresponde.
3. Corregir el import del test Kalman y correr la suite completa.
4. Probar una cámara real o, si no hay equipo, dejar el límite escrito.

## Cómo registrarlo en la bitácora (propuesta honesta)

"H2: verificado el 01/12/2026. Cumplimiento parcial; brechas: calibración sin validación física, conteo sin
duplicados sin anotación de referencia, cámara real sin probar."
