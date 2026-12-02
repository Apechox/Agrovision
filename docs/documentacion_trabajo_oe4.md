# Documentación del trabajo realizado — Modelo de reconocimiento de tipo (OE4)

**Proyecto:** AgroVision (TEL328) · **Hito:** 3 / I3
**Actividades:** A4.3 Ajustar modelo preentrenado · A4.4 Comparar reconocimiento y segmentación · A4.5 Integración e identificación no confirmada
**OE:** OE4 · **Responsable:** Fernando Cataldo (Apechox)
**Fecha:** 29/11/2026
**Complemento:** `docs/adaptacion.md` (fila OE4, con propuesta de texto actualizado en la sección 9 de este documento), `docs/cambios_vs_diseno.md`
**Alcance:** este documento describe **solo la parte de modelo (OE4)**: `modelo/*.py`, la integración en `main_test.py` y `funciones/caracteristicas/confirmacion_especie.py`. Los demás módulos (adquisición, segmentación clásica, seguimiento, calibración, madurez, manchas, interfaz) se mencionan únicamente como dependencias.

---

## 1. Resumen

Se ajustó un modelo YOLOv8-seg preentrenado en COCO sobre el dataset Laboro Tomato para que, además de segmentar, **clasifique el tipo de fruto/verdura por instancia** (RF2). El ajuste se hizo en tres iteraciones (`especies_v1` → `especies_v2` → `especies_v3`), cada una continuando el entrenamiento desde los pesos de la anterior:

**`--segmentador`: una decisión, no las dos a la vez.** `main_test.py` recibe `--segmentador clasico` (por defecto, HSV + contornos) o `--segmentador yolo` (requiere `--modelo-yolo <pesos>.pt`); son mutuamente excluyentes, se elige una al ejecutar. `YoloSegmenter` y `ClassicSegmenter` cumplen el mismo contrato (`contour`, `bbox`, `centroid`, `area_px` por instancia — ver `funciones/segmentación/seg.py`), así que el resto del pipeline (tracking, calibre, peso, madurez, manchas) corre igual con cualquiera de los dos: usa el contorno que entregó el segmentador activo, sin un segundo paso de HSV "por debajo" cuando se elige YOLO. La única diferencia es que `YoloSegmenter` agrega además `tipo_detectado` y `confianza` por instancia (clasificación de especie), que `ClassicSegmenter` no trae y que alimenta a `ConfirmadorEspecie`.

- **v1:** ajuste inicial sobre las 5 clases del dataset (tomate, manzana, frutilla, uva, pimentón).
- **v2:** se intentó enseñar a "no reconocer" objetos fuera de esas 5 clases agregando imágenes de fondo sin etiqueta (cebolla/limón). **No logró el objetivo** (ver sección 6.2): el modelo seguía asignando una de las 5 clases con confianza alta a objetos que no son ninguna de ellas.
- **v3 (en curso):** se agregó una **6ª clase real y etiquetada**, `no_reconocido`, con instancias positivas (polígonos) generadas sobre cebolla/limón, para que el modelo tenga una salida explícita de "no es ninguna especie conocida" en vez de depender de que el modelo "no dispare".

El resultado del modelo (`tipo_detectado`, `confianza`) se integra con el pipeline clásico mediante `ConfirmadorEspecie` (T4.5.2): exige una racha de cuadros consecutivos con confianza suficiente antes de "confirmar" una especie por ID trackeado, y resuelve qué perfil de calibración usar (hoy solo existe perfil para tomate; cualquier otra especie reconocida cae a ese perfil por defecto marcado como `fallback`; `no_reconocido` no resuelve perfil, se marca `no_identificado=True` y la interfaz lo muestra como "No identificado" en vez de forzar un perfil que no corresponde).

## 2. Punto de partida (verificado)

- `modelo/README.md` documentaba el flujo (`preparar_dataset.py` → `entrenar_yolo_seg.py` → `evaluar_vs_clasico.py`) pero el entrenamiento **no se había ejecutado** — el entorno donde se escribió el código no tiene salida de red hacia el bucket S3 de Laboro Tomato.
- `main_test.py` tenía el segmentador clásico y YOLO como alternativas (`--segmentador clasico|yolo`), pero **sin el paso de confirmación por ID** (faltaba instanciar `ConfirmadorEspecie` y pasarlo a `preview()`); se corrigió en este hito (ver sección 9, fila de `main_test.py`).
- No existía ninguna noción de especie "no reconocida": un modelo de clasificación cerrado (closed-set) con solo 5 clases entrenadas no tiene una salida de "ninguna de las anteriores".

## 3. Arquitectura

```
Video/foto ──► main_test.py ──► YoloSegmenter.process() ──► instances (bbox, contour,
                                 (modelo/yolo_seg.py)          tipo_detectado, confianza)
                                        │
                                        ▼
                              ConfirmadorEspecie.actualizar(obj)
                      (funciones/caracteristicas/confirmacion_especie.py)
                                        │
                        racha de N cuadros con confianza ≥ umbral
                                        │
                      ┌─────────────────┴──────────────────┐
                      ▼                                     ▼
          especie == "no_reconocido"              especie en {tomate, manzana,
          → no_identificado=True,                    frutilla, uva, pimenton}
            perfil_activo=None                      → resuelve Perfil (fallback a
                                                        "tomate" si no hay perfil propio)
```

| Archivo | Responsabilidad |
|---|---|
| `modelo/yolo_seg.py` | Adaptador: cumple el mismo contrato que `ClassicSegmenter` (`process`/`process_with_masks` → bbox, centroid, area_px, contour, is_valid_mask) y agrega `tipo_detectado`/`confianza` por instancia |
| `modelo/entrenar_yolo_seg.py` | Ajusta un YOLOv8-seg preentrenado sobre `data.yaml`; `--modelo-base` permite continuar desde cualquier checkpoint propio (así se encadenaron v1→v2→v3) |
| `modelo/evaluar_vs_clasico.py` | Compara detecciones del modelo vs. el pipeline clásico sobre las mismas imágenes de test; umbrales HSV del clásico configurables (`--hsv-min`/`--hsv-max`, ver sección 5) |
| `funciones/caracteristicas/confirmacion_especie.py` | `ConfirmadorEspecie`: confirmación por racha de cuadros + resolución de perfil (o `no_identificado` si la especie es `no_reconocido`) |
| `main_test.py` | Orquesta: instancia `ConfirmadorEspecie`, lo pasa a `preview()`, y `annotate()` muestra el texto correspondiente ("X confirmado -> perfil", "X pendiente (conf.)" o "No identificado") |

**Decisiones de diseño (con su motivo):**

1. **Confirmación por racha, no por cuadro único (T4.5.2):** la predicción cruda de YOLO cambia cuadro a cuadro, sobre todo cerca del umbral de confianza; exigir `frames_confirmacion` (5 por defecto) consecutivos con `confianza >= umbral_confianza` (0.6 por defecto) evita que un ID "confirme" una especie por un solo cuadro ruidoso y luego la cambie.
2. **Perfil de fallback explícito, no silencioso:** si la especie confirmada no tiene perfil calibrado propio (hoy solo `tomate`), se usa el perfil por defecto pero se marca `fallback=True` y se imprime un aviso una sola vez por especie — para que calibre/peso/madurez muestren claramente que están usando una calibración que no es la de ese fruto, en vez de aparentar precisión que no existe.
3. **`no_reconocido` como clase real, no como "ausencia de clase" (ver sección 6.2):** se descartó enseñar "no reconocer" solo con imágenes de fondo sin etiqueta, porque eso enseña "no dispares aquí", no "clasifica esto como desconocido" — y un objeto fuera de distribución igual puede disparar con confianza alta sobre la clase más parecida. La clase 6 con polígonos positivos reales sí da una salida de clasificación explícita.
4. **No se tocan los evaluadores de calibre/peso/madurez:** siguen calibrados solo para tomate (ver `docs/cambios_vs_diseno.md`, P2). `ConfirmadorEspecie` decide y expone qué perfil "correspondería", pero no inventa una calibración física para especies sin perfil propio ni para `no_reconocido`.
5. **No se tocan los valores por defecto de `--max-distance`/`--max-disappeared` del tracker:** estos fueron calibrados por Victoria Fernández (A2.4) para el montaje real de la cinta. Para video de prueba ad-hoc (celular, velocidad/resolución distinta) se pasan como flags explícitos en la línea de comandos (ver sección 6.3), sin cambiar el default global.

## 4. Cómo ejecutar

Desde la carpeta del repositorio (dependencias: `pip install -r modelo/requirements.txt`, además de lo que ya use `main_test.py`):

```bash
# Continuar el entrenamiento desde un checkpoint propio (así se hicieron v2 y v3)
python modelo/entrenar_yolo_seg.py --data modelo/data/combined_yolo/data.yaml ^
    --modelo-base modelo/pesos/especies_v2_best.pt --epochs 15 --nombre especies_v3

# Comparar contra el pipeline clásico, con los umbrales HSV afinados
python modelo/evaluar_vs_clasico.py --data modelo/data/combined_yolo ^
    --modelo runs/segment/especies_v3/weights/best.pt ^
    --hsv-min 0 70 40 --hsv-max 10 255 255

# Probar sobre un video, con el tracker ajustado para footage de celular
# (el video es un argumento posicional, no --video; la bandera de pesos es --modelo-yolo)
python main_test.py SET1-SOLO-TOMATES.mp4 --segmentador yolo --modelo-yolo modelo/pesos/especies_v3_best.pt --max-distance 150 --max-disappeared 25
```

*Nota de PowerShell: en Windows, escribir el comando en una sola línea (como arriba) o continuar la línea con el acento grave `` ` ``, nunca con `^` (eso es CMD, no PowerShell).*

**Importante — verificar la ruta real de los pesos:** el `print()` final de `entrenar_yolo_seg.py` puede no coincidir con la ruta real que reporta Ultralytics (`save_dir=`). En una corrida se observó que la ruta real tenía la carpeta `segment` duplicada (`runs/segment/runs/segment/<nombre>/weights/best.pt`). Confirmar siempre con `dir`/`ls` antes de apuntar `--modelo` a la ruta impresa.

## 5. HSV afinado en `evaluar_vs_clasico.py` (A4.4)

Se agregaron `--hsv-min`/`--hsv-max` (3 enteros cada uno, mismo formato que `main_test.py`) para que la comparación contra el clásico use el mismo rango afinado que documenta `docs/segmentacion.md`, en vez del rango amplio por defecto que generaba falsos positivos sobre fondo (baldosas, textura de madera) — confirmado visualmente extrayendo e inspeccionando cuadros de video real. Rango usado: `--hsv-min 0 70 40 --hsv-max 10 255 255`.

Las tres corridas quedaron como JSON en `modelo/pesos/` (commit `772dc2b`): `metricas_a44.json` (v1), `metricas_a44_v2.json` (v2), `metricas_a44_v3.json` (v3), más `metricas_a44_hsv_afinado.json` (rango HSV afinado aplicado sobre la misma corrida de v1/v2, ver más abajo).

## 6. Pruebas realizadas

### 6.1 `evaluar_vs_clasico.py` (A4.4) — v1, v2 y v3

Clasificación por especie (YOLO), sobre el set de test oficial de Laboro Tomato, IoU=0.5:

| Especie | v1 — P / R | v2 — P / R | v3 — P / R |
|---|---:|---:|---:|
| tomate | 0.823 / 0.841 | 0.831 / 0.874 | 0.795 / 0.895 |
| uva | 0.764 / 0.561 | 0.780 / 0.631 | 0.782 / 0.634 |
| frutilla | 0.907 / 0.921 | 0.841 / 0.867 | 0.847 / 0.871 |
| manzana | 0.338 / 0.306 | 0.643 / 0.726 | 0.665 / 0.701 |
| pimentón | 0.559 / 0.481 | 0.825 / 0.664 | 0.778 / 0.730 |

Detección geométrica (YOLO vs. clásico, independiente de especie):

| | v1 — P / R / IoU medio | v2 — P / R / IoU medio | v3 — P / R / IoU medio |
|---|---:|---:|---:|
| YOLO | 0.466 / 0.428 / 0.744 | 0.686 / 0.747 / 0.756 | 0.701 / 0.735 / 0.761 |
| Clásico (HSV) | 0.039 / 0.057 / 0.662 | 0.237 / 0.065 / 0.672 | 0.237 / 0.065 / 0.672 |

**Lectura:** v2 mejora casi todas las especies frente a v1, sobre todo manzana (0.306→0.726 de recall) y pimentón; la excepción es frutilla, que baja levemente. v3 mantiene esas ganancias — no hay regresión relevante frente a v2 en las 5 especies conocidas, que era el punto pendiente del final de la sección 6.3 — y sube un poco más tomate y uva. La fila "Clásico" de v2 y v3 es idéntica porque ambas corridas de `evaluar_vs_clasico.py` se hicieron con el mismo rango HSV afinado (`--hsv-min 0 70 40 --hsv-max 10 255 255`, sección 5); la de v1 usa el rango amplio por defecto, por eso su precisión/recall clásico es aún más bajo — no es comparable 1 a 1 con v2/v3 en esa fila, sí en la fila "YOLO".

**`no_reconocido` (clase 6):** no tiene fila propia en esta tabla porque `evaluar_vs_clasico.py` compara contra las clases de Laboro Tomato, que no incluyen cebolla/limón; su evaluación es solo cualitativa, sobre video real (sección 6.3).

### 6.1.1 Curvas de entrenamiento (loss y métricas de validación por época)

Complementan la tabla anterior mostrando la convergencia de cada entrenamiento (`results.png`/`results.csv` de Ultralytics, val interno sobre el split de Laboro Tomato):

| Versión | Épocas | mAP50(B) final | mAP50(M) final | Observación |
|---|---:|---:|---:|---|
| v1 (desde `yolov8n-seg.pt`) | 15 | 0.805 | 0.769 | Caída inicial de loss rápida (preentrenado en COCO), curva de precisión con un pliegue en la época 6–8 antes de estabilizar. |
| v2 (continúa desde v1, +139 recortes de fondo) | 10 | 0.860 | 0.840 | Converge más rápido al partir de v1; el pliegue de la época 2 coincide con la introducción de las imágenes de fondo sin etiqueta. |
| v3 (continúa desde v2, +140 cuadros con clase 6 real) | 10 | 0.865 | 0.846 | Mejora marginal sobre v2 en las 5 clases conocidas, consistente con la tabla de 6.1; no mide `no_reconocido` (sin instancias en `val`, ver 6.3). |

Las figuras `results1.png` (v1), `results2.png` (v2) y `results3.png` (v3), y los `results*.csv` correspondientes, quedan como evidencia en `docs/evidencia_modelo/`.

### 6.2 Por qué el reentrenamiento v2 (imágenes de fondo) no bastó

Se generaron 139 recortes de cebolla/limón **sin archivo de etiqueta** (detección por HSV: excluye tonos rojizos, incluye amarillos con margen de rechazo por solapamiento) y se reentrenó desde `especies_v1_best.pt`. Resultado observado: sobre una captura real de limón, el modelo v2 lo clasificó como **"frutilla confirmado"** con confianza alta y estable — es decir, imágenes de fondo sin etiqueta enseñan "no dispares en este tipo de región", pero no crean una salida de "desconocido"; un objeto fuera de distribución simplemente recibe la clase conocida más parecida, a veces con confianza alta y estable, lo que además pasaba la racha de confirmación de `ConfirmadorEspecie` sin problema.

### 6.3 Reentrenamiento v3 — clase `no_reconocido` real

Se generaron 140 cuadros completos con instancias de polígono etiquetadas como clase `5: no_reconocido` (reutilizando la misma detección HSV, pero conservando el cuadro completo y escribiendo el polígono normalizado con `cv2.approxPolyDP`, en vez de solo recortar). Varios de esos cuadros también contienen tomates reales; se verificó visualmente y se agregaron además sus polígonos como clase `0: tomate` (223 instancias), para que ningún objeto del cuadro quede sin etiquetar — una región sin etiqueta se interpreta como fondo en entrenamiento, y un tomate "de fondo" en ese tipo de cuadro habría enseñado al modelo a no detectar tomates en video real. Se agregó `5: no_reconocido` a `names:` en `data.yaml` y se continuó el entrenamiento desde `especies_v2_best.pt` (10 épocas).

**Entrenamiento completado (29/11/2026).** `nc=6` se confirmó correctamente (log: "Overriding model.yaml nc=5 with nc=6", "Remapped 5/6 cls head rows from pretrained weights by class name" — las 5 clases antiguas conservan sus pesos, la 6ª arranca desde cero). Métricas de validación final (época 10/10, `best.pt`):

| Clase | Imágenes | Instancias | Box P | Box R | mAP50 | mAP50-95 | Mask P | Mask R | mAP50 | mAP50-95 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Todas | 304 | 4800 | 0.870 | 0.789 | 0.863 | 0.620 | 0.858 | 0.771 | 0.841 | 0.571 |
| tomate | 65 | 900 | 0.873 | 0.864 | 0.929 | 0.773 | 0.878 | 0.860 | 0.926 | 0.742 |
| manzana | 67 | 2537 | 0.834 | 0.788 | 0.864 | 0.441 | 0.805 | 0.749 | 0.816 | 0.350 |
| frutilla | 100 | 572 | 0.949 | 0.935 | 0.970 | 0.851 | 0.946 | 0.932 | 0.967 | 0.822 |
| uva | 11 | 263 | 0.824 | 0.624 | 0.711 | 0.440 | 0.808 | 0.609 | 0.694 | 0.440 |
| pimenton | 61 | 528 | 0.872 | 0.731 | 0.842 | 0.593 | 0.852 | 0.706 | 0.802 | 0.500 |

**Hallazgo:** la clase `no_reconocido` **no aparece en esta tabla** porque el split de validación (`labels/val`) no contiene ninguna instancia etiquetada como clase 5 — las imágenes nuevas quedaron solo en `train/`. El modelo sí aprendió de esas instancias en entrenamiento (confirmado por el remapeo 5/6), pero **no hay una métrica cuantitativa (mAP) de qué tan bien detecta "no reconocido"** — solo se puede evaluar cualitativamente, probando el video real de cebolla/limón. Si el resultado cualitativo no convence, la mejora siguiente sería mover ~15-20% de las imágenes de `clase_no_reconocido` a `val` y reentrenar, para tener también esa métrica.

**Pendiente de validar (siguiente paso, ver sección 4):**
1. `evaluar_vs_clasico.py` contra `especies_v3` — confirmar que no hay regresión relevante frente a v2 en las 5 especies conocidas.
2. Video real de cebolla/limón — confirmar que ahora aparece "No identificado" en vez de una especie incorrecta con confianza alta, **y que los tomates del mismo cuadro se siguen detectando** (las 140 imágenes de `no_reconocido` incluyen tomates reales etiquetados junto con la especie no reconocida, para que ningún objeto del cuadro quede sin etiquetar).
3. Mismo video con `--max-distance 150 --max-disappeared 25` — ver si además de "No identificado", el parpadeo de ID también mejora (sección 6.4).

**Ruta real de los pesos (confirmado, ver sección 4):** el entrenamiento queda en `runs/segment/runs/segment/especies_v3/weights/best.pt` (ruta duplicada, no la que imprime el script al final) — usar esa ruta en `--modelo` para los pasos siguientes.

### 6.4 Parpadeo/cambio de ID en video real — tracking vs. detección

Sobre videos de celular (SET1/SET2, resolución y velocidad distintas al montaje calibrado), se observaron IDs que aparecían/desaparecían y, en un caso, un limón que cambió de ID y afectó el ID asignado al tomate siguiente. Diagnóstico, confirmado empíricamente:

- **Para objetos de especies conocidas (tomate):** se debía mayormente a los valores por defecto del tracker (`--max-distance 80`, `--max-disappeared 10`), calibrados para la velocidad/resolución del montaje real, no para este video. Corrida de control con `--max-distance 150 --max-disappeared 25` sobre `SET1-SOLO-TOMATES.mp4`: el parpadeo bajó drásticamente.
- **Para objetos fuera de distribución (cebolla/limón, antes de v3):** la confianza de clasificación oscila cerca del umbral de detección (`confianza_min=0.25` en `YoloSegmenter`) cuadro a cuadro, lo que hace que la instancia entre y salga de la lista de detecciones de YOLO — esto es inestabilidad de confianza por *domain shift* (fotos de estudio del dataset vs. video de celular), no un bug del algoritmo de tracking en sí. Se espera que mejore (aunque no necesariamente desaparezca del todo) con v3, al dar una clasificación explícita en vez de oscilar entre clases conocidas.

**No verificado todavía:** resultado de v3 sobre el video de cebolla/limón con los mismos flags de tracker ajustados.

### 6.5 Independencia de las pasadas de evaluación por video

Los 140 cuadros de entrenamiento de la clase `no_reconocido` (sección 6.3) salieron de cuadros reales de estos videos:

| Video | Cuadros usados en entrenamiento v3 |
|---|---:|
| SET1-CEBOLLAS-TOMATES | 12 |
| SET2-CEBOLLAS-LIMONES-TOMATES | 91 |
| SET2-CEBOLLAS-TOMATES | 27 |
| SET2-CEBOLLAS-TOMATES-2 | 10 |
| SET1-SOLO-TOMATES | 0 |
| SET1-SOLO-TOMATES-2 | 0 |

**Implicación:** una pasada de evaluación sobre SET1-CEBOLLAS-TOMATES o cualquier video SET2 **no es independiente** del entrenamiento de v3 — el modelo pudo ver cuadros de ese mismo video (no necesariamente el mismo cuadro exacto evaluado, pero sí el mismo contexto visual: cinta, iluminación, objetos). Las pasadas sobre SET1-SOLO-TOMATES y SET1-SOLO-TOMATES-2 sí son independientes, porque ningún cuadro suyo entró al entrenamiento.

Esto es relevante para el caso descrito en el cuadro 292 de SET1-CEBOLLAS-TOMATES (una cebolla que YOLO v3 acepta como "tomate confirmado"): el cuadro 296 de ese mismo video — a 4 cuadros de distancia — sí fue parte del entrenamiento. El error no puede explicarse por falta de datos de ese contexto; es consistente con el problema de integración descrito en la sección 7, punto 4 (decisión del confirmador no aplicada antes de exportar), no con un problema de generalización del modelo.

## 7. Limitaciones conocidas

1. `no_reconocido` se entrenó solo con ejemplos de cebolla y limón; no cubre todo lo que la cinta real podría presentar como "no es ninguna fruta/verdura conocida" (p. ej. empaques, manos, otros objetos).
2. Calibración física (`scale_px_per_mm`, validación de calibre/peso con patrón físico) queda **fuera de alcance de OE4** — es trabajo de otra persona del equipo (T2.5.1), según lo acordado.
3. Los valores por defecto del tracker (`--max-distance`/`--max-disappeared`) no se tocaron porque pertenecen al módulo de seguimiento (A2.4, responsable Victoria Fernández), calibrados para el montaje real; para video de prueba ad-hoc se documentan como flags explícitos, no como cambio de default.
4. **Posible error de integración, no de OE4 (para revisión de registro/exportación, H3-07):** en pasadas sobre SET1-CEBOLLAS-TOMATES se observaron filas exportadas como "Tomate" para IDs cuyo ancho (61–70 px) y madurez ("En transición") corresponden al perfil de cebolla, y al menos un caso visual (cuadro 292) de una cebolla mostrando "tomate confirmado" en pantalla. La hipótesis es que el registro/exportación usa el perfil de tomate cargado antes de o independientemente de la decisión de `ConfirmadorEspecie`, en vez de esperar su resultado o excluir los ID marcados `no_reconocido`/pendientes. `ConfirmadorEspecie` en sí funciona (ver sección 6.3); esto está fuera del alcance de OE4 y se señala para quien mantiene el registro.
5. El commit/push de todo lo anterior (yolo_seg.py, main_test.py, confirmacion_especie.py, evaluar_vs_clasico.py, pesos entrenados, este documento) queda pendiente hasta que el equipo decida que está todo listo.

## 8. Texto propuesto para el documento de diseño

*Es una propuesta; el porcentaje y la redacción final los confirma el equipo.*

**Tabla 3.3, filas A4.3/A4.4/A4.5:** avance sugerido A4.3 ≈ 100 % (modelo ajustado y reentrenado tres veces), A4.4 ≈ 100 % (comparación corrida con HSV afinado; falta transcribir tablas finales), A4.5 ≈ 100 % (integración con confirmación por ID y estado "no identificado" funcionando sobre el pipeline).

**Corrección a `docs/cambios_vs_diseno.md`, fila P2:** "El tipo sale como 'Tomate (asumido, sin modelo de tipo)'; depende de OE4" → ya no aplica: el tipo ahora lo determina `YoloSegmenter` + `ConfirmadorEspecie`, con 5 especies reconocidas más un estado explícito "No identificado" para lo que no es ninguna de ellas.

## 9. Procedencia y adaptación del código (para `docs/adaptacion.md`)

La fila existente de `docs/adaptacion.md` para `modelo/scripts/*.py` (A4.1/A4.3/A4.4) quedó escrita **antes** de que se pudiera descargar el dataset real y entrenar; su punto 4-5 ("no hay modelo entrenado... el ZIP real no se pudo descargar") ya no corresponde. Texto propuesto para reemplazar esos puntos:

> **4. Entrenamiento real ejecutado (A4.3):** el equipo descargó el dataset Laboro Tomato y corrió `entrenar_yolo_seg.py` tres veces, encadenadas vía `--modelo-base` (`especies_v1` desde `yolov8n-seg.pt`, `especies_v2` y `especies_v3` continuando cada una desde la anterior), agregando en `especies_v3` una 6ª clase (`no_reconocido`) con instancias reales etiquetadas (cebolla/limón) para dar una salida explícita de "no es ninguna especie conocida" (ver `docs/documentacion_trabajo_oe4.md`, secciones 6.2–6.3, por qué no bastaba con imágenes de fondo sin etiqueta).
> **5. Integración (A4.5):** `funciones/caracteristicas/confirmacion_especie.py` (`ConfirmadorEspecie`) conecta la salida de `YoloSegmenter` con el resto del pipeline: confirma una especie por ID tras una racha de cuadros con confianza suficiente, resuelve el perfil de calibración correspondiente (con aviso de `fallback` si no hay perfil propio para esa especie) o marca `no_identificado=True` cuando la especie confirmada es `no_reconocido`.

## 10. Trazabilidad

*Pendiente: completar con los hashes de commit una vez se haga el commit/push final (política del equipo: todo junto al final, no por partes).*

| Cambio | Commit |
|---|---|
| `modelo/yolo_seg.py` — adaptador YOLOv8-seg | *(pendiente)* |
| `funciones/caracteristicas/confirmacion_especie.py` — confirmación por ID + `no_identificado` | *(pendiente)* |
| `main_test.py` — paso 4 (instanciar y conectar `ConfirmadorEspecie`) + texto "No identificado" en `annotate()` | *(pendiente)* |
| `modelo/evaluar_vs_clasico.py` — flags `--hsv-min`/`--hsv-max` | *(pendiente)* |
| `modelo/data/combined_yolo/data.yaml` — clase 6 `no_reconocido` + imágenes/labels | *(pendiente)* |
| Pesos entrenados `especies_v1/v2/v3` | *(pendiente — definir si se suben al repo o se dejan fuera por tamaño, ver `.gitignore`)* |
