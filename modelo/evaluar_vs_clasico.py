r"""
COMPARACIÓN MODELO ENTRENADO vs. PIPELINE CLÁSICO (Actividad A4.4)

QUÉ CAMBIÓ RESPECTO A LA VERSIÓN ANTERIOR
------------------------------------------
La versión anterior dejaba `calcular_metricas()` como NotImplementedError porque
no existía un modelo entrenado sobre datos reales ni ground truth real (solo un
dataset sintético). Ya no es el caso: hay un modelo entrenado (`especies_v1`,
ver `modelo/pesos/README.md`) y un dataset real con partición de test propia
(`modelo/data/combined_yolo/{images,labels}/test/`, generado por
`preparar_dataset_multiespecie.py`). Esta versión sí calcula precisión,
exhaustividad, IoU y latencia, de verdad, contra ese ground truth.

Además, la versión anterior llamaba `segmentador.process(frame)` esperando que
devolviera `(mascara, contornos)` -- pero `ClassicSegmenter.process()` en
realidad devuelve `(clean_mask, instances)`, donde `instances` es una lista de
diccionarios (`bbox`, `contour`, etc.), no una lista de contornos. Ese bug ya
está corregido acá.

METODOLOGÍA
-----------
Ground truth: se lee directo el `.txt` YOLO-seg de cada imagen de test (mismo
formato que usa Ultralytics para entrenar), se rasteriza cada polígono a una
máscara binaria por instancia -- no se depende de pycocotools ni de un
`annotations_test.json` (ese archivo ya no existe desde que el dataset es
multiespecie y no solo COCO).

Emparejamiento: por imagen, cada predicción se empareja de forma voraz (greedy)
con la instancia de ground truth de mayor IoU disponible; se cuenta acierto
(TP) si esa IoU >= 0.5 (umbral estándar, COCO/Pascal VOC). Lo que no se
empareja es, según el lado: una predicción sin pareja es un falso positivo
(FP); una instancia real sin pareja es un falso negativo (FN, "no detectado").

Dos métricas separadas a propósito:
  1. **Detección geométrica** ("¿encontró el objeto?", sin exigir que acierte
     la especie) -- esta SÍ es comparable entre YOLO y `ClassicSegmenter`,
     porque el clásico no clasifica tipo, solo segmenta por color.
  2. **Clasificación por especie** (solo YOLO, exigiendo que la clase
     predicha coincida con la clase real) -- el clásico no tiene con qué
     compararse acá, por diseño (RF2 es justo lo que resuelve el modelo).

Latencia: tiempo de `predict()`/`process()` por imagen (ms), sin incluir
lectura de disco ni post-procesamiento del resto del pipeline (calibre,
madurez, etc. no corren en este script).

LIMITACIÓN CONOCIDA (documentarla, no esconderla)
---------------------------------------------------
`ClassicSegmenter` se instancia con los parámetros HSV que se le pasen por
`--hsv-min`/`--hsv-max` (por defecto, el rango amplio (0,70,50)-(179,255,255),
que NO es el que se usa en la demo real -- ver docs/segmentacion.md, que
documenta (0,70,40)-(10,255,255) para tomate rojo maduro). Con el rango
amplio, el clásico no distingue tomate de cualquier objeto rojizo/anaranjado
del fondo; con el rango acotado, mejora en tomate pero sigue sin tener forma
de detectar manzana/uva/pimentón/frutilla (son de otro color) -- no es un bug
del script, es justamente la limitación que motiva tener un modelo por
especie (OE4). El desglose por especie en la salida deja esto visible en vez
de promediarlo y esconderlo.
"""

import argparse
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from funciones.segmentación.seg import ClassicSegmenter  

IOU_MATCH = 0.5


def _leer_instancias_yolo(label_path, ancho, alto):
    """Lee un .txt YOLO-seg (class_id x1 y1 x2 y2 ...) y devuelve
    [(class_id, mascara_binaria_HxW, bbox), ...], bbox=(x1,y1,x2,y2)."""
    instancias = []
    if not label_path.exists():
        return instancias
    with open(label_path, encoding="utf-8") as f:
        for linea in f:
            partes = linea.split()
            if len(partes) < 7:  # clase + al menos 3 puntos (x,y)
                continue
            clase_id = int(float(partes[0]))
            coords = [float(x) for x in partes[1:]]
            puntos = np.array(
                [(coords[i] * ancho, coords[i + 1] * alto) for i in range(0, len(coords), 2)],
                dtype=np.float64,
            )
            puntos[:, 0] = np.clip(puntos[:, 0], 0, ancho - 1)
            puntos[:, 1] = np.clip(puntos[:, 1], 0, alto - 1)
            bbox = (
                int(puntos[:, 0].min()), int(puntos[:, 1].min()),
                int(puntos[:, 0].max()), int(puntos[:, 1].max()),
            )
            mascara = np.zeros((alto, ancho), dtype=np.uint8)
            cv2.fillPoly(mascara, [puntos.astype(np.int32)], 1)
            instancias.append((clase_id, mascara, bbox))
    return instancias


def _mascara_y_bbox_desde_contorno(contorno, alto, ancho):
    mascara = np.zeros((alto, ancho), dtype=np.uint8)
    cv2.drawContours(mascara, [contorno], -1, 1, thickness=cv2.FILLED)
    x, y, w, h = cv2.boundingRect(contorno)
    return mascara, (x, y, x + max(w - 1, 0), y + max(h - 1, 0))


def _solapan(b1, b2):
    """Rechazo barato: dos cajas que ni se tocan no pueden tener IoU > 0,
    así nos ahorramos calcular IoU sobre la máscara completa para la
    mayoría de los pares (clave cuando hay decenas de instancias por
    imagen, como en manzana -- sin esto, cada imagen hace hasta N² cálculos
    de IoU sobre arrays del tamaño completo de la foto)."""
    x1, y1, x2, y2 = b1
    X1, Y1, X2, Y2 = b2
    return not (x2 < X1 or X2 < x1 or y2 < Y1 or Y2 < y1)


def _iou(m1, b1, m2, b2):
    """IoU calculado solo sobre el recorte que cubre ambas cajas, no sobre
    la imagen completa -- mismo resultado, mucho más rápido."""
    xu1, yu1 = min(b1[0], b2[0]), min(b1[1], b2[1])
    xu2, yu2 = max(b1[2], b2[2]), max(b1[3], b2[3])
    sub1 = m1[yu1:yu2 + 1, xu1:xu2 + 1]
    sub2 = m2[yu1:yu2 + 1, xu1:xu2 + 1]
    interseccion = np.logical_and(sub1, sub2).sum()
    union = np.logical_or(sub1, sub2).sum()
    return float(interseccion) / float(union) if union > 0 else 0.0


def _emparejar(gt, predicciones, exigir_clase):
    """gt y predicciones: listas de (clase_o_None, mascara, bbox).
    Empareja voraz por IoU descendente; TP si IoU >= IOU_MATCH (y, si
    exigir_clase, además coincide la clase). Devuelve (tp, fp, fn, ious_tp)."""
    usados_gt = set()
    pares_iou = []
    aciertos = 0
    for clase_pred, m_pred, b_pred in predicciones:
        mejor_iou, mejor_j = 0.0, None
        for j, (clase_gt, m_gt, b_gt) in enumerate(gt):
            if j in usados_gt:
                continue
            if exigir_clase and clase_pred is not None and clase_pred != clase_gt:
                continue
            if not _solapan(b_pred, b_gt):
                continue
            iou = _iou(m_pred, b_pred, m_gt, b_gt)
            if iou > mejor_iou:
                mejor_iou, mejor_j = iou, j
        if mejor_j is not None and mejor_iou >= IOU_MATCH:
            usados_gt.add(mejor_j)
            aciertos += 1
            pares_iou.append(mejor_iou)
    tp = aciertos
    fp = len(predicciones) - tp
    fn = len(gt) - tp
    return tp, fp, fn, pares_iou


def _acumular(acc, tp, fp, fn, ious):
    acc["tp"] += tp
    acc["fp"] += fp
    acc["fn"] += fn
    acc["ious"].extend(ious)


def _nuevo_acumulador():
    return {"tp": 0, "fp": 0, "fn": 0, "ious": [], "latencias_ms": []}


def _resumen(acc):
    tp, fp, fn = acc["tp"], acc["fp"], acc["fn"]
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    iou_medio = sum(acc["ious"]) / len(acc["ious"]) if acc["ious"] else 0.0
    fila = {
        "tp": tp, "fp": fp, "fn": fn,
        "precision": round(precision, 3),
        "exhaustividad": round(recall, 3),
        "iou_medio": round(iou_medio, 3),
    }
    if acc["latencias_ms"]:
        fila["latencia_media_ms"] = round(sum(acc["latencias_ms"]) / len(acc["latencias_ms"]), 1)
    return fila


def calcular_metricas(data_dir, modelo_path, confianza_min=0.25, hsv_min=(0, 70, 50), hsv_max=(179, 255, 255)):
    """Corre YOLO y ClassicSegmenter sobre modelo/data/.../images/test/ y
    devuelve (por_especie_yolo, geometrico_yolo, geometrico_clasico)."""
    from ultralytics import YOLO

    data_dir = Path(data_dir)
    imagenes_dir = data_dir / "images" / "test"
    labels_dir = data_dir / "labels" / "test"
    rutas = sorted(imagenes_dir.glob("*.jpg")) + sorted(imagenes_dir.glob("*.png"))
    if not rutas:
        raise FileNotFoundError(f"No hay imágenes en {imagenes_dir}.")

    if not Path(modelo_path).exists():
        raise FileNotFoundError(
            f"No se encontró el modelo en {modelo_path}. Corre primero "
            f"entrenar_yolo_seg.py (ver modelo/pesos/README.md)."
        )

    modelo = YOLO(str(modelo_path))
    clasico = ClassicSegmenter(hsv_lower=tuple(hsv_min), hsv_upper=tuple(hsv_max))

    por_especie_yolo = {}
    geo_yolo = _nuevo_acumulador()
    geo_clasico_por_especie = {}
    geo_clasico_total = _nuevo_acumulador()

    for idx, img_path in enumerate(rutas, 1):
        if idx == 1 or idx % 25 == 0 or idx == len(rutas):
            print(f"  [{idx}/{len(rutas)}] {img_path.name}", flush=True)

        especie = img_path.stem.split("_", 1)[0]
        frame = cv2.imread(str(img_path))
        if frame is None:
            continue
        alto, ancho = frame.shape[:2]

        gt = _leer_instancias_yolo(labels_dir / (img_path.stem + ".txt"), ancho, alto)
        if not gt:
            continue

        # --- YOLO ---
        t0 = time.perf_counter()
        resultado = modelo.predict(frame, verbose=False)[0]
        t1 = time.perf_counter()

        pred_yolo = []
        if resultado.masks is not None:
            mascaras = resultado.masks.data.cpu().numpy()
            cajas = resultado.boxes
            xyxy = cajas.xyxy.cpu().numpy()
            for i in range(len(mascaras)):
                if float(cajas.conf[i]) < confianza_min:
                    continue
                m = cv2.resize(
                    (mascaras[i] * 255).astype(np.uint8), (ancho, alto),
                    interpolation=cv2.INTER_NEAREST,
                )
                x1, y1, x2, y2 = xyxy[i]
                bbox = (int(x1), int(y1), int(x2), int(y2))
                pred_yolo.append((int(cajas.cls[i]), (m > 0).astype(np.uint8), bbox))

        # geométrico (sin exigir especie) -- comparable con el clásico
        tp, fp, fn, ious = _emparejar(gt, pred_yolo, exigir_clase=False)
        _acumular(geo_yolo, tp, fp, fn, ious)
        geo_yolo["latencias_ms"].append((t1 - t0) * 1000)

        # clasificación por especie (exige clase correcta)
        acc_especie = por_especie_yolo.setdefault(especie, _nuevo_acumulador())
        tpc, fpc, fnc, iousc = _emparejar(gt, pred_yolo, exigir_clase=True)
        _acumular(acc_especie, tpc, fpc, fnc, iousc)

        # --- Clásico ---
        t0 = time.perf_counter()
        _, instancias = clasico.process(frame)
        t1 = time.perf_counter()
        pred_clasico = []
        for inst in instancias:
            m, b = _mascara_y_bbox_desde_contorno(inst["contour"], alto, ancho)
            pred_clasico.append((None, m, b))

        tp, fp, fn, ious = _emparejar(gt, pred_clasico, exigir_clase=False)
        _acumular(geo_clasico_total, tp, fp, fn, ious)
        geo_clasico_total["latencias_ms"].append((t1 - t0) * 1000)

        acc_especie_clasico = geo_clasico_por_especie.setdefault(especie, _nuevo_acumulador())
        _acumular(acc_especie_clasico, tp, fp, fn, ious)

    return por_especie_yolo, geo_yolo, geo_clasico_total, geo_clasico_por_especie


def _imprimir_tabla(titulo, filas_por_clave):
    print(f"\n=== {titulo} ===")
    encabezado = f"{'':12} {'TP':>5} {'FP':>5} {'FN':>5} {'Precision':>10} {'Exhaust.':>9} {'IoU med.':>9} {'Latencia ms':>12}"
    print(encabezado)
    for clave, acc in sorted(filas_por_clave.items()):
        r = _resumen(acc)
        lat = f"{r['latencia_media_ms']:.1f}" if "latencia_media_ms" in r else "-"
        print(f"{clave:12} {r['tp']:>5} {r['fp']:>5} {r['fn']:>5} {r['precision']:>10.3f} {r['exhaustividad']:>9.3f} {r['iou_medio']:>9.3f} {lat:>12}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--data", required=True, type=Path,
        help="Carpeta YOLO-seg generada por preparar_dataset_multiespecie.py "
             "(debe tener images/test/ y labels/test/), p.ej. modelo/data/combined_yolo",
    )
    parser.add_argument(
        "--modelo", required=True,
        help="Ruta a los pesos entrenados (.pt), p.ej. modelo/pesos/especies_v1_best.pt",
    )
    parser.add_argument("--confianza-min", type=float, default=0.25)
    parser.add_argument(
        "--hsv-min", type=int, nargs=3, default=(0, 70, 50),
        help="Límite inferior HSV para ClassicSegmenter. Por defecto, rango amplio "
             "(no el afinado de la demo real). Para tomate rojo maduro (docs/segmentacion.md): 0 70 40.",
    )
    parser.add_argument(
        "--hsv-max", type=int, nargs=3, default=(179, 255, 255),
        help="Límite superior HSV para ClassicSegmenter. Para tomate rojo maduro (docs/segmentacion.md): 10 255 255.",
    )
    parser.add_argument("--salida-json", type=Path, help="Si se da, guarda las métricas también en JSON.")
    args = parser.parse_args()

    for low, high, limite in zip(args.hsv_min, args.hsv_max, (179, 255, 255)):
        if not 0 <= low <= high <= limite:
            parser.error("Cada límite HSV debe cumplir 0 <= mínimo <= máximo <= límite del canal.")

    por_especie_yolo, geo_yolo, geo_clasico_total, geo_clasico_por_especie = calcular_metricas(
        args.data, args.modelo, args.confianza_min, args.hsv_min, args.hsv_max
    )

    print("=== A4.4 — Modelo entrenado vs. pipeline clásico ===")
    print(f"Dataset: {args.data}")
    print(f"Modelo:  {args.modelo}")
    print(f"HSV clásico: min={args.hsv_min} max={args.hsv_max}")
    print(f"Umbral IoU para acierto: {IOU_MATCH}")

    _imprimir_tabla(
        "Detección geométrica (localiza el objeto, sin exigir especie) — comparable",
        {"YOLO": geo_yolo, "Clasico": geo_clasico_total},
    )
    _imprimir_tabla(
        "Detección geométrica del clásico, desglosada por especie de la imagen",
        geo_clasico_por_especie,
    )
    _imprimir_tabla(
        "Clasificación por especie (solo YOLO — el clásico no tiene con qué compararse)",
        por_especie_yolo,
    )

    if args.salida_json:
        salida = {
            "deteccion_geometrica": {
                "yolo": _resumen(geo_yolo),
                "clasico": _resumen(geo_clasico_total),
            },
            "deteccion_geometrica_clasico_por_especie": {
                k: _resumen(v) for k, v in geo_clasico_por_especie.items()
            },
            "clasificacion_por_especie_yolo": {
                k: _resumen(v) for k, v in por_especie_yolo.items()
            },
            "umbral_iou": IOU_MATCH,
            "hsv_min_clasico": list(args.hsv_min),
            "hsv_max_clasico": list(args.hsv_max),
        }
        args.salida_json.parent.mkdir(parents=True, exist_ok=True)
        with open(args.salida_json, "w", encoding="utf-8") as f:
            json.dump(salida, f, ensure_ascii=False, indent=2)
        print(f"\nGuardado también en {args.salida_json}")


if __name__ == "__main__":
    main()