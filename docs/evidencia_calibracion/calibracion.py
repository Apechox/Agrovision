"""Calcula px_per_mm midiendo en un cuadro del video una distancia real conocida
(por ejemplo, el ancho de la mesa) y actualiza config/calib.json.

    px_per_mm = distancia en píxeles entre dos puntos / distancia real en mm

Uso interactivo (haz clic en los DOS extremos de la medida conocida, luego Enter):
    python calibrar.py video.mp4 --ancho-real-mm 1200

Sin ventanas (si ya conoces las coordenadas de los dos puntos en píxeles):
    python calibrar.py video.mp4 --ancho-real-mm 1200 --puntos 38 240 602 238

Opciones útiles:
    --cuadro N              usa el cuadro N del video (por defecto 1)
    --altura-camara-mm 400  guarda la distancia cámara-mesa en camera_height_mm
    --zona-auto             propone valid_zone_bbox (centro del cuadro, sin bordes)
Importante: mide los puntos A LA ALTURA DE LA MESA (donde viajan los tomates), no en
el fondo. La escala resultante corresponde al plano de la mesa; para tomates (cuyo
ancho máximo está más cerca de la cámara) usa además --altura-camara-mm en main_test.py.
"""
import argparse
import json
import math
from pathlib import Path

import cv2


def calcular_px_per_mm(p1, p2, real_mm):
    if real_mm <= 0:
        raise ValueError("La medida real debe ser mayor que 0 mm.")
    px = math.dist(p1, p2)
    if px < 10:
        raise ValueError("Los dos puntos están casi en el mismo lugar (< 10 px).")
    return px / real_mm, px


def zona_auto(ancho, alto, margen=0.10):
    mx, my = int(ancho * margen), int(alto * margen)
    return [mx, my, ancho - 2 * mx, alto - 2 * my]


def leer_cuadro(fuente, n):
    cap = cv2.VideoCapture(str(fuente))
    frame = None
    for _ in range(max(1, n)):
        ok, f = cap.read()
        if not ok:
            break
        frame = f
    cap.release()
    return frame


def elegir_puntos(frame):
    puntos, vista = [], frame.copy()

    def clic(evento, x, y, *_):
        if evento == cv2.EVENT_LBUTTONDOWN and len(puntos) < 2:
            puntos.append((x, y))
            cv2.circle(vista, (x, y), 5, (0, 255, 0), -1)
            if len(puntos) == 2:
                cv2.line(vista, puntos[0], puntos[1], (0, 255, 0), 1)

    cv2.namedWindow("Calibrar")
    cv2.setMouseCallback("Calibrar", clic)
    print("Haz clic en los dos extremos de la medida conocida y presiona Enter (Esc cancela).")
    while True:
        cv2.imshow("Calibrar", vista)
        k = cv2.waitKey(30) & 0xFF
        if k == 27:
            cv2.destroyAllWindows()
            return None
        if k in (13, 10) and len(puntos) == 2:
            break
    cv2.destroyAllWindows()
    return puntos


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video", type=Path, help="Video o imagen donde se ve la medida conocida.")
    ap.add_argument("--ancho-real-mm", type=float, required=True,
                    help="Distancia real entre los dos puntos, en mm.")
    ap.add_argument("--puntos", type=int, nargs=4, metavar=("X1", "Y1", "X2", "Y2"))
    ap.add_argument("--cuadro", type=int, default=1)
    ap.add_argument("--altura-camara-mm", type=float, default=None)
    ap.add_argument("--zona-auto", action="store_true")
    ap.add_argument("--salida", type=Path, default=Path("config/calib.json"))
    args = ap.parse_args()

    img = cv2.imread(str(args.video))
    frame = img if img is not None else leer_cuadro(args.video, args.cuadro)
    if frame is None:
        ap.exit(1, f"No se pudo leer {args.video}\n")
    alto, ancho = frame.shape[:2]

    if args.puntos:
        x1, y1, x2, y2 = args.puntos
        puntos = [(x1, y1), (x2, y2)]
    else:
        puntos = elegir_puntos(frame)
        if puntos is None:
            ap.exit(1, "Cancelado.\n")

    try:
        px_mm, px = calcular_px_per_mm(puntos[0], puntos[1], args.ancho_real_mm)
    except ValueError as e:
        ap.exit(1, f"{e}\n")

    datos = {}
    if args.salida.exists():
        datos = json.loads(args.salida.read_text(encoding="utf-8"))
    datos["px_per_mm"] = round(px_mm, 4)
    if args.altura_camara_mm:
        datos["camera_height_mm"] = args.altura_camara_mm
    if args.zona_auto or "valid_zone_bbox" not in datos:
        datos["valid_zone_bbox"] = zona_auto(ancho, alto)
    datos["notes"] = (f"px_per_mm medido sobre {args.ancho_real_mm:g} mm = {px:.1f} px "
                      f"(video {ancho}x{alto}). Falta validar con pie de metro (T2.5.1).")
    args.salida.parent.mkdir(parents=True, exist_ok=True)
    args.salida.write_text(json.dumps(datos, indent=4, ensure_ascii=False), encoding="utf-8")

    print(f"Resolución: {ancho}x{alto}")
    print(f"{px:.1f} px / {args.ancho_real_mm:g} mm  =>  px_per_mm = {px_mm:.4f}")
    print(f"Un tomate de 60 mm debería medir ~{60 * px_mm:.0f} px de ancho (a la altura de la mesa).")
    print(f"Un píxel equivale a {1 / px_mm:.2f} mm (error mínimo de medida).")
    if px_mm < 2:
        print("[AVISO] Resolución baja (< 2 px/mm): el calibre puede cambiar de categoría por 1-2 mm.")
    print(f"[OK] Guardado en {args.salida}")


if __name__ == "__main__":
    main()