"""Ensayos de Planning T5.2.1 y T5.2.2. Ejecutar desde la raíz con python -m test.pruebas_a52 DIRECTORIO."""
import argparse
import csv
import hashlib
import json
import platform
import shutil
import subprocess
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

import cv2
import numpy as np
import torch
import ultralytics

from funciones.acq import VideoSource
from web.inspeccion import InspeccionYOLO, PESOS
from web.motor import DETENIDO, INTERRUMPIDO, TERMINADO, Motor

VIDEO = Path("dataset/videos/SET1-CEBOLLAS-TOMATES.mp4")


def exigir(condicion, mensaje):
    if not condicion:
        raise RuntimeError(mensaje)


def iniciar_y_esperar(motor):
    ok, mensaje = motor.iniciar()
    exigir(ok, mensaje)
    motor.hilo.join(timeout=600)
    exigir(not motor.hilo.is_alive(), "La ejecución excedió 600 s")


def rendimiento(motor, salida):
    video = cv2.VideoCapture(str(VIDEO))
    try:
        esperados = int(video.get(cv2.CAP_PROP_FRAME_COUNT))
        dimensiones = [int(video.get(k)) for k in (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT)]
        fps_video = video.get(cv2.CAP_PROP_FPS)
    finally:
        video.release()
    ok, mensaje = motor.fijar_archivo(VIDEO, VIDEO.name)
    exigir(ok, mensaje)
    muestras = []
    leer, procesar, aplicar = VideoSource.read_frame, InspeccionYOLO.procesar, motor._aplicar
    inicio_cuadro = tiempo_proceso = 0.0

    def leer_con_reloj(fuente):
        nonlocal inicio_cuadro
        inicio_cuadro = perf_counter()
        return leer(fuente)

    def procesar_con_reloj(pipeline, frame):
        nonlocal tiempo_proceso
        inicio = perf_counter()
        resultado = procesar(pipeline, frame)
        tiempo_proceso = 1000 * (perf_counter() - inicio)
        return resultado

    def registrar_con_reloj(resultado, pipeline, meta, sesion, detener):
        aplicar(resultado, pipeline, meta, sesion, detener)
        muestras.append((meta["frame_idx"], tiempo_proceso, 1000 * (perf_counter() - inicio_cuadro)))

    with patch.object(VideoSource, "read_frame", leer_con_reloj), \
            patch.object(InspeccionYOLO, "procesar", procesar_con_reloj), \
            patch.object(motor, "_aplicar", registrar_con_reloj):
        inicio = perf_counter()
        iniciar_y_esperar(motor)
        segundos = perf_counter() - inicio
    estado = motor.estado_json()
    exigir(estado["cola"][0]["estado"] == TERMINADO, estado["mensaje"])
    exigir(esperados == 485 and estado["cuadros"] == esperados, "Video incompleto")
    exigir([r[0] for r in muestras] == list(range(1, esperados + 1)), "Salto o duplicado de índice")
    with (salida / "latencia_p01.csv").open("w", newline="") as archivo:
        writer = csv.writer(archivo, lineterminator="\n")
        writer.writerow(["cuadro", "proceso_ms", "lectura_hasta_registro_ms"])
        writer.writerows((i, f"{p:.3f}", f"{r:.3f}") for i, p, r in muestras)
    def percentiles(columna):
        valores = [r[columna] for r in muestras]
        return {f"p{p}": round(float(np.percentile(valores, p)), 3) for p in (50, 95)}
    return dict(video=str(VIDEO), sha256=hashlib.sha256(VIDEO.read_bytes()).hexdigest(),
                resolucion=dimensiones, fps_nominal=fps_video, cuadros=esperados, saltos_de_indice=0,
                duracion_s=round(segundos, 3), fps_efectivos=round(esperados / segundos, 3),
                proceso_ms=percentiles(1), lectura_hasta_registro_ms=percentiles(2),
                estado=estado["cola"][0]["estado"], registros=len(estado["registro"]))


def incidencias(motor):
    # El motor abre una cámara (índice entero). Solo se sustituye el dispositivo
    # de OpenCV: entrega imágenes reales de P01 y pierde la señal en el cuadro 201.
    abrir = cv2.VideoCapture
    limite = 200

    class CapturaDePrueba:
        def __init__(self, indice):
            exigir(indice == 0, "Se esperaba el índice de cámara 0")
            self.video = abrir(str(VIDEO))

        def isOpened(self):
            return self.video.isOpened()

        def read(self):
            if self.video.get(cv2.CAP_PROP_POS_FRAMES) >= limite:
                self.release()
                return False, None
            return self.video.read()

        def release(self):
            self.video.release()

    ok, mensaje = motor.fijar_camara(0)
    exigir(ok, mensaje)
    with patch.object(cv2, "VideoCapture", CapturaDePrueba):
        iniciar_y_esperar(motor)
    estado = motor.estado_json()
    exigir(estado["interrumpida"] and estado["cola"][0]["estado"] == INTERRUMPIDO, estado["mensaje"])
    exigir(estado["cuadros"] == limite and "PERDIDA_DE_SENAL" in estado["mensaje"], estado["mensaje"])
    sesion = motor.sesion
    filas = deepcopy(sesion.filas)
    exigir(filas and sesion.sin_guardar, "Se requieren observaciones auténticas pendientes de guardar")
    # Error de escritura real: el nombre de destino está ocupado por un directorio.
    destino = motor.carpeta_tmp / f"registro_{motor._lote}_tecnico.csv"
    destino.mkdir()
    ok, error = motor.exportar_csv("tecnico")
    exigir(not ok and "No se pudo escribir" in error, error)
    exigir(sesion.sin_guardar and sesion.filas == filas, "El fallo alteró el registro")
    exigir(any(i["origen"] == "Exportación" for i in motor.estado_json()["incidencias"]), "Falta aviso")
    destino.rmdir()
    ok, ruta = motor.exportar_csv("tecnico")
    exigir(ok and not sesion.sin_guardar, str(ruta))
    with ruta.open(encoding="utf-8-sig", newline="") as archivo:
        exportadas = list(csv.DictReader(archivo))
    claves = [(int(f["id"]), int(f["cuadro"]), f["sesion"], f["estado_registro"]) for f in exportadas]
    esperado = [(i, f["cuadro"], sesion.id_sesion, f["estado_registro"]) for i, f in sorted(filas.items())]
    exigir(claves == esperado, "Los registros reexportados difieren del cierre")
    respaldo = ruta.read_bytes()
    ok, mensaje = motor.repetir()
    exigir(ok and motor.sesion is None and motor.cuadros == 0, mensaje)
    # La misma cámara vuelve a entregar señal. El operador detiene la segunda
    # sesión después de diez cuadros registrados para acotar esta comprobación.
    aplicar = motor._aplicar

    def detener_al_decimo(*args):
        aplicar(*args)
        if motor.cuadros == 10:
            motor.detener()

    with patch.object(cv2, "VideoCapture", CapturaDePrueba), patch.object(motor, "_aplicar", detener_al_decimo):
        iniciar_y_esperar(motor)
    nueva = motor.estado_json()
    exigir(nueva["cola"][0]["estado"] == DETENIDO and nueva["cuadros"] == 10, nueva["mensaje"])
    exigir(nueva["sesion"] != sesion.id_sesion and not nueva["interrumpida"], "Sesión sin reiniciar")
    exigir(ruta.read_bytes() == respaldo, "El reinicio alteró el CSV anterior")
    return dict(tipo_desconexion="simulada en la lectura de cámara", ultimo_cuadro=limite,
                aviso_fuente=estado["mensaje"], registros_conservados=len(filas),
                fallo_exportacion="Destino ocupado por un directorio; incidencia visible",
                filas_recuperadas=len(exportadas), sesion_interrumpida=sesion.id_sesion,
                sesion_reiniciada=nueva["sesion"], cuadros_tras_reinicio=nueva["cuadros"],
                estado_final=nueva["cola"][0]["estado"], csv_anterior_intacto=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("salida", type=Path)
    salida = parser.parse_args().salida
    salida.mkdir(parents=True, exist_ok=True)
    info = dict(fecha=datetime.now().astimezone().isoformat(timespec="seconds"),
                revision=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
                sistema=(platform.freedesktop_os_release()["PRETTY_NAME"] if platform.system() == "Linux" else platform.platform()), arquitectura=platform.machine(),
                python=platform.python_version(), opencv=cv2.__version__, torch=torch.__version__,
                ultralytics=ultralytics.__version__, cuda=torch.cuda.is_available(),
                pesos=PESOS.name, sha256_pesos=hashlib.sha256(PESOS.read_bytes()).hexdigest())
    for tarea, prueba in [("T5.2.1", lambda m: rendimiento(m, salida)), ("T5.2.2", incidencias)]:
        motor = Motor()
        try:
            info[tarea] = prueba(motor)
            print(tarea, info[tarea], flush=True)
            (salida / "resultado.json").write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n")
        finally:
            motor.cerrar()
            if motor.hilo:
                motor.hilo.join()
            shutil.rmtree(motor.carpeta_tmp)


if __name__ == "__main__":
    main()
