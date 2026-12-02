"""Prueba M5 · Madurez sobre fotos reales.
Uso:  python probar_madurez.py              -> abre selector de archivos (se repite hasta cancelar)
      python probar_madurez.py foto.jpg     -> procesa esa foto directamente
Guarda el resultado en salidas/madurez/<nombre>_madurez.png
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
from funciones.caracteristicas.madurez import ColorMaturityClassifier  # <-- ajusta la ruta
from funciones.segmentación.seg import ClassicSegmenter

SEGMENTADOR = ClassicSegmenter()

COLORES = {"Maduro": (0, 0, 255), "En transición": (0, 165, 255), "Verde": (0, 200, 0)}
GRIS = (160, 160, 160)
SALIDA = RAIZ / "docs" / "evidencia_madurez"
MAX_VENTANA = 1100  # px, lado mayor de la ventana


def segmentar(frame):
    _, instances = SEGMENTADOR.process(frame)
    salida = []
    for inst in instances:
        m = np.zeros(frame.shape[:2], np.uint8)
        cv2.drawContours(m, [inst["contour"]], -1, 255, cv2.FILLED)
        salida.append((m, inst["is_valid_mask"]))
    return salida


# ---------------- flujo ----------------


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
    return unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()


# ---------------- anotación ----------------
def texto_con_fondo(img, lineas, x, y, col, esc):
    fuente = cv2.FONT_HERSHEY_SIMPLEX
    fs, gr = 0.6 * esc, max(1, int(round(1.5 * esc)))
    alto = int(26 * esc)
    ancho = max(cv2.getTextSize(l, fuente, fs, gr)[0][0] for l in lineas) + 10
    y0 = max(0, y - alto * len(lineas) - 6)
    x0 = min(max(0, x), img.shape[1] - ancho)
    cv2.rectangle(img, (x0, y0), (x0 + ancho, y0 + alto * len(lineas) + 6), (0, 0, 0), -1)
    cv2.rectangle(img, (x0, y0), (x0 + ancho, y0 + alto * len(lineas) + 6), col, gr)
    for j, l in enumerate(lineas):
        cv2.putText(img, l, (x0 + 5, y0 + alto * (j + 1)), fuente, fs, (255, 255, 255), gr, cv2.LINE_AA)


def anotar(frame, mascaras, resultados):
    out = frame.copy()
    esc = max(1.0, max(frame.shape[:2]) / 900)
    for i, (m, res) in enumerate(zip(mascaras, resultados), 1):
        col = COLORES.get(res["label"], GRIS)
        cnts, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(out, cnts, -1, col, max(2, int(3 * esc)))
        x, y, _, _ = cv2.boundingRect(max(cnts, key=cv2.contourArea))
        lineas = [f"#{i} {sin_tildes(res['label'])}"]
        if res["r_ratio"] is not None:
            lineas.append(f"R={res['r_ratio']:.2f} C={res['c_ratio']:.2f} G={res['g_ratio']:.2f}")
        if res["causa"]:
            lineas.append(sin_tildes(res["causa"]))
        texto_con_fondo(out, lineas, x, y, col, esc)
    if not mascaras:
        texto_con_fondo(out, ["Sin tomates segmentados"], 10, 60, GRIS, esc)
    return out


# ---------------- flujo ----------------
def procesar(ruta, clf):
    ruta = Path(ruta)
    frame = leer(ruta)
    segs = segmentar(frame)
    mascaras = [m for m, _ in segs]
    resultados = []
    for m, valida in segs:
        r = clf.process(frame, m)
        if not valida:
            r["causa"] = (r["causa"] + " | " if r["causa"] else "") + "Toca el borde"
        resultados.append(r)

    print(f"\n=== {ruta.name}  ({len(mascaras)} tomate(s)) ===")
    for i, r in enumerate(resultados, 1):
        print(f"  #{i}: {r['label']:<14} R={r['r_ratio']}  C={r['c_ratio']}  G={r['g_ratio']}  "
              f"validos={r['pixeles_validos']}  {r['causa'] or ''}")

    anotada = anotar(frame, mascaras, resultados)
    destino = SALIDA / f"{ruta.stem}_madurez.png"
    guardar(destino, anotada)
    print(f"  -> guardada en {destino}")

    f = MAX_VENTANA / max(anotada.shape[:2])
    vista = cv2.resize(anotada, None, fx=f, fy=f) if f < 1 else anotada
    cv2.imshow("Madurez (cualquier tecla para seguir)", vista)
    cv2.waitKey(0)
    cv2.destroyAllWindows()

def elegir_foto():
    import tkinter as tk
    from tkinter import filedialog
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    ruta = filedialog.askopenfilename(
        title="Elige una foto de tomate",
        filetypes=[("Imágenes", "*.jpg *.jpeg *.png *.bmp"), ("Todos", "*.*")])
    root.destroy()
    return ruta


def main():
    clf = ColorMaturityClassifier(Perfil.cargar("tomate"))
    if len(sys.argv) > 1:
        for ruta in sys.argv[1:]:
            procesar(ruta, clf)
        return
    while True:
        ruta = elegir_foto()
        if not ruta:
            break
        procesar(ruta, clf)


if __name__ == "__main__":
    main()