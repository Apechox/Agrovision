"""Inspección por cuadro utilizada por la consola y por el operador web."""
import math
import unicodedata
from dataclasses import dataclass

import cv2
import numpy as np

from funciones.caracteristicas.calibre import CalibreEvaluator
from funciones.caracteristicas.madurez import ColorMaturityClassifier
from funciones.caracteristicas.manchas import DarkSpotDetector
from funciones.caracteristicas.peso import PesoEvaluator
from funciones.caracteristicas.confirmacion_especie import ConfirmadorEspecie, etiqueta_especie


class Evaluadores:
    """Agrupa el perfil y los evaluadores por atributo (M4 + M5 + peso)."""

    def __init__(self, perfil, calibrator, fuente):
        self.perfil = perfil
        self.calibrator = calibrator
        self.fuente = fuente
        self.calibre = CalibreEvaluator(perfil)
        self.peso = PesoEvaluator(perfil)
        self.maturity = ColorMaturityClassifier(perfil)
        self.spots = DarkSpotDetector(perfil)


def instance_mask(shape_hw, contour):
    """Construye la máscara binaria (0/255) de un solo tomate a partir de su contorno."""
    mask = np.zeros(shape_hw, dtype=np.uint8)
    cv2.drawContours(mask, [contour], -1, 255, thickness=cv2.FILLED)
    return mask


def _no_evaluable(causa):
    return {
        "label": "No evaluable",
        "c_ratio": None,
        "r_ratio": None,
        "g_ratio": None,
        "defect_ratio": None,
        "regiones": [],
        "causa": causa,
    }


def evaluate_instances(frame, tracked, ev):
    """Calcula calibre, peso, madurez y manchas por tomate seguido."""
    h, w = frame.shape[:2]
    scale = getattr(ev.calibrator, "scale_px_per_mm", None)
    results = []
    for obj in tracked:
        mask = instance_mask((h, w), obj["contour"])
        calibre = ev.calibre.evaluate(obj, ev.calibrator, (w, h))

        if obj.get("is_valid_mask") is False:
            mad = _no_evaluable("Máscara recortada o ambigua")
            man = _no_evaluable("Máscara recortada o ambigua")
        else:
            mad = ev.maturity.process(frame, mask)
            man = ev.spots.process(frame, mask)

        area_mm2 = (cv2.countNonZero(mask) / (scale**2)) if scale else None
        peso = ev.peso.evaluate(calibre, area_mm2)
        results.append({"calibre": calibre, "peso": peso, "madurez": mad, "manchas": man})
    return results


def evaluar_tomates_en_zona(frame, objetos, ev, confirmador):
    """Autoriza cada ID con la evidencia del cuadro antes de invocar cualquier evaluador."""
    estados = confirmador.clasificar_cuadro(objetos)
    medibles = [obj for obj, estado in zip(objetos, estados)
                if estado["perfil_activo"] == ev.perfil.tipo == "tomate"
                and obj.get("is_valid_mask", True)
                and ev.calibrator.is_inside_valid_zone(obj["centroid"])]
    resultados = evaluate_instances(frame, medibles, ev) if medibles else []
    return estados, {obj["id"]: r for obj, r in zip(medibles, resultados)}


def _v(x):
    """Dato ausente => cadena vacía."""
    return "" if x is None else x


def build_row(session_id, frame_idx, timestamp, obj, result, ev):
    mad, man, cal, pes = result["madurez"], result["manchas"], result["calibre"], result["peso"]
    return {
        "session_id": session_id,
        "fuente": ev.fuente,
        "frame_idx": frame_idx,
        "id": obj["id"],
        "timestamp": round(timestamp, 3),
        "tipo": ev.perfil.tipo,
        "ancho_px": obj["bbox"][2],
        "ancho_mm": _v(cal["ancho_mm"]),
        "calibre_categoria": _v(cal["categoria"]),
        "calibre_estado": cal["estado"],
        "calibre_causa": _v(cal["causa"]),
        "peso_g": _v(pes["peso_g"]),
        "peso_estado": pes["estado"],
        "peso_causa": _v(pes["causa"]),
        "madurez_label": mad["label"],
        "c_ratio": _v(mad["c_ratio"]),
        "r_ratio": _v(mad["r_ratio"]),
        "madurez_causa": _v(mad.get("causa")),
        "manchas_label": man["label"],
        "defect_ratio": _v(man["defect_ratio"]),
        "manchas_causa": _v(man.get("causa")),
        "px_per_mm": _v(ev.calibrator.scale_px_per_mm),
        "calibracion_validada": cal["calibracion_validada"],
        "altura_corregida": cal["altura_corregida"],
        "perfil_version": ev.perfil.version,
        "peso_modelo_version": _v(pes["modelo_version"]),
    }


def _ascii(texto):
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()


def _texto(img, linea, x, y, color=(0, 255, 0)):
    linea = _ascii(linea)
    (tw, _), _ = cv2.getTextSize(linea, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
    x = max(2, min(x, img.shape[1] - tw - 2))
    cv2.putText(img, linea, (x, y), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1, cv2.LINE_AA)


def annotate(frame, tracked, results, modo="interfaz", estados_especie=None):
    """modo='interfaz' -> solo el ID.
    modo='prueba' -> métricas limpias sobre el video (estilo original).
    """
    annotated = frame.copy()
    for i, obj in enumerate(tracked):
        result = results.get(obj["id"])
        x, y, _, _ = obj["bbox"]
        cv2.drawContours(annotated, [obj["contour"]], -1, (0, 255, 0), 2)
        cv2.circle(annotated, obj["centroid"], 4, (0, 255, 0), -1)

        texto_especie = etiqueta_especie(estados_especie[i]) if estados_especie else None
        if modo == "interfaz" or result is None:
            etiqueta = f'ID {obj["id"]}'
            if texto_especie:
                etiqueta += f' | {texto_especie}'
            _texto(annotated, etiqueta, x, max(16, y - 8))
            continue

        if result["manchas"]["regiones"]:
            cv2.drawContours(annotated, result["manchas"]["regiones"], -1, (0, 255, 255), 2)

        cal, pes = result["calibre"], result["peso"]
        mad, man = result["madurez"], result["manchas"]

        if cal["ancho_mm"] is not None:
            ancho = f'{cal["ancho_mm"]} mm (prov.)' if not cal["calibracion_validada"] else f'{cal["ancho_mm"]} mm'
            ancho += f' [{cal["categoria"]}]' if cal["categoria"] else f' [{cal["estado"]}]'
        else:
            ancho = cal["estado"]

        peso = f'{pes["peso_g"]} g' if pes["peso_g"] is not None else pes["estado"]
        madurez = mad["label"]
        manchas = man["label"]
        if man["defect_ratio"] is not None and man["defect_ratio"] > 0:
            manchas += f' ({man["defect_ratio"] * 100:.1f}%)'

        lines = [
            f'ID {obj["id"]}  {ancho}',
            f"Peso: {peso}",
            f"Madurez: {madurez}",
            f"Manchas: {manchas}",
        ]
        if texto_especie:
            lines.insert(1, f'Especie: {texto_especie}')

        top = max(16, y - 8 - 18 * len(lines))
        for k, line in enumerate(lines):
            _texto(annotated, line, x, top + 18 * k)

    return annotated


def _dist_centro(obj, calibrator):
    rx, ry, rw, rh = calibrator.valid_roi
    cx, cy = obj["centroid"]
    return math.hypot(cx - (rx + rw / 2), cy - (ry + rh / 2))


def confirmador_para_fuente(foto=False, umbral=None):
    if umbral is None:
        umbral = 0.80 if foto else 0.60
    return ConfirmadorEspecie(frames_confirmacion=1 if foto else 5, umbral_tomate=umbral)


@dataclass
class CuadroInspeccion:
    anotado: np.ndarray
    mascara: np.ndarray
    mascara_limpia: np.ndarray
    objetos: list
    estados: list
    resultados: dict
    recortados: list

    def registrar(self, registry, ev, frame_idx, timestamp):
        for obj in self.objetos:
            result = self.resultados.get(obj["id"])
            if result is not None:
                row = build_row(registry.id_sesion, frame_idx, timestamp, obj, result, ev)
                registry.observe(obj["id"], row, _dist_centro(obj, ev.calibrator), frame_idx)
        registry.confirmar_ausentes({obj["id"] for obj in self.objetos})


def procesar_cuadro(frame, segmenter, tracker, ev, confirmador, modo="interfaz"):
    raw_mask, clean_mask, instances = segmenter.process_with_masks(frame)
    tracked = tracker.update(instances)
    estados_especie, results = evaluar_tomates_en_zona(frame, tracked, ev, confirmador)

    annotated = annotate(frame, tracked, results, modo, estados_especie)

    if any(e["code"] == "ASSOCIATION_AMBIGUOUS" for e in getattr(tracker, "last_events", [])):
        cv2.putText(
            annotated,
            "Asociacion ambigua: observaciones suspendidas",
            (10, 25),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (0, 165, 255),
            1,
        )

    # Tomate cortado por el borde del cuadro: solo cambia el color del contorno (naranja),
    # sin texto, en cualquier modo.
    recortados = [obj for obj in instances if not obj["is_valid_mask"]]
    for obj in recortados:
        cv2.drawContours(annotated, [obj["contour"]], -1, (0, 165, 255), 2)

    return CuadroInspeccion(annotated, raw_mask, clean_mask, tracked, estados_especie, results, recortados)
