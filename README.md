# AgroVision

Proyecto de TEL328 para inspeccionar tomates mediante imágenes y videos RGB.
La interfaz web local permite ver detecciones, máscaras e IDs, consultar calibre,
peso estimado, madurez visual y manchas, y exportar los resultados de la sesión.

## Preparar el entorno virtual

Usa Python 3.14 y ejecuta los comandos desde la raíz del repositorio, donde están
las carpetas `web/`, `funciones/` y `config/`.

Crea el entorno una vez por equipo. Actívalo cada vez que abras una terminal para
trabajar en el proyecto.

### Windows con PowerShell

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Si PowerShell bloquea la activación, abre Símbolo del sistema (CMD) en la misma
carpeta y activa el entorno ya creado:

```bat
.venv\Scripts\activate.bat
```

### Linux con Bash

```bash
python3.14 -m venv .venv
source .venv/bin/activate
```

### Instalar dependencias

Con el entorno activado, ejecuta el mismo comando en Windows o Linux:

```bash
python -m pip install -r requirements.txt
```

Incluye Ultralytics y las dependencias de procesamiento. La web utiliza los pesos
versionados en `modelo/pesos/especies_v3_best.pt`.
El servidor web utiliza la biblioteca estándar de Python.

Para salir del entorno virtual, ejecuta `deactivate`.

## Iniciar la interfaz web

Con el entorno activado:

```bash
python -m web.server
```

Abre [AgroVision local](http://127.0.0.1:8000) en el navegador del mismo equipo.
El servidor escucha en `127.0.0.1`. Mantén la terminal abierta durante la sesión.

Si el puerto 8000 está ocupado:

```bash
python -m web.server --puerto 8080
```

En ese caso abre [AgroVision en el puerto 8080](http://127.0.0.1:8080).
Para apagar el servidor, presiona `Ctrl+C` en la terminal.

## Probar con los archivos incluidos

1. Carga `dataset/fotos/summerlast.png` o uno de los cinco archivos
   `dataset/videos/tomates_sabana_gris_1.mp4` a
   `dataset/videos/tomates_sabana_gris_5.mp4`. Puedes arrastrarlos a la página o
   usar el selector de archivos.
2. Presiona **Iniciar** para procesar la fuente. Si cargas varios archivos,
   revisa su orden en la cola.
3. Activa **Modo didáctico** para alternar entre **Detecciones** y **Máscara YOLO**.
   La zona inicial viene de la calibración. Puedes ajustarla en el visor.
4. Consulta el estado de cada ID en **Actuales**. Solo un tomate confirmado con máscara
   válida y centro dentro de la zona activa las medidas y el registro.
5. Abre **Dashboard** para consultar las estadísticas de la sesión o cargar un
   CSV anterior.
6. Usa **Exportar** para descargar los resultados disponibles de la sesión.

**Alcance de la entrega TEL328.** Las pruebas del montaje utilizan fotos y videos
grabados. La captura en vivo mediante webcam, cámara externa o USB y la desconexión
física del dispositivo figuran como **NO APLICA**. La interfaz conserva el selector
de cámara. El [informe de estabilidad y rendimiento](docs/evidencia_a52/README.md)
documenta las pruebas sobre video, la pérdida simulada de señal y la recuperación
de los registros tras un fallo de exportación.

| Tecla | Acción |
|---|---|
| Q | Seleccionar archivos |
| W | Iniciar |
| S | Pausar o continuar |
| E | Exportar |
| R | Repetir |
| D | Abrir o cerrar el dashboard |
| Esc | Cerrar el dashboard o detener el procesamiento |

Los atajos se desactivan mientras escribes en un campo de entrada.

## Dos flujos de inspección para el Hito 3

Desde la raíz del proyecto, sustituye `cinta.mp4` por la ruta del video. El segundo
comando requiere Ultralytics y PyTorch instalados en el entorno.

```bash
python main_test.py cinta.mp4 --segmentador clasico --sin-ventanas --modo prueba --salida-video salidas/clasico.mp4 --salida-csv salidas/clasico.csv
python main_test.py cinta.mp4 --segmentador yolo --modelo-yolo modelo/pesos/especies_v3_best.pt --sin-ventanas --modo prueba --salida-video salidas/yolo.mp4 --salida-csv salidas/yolo.csv
```

En la ejecución por consola, el flujo clásico segmenta por HSV y contornos.
Para la cinta de tomates rojos exige una forma compacta y rojo saturado en al
menos el 65 % del contorno relleno. Los tomates verdes pueden quedar excluidos
y otros objetos rojos de forma similar pueden pasar la regla. YOLO propone la
especie y la máscara por instancia en el cuadro completo.

Ambos flujos mantienen el ID de los objetos detectados. Para medir y registrar
un tomate en video se requieren cinco cuadros consecutivos de evidencia positiva
para ese ID, una máscara válida y el centroide dentro de la zona de medición.
En video se usa el umbral original de YOLO de 0,60. Para un ensayo de sensibilidad
se puede ejecutar el mismo comando con `--confianza-tomate 0.80` y otras rutas de salida. Un descarte se conserva mientras se observa ese ID. Una ausencia, una
contradicción o una predicción débil interrumpen la confirmación de tomate. Las fotos se
evalúan una vez, con la misma regla clásica o con confianza YOLO mínima de 0,80.
Los estados pendientes y de no interés se ven en pantalla. Solo los tomates
admitidos activan calibre, peso, madurez y manchas y generan filas en el CSV.

### Montaje experimental en cinta

Los seis videos del [montaje original](https://github.com/TomasChac/AGROVISION/releases/tag/v1.0.0)
están en `dataset/videos/`. La [referencia manual de las seis pasadas](Anotaciones/README.md)
vincula cada archivo con sus ejemplares anotados y con los cotejos de seguimiento.
En los dos montajes, los 400 mm de ancho corresponden a la banda negra móvil.
Las dimensiones por toma están en `MEDIDAS.txt` del release. Para reproducir
los comandos anteriores con una escena mixta, usa
`dataset/videos/SET1-CEBOLLAS-TOMATES.mp4` como entrada en ambos. Revisa la escala
px/mm de la toma antes de interpretar dimensiones físicas o estimaciones de peso.

## Configuración y resultados

- `config/calib.json` contiene la escala, la zona y las condiciones de calibración.
- `config/perfiles/tomate.json` define los atributos y sus reglas.
- `config/peso_modelo_tomate.json` contiene el modelo de estimación de peso.
- `funciones/segmentación/`, `funciones/tracking/` y
  `funciones/caracteristicas/` contienen los módulos de procesamiento.
- `funciones/registro.py` gestiona el registro y la exportación.
- `interfaz/pipeline.py` conecta el procesamiento con la interfaz web.

El calibre y el peso requieren referencias físicas compatibles con el montaje.
Cambiar la distancia cámara-superficie exige revisar la calibración. Esa distancia
por sí sola no recalcula la escala en píxeles por milímetro. Revisa los estados
provisionales, fuera de rango y no evaluables antes de interpretar las medidas.

## Evidencias del Hito 2

- [Segmentación y resultados](docs/segmentacion.md)
- [Seguimiento y pruebas](docs/tracking/seguimiento.md)
- [Pruebas con los cinco videos](docs/pruebas_video_hito2.md)
- [Desarrollo de la interfaz web](docs/documentacion_trabajo.md)

Las evidencias describen la versión y las condiciones de cada ensayo.
