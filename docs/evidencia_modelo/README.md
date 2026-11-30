# Evidencia — Modelo de reconocimiento de tipo (OE4)

Carpeta nueva (no existía): los demás bloques (`docs/evidencia/`, `docs/evidencia_segmentacion/`,
`docs/evidencia_tracking/`, `docs/evidencias_video/`) ya tienen su carpeta de evidencia; OE4 todavía
no, y AD6 señala justamente eso como pendiente ("los cinco integrantes publicaron evidencias de sus
bloques — falta confirmar quién compiló"). Esta carpeta es la de Fernando/OE4 para ese paquete.

Las corridas reales (entrenamiento, evaluación, video de prueba) se hicieron en el equipo de
Fernando, no en este entorno — por eso aquí van **instrucciones de qué guardar y dónde**, no los
archivos en sí. Completar esta lista antes de empaquetar la entrega (AD6):

## Checklist de archivos a copiar aquí

- [ ] **`evaluar_vs_clasico_v1.json`, `_v2.json`, `_v3.json`** — salida de
      `python modelo/evaluar_vs_clasico.py --data ... --hsv-min 0 70 40 --hsv-max 10 255 255`
      para cada versión del modelo (A4.4). Hoy esas tres corridas solo existen como texto pegado
      en el chat con Claude; guardarlas como JSON real aquí.
- [ ] **`captura_cebolla_v2_frutilla.png`** — la captura ya tomada donde v2 clasifica un limón
      como "frutilla confirmado" (evidencia de por qué no bastaba con imágenes de fondo, sección
      6.2 de `docs/documentacion_trabajo_oe4.md`).
- [ ] **`captura_cebolla_v3_no_identificado.png`** — equivalente una vez validado v3: mismo objeto,
      mostrando "No identificado".
- [ ] **`tracking_tomates_default_vs_ajustado.png` (o .mp4 corto)** — comparación del parpadeo de
      ID en `SET1-SOLO-TOMATES.mp4` con los valores por defecto del tracker vs. con
      `--max-distance 150 --max-disappeared 25`.
- [ ] **`especies_v3_resultados.txt`** — log de entrenamiento de `especies_v3` (igual al de v1/v2
      ya compartido), con la ruta real verificada de los pesos (`dir`/`ls`, ver nota en
      `docs/documentacion_trabajo_oe4.md` sección 4 sobre la ruta duplicada que imprime el script).
- [ ] **`clase_no_reconocido_muestras/`** (opcional, 4–6 imágenes) — ejemplos de los 140 cuadros
      etiquetados para la clase 6, para mostrar de dónde salió el dataset de "no reconocido".

## Qué ya está listo (no son evidencia visual, pero son el trabajo en sí)

- `modelo/yolo_seg.py`, `funciones/caracteristicas/confirmacion_especie.py`,
  `modelo/evaluar_vs_clasico.py` (con flags HSV), parche de `main_test.py` — entregados por chat,
  pendientes de commit junto con todo lo demás (política del equipo: al final).
- `docs/documentacion_trabajo_oe4.md` — informe de esta actividad (T5.4.1), con la narrativa
  completa de v1→v2→v3 y las decisiones tomadas.

## Para AD6 (compilación del paquete final)

Esta carpeta cubre la parte de OE4. La compilación completa del paquete para AULA sigue
coordinándose con el resto del equipo (quién junta las 5 carpetas de evidencia, el informe final
A5.4 y el video A5.5) — no es algo que se resuelva solo desde este bloque.
