# Pruebas de controles y avisos de la interfaz web (T3.6.2)

**Actividad:** A3.6 · **Tarea:** T3.6.2 — controles de sesión y avisos de incidencias · **Requisitos:** RF8, RF11, RNF5
**Responsable:** Cristóbal Fuentes

## Qué se probó y cómo

La prueba llama a la API HTTP de `web/server.py` (mismas rutas que usa el navegador) y verifica el estado
que devuelve `/api/estado`. Es repetible:

```bash
python -m web.server --puerto 8123
python test/web/casos_controles_t362.py --puerto 8123
```

El script genera sus archivos de prueba en una carpeta temporal a partir de
`dataset/videos/tomates_sabana_gris_1.mp4` (video corto de 60 cuadros, archivo corrupto, video truncado al 30 %
e imagen corrupta). No agrega archivos al repositorio.

## Resultado: 15 de 15 verificaciones OK

| # | Caso | Resultado esperado | Estado |
|---|---|---|---|
| 1 | Iniciar sin fuente | Se rechaza con mensaje | OK |
| 2 | Pausar o detener sin sesión | Se rechaza ("No hay una sesión en curso") | OK |
| 3 | Foto de ejemplo | Termina y deja un registro | OK |
| 4 | Video completo (60 cuadros) | Termina sin interrupción | OK |
| 5 | Video corrupto | Queda *Interrumpido*, causa "No se pudo abrir la fuente" | OK |
| 6 | Video truncado (120 de 421 cuadros) | Queda *Interrumpido*, causa "Archivo incompleto" | OK (corregido) |
| 7a | Imagen corrupta + imagen válida en cola | La mala queda en *Error*, la buena se procesa | OK |
| 7b | Nombre en la incidencia de la imagen mala | Nombre original (`mala.png`) | OK (corregido) |
| 8 | Cámara inexistente | Queda *Interrumpido* | OK |
| 9a | Pausa en medio de un video | Los cuadros no avanzan | OK |
| 9b | Continuar tras la pausa | El video llega al final (60 cuadros) | OK |
| 10 | Detener a mitad y exportar | Conserva lo registrado; CSV disponible | OK |
| 11 | Repetir | Cola en espera, sin resultados | OK |
| 12 | Cola con un archivo malo en medio | El resto se procesa (Listo, Interrumpido, Listo) | OK |
| 13 | CSV tras la interrupción | Se puede exportar | OK |

## Fallos encontrados y corregidos

Ambos se encontraron en la primera corrida (antes de corregir) y se corrigieron solo en `web/motor.py`.

1. **Video truncado tomado como fin normal (RF11).** Un video que declara 421 cuadros pero se corta en 120
   terminaba como *Listo*, sin aviso. `VideoSource` (`funciones/acq.py`) no distingue ambos casos porque la
   lectura falla igual. Ahora el motor contrasta los cuadros leídos con los que declara el archivo
   (`CAP_PROP_FRAME_COUNT`) y, si faltan más de 2 % (mínimo 2 cuadros), registra la incidencia
   "Archivo incompleto: se leyeron X de Y cuadros" y deja la fuente como *Interrumpido*.
   - No se modificó `acq.py`, que es un módulo compartido con el resto del equipo.
   - Verificado sin falsos avisos: los 5 videos del dataset declaran exactamente los cuadros que se leen
     (421, 407, 348, 275 y 387).
2. **Nombre temporal en la incidencia de imagen.** El aviso decía "fuente_4.png" en vez del nombre del
   archivo del usuario. Ahora usa el nombre original, igual que ya hacía el caso de video.

## Límites de esta prueba

- **No se probó con una cámara real**, ni su desconexión en vivo. El caso 8 usa un índice de cámara
  inexistente, que cubre "no se pudo abrir", pero no "se perdió la señal a mitad de sesión".
- **No se midió** el riesgo de acumulación de incidencias si todos los cuadros fallan al procesarse
  (`_procesar_video`, captura de excepción por cuadro): no apareció con estos videos, pero no se forzó.
- Un archivo que no se puede abrir se rotula con el estado `PERDIDA_DE_SENAL`, nombre pensado para cámaras;
  la causa mostrada al usuario ("No se pudo abrir la fuente") sí es correcta. Cambiar el rótulo implicaría
  tocar `acq.py`, por eso se deja anotado y no se modificó.
- La prueba verifica el estado de la API, no la pantalla: cómo se ven los avisos en el navegador se
  comprueba a mano (ver el manual de usuario, sección "Resultados").
