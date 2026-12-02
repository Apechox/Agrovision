"""Validación con UN tomate de referencia: calibre (con/sin corrección de altura) y peso.
Correr desde la raíz Agrovision:   python -m test.validar_tomate_referencia
Edita SOLO el bloque CONFIG. Al partir se muestra el primer frame: haz clic sobre el tomate
de referencia y presiona cualquier tecla. Después lo sigue solo por el video.

Salidas en docs/validacion_referencia/:
  <ID>_frames.csv     medición frame a frame
  <ID>_resumen.md     tablas de error + condiciones de uso (para pegar en el informe)
  <ID>_evidencia.png  frame representativo anotado
"""
# ============================ CONFIG ============================
VIDEO        = r"C:\Users\valis\Desktop\Agrovision\dataset\videos\SET1-SOLO-TOMATES.mp4"
ID           = "T01"
D_REAL_MM    = 65.0      # pie de metro, diámetro ecuatorial (el que ve la cámara desde arriba)
PESO_REAL_G  = 199.0     # balanza
FRAME_INI    = 10       # primer frame donde aparece el tomate
FRAME_FIN    = None      # último frame (None = hasta el final)
PASO         = 1         # procesar 1 de cada PASO frames
SALTO_MAX_PX = 80        # seguimiento: salto máx. del centroide entre frames procesados
# ================================================================

import csv
import json
import sys
from pathlib import Path

import cv2
import numpy as np

RAIZ_PROYECTO = Path(__file__).resolve().parents[1]
if str(RAIZ_PROYECTO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROYECTO))

from funciones.caracteristicas.perfiles import Perfil, RAIZ
from funciones.caracteristicas.calibre import CalibreEvaluator      # <-- ajusta nombre
from funciones.caracteristicas.calib import Calibrator                 # <-- ajusta ruta del Calibrator
from funciones.segmentación.seg import ClassicSegmenter

SEGMENTADOR = ClassicSegmenter()   # mismos parámetros que en tu pipeline
SALIDA = RAIZ / "docs" / "validacion_referencia"


def elegir_tomate(frame, instances):
    vista = frame.copy()
    for inst in instances:
        cv2.drawContours(vista, [inst["contour"]], -1, (0, 255, 255), 2)
    f = min(1.0, 1100 / max(vista.shape[:2]))
    vista = cv2.resize(vista, None, fx=f, fy=f) if f < 1 else vista
    clic = []
    win = "Clic sobre el tomate de referencia y luego cualquier tecla"

    def cb(ev, x, y, *_):
        if ev == cv2.EVENT_LBUTTONDOWN:
            clic[:] = [(x / f, y / f)]

    cv2.imshow(win, vista)
    cv2.setMouseCallback(win, cb)
    cv2.waitKey(0)
    cv2.destroyWindow(win)
    if not clic or not instances:
        return None
    p = clic[0]
    dentro = [i for i in instances if cv2.pointPolygonTest(i["contour"], p, False) >= 0]
    if dentro:
        return dentro[0]["centroid"]
    return min(instances, key=lambda i: np.hypot(i["centroid"][0] - p[0], i["centroid"][1] - p[1]))["centroid"]


def stats(x):
    x = np.asarray(x, float)
    return {"n": len(x), "mediana": float(np.median(x)), "media": float(x.mean()),
            "std": float(x.std(ddof=1)) if len(x) > 1 else 0.0,
            "p5": float(np.percentile(x, 5)), "p95": float(np.percentile(x, 95))}


def main():
    perfil = Perfil.cargar("tomate")
    ev = CalibreEvaluator(perfil)
    cal = Calibrator(str(RAIZ / "config" / "calib.json"), fuente=VIDEO)
    H = cal.altura_para_calibre(ev.cfg)
    modelo = json.load(open(RAIZ / perfil.seccion("peso")["modelo"], encoding="utf-8"))
    a, b = modelo["a"], modelo["b"]
    peso = lambda d: a * d ** b

    cap = cv2.VideoCapture(VIDEO)
    if not cap.isOpened():
        sys.exit(f"No se pudo abrir {VIDEO}")
    n_total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fin = FRAME_FIN if FRAME_FIN is not None else n_total - 1
    cap.set(cv2.CAP_PROP_POS_FRAMES, FRAME_INI)

    ok, frame = cap.read()
    if not ok:
        sys.exit("No se pudo leer el primer frame")
    res_video = (frame.shape[1], frame.shape[0])
    if cal.resolucion and tuple(cal.resolucion) != res_video:
        print(f"OJO: el montaje pide resolución {cal.resolucion} y el video es {res_video}")

    _, inst0 = SEGMENTADOR.process(frame)
    pos = elegir_tomate(frame, inst0)
    if pos is None:
        sys.exit("No se eligió tomate")

    filas, mejor = [], None
    idx = FRAME_INI
    while idx <= fin:
        if idx != FRAME_INI:
            ok, frame = cap.read()
            if not ok:
                break
        if (idx - FRAME_INI) % PASO == 0:
            _, instances = SEGMENTADOR.process(frame)
            cand = [i for i in instances
                    if np.hypot(i["centroid"][0] - pos[0], i["centroid"][1] - pos[1]) <= SALTO_MAX_PX * PASO]
            if cand:
                inst = min(cand, key=lambda i: np.hypot(i["centroid"][0] - pos[0], i["centroid"][1] - pos[1]))
                pos = inst["centroid"]
                px = ev._dimension_px(inst)
                d0 = float(cal.pixels_to_mm(px))
                dc = d0 / (1.0 + d0 / (2.0 * H)) if H else None
                fila = {"frame": idx, "cx": pos[0], "cy": pos[1],
                        "en_zona": cal.is_inside_valid_zone(pos),
                        "mascara_valida": bool(inst["is_valid_mask"]),
                        "ancho_px": round(px, 1), "d_sin_corr_mm": round(d0, 2),
                        "d_con_corr_mm": round(dc, 2) if dc else None}
                filas.append(fila)
                if fila["en_zona"] and fila["mascara_valida"]:
                    mejor = mejor or []
                    mejor.append((fila, frame.copy(), inst["contour"]))
        idx += 1
    cap.release()

    usados = [f for f in filas if f["en_zona"] and f["mascara_valida"]]
    if not usados:
        sys.exit("El tomate nunca estuvo completo dentro de la zona válida. Revisa FRAME_INI/FIN o el clic.")

    s0 = stats([f["d_sin_corr_mm"] for f in usados])
    sc = stats([f["d_con_corr_mm"] for f in usados]) if H else None

    # ---------- peso ----------
    d_sistema = sc["mediana"] if sc else s0["mediana"]
    p_modelo = peso(D_REAL_MM)      # error solo del modelo (con diámetro real)
    p_sistema = peso(d_sistema)     # error del sistema completo (visión + modelo)
    lo, hi = modelo["x_min"], modelo["x_max"]
    en_dominio = lo <= d_sistema <= hi

    # ---------- salidas ----------
    SALIDA.mkdir(parents=True, exist_ok=True)
    with open(SALIDA / f"{ID}_frames.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)

    # frame representativo: el más cercano a la mediana
    clave = "d_con_corr_mm" if H else "d_sin_corr_mm"
    med = (sc or s0)["mediana"]
    fila_r, img, cnt = min(mejor, key=lambda t: abs(t[0][clave] - med))
    cv2.drawContours(img, [cnt], -1, (0, 255, 0), 2)
    rx, ry, rw, rh = cal.valid_roi
    cv2.rectangle(img, (rx, ry), (rx + rw, ry + rh), (255, 200, 0), 1)
    txt = [f"{ID} frame {fila_r['frame']}",
           f"vision: {fila_r[clave]:.1f} mm | pie de metro: {D_REAL_MM:.1f} mm",
           f"peso est.: {p_sistema:.1f} g | balanza: {PESO_REAL_G:.1f} g"]
    for j, t in enumerate(txt):
        cv2.putText(img, t, (10, 25 + 22 * j), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 3, cv2.LINE_AA)
        cv2.putText(img, t, (10, 25 + 22 * j), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
    cv2.imencode(".png", img)[1].tofile(str(SALIDA / f"{ID}_evidencia.png"))

    def err(x, ref):
        return f"{x - ref:+.2f}", f"{100 * (x - ref) / ref:+.1f} %"

    e0, e0p = err(s0["mediana"], D_REAL_MM)
    filas_cal = [f"| Sin corrección de altura | {s0['mediana']:.2f} | {s0['std']:.2f} | "
                 f"{s0['p5']:.2f} – {s0['p95']:.2f} | {e0} | {e0p} |"]
    if sc:
        ec, ecp = err(sc["mediana"], D_REAL_MM)
        filas_cal.append(f"| Con corrección (H = {H:.0f} mm) | {sc['mediana']:.2f} | {sc['std']:.2f} | "
                         f"{sc['p5']:.2f} – {sc['p95']:.2f} | {ec} | {ecp} |")
    em, emp = err(p_modelo, PESO_REAL_G)
    es, esp = err(p_sistema, PESO_REAL_G)

    md = f"""# Validación con tomate de referencia {ID}

**Video:** `{Path(VIDEO).name}` · **Montaje:** {cal.montaje or "por defecto"} · **Resolución:** {res_video[0]}×{res_video[1]}
**Escala:** {cal.scale_px_per_mm:.4f} px/mm (obtenida del ancho de la banda, independiente del tomate) · **Calibración validada:** {"sí" if cal.validated else "no"}
**Zona de medición:** x={rx}, y={ry}, ancho={rw}, alto={rh} px · **Dimensión:** {ev.cfg.get("dimension", "ancho_bbox")}
**Frames:** {len(filas)} con el tomate seguido, {len(usados)} usados (completo y dentro de la zona)

**Referencia:** pie de metro = {D_REAL_MM:.1f} mm · balanza = {PESO_REAL_G:.1f} g

## Calibre frente a pie de metro

| Método | Mediana (mm) | Desv. est. entre frames (mm) | P5 – P95 (mm) | Error (mm) | Error (%) |
|---|---|---|---|---|---|
{chr(10).join(filas_cal)}

## Peso estimado frente a balanza

Modelo: m = {a:.6g} · d^{b:.4f} ({modelo["version"]}, n = {modelo["n"]}, R² = {modelo["r2"]}, RMSE LOO = {modelo["rmse_loo_g"]} g)

| Entrada al modelo | d (mm) | Peso estimado (g) | Error (g) | Error (%) |
|---|---|---|---|---|
| Diámetro real (error solo del modelo) | {D_REAL_MM:.2f} | {p_modelo:.1f} | {em} | {emp} |
| Diámetro por visión (error del sistema) | {d_sistema:.2f} | {p_sistema:.1f} | {es} | {esp} |

Dominio del modelo: {lo} – {hi} mm → el diámetro medido **{"está dentro" if en_dominio else "queda FUERA"}** del dominio.

## Condiciones de uso y limitaciones

- La masa entregada es **estimada a partir del calibre aparente, no medida**.
- El modelo de peso vale para anchos entre {lo} y {hi} mm (dominio de ajuste, n = {modelo["n"]}); fuera de ese rango no se extrapola.
- La validación externa del calibre y del peso se hizo con **un solo ejemplar** ({D_REAL_MM:.1f} mm) medido en {len(usados)} frames.
  Esto cuantifica el sesgo y la repetibilidad en ese diámetro, pero **no** basta para afirmar el error en todo el rango
  del perfil ({ev.cfg["rango_validado_mm"][0]}–{ev.cfg["rango_validado_mm"][1]} mm). Ese rango queda como **no validado** fuera del punto ensayado.
- Medición válida solo dentro de la zona de medición, con la máscara completa (sin tocar el borde), en el montaje y resolución indicados.
- Trabajo pendiente: repetir con 10–15 ejemplares que cubran el rango completo.
"""
    (SALIDA / f"{ID}_resumen.md").write_text(md, encoding="utf-8")
    print(md)
    print(f"Archivos en {SALIDA}")


if __name__ == "__main__":
    main()