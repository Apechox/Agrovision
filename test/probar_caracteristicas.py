"""Prueba M4/M5 sobre fotos sueltas: madurez, manchas y calibre.
Uso (desde la raíz Agrovision):  python -m test.probar_caracteristicas
  1) eliges la característica  2) eliges la foto
  -> anota, muestra y guarda en docs/evidencia_<caracteristica>/<foto>_<caracteristica>.png
Se repite hasta que presiones Enter sin elegir nada.
"""
import sys
import unicodedata
from pathlib import Path

import cv2
import numpy as np

RAIZ_PROYECTO = Path(__file__).resolve().parents[1]   # .../Agrovision
if str(RAIZ_PROYECTO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROYECTO))

from funciones.caracteristicas.perfiles import Perfil, RAIZ
from funciones.caracteristicas.madurez import ColorMaturityClassifier
from funciones.caracteristicas.manchas import DarkSpotDetector      # <-- ajusta nombre de archivo
from funciones.caracteristicas.calibre import CalibreEvaluator      # <-- ajusta nombre de archivo
from funciones.segmentación.seg import ClassicSegmenter

SEGMENTADOR = ClassicSegmenter()   # mismos parámetros que en tu pipeline
MAX_VENTANA = 1100
GRIS = (160, 160, 160)
COLOR_MANCHA = (255, 0, 255)
COLORES = {
    "Maduro": (0, 0, 255), "En transición": (0, 165, 255), "Verde": (0, 200, 0),
    "Sin manchas": (0, 200, 0), "Con manchas": (255, 0, 255),
    "Válido": (0, 200, 0), "Provisional": (0, 220, 255), "Fuera de rango": (0, 0, 255),
}


# ---------------- calibrador para fotos de dataset ----------------
class CalibradorManual:
    """Imita la interfaz del Calibrator real para fotos sin montaje (escala dada a mano).
    Siempre queda como NO validado -> el calibre sale 'Provisional'."""

    def __init__(self, escala_px_mm):
        self.scale_px_per_mm = escala_px_mm
        self.resolucion = None
        self.montaje = "foto de dataset"
        self.validated = False

    def is_inside_valid_zone(self, centroid):
        return True

    def pixels_to_mm(self, px):
        return px / self.scale_px_per_mm

    def altura_para_calibre(self, cfg):
        return cfg.get("altura_camara_mm")


def ajustar_vista(img):
    f = min(1.0, MAX_VENTANA / max(img.shape[:2]))
    vista = cv2.resize(img, None, fx=f, fy=f) if f < 1 else img.copy()
    return vista, f


def medir_escala(frame):
    """Clic en 2 puntos de un objeto de largo conocido (regla, moneda...) y escribes los mm."""
    vista, f = ajustar_vista(frame)
    puntos = []
    win = "Escala: clic en 2 puntos de largo conocido (ESC cancela)"

    def cb(ev, x, y, *_):
        if ev == cv2.EVENT_LBUTTONDOWN and len(puntos) < 2:
            puntos.append((x / f, y / f))
            cv2.circle(vista, (x, y), 5, (0, 255, 255), -1)
            if len(puntos) == 2:
                p0 = tuple(int(c * f) for c in puntos[0])
                cv2.line(vista, p0, (x, y), (0, 255, 255), 2)
            cv2.imshow(win, vista)

    cv2.imshow(win, vista)
    cv2.setMouseCallback(win, cb)
    while len(puntos) < 2:
        if cv2.waitKey(30) == 27:
            break
    cv2.waitKey(400)
    cv2.destroyWindow(win)
    if len(puntos) < 2:
        return None
    px = float(np.hypot(puntos[1][0] - puntos[0][0], puntos[1][1] - puntos[0][1]))
    mm = float(input(f"  Distancia marcada = {px:.1f} px. ¿Cuántos mm son? ").replace(",", "."))
    print(f"  Escala = {px / mm:.3f} px/mm")
    return px / mm


def pedir_escala(frame):
    txt = input("  Escala px/mm (Enter = medir con 2 clics): ").strip()
    if txt:
        return float(txt.replace(",", "."))
    return medir_escala(frame)


# ---------------- E/S compatible con rutas con tildes (Windows) ----------------
def leer(ruta):
    img = cv2.imdecode(np.fromfile(str(ruta), np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError(f"No se pudo leer {ruta}")
    return img


def guardar(ruta, img):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    cv2.imencode(ruta.suffix, img)[1].tofile(str(ruta))


def sin_tildes(t):  # cv2.putText no dibuja tildes
    return unicodedata.normalize("NFKD", str(t)).encode("ascii", "ignore").decode()


# ---------------- segmentación ----------------
def segmentar(frame):
    """Lista de (mascara 0/255, instancia de seg.py), una por tomate."""
    _, instances = SEGMENTADOR.process(frame)
    salida = []
    for inst in instances:
        m = np.zeros(frame.shape[:2], np.uint8)
        cv2.drawContours(m, [inst["contour"]], -1, 255, cv2.FILLED)
        salida.append((m, inst))
    return salida


# ---------------- evaluación ----------------
def evaluar(caract, frame, segs, ev, calibrador=None):
    resultados = []
    for m, inst in segs:
        if caract == "madurez":
            r = ev["madurez"].process(frame, m)
        elif caract == "manchas":
            r = ev["manchas"].process(frame, m)
        else:
            r = ev["calibre"].evaluate(inst, calibrador)   # calibre ya revisa is_valid_mask
        if caract != "calibre" and not inst["is_valid_mask"]:
            r["causa"] = (r["causa"] + " | " if r["causa"] else "") + "Toca el borde"
        resultados.append(r)
    return resultados


def resumen(caract, r):
    """(etiqueta corta, lineas de texto) para anotar e imprimir."""
    if caract == "madurez":
        et = r["label"]
        lineas = [et]
        if r["r_ratio"] is not None:
            lineas.append(f"R={r['r_ratio']:.2f} C={r['c_ratio']:.2f} G={r['g_ratio']:.2f}")
    elif caract == "manchas":
        et = r["label"]
        lineas = [et]
        if r["defect_ratio"] is not None:
            lineas.append(f"D={r['defect_ratio'] * 100:.1f}%  regiones={r['n_regiones']}")
    else:
        et = r["estado"].split(" (")[0]          # 'Provisional (...)' -> 'Provisional'
        lineas = [et]
        if r["ancho_mm"] is not None:
            lineas.append(f"{r['ancho_mm']:.1f} mm  {r['categoria'] or '-'}")
    if r.get("causa"):
        lineas.append(r["causa"])
    return et, lineas


# ---------------- anotación ----------------
def texto_con_fondo(img, lineas, x, y, col, esc):
    fuente = cv2.FONT_HERSHEY_SIMPLEX
    fs, gr = 0.6 * esc, max(1, int(round(1.5 * esc)))
    alto = int(26 * esc)
    lineas = [sin_tildes(l) for l in lineas]
    ancho = max(cv2.getTextSize(l, fuente, fs, gr)[0][0] for l in lineas) + 10
    y0 = max(0, y - alto * len(lineas) - 6)
    x0 = min(max(0, x), max(0, img.shape[1] - ancho))
    cv2.rectangle(img, (x0, y0), (x0 + ancho, y0 + alto * len(lineas) + 6), (0, 0, 0), -1)
    cv2.rectangle(img, (x0, y0), (x0 + ancho, y0 + alto * len(lineas) + 6), col, gr)
    for j, l in enumerate(lineas):
        cv2.putText(img, l, (x0 + 5, y0 + alto * (j + 1)), fuente, fs, (255, 255, 255), gr, cv2.LINE_AA)


def anotar(caract, frame, segs, resultados):
    out = frame.copy()
    esc = max(1.0, max(frame.shape[:2]) / 900)
    for i, ((_, inst), r) in enumerate(zip(segs, resultados), 1):
        et, lineas = resumen(caract, r)
        col = COLORES.get(et, GRIS)
        cv2.drawContours(out, [inst["contour"]], -1, col, max(2, int(3 * esc)))
        if caract == "manchas" and r.get("regiones"):
            cv2.drawContours(out, r["regiones"], -1, COLOR_MANCHA, max(1, int(2 * esc)))
        x, y, _, _ = inst["bbox"]
        texto_con_fondo(out, [f"#{i} {lineas[0]}"] + lineas[1:], x, y, col, esc)
    if not segs:
        texto_con_fondo(out, ["Sin tomates segmentados"], 10, 60, GRIS, esc)
    texto_con_fondo(out, [caract.upper()], 10, int(40 * esc), (255, 255, 255), esc)
    return out


# ---------------- flujo ----------------
def procesar(ruta, caract, ev):
    ruta = Path(ruta)
    frame = leer(ruta)
    segs = segmentar(frame)

    calibrador = None
    if caract == "calibre":
        escala = pedir_escala(frame)
        if not escala:
            print("  Sin escala, se cancela.")
            return
        calibrador = CalibradorManual(escala)

    resultados = evaluar(caract, frame, segs, ev, calibrador)

    print(f"\n=== {caract.upper()} · {ruta.name}  ({len(segs)} tomate(s)) ===")
    for i, r in enumerate(resultados, 1):
        print(f"  #{i}: " + " | ".join(resumen(caract, r)[1]))

    anotada = anotar(caract, frame, segs, resultados)
    destino = RAIZ / "docs" / f"evidencia_{caract}" / f"{ruta.stem}_{caract}.png"
    guardar(destino, anotada)
    print(f"  -> guardada en {destino}")

    vista, _ = ajustar_vista(anotada)
    cv2.imshow("Resultado (cualquier tecla para seguir)", vista)
    cv2.waitKey(0)
    cv2.destroyAllWindows()


def elegir_foto():
    import tkinter as tk
    from tkinter import filedialog
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    ruta = filedialog.askopenfilename(
        title="Elige una foto",
        filetypes=[("Imágenes", "*.jpg *.jpeg *.png *.bmp"), ("Todos", "*.*")])
    root.destroy()
    return ruta


def main():
    perfil = Perfil.cargar("tomate")
    ev = {"madurez": ColorMaturityClassifier(perfil),
          "manchas": DarkSpotDetector(perfil),
          "calibre": CalibreEvaluator(perfil)}
    opciones = {"1": "madurez", "2": "manchas", "3": "calibre"}
    while True:
        op = input("\n¿Qué probar? [1] madurez  [2] manchas  [3] calibre  [Enter] salir: ").strip()
        if op not in opciones:
            break
        ruta = elegir_foto()
        if ruta:
            procesar(ruta, opciones[op], ev)


if __name__ == "__main__":
    main()