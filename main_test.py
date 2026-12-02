import argparse
import hashlib
import json
import time
from pathlib import Path

import cv2

from funciones.inspeccion import (Evaluadores, confirmador_para_fuente, evaluar_tomates_en_zona,
                                 evaluate_instances, procesar_cuadro)
from funciones.acq import SourceState, VideoSource
from funciones.caracteristicas.calib import Calibrator
from funciones.caracteristicas.perfiles import Perfil, PerfilInvalido
from funciones.registro import SessionRegistry, describir_calibracion
from funciones.segmentación.seg import ClassicSegmenter
from funciones.tracking.track import CentroidTracker


def preview(
    frame,
    segmenter,
    tracker,
    ev,
    registry,
    session_id,
    frame_idx,
    timestamp,
    modo="interfaz",
    *,
    confirmador,
):
    cuadro = procesar_cuadro(frame, segmenter, tracker, ev, confirmador, modo)
    if registry is not None:
        cuadro.registrar(registry, ev, frame_idx, timestamp)
    return {
        "Detecciones": cuadro.anotado,
        ("Mascara HSV" if isinstance(segmenter, ClassicSegmenter) else "Mascara YOLO"): cuadro.mascara,
        "Mascara limpia": cuadro.mascara_limpia,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("video", nargs="?", help="Ruta al video. Por defecto usa la cámara 0.")
    parser.add_argument("--foto", type=Path)
    parser.add_argument("--salida-foto", type=Path, help="Guarda las tres vistas sin abrir ventanas.")
    parser.add_argument("--salida-csv", type=Path, help="Exporta el registro consolidado por tomate.")
    parser.add_argument(
        "--formato-csv",
        choices=("excel", "operador", "datos", "tecnico", "completo"),
        default="excel",
        help="excel/operador = 12 columnas, ';' y coma decimal, solo registros definitivos; "
        "datos/tecnico = 28 columnas con la configuración desglosada; "
        "completo = las 28 + el detalle del análisis (C, R, %% de manchas...).",
    )
    parser.add_argument("--sesion", default="SESION_01", help="Identificador de sesión para el CSV.")
    parser.add_argument(
        "--modo",
        choices=("prueba", "interfaz"),
        default="interfaz",
        help="interfaz = solo ID; prueba = métricas completas en pantalla.",
    )
    parser.add_argument("--perfil", default="tomate", help="Perfil en config/perfiles/<tipo>.json.")
    parser.add_argument(
        "--altura-camara-mm",
        type=float,
        default=None,
        help="Altura de la cámara sobre la cinta en mm.",
    )
    parser.add_argument(
        "--calib-validada",
        action="store_true",
        help="Indica calibración validada físicamente.",
    )
    parser.add_argument(
        "--tracker",
        choices=("centroide", "kalman"),
        default="centroide",
        help="Algoritmo de seguimiento.",
    )
    parser.add_argument(
        "--max-distance",
        type=float,
        default=80.0,
        help="Distancia máxima de asociación en píxeles.",
    )
    parser.add_argument(
        "--max-disappeared",
        type=int,
        default=10,
        help="Cuadros consecutivos ausentes tolerados.",
    )
    parser.add_argument(
        "--ambiguity-margin",
        type=float,
        default=2.0,
        help="Margen de coste en píxeles para ambigüedad (Kalman).",
    )
    parser.add_argument("--hsv-min", type=int, nargs=3, default=(0, 70, 50))
    parser.add_argument("--hsv-max", type=int, nargs=3, default=(179, 255, 255))
    parser.add_argument("--resumen", type=Path, help="Ruta para exportar métricas JSON al finalizar.")
    parser.add_argument("--salida-video", type=Path, help="Ruta para guardar el video procesado.")
    parser.add_argument("--sin-ventanas", action="store_true", help="Ejecuta sin abrir ventanas OpenCV.")
    parser.add_argument(
        "--segmentador",
        choices=("clasico", "yolo"),
        default="clasico",
        help="clasico = HSV + contornos; yolo = modelo entrenado (requiere --modelo-yolo).",
    )
    parser.add_argument("--modelo-yolo", type=Path, help="Ruta a los pesos .pt entrenados.")
    parser.add_argument("--confianza-tomate", type=float,
                        help="Confianza mínima de YOLO para admitir tomate (video: 0.60, foto: 0.80).")
    args = parser.parse_args()
    if args.confianza_tomate is not None:
        if args.segmentador != "yolo" or not 0 <= args.confianza_tomate <= 1:
            parser.error("--confianza-tomate requiere YOLO y un valor entre 0 y 1.")

    if args.foto and args.video:
        parser.error("Indica una foto o un video.")
    if args.salida_foto and not args.foto:
        parser.error("--salida-foto requiere --foto.")
    if args.foto and (args.salida_video or args.resumen or args.sin_ventanas):
        parser.error("Las opciones de ejecución de video requieren una fuente de video.")
    if args.sin_ventanas and not args.video:
        parser.error("--sin-ventanas requiere un archivo de video.")
    if args.salida_video and args.video and args.salida_video.resolve() == Path(args.video).resolve():
        parser.error("El video de salida debe ser distinto del archivo de entrada.")
    if args.segmentador == "yolo" and not args.modelo_yolo:
        parser.error("--segmentador yolo requiere --modelo-yolo <ruta/a/best.pt>.")

    for low, high, limit in zip(args.hsv_min, args.hsv_max, (179, 255, 255)):
        if not 0 <= low <= high <= limit:
            parser.error("Cada límite HSV debe cumplir 0 <= mínimo <= máximo <= límite del canal.")

    try:
        perfil = Perfil.cargar(args.perfil)
    except (PerfilInvalido, KeyError, ValueError) as e:
        parser.exit(1, f"Perfil no válido: {e}\n")

    if args.altura_camara_mm is not None:
        perfil.datos.setdefault("calibre", {})["altura_camara_mm"] = args.altura_camara_mm

    if args.segmentador == "yolo":
        from modelo.yolo_seg import YoloSegmenter

        segmenter = YoloSegmenter(modelo_path=args.modelo_yolo)
    else:
        segmenter = ClassicSegmenter(hsv_lower=args.hsv_min, hsv_upper=args.hsv_max)

    confirmador = confirmador_para_fuente(bool(args.foto), args.confianza_tomate)
    umbral_tomate = confirmador.umbral_tomate

    if args.tracker == "kalman":
        from funciones.tracking.track_kalman import KalmanCentroidTracker

        tracker = KalmanCentroidTracker(
            max_distance=args.max_distance,
            max_disappeared=args.max_disappeared,
            ambiguity_margin=args.ambiguity_margin,
        )
    else:
        tracker = CentroidTracker(
            max_distance=args.max_distance,
            max_disappeared=args.max_disappeared,
        )

    fuente = str(args.foto or args.video or "camara_0")
    calibrator = Calibrator(fuente=fuente)
    if args.calib_validada:
        calibrator.validated = True

    ev = Evaluadores(perfil, calibrator, fuente)

    registry = None
    if args.salida_csv:
        altura_mm = calibrator.altura_para_calibre(perfil.seccion("calibre"))
        version_cal = describir_calibracion(
            calibrator.scale_px_per_mm,
            getattr(calibrator, "validated", False),
            calibrator.valid_roi,
            args.hsv_min,
            args.hsv_max,
            dist_cm=(altura_mm / 10) if altura_mm else None,
        )
        # El registro tolera los mismos cuadros ausentes que el seguimiento antes de confirmar.
        registry = SessionRegistry(args.sesion, fuente, version_cal, gap_confirmacion=args.max_disappeared)

    def export_if_requested(motivo):
        if not args.salida_csv:
            return
        registry.close(motivo)
        ok, msg = registry.export_csv(str(args.salida_csv), args.formato_csv)
        print(("[OK] " if ok else "[INCIDENCIA] ") + msg)

    if args.foto:
        frame = cv2.imread(str(args.foto))
        if frame is None:
            parser.exit(1, f"No se pudo leer la foto {args.foto}\n")
        views = preview(
            frame,
            segmenter,
            tracker,
            ev,
            registry,
            args.sesion,
            1,
            time.time(),
            args.modo,
            confirmador=confirmador,
        )
        if args.salida_foto:
            args.salida_foto.mkdir(parents=True, exist_ok=True)
            for name, view in views.items():
                path = args.salida_foto / (name.lower().replace(" ", "_") + ".png")
                if not cv2.imwrite(str(path), view):
                    parser.exit(1, f"No se pudo guardar {path}\n")
        else:
            try:
                for name, view in views.items():
                    cv2.imshow(name, view)
                cv2.waitKey(0)
            finally:
                cv2.destroyAllWindows()
        export_if_requested("Confirmado")
        return

    source = VideoSource(source=args.video if args.video else 0, session_id=args.sesion)
    motivo = "Cerrado por interrupción del operador"
    tracked_ids = set()
    video_writer = None

    try:
        while True:
            state, meta, frame = source.read_frame()
            if meta["suspend_observations"]:
                tracker.reset()
                if state == SourceState.EOF and meta["frame_idx"] > 0:
                    motivo = "Cerrado por fin de video"
                    break
                motivo = "Cerrado por fuente interrumpida"
                parser.exit(1, f"Fuente sin cuadros disponibles: {state.value}\n")

            views = preview(
                frame,
                segmenter,
                tracker,
                ev,
                registry,
                args.sesion,
                meta["frame_idx"],
                meta["timestamp"],
                args.modo,
                confirmador=confirmador,
            )

            # Acumular IDs observados para el resumen
            for obj in getattr(tracker, "objects", {}).keys():
                tracked_ids.add(obj)

            for event in getattr(tracker, "last_events", []):
                if event.get("severity") == "warning":
                    print(
                        json.dumps(
                            {
                                "session_id": meta["session_id"],
                                "frame_idx": meta["frame_idx"],
                                **event,
                            }
                        )
                    )

            if args.salida_video:
                if video_writer is None:
                    h, w = views["Detecciones"].shape[:2]
                    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                    args.salida_video.parent.mkdir(parents=True, exist_ok=True)
                    video_writer = cv2.VideoWriter(str(args.salida_video), fourcc, 30.0, (w, h))
                video_writer.write(views["Detecciones"])

            if not args.sin_ventanas:
                for name, view in views.items():
                    cv2.imshow(name, view)
                if cv2.waitKey(30) & 0xFF == ord("q"):
                    break
    finally:
        if video_writer is not None:
            video_writer.release()
        source.release()
        if not args.sin_ventanas:
            cv2.destroyAllWindows()
        export_if_requested(motivo)

    if args.resumen:
        stats = {
            "ids": sorted(list(tracked_ids)),
            "ids_asignados": len(tracked_ids),
            "fuente": args.video if args.video else "camara:0",
            "tracker": args.tracker,
            "hsv_min": args.hsv_min,
            "hsv_max": args.hsv_max,
            "estado_final": motivo,
            "opencv": cv2.__version__,
        }
        stats["segmentador"] = args.segmentador
        if args.segmentador == "yolo":
            stats["modelo"] = str(args.modelo_yolo)
            stats["confianza_tomate"] = umbral_tomate
        if args.video and Path(args.video).is_file():
            with open(args.video, "rb") as input_file:
                stats["sha256"] = hashlib.file_digest(input_file, "sha256").hexdigest()

        args.resumen.parent.mkdir(parents=True, exist_ok=True)
        args.resumen.write_text(json.dumps(stats, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()