# PR2 — Prototipo clásico e híbrido: contenido y versión

Revisado el 01/12/2026 (rama `Hito3-CFDC`).
Entregable del plan: *código, entorno, calibración, perfiles, modelo, GUI y exportación CSV*.

| Componente | Dónde está | Estado |
|---|---|---|
| Código (pipeline) | `funciones/` (acq, segmentación, tracking, caracteristicas, registro), `main_test.py` | Funciona (demo T3.7.2 con 2 videos reales) |
| Entorno | `requirements-tracking.txt` (opencv, numpy, scipy); manuales en `docs/manual_instalacion.docx` | Parcial: ver ambigüedad 1 |
| Calibración | `config/calib.json` (`px_per_mm` 0,98) | Sin validar contra pie de metro |
| Perfiles | `config/perfiles/tomate.json` (v1.0) | Solo tomate; `altura_camara_mm` es `null` |
| Modelo | `modelo/` y pesos `especies_v1/v2/v3_best.pt` | Lo integró Fernando por línea de comandos; la interfaz web no lo usa |
| GUI | `web/` e `interfaz/` | Funciona; 23 verificaciones de prueba OK (T3.6.2 y A3.6) |
| Exportación CSV | formatos operador y técnico (`funciones/registro.py`) | Funciona |

## Versión de esta entrega (local)

Commits de Cristóbal en `main`:
1. `85f2fb2` fix(web): detectar video incompleto y nombrar el archivo original en incidencias
2. `17d5543` feat(web): tipo y peso en tablas, configuración guardada (RF10) y textos al día
3. `0382fa4` docs(web): comentarios del código y textos corregidos
4. `560abc6` chore: `requirements.txt` general

## Ambigüedades y brechas

1. **Versión de Python:** el README y el manual piden 3.14; esta verificación se hizo con 3.13.3 y funcionó.
   No se probó con 3.14.
2. **`requirements-tracking.txt` no basta para todo:** su propio comentario dice que la interfaz y YOLO
   requieren otras dependencias. No hay un `requirements.txt` general (RNF1).
3. **El modelo de especie no está en la interfaz web:** PR2 dice "híbrido", pero hoy el híbrido solo corre por línea de comandos.
4. **Test roto de otro integrante:** `test_tracking_kalman.py` importa `funciones.seg` (movido).
5. **Perfiles versionados:** solo existe el de tomate; el plan pide perfiles por especie.
