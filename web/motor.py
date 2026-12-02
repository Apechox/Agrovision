"""
MOTOR DE LA INTERFAZ WEB

Procesa con YOLO las fuentes que recibe del navegador. Aquí vive el
estado (la cola de archivos, el último resultado, la zona de medición) y el servidor HTTP
(`web/server.py`) solo lo lee y le pasa las órdenes del navegador.
No hay lógica de visión propia: se apoya en `funciones/inspeccion.py` (para medir) y en
`funciones/registro.py` (una fila por tomate y exportación a CSV).

Cola: se pueden cargar varios archivos. Cada archivo se procesa uno tras otro con su propia
sesión de registro (sus IDs de tracking no se mezclan con los de otro archivo) y al guardar
se exporta un solo CSV con las filas de toda la cola.

Concurrencia: un hilo de procesamiento escribe el estado; los hilos HTTP lo leen. Todo acceso
al estado compartido pasa por `self.lock`.
"""

import json
import tempfile
import threading
import time
from collections import Counter
from pathlib import Path

import cv2

from funciones.acq import SourceState, VideoSource
from interfaz.pipeline import leer_imagen
from funciones.caracteristicas.calib import Calibrator
from modelo.yolo_seg import YoloSegmenter
from web.inspeccion import CONFIG_CALIB, PESOS, InspeccionYOLO, observaciones_actuales
from funciones.registro import SessionRegistry, exportar_sesiones

RAIZ = Path(__file__).resolve().parent.parent
MUESTRA = RAIZ / "dataset" / "fotos" / "summerlast.png"

EXT_IMAGEN = {".png", ".jpg", ".jpeg", ".bmp"}
EXT_VIDEO = {".mp4", ".avi", ".mov", ".mkv"}
PERIODO_CUADRO = 1 / 25  # ritmo de reproducción, no velocidad de la cinta

# Hay dos juegos de estados y conviene no confundirlos: los de abajo describen a la interfaz
# completa (lo que se ve en la etiqueta de arriba) y los siguientes, a cada archivo de la cola.
ESPERANDO, LISTO, PROCESANDO, RESULTADO = "ESPERANDO", "LISTO", "PROCESANDO", "RESULTADO"
EN_ESPERA, EN_PROCESO, TERMINADO, INTERRUMPIDO, DETENIDO, ERROR = (
    "En espera", "Procesando", "Listo", "Interrumpido", "Detenido", "Error")

ROI_MIN = 20  # lado mínimo de la zona de medición, en px
CONFIG_INTERFAZ = CONFIG_CALIB.parent / "interfaz.json"  # zona guardada (RF10)
DISTANCIA_MIN_CM, DISTANCIA_MAX_CM = 10, 500
# Una "fuente" es una tupla (tipo, valor, nombre). Las fotos se distinguen de los videos solo
# por la extensión del archivo, no abrimos nada para saberlo.
def _es_imagen(fuente):
    return fuente[0] == "archivo" and fuente[1].suffix.lower() in EXT_IMAGEN


# Una sola instancia de Motor vive mientras el servidor esté arriba. Los hilos HTTP la leen y
# un hilo aparte procesa; por eso casi todo método toma `self.lock` antes de tocar el estado.
class Motor:
    def __init__(self):
        self.lock = threading.RLock()
        self.carpeta_tmp = Path(tempfile.mkdtemp(prefix="agrovision_"))
        self.estado = ESPERANDO
        self.mensaje = "Esperando imagen/video"
        self.cola = []              # [{"fuente": (tipo, valor, nombre), "estado": str, "sesion": SesionRegistro|None}]
        self.sesion = None          # sesión del archivo en proceso (o la última)
        self.ultimo = None          # ResultadoCuadro más reciente
        self.frame_id = 0
        self.cuadros = 0
        self.t_inicio = 0.0
        self.interrumpida = False
        self.pausada = False        # el hilo sigue vivo y espera; al continuar sigue en el mismo cuadro
        self._t_pausa = 0.0
        self._mensaje_previo = ""
        self.detener_ev = threading.Event()
        self.hilo = None
        self.segmentador = None
        self.lock_modelo = threading.Lock()
        self.roi = None  # None usa el rectángulo original de calibración, igual que la consola.
        self._seleccionar_calibracion(None)
        self.frame_vista = None
        self.foto_vista = False
        self._n_archivo = 0         # para nombres únicos de subida
        self._n_sesion = 0          # para ids únicos de sesión
        self._lote = None

    # -------------------------------------------------------------- cola
    # "Ocupado" = hay una sesión corriendo; incluso en pausa, porque el hilo sigue vivo esperando.
    def _ocupado(self):
        return self.hilo is not None and self.hilo.is_alive()

    # El navegador manda el archivo crudo y lo guardamos en una carpeta temporal con un nombre
    # nuestro (fuente_1, fuente_2...). Así no dependemos del nombre original, que puede traer
    # tildes o repetirse; el nombre que ve el usuario se guarda aparte, en la fuente.
    def ruta_subida(self, nombre):
        with self.lock:
            self._n_archivo += 1
            return self.carpeta_tmp / f"fuente_{self._n_archivo}{Path(nombre).suffix.lower()}"

    def _agregar(self, fuente):
        if any(it["fuente"][0] == "camara" for it in self.cola):
            return False, "La cámara no admite cola: vacía la cola para usar archivos"
        self.cola.append({"fuente": fuente, "estado": EN_ESPERA, "sesion": None})
        # La vista previa tiene sus propios IDs y nunca escribe en la sesión.
        if not self._ocupado():
            self._mirar(fuente)
            self.estado = LISTO
            self.mensaje = f"{len(self.cola)} archivo(s) en la cola. Presiona Iniciar."
        return True, f"Agregado a la cola: {fuente[2]} ({len(self.cola)} en total)"

    def fijar_archivo(self, ruta, nombre):
        suf = Path(nombre).suffix.lower()
        if suf not in EXT_IMAGEN | EXT_VIDEO:
            return False, f"Formato no soportado: {suf or 'sin extensión'}"
        with self.lock:
            return self._agregar(("archivo", Path(ruta), Path(nombre).name))

    def fijar_muestra(self):
        if not MUESTRA.exists():
            return False, "No se encontró la foto de ejemplo del dataset"
        with self.lock:
            return self._agregar(("archivo", MUESTRA, MUESTRA.name))

    def fijar_camara(self, n):
        with self.lock:
            if self._ocupado():
                return False, "Detén la sesión antes de cambiar la fuente"
            if self.cola:
                return False, "Vacía la cola antes de usar la cámara"
            self.cola.append({"fuente": ("camara", int(n), f"Cámara {int(n)}"), "estado": EN_ESPERA, "sesion": None})
            self._seleccionar_calibracion(None)
            self.frame_vista = None
            self.estado, self.mensaje = LISTO, f"Cámara {int(n)} lista. Presiona Iniciar."
            return True, self.mensaje

    def quitar(self, i):
        with self.lock:
            if not 0 <= i < len(self.cola):
                return False, "Ese archivo no está en la cola"
            if self.cola[i]["estado"] == EN_PROCESO:
                return False, "No se puede quitar el archivo que se está procesando: detén la sesión"
            nombre = self.cola.pop(i)["fuente"][2]
            self._tras_cambio_de_cola()
            return True, f"Quitado de la cola: {nombre}"

    def mover(self, de, a):
        """Cambia el orden de análisis: mueve el archivo `de` a la posición `a`.
        Solo se puede mover un archivo que sigue en espera."""
        with self.lock:
            n = len(self.cola)
            if not (0 <= de < n and 0 <= a < n):
                return False, "Posición inválida"
            if self.cola[de]["estado"] != EN_ESPERA:
                return False, "Solo se puede reordenar un archivo que sigue en espera"
            if de != a:
                self.cola.insert(a, self.cola.pop(de))
            return True, f"Orden actualizado: {self.cola[a]['fuente'][2]} ahora es el n.º {a + 1}"

    def vaciar(self):
        with self.lock:
            if self._ocupado():
                return False, "Detén la sesión antes de vaciar la cola"
            self.cola.clear()
            self._tras_cambio_de_cola()
            return True, "Cola vacía"

    def _tras_cambio_de_cola(self):
        if not self.cola:
            self._seleccionar_calibracion(None)
            self.sesion, self.ultimo, self.frame_vista, self._lote = None, None, None, None
            self.frame_id = self.cuadros = 0
            self.interrumpida = False
            self.estado, self.mensaje = ESPERANDO, "Esperando imagen/video"
        elif not self._ocupado():
            self.sesion = next((it["sesion"] for it in reversed(self.cola) if it["sesion"]), None)

    def _seleccionar_calibracion(self, nombre):
        self.nombre_fuente = nombre
        self.calibrador = Calibrator(CONFIG_CALIB, nombre)
        self.roi_calibrada = tuple(self.calibrador.valid_roi)
        self.distancia_cm = self.calibrador.camera_height_mm / 10
        self.calibracion = "Calibrado" if self.calibrador.validated else "Estimado (calibración pendiente de validar)"
        if self.calibrador.montaje:
            self.calibracion += f" · {self.calibrador.montaje} · {self.calibrador.scale_px_per_mm:.4f} px/mm"

    def _mirar(self, fuente):
        """Muestra el primer cuadro de la fuente recién agregada para poder ajustar la zona
        antes de iniciar (no toca el registro)."""
        self._seleccionar_calibracion(fuente[2])
        self.foto_vista = _es_imagen(fuente)
        self.frame_vista = self.ultimo = None
        self.frame_id += 1
        frame = None
        try:
            if _es_imagen(fuente):
                frame = leer_imagen(fuente[1])
            elif fuente[0] == "archivo":
                cap = cv2.VideoCapture(str(fuente[1]))
                try:
                    ok, frame = cap.read()
                    frame = frame if ok else None
                finally:
                    cap.release()
        except Exception:  # noqa: BLE001  la vista previa es opcional; el error real saldrá al iniciar
            frame = None
        if frame is not None:
            self.frame_vista = frame
            self._previsualizar()

    def _modelo(self):
        if self.segmentador is None:
            self.segmentador = YoloSegmenter(PESOS)
        return self.segmentador

    def _previsualizar(self):
        """Reprocesa el cuadro de vista previa con la configuración actual (sin tocar el registro)."""
        try:
            pipeline = InspeccionYOLO(self._modelo(), self.lock_modelo, self.nombre_fuente, self.foto_vista, self.calibrador)
            self._configurar(pipeline, self.frame_vista)
            self.ultimo = pipeline.procesar(self.frame_vista)
            self.frame_id += 1
        except Exception as exc:  # noqa: BLE001
            return False, str(exc)
        return True, ""

    # ------------------------------------- calibración: distancia cámara-superficie
    def fijar_distancia(self, cm):
        """Guarda la distancia cámara-superficie en config/calib.json (clave camera_height_mm).
        Al cambiarla, la calibración queda pendiente de verificación (RF10): la escala px/mm NO se
        recalcula sola, hay que volver a medir con el patrón (T2.5.1)."""
        try:
            cm = float(cm)
        except (TypeError, ValueError):
            return False, "La distancia debe ser un número"
        if not DISTANCIA_MIN_CM <= cm <= DISTANCIA_MAX_CM:
            return False, f"La distancia debe estar entre {DISTANCIA_MIN_CM} y {DISTANCIA_MAX_CM} cm"
        with self.lock:
            if self._ocupado():
                return False, "Termina la sesión antes de cambiar la calibración"
            if abs(cm - self.distancia_cm) < 1e-9:
                return True, f"Sin cambios: la distancia ya es {cm:g} cm"
            try:
                try:
                    config = json.loads(Path(CONFIG_CALIB).read_text(encoding="utf-8"))
                except FileNotFoundError:
                    config = {}
                mm = round(cm * 10, 1)
                destino = config["montajes"][self.calibrador.montaje] if self.calibrador.montaje else config
                destino["camera_height_mm"] = int(mm) if mm == int(mm) else mm  # 900, no 900.0
                destino["validated"] = False  # cambió la geometría: pendiente de verificación
                tmp = Path(str(CONFIG_CALIB) + ".tmp")
                tmp.write_text(json.dumps(config, indent=4, ensure_ascii=False) + "\n", encoding="utf-8")
                tmp.replace(CONFIG_CALIB)
            except (OSError, ValueError) as exc:
                return False, f"No se pudo guardar config/calib.json: {exc}"
            self._seleccionar_calibracion(self.nombre_fuente)
            if self.frame_vista is not None:
                self._previsualizar()
            return True, (f"Distancia guardada: {cm:g} cm. Calibración pendiente de verificación: "
                          "la escala px/mm no se recalcula sola.")

    # ------------------------------------- configuración guardada (RF10)
    def guardar_config(self):
        """Guarda la zona de medición y la distancia cámara-superficie en config/interfaz.json.

        Guardar no toca config/calib.json. La escala px/mm no se guarda: la gestiona el equipo
        de calibración (A2.5).
        """
        with self.lock:
            dim = self._dim_cuadro()
            datos = {
                "version": 2,
                "guardado": time.strftime("%Y-%m-%d %H:%M:%S"),
                "zona": list(self.roi) if self.roi is not None else None,
                "resolucion_zona": list(dim) if (dim and self.roi is not None) else None,
                "distancia_cm": self.distancia_cm,
                "montaje": self.calibrador.montaje,  # cada montaje (SET1, SET2) tiene su distancia
            }
            try:
                CONFIG_INTERFAZ.parent.mkdir(parents=True, exist_ok=True)
                tmp = Path(str(CONFIG_INTERFAZ) + ".tmp")
                tmp.write_text(json.dumps(datos, indent=4, ensure_ascii=False) + "\n", encoding="utf-8")
                tmp.replace(CONFIG_INTERFAZ)  # se reemplaza completo: nunca queda un archivo a medias
            except OSError as exc:
                return False, f"No se pudo guardar la configuración: {exc}"
            return True, f"Configuración guardada en {CONFIG_INTERFAZ.name} ({datos['guardado']})"

    def cargar_config(self):
        """Recupera la zona y la distancia. También acepta archivos antiguos que solo traen la zona.
        Si la distancia guardada es distinta, se aplica igual que con el botón Aplicar."""
        with self.lock:
            if self._ocupado():
                return False, "Termina la sesión antes de cargar la configuración"
            try:
                datos = json.loads(CONFIG_INTERFAZ.read_text(encoding="utf-8"))
                zona = datos["zona"]
                guardada = datos.get("resolucion_zona")
                distancia = datos.get("distancia_cm")
                if distancia is not None and not isinstance(distancia, (int, float)):
                    raise ValueError("distancia")
                if zona is not None and not (isinstance(zona, list) and len(zona) == 4):
                    raise ValueError("zona")
                if guardada is not None and not (isinstance(guardada, list) and len(guardada) == 2):
                    raise ValueError("resolución")
            except FileNotFoundError:
                return False, "Todavía no hay una configuración guardada"
            except (OSError, ValueError, KeyError, TypeError):
                return False, "El archivo de configuración está dañado o incompleto"
            aviso_distancia = ""
            if distancia is not None:
                # No se copia la distancia de un montaje a otro: son geometrías distintas.
                if datos.get("montaje") != self.calibrador.montaje:
                    aviso_distancia = " La distancia no se aplicó: se guardó para otro montaje."
                else:
                    ok, msg = self.fijar_distancia(distancia)
                    if not ok:
                        return False, msg
                    if not msg.startswith("Sin cambios"):
                        aviso_distancia = f" {msg}"
            ok, msg = self.restablecer_roi() if zona is None else self.fijar_roi(*zona)
            if not ok:
                return False, msg
            dim = self._dim_cuadro()
            aviso = ""
            if zona is not None and dim and guardada and list(dim) != guardada:
                aviso = f" Zona guardada para {guardada[0]}×{guardada[1]} px. Revisa la resolución."
            return True, "Configuración cargada." + aviso_distancia + aviso

    # ------------------------------------------------- zona de medición (ROI)
    def _roi_efectivo(self, ancho, alto):
        """Zona vigente para un cuadro de ancho×alto: la zona calibrada si no se personalizó;
        si se personalizó para otra resolución, se recorta a este cuadro."""
        if self.roi is None:
            return self.roi_calibrada
        x, y, w, h = self.roi
        x = min(max(x, 0), max(ancho - 1, 0))
        y = min(max(y, 0), max(alto - 1, 0))
        return (x, y, max(1, min(w, ancho - x)), max(1, min(h, alto - y)))

    def _configurar(self, pipeline, cuadro, sesion=None):
        alto, ancho = cuadro.shape[:2]
        roi = self._roi_efectivo(ancho, alto)
        cal = pipeline.calibrador
        cal.valid_roi = list(roi)
        if sesion is not None:
            validada = "sí" if cal.validated else "no"
            sesion.version_calibracion = (f"px_per_mm={cal.scale_px_per_mm}; validada={validada}; "
                                         f"roi={list(roi)}; dist_cm={self.distancia_cm:g}")

    def _dim_cuadro(self):
        """(ancho, alto) del último cuadro mostrado, o None si aún no hay ninguno."""
        if self.ultimo is None:
            return None
        alto, ancho = self.ultimo.anotado.shape[:2]
        return ancho, alto

    def _roi_cambiado(self, descripcion):
        if self._ocupado():
            if self.sesion:
                self.sesion.incidencia("Configuración", f"Zona de medición cambiada durante la sesión a {descripcion}")
            return True, "Zona actualizada (se aplica al video en curso)"
        if self.frame_vista is None:
            return True, "Zona actualizada"
        ok, msg = self._previsualizar()
        if not ok:
            return False, f"No evaluable con esa zona: {msg}"
        return True, "Vista previa actualizada. Presiona Iniciar para registrar con esta zona."

    def fijar_roi(self, x, y, ancho, alto):
        try:
            x, y, ancho, alto = (int(v) for v in (x, y, ancho, alto))
        except (TypeError, ValueError):
            return False, "Zona inválida: se esperan 4 números enteros"
        if ancho < ROI_MIN or alto < ROI_MIN or x < 0 or y < 0:
            return False, f"La zona debe empezar en 0 o más y medir al menos {ROI_MIN} px por lado"
        with self.lock:
            dim = self._dim_cuadro()
            if dim and (x + ancho > dim[0] or y + alto > dim[1]):
                return False, f"La zona se sale de la imagen ({dim[0]}×{dim[1]} px)"
            self.roi = (x, y, ancho, alto)
            return self._roi_cambiado(str([x, y, ancho, alto]))

    def restablecer_roi(self):
        """Restaura la zona calibrada que usa la consola."""
        with self.lock:
            self.roi = None
            return self._roi_cambiado("zona calibrada")

    # ------------------------------------------------------------ control
    def iniciar(self):
        with self.lock:
            if not self.cola:
                return False, "Primero agrega una fuente (archivos, cámara o foto de ejemplo)"
            if self._ocupado():
                return False, "Ya hay una sesión en curso"
            if not any(it["estado"] == EN_ESPERA for it in self.cola):
                return False, "No quedan archivos en espera. Usa Repetir para reprocesar la cola."
            try:
                self._modelo()
            except Exception as exc:
                self.mensaje = f"No se pudo cargar YOLO ({PESOS.name}). Revisa los pesos y las dependencias: {exc}"
                return False, self.mensaje
            if self._lote is None:
                self._lote = time.strftime("S%Y%m%d_%H%M%S")
            self.cuadros, self.t_inicio = 0, time.perf_counter()
            self.interrumpida = self.pausada = False
            self.estado, self.mensaje = PROCESANDO, "Procesando…"
            self.detener_ev = threading.Event()
            self.hilo = threading.Thread(target=self._trabajador, args=(self.detener_ev,), daemon=True)
            self.hilo.start()
            return True, "Procesando…"

    def detener(self):
        """Termina la sesión: lo ya registrado se conserva y el archivo en curso queda 'Detenido'."""
        with self.lock:
            if self._ocupado():
                self.pausada = False
                self.detener_ev.set()
                self.mensaje = "Deteniendo…"
                return True, self.mensaje
            return False, "No hay una sesión en curso"

    def alternar_pausa(self):
        """Pausa el análisis o lo continúa desde el mismo cuadro (no reinicia nada)."""
        with self.lock:
            if not self._ocupado() or self.detener_ev.is_set():
                return False, "No hay una sesión en curso"
            if not self.pausada:
                self.pausada, self._t_pausa = True, time.perf_counter()
                self._mensaje_previo = self.mensaje
                self.mensaje = "En pausa. Presiona S para continuar."
                return True, self.mensaje
            self.pausada = False
            self.t_inicio += time.perf_counter() - self._t_pausa  # la pausa no cuenta para los FPS
            self.mensaje = self._mensaje_previo
            return True, "Continuando el análisis"

    def _esperar_pausa(self, detener):
        while self.pausada and not detener.is_set() and self._vigente(detener):
            detener.wait(0.1)

    def repetir(self):
        """Descarta los resultados y deja toda la cola de nuevo en espera."""
        with self.lock:
            self.detener_ev.set()
            self.detener_ev = threading.Event()  # el hilo viejo queda descartado y no contamina
            for it in self.cola:
                it["estado"], it["sesion"] = EN_ESPERA, None
            self.sesion, self.ultimo, self._lote = None, None, None
            self.frame_id = self.cuadros = 0
            self.interrumpida = self.pausada = False
            if self.cola:
                self._mirar(self.cola[0]["fuente"])
            self.estado = LISTO if self.cola else ESPERANDO
            self.mensaje = (f"{len(self.cola)} archivo(s) en la cola. Presiona Iniciar."
                            if self.cola else "Esperando imagen/video")
            return True, self.mensaje

    def cerrar(self):
        self.detener_ev.set()

    # ------------------------------------------------------ procesamiento
    def _vigente(self, detener):
        return self.detener_ev is detener

    def _trabajador(self, detener):
        """Procesa, uno tras otro, los archivos de la cola que están en espera."""
        try:
            while not detener.is_set():
                self._esperar_pausa(detener)  # también entre archivo y archivo de la cola
                if detener.is_set():
                    break
                with self.lock:
                    # Siempre tomamos el primero que siga en espera, así da lo mismo si alguien
                    # quita o reordena la cola mientras se procesa otro archivo.
                    item = next((it for it in self.cola if it["estado"] == EN_ESPERA), None)
                    if item is None or not self._vigente(detener):
                        break
                    self._n_sesion += 1
                    nombre = item["fuente"][2]
                    sesion = SessionRegistry(f"{self._lote}-{self._n_sesion}", nombre, "")
                    item["estado"], item["sesion"] = EN_PROCESO, sesion
                    self.sesion, self.interrumpida = sesion, False
                    self._seleccionar_calibracion(nombre)
                    self.frame_vista = None
                    self.foto_vista = _es_imagen(item["fuente"])
                    pipeline = InspeccionYOLO(self._modelo(), self.lock_modelo, nombre, self.foto_vista, self.calibrador)
                    hechos = sum(1 for it in self.cola if it["estado"] != EN_ESPERA)
                    self.mensaje = f"Procesando {nombre} ({hechos} de {len(self.cola)})…"
                if _es_imagen(item["fuente"]):
                    self._procesar_imagen(item, pipeline, sesion, detener)
                else:
                    self._procesar_video(item, pipeline, sesion, detener)
        finally:
            with self.lock:
                if self._vigente(detener):
                    self.pausada = False
                    if self.estado == PROCESANDO:
                        self.estado = RESULTADO
                    if detener.is_set():
                        self.mensaje = "Sesión detenida"
                    elif not self.mensaje.startswith(("Fuente interrumpida", "Error")):
                        listos = sum(1 for it in self.cola if it["estado"] == TERMINADO)
                        self.mensaje = f"Cola procesada: {listos} de {len(self.cola)} archivo(s) completos"

    def _procesar_imagen(self, item, pipeline, sesion, detener):
        ruta = item["fuente"][1]
        frame = leer_imagen(ruta)
        with self.lock:
            if not self._vigente(detener):
                return
            if frame is None:  # error de lectura (sección 6.1): se marca y se sigue con el resto
                # Se informa el nombre que eligió el usuario, no el de la copia temporal (fuente_N.ext).
                nombre = item["fuente"][2]
                sesion.incidencia("Fuente", f"No se pudo leer la imagen {nombre}")
                item["estado"] = ERROR
                self.mensaje = f"Error de lectura en {nombre}"
                return
            self.frame_vista = frame
            self.foto_vista = True
            self._configurar(pipeline, frame, sesion)
        try:
            resultado = pipeline.procesar(frame)
        except Exception as exc:  # noqa: BLE001  error de procesamiento: "No evaluable"
            with self.lock:
                if self._vigente(detener):
                    sesion.incidencia("Procesamiento", f"No evaluable: {exc}")
                    item["estado"] = ERROR
            return
        self._aplicar(resultado, pipeline, {"frame_idx": 1, "timestamp": time.time()}, sesion, detener)
        with self.lock:
            if self._vigente(detener):
                sesion.confirmar_ausentes(set())
                sesion.cerrar("Confirmado")
                item["estado"] = TERMINADO

    def _procesar_video(self, item, pipeline, sesion, detener):
        tipo, valor, _ = item["fuente"]
        origen = str(valor) if tipo == "archivo" else int(valor)
        fuente = VideoSource(source=origen, session_id=sesion.id_sesion)
        esperados = self._cuadros_esperados(fuente, tipo)
        try:
            while not detener.is_set():
                self._esperar_pausa(detener)  # en pausa no se lee ningún cuadro: al continuar sigue donde quedó
                if detener.is_set():
                    break
                t0 = time.perf_counter()
                estado, meta, cuadro = fuente.read_frame()
                if meta["suspend_observations"]:
                    self._fuente_terminada(estado, meta, sesion, item, detener, esperados)
                    break
                with self.lock:  # recoge la zona también durante el video
                    if not self._vigente(detener):
                        break
                    if self.frame_vista is None:
                        self.frame_vista = cuadro
                    self._configurar(pipeline, cuadro, sesion)
                try:
                    resultado = pipeline.procesar(cuadro)
                except Exception as exc:  # noqa: BLE001
                    with self.lock:
                        if not detener.is_set():
                            sesion.incidencia("Procesamiento",
                                              f"Cuadro {meta['frame_idx']} no evaluable: {exc}")
                            sesion.cerrar("Interrumpido")
                            item["estado"] = ERROR
                            self.mensaje = f"Error al procesar {item['fuente'][2]} con YOLO: {exc}"
                    break
                self._aplicar(resultado, pipeline, meta, sesion, detener)
                # Dormimos solo lo que falte para llegar a unos 25 cuadros por segundo. Si el
                # análisis tarda más que eso no esperamos nada y el video va más lento (la
                # latencia real, RNF2, todavía no se mide). Usamos wait y no sleep para que
                # "Detener" corte la espera al tiro.
                detener.wait(max(0.0, PERIODO_CUADRO - (time.perf_counter() - t0)))
        finally:
            # Pase lo que pase (fin del video, error o Detener) hay que soltar el archivo o la cámara.
            fuente.release()
            with self.lock:
                if self._vigente(detener) and item["estado"] == EN_PROCESO:
                    sesion.cerrar("Cerrado por interrupción del operador" if detener.is_set() else "Cerrado por fin de video")
                    item["estado"] = DETENIDO if detener.is_set() else TERMINADO

    def _aplicar(self, resultado, pipeline, meta, sesion, detener):
        with self.lock:
            if detener.is_set() or not self._vigente(detener):
                return  # sesión descartada con Repetir: no contaminar la siguiente
            # Se avisa solo cuando el tipo ya quedó confirmado y no es tomate, una vez por ID.
            for obj, estado in zip(resultado.objetos, resultado.estados):
                if estado["confirmado"] and not estado["perfil_activo"]:
                    sesion.incidencia("Detección", f"ID {obj['id']} se detectó como de no interés", unica=True)
            resultado.registrar(sesion, pipeline.ev, meta["frame_idx"], meta["timestamp"])
            self.ultimo = resultado
            self.frame_id += 1
            self.cuadros += 1

    @staticmethod
    def _cuadros_esperados(fuente, tipo):
        """Cuadros que el archivo declara tener (0 si no se sabe: cámara o contenedor sin dato).

        VideoSource no distingue un video que termina bien de uno cortado a la mitad: en ambos
        casos la lectura falla igual. Contrastar lo leído con lo declarado es la forma de
        detectar un archivo incompleto (RF11) sin tocar el módulo de adquisición.
        """
        if tipo != "archivo" or fuente.cap is None:
            return 0
        try:
            return max(0, int(fuente.cap.get(cv2.CAP_PROP_FRAME_COUNT)))
        except (TypeError, ValueError):
            return 0

    @staticmethod
    def _archivo_incompleto(leidos, esperados):
        """True si faltan más cuadros que la tolerancia (2 % o 2 cuadros, lo que sea mayor).

        La tolerancia evita falsos avisos: algunos contenedores declaran un total aproximado.
        """
        return esperados > 0 and (esperados - leidos) > max(2, esperados * 0.02)

    def _fuente_terminada(self, estado, meta, sesion, item, detener, esperados=0):
        with self.lock:
            if detener.is_set() or not self._vigente(detener):
                return
            if estado == SourceState.EOF and meta["frame_idx"] > 0:
                if not self._archivo_incompleto(meta["frame_idx"], esperados):
                    self.mensaje = f"Fin de {item['fuente'][2]}"
                    return
                # El archivo terminó antes de lo que declara: no es un fin normal (RF11).
                causa = (f"Archivo incompleto: se leyeron {meta['frame_idx']} de "
                         f"{esperados} cuadros")
                sesion.incidencia("Fuente", causa)
                sesion.cerrar("Interrumpido")
                item["estado"] = INTERRUMPIDO
                self.interrumpida = True  # RF8: lo visible ya no es una observación actual
                self.mensaje = f"Fuente interrumpida: {item['fuente'][2]}. {causa}."
                return
            causa = ("No se pudo abrir la fuente" if meta["frame_idx"] == 0
                     else "Se perdió la señal de la fuente")
            sesion.incidencia("Fuente", f"{causa} ({estado.value})")
            sesion.cerrar("Interrumpido")
            item["estado"] = INTERRUMPIDO
            self.interrumpida = True  # RF8: lo visible ya no es una observación actual
            self.mensaje = f"Fuente interrumpida: {item['fuente'][2]} — {estado.value}. {causa}."

    # ------------------------------------------------------------ lectura
    def _sesiones(self):
        return [it["sesion"] for it in self.cola if it["sesion"]]

    def imagen(self, vista):
        """Devuelve (ndarray, frame_id) de la vista pedida, o (None, id)."""
        with self.lock:
            r = self.ultimo
            if r is None:
                return None, self.frame_id
            img = {"detecciones": r.anotado, "mascara": r.mascara,
                   "limpia": r.mascara_limpia}.get(vista, r.anotado)
            return img, self.frame_id

    def estado_json(self):
        with self.lock:
            ahora = self._t_pausa if self.pausada else time.perf_counter()
            seg = max(ahora - self.t_inicio, 1e-6) if self.t_inicio else 1.0
            # El navegador pregunta esto cada 300 ms (polling), así que acá solo se arman
            # diccionarios simples con lo que ya hay en memoria; nada pesado mientras se tiene el lock.
            obs, reg, inc = [], [], []
            if self.ultimo:
                obs = observaciones_actuales(self.ultimo)
            sesiones = self._sesiones()
            for s in sesiones:
                reg += [{k: v for k, v in f.items() if not k.startswith("_")}
                        for _, f in sorted(s.filas.items())]
                inc += [{"hora": h, "origen": o, "causa": c, "fuente": s.fuente} for h, o, c in s.incidencias]
            dim = self._dim_cuadro()
            roi = list(self._roi_efectivo(*dim)) if dim else None
            cola = [{"i": i, "nombre": it["fuente"][2],
                     "tipo": "cámara" if it["fuente"][0] == "camara" else (
                         "imagen" if _es_imagen(it["fuente"]) else "video"),
                     "estado": it["estado"], "registros": len(it["sesion"].filas) if it["sesion"] else 0}
                    for i, it in enumerate(self.cola)]
            return {
                "estado": self.estado, "mensaje": self.mensaje,
                "cola": cola,
                "sesion": self.sesion.id_sesion if self.sesion else None,
                "cuadros": self.cuadros, "frame_id": self.frame_id,
                "fps": round(self.cuadros / seg, 1) if self._ocupado() else None,
                "ocupado": self._ocupado(), "interrumpida": self.interrumpida, "pausada": self.pausada,
                "calibracion": self.calibracion,
                "calibracion_cfg": {"distancia_cm": self.distancia_cm},
                "modelo": PESOS.name,
                "roi": {"valor": roi, "cuadro": list(dim) if dim else None, "personalizada": self.roi is not None},
                "observaciones": obs, "registro": reg, "incidencias": inc,
                "puede_guardar": any(s.filas for s in sesiones),
            }

    # Para las gráficas solo cuentan los registros definitivos: los provisionales todavía pueden
    # cambiar de valor (el tomate sigue a la vista), así que se informan aparte, sin graficarlos.
    def dashboard_json(self):
        with self.lock:
            sesiones = self._sesiones()
            filas = [f for s in sesiones for f in s.filas_definitivas()]
            total = sum(len(s.filas) for s in sesiones)

            def contar(campo):
                return dict(Counter(f[campo] for f in filas if f.get(campo)))

            return {"definitivos": len(filas), "provisionales": total - len(filas),
                    "madurez": contar("madurez"), "manchas": contar("manchas"),
                    "calibre": contar("calibre")}

    def exportar_csv(self, formato="operador"):
        """Escribe el CSV de toda la cola en una carpeta temporal y devuelve (ok, ruta_o_mensaje).
        formato: 'operador' (para Excel) o 'tecnico' (para procesar con código)."""
        with self.lock:
            sesiones = [s for s in self._sesiones() if s.filas]
            if not sesiones:
                return False, "No hay registros para guardar todavía"
            formato = "tecnico" if formato in ("tecnico", "datos") else "operador"
            ruta = self.carpeta_tmp / f"registro_{self._lote}_{formato}.csv"
            ok, msg = exportar_sesiones(sesiones, ruta, formato)
            if not ok:
                if self.sesion:
                    self.sesion.incidencia("Exportación", msg)
                return False, msg
            return True, ruta
