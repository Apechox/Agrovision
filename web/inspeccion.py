"""Sesión YOLO de una fuente y representación de sus detecciones para la web."""
from pathlib import Path

from funciones.caracteristicas.calib import Calibrator
from funciones.caracteristicas.confirmacion_especie import etiqueta_especie
from funciones.caracteristicas.perfiles import Perfil
from funciones.inspeccion import Evaluadores, confirmador_para_fuente, procesar_cuadro
from funciones.tracking.track import CentroidTracker

RAIZ = Path(__file__).resolve().parents[1]
CONFIG_CALIB = RAIZ / "config" / "calib.json"
PESOS = RAIZ / "modelo" / "pesos" / "especies_v3_best.pt"


class InspeccionYOLO:
    def __init__(self, segmentador, lock_modelo, fuente, foto, calibrador=None):
        self.segmentador = segmentador
        self.lock_modelo = lock_modelo
        self.seguidor = CentroidTracker()
        self.confirmador = confirmador_para_fuente(foto)
        self.calibrador = calibrador or Calibrator(CONFIG_CALIB, fuente)
        self.ev = Evaluadores(Perfil.cargar("tomate"), self.calibrador, fuente)

    def procesar(self, frame):
        # La vista previa y el trabajador pueden compartir los pesos, nunca sus IDs.
        with self.lock_modelo:
            return procesar_cuadro(frame, self.segmentador, self.seguidor, self.ev, self.confirmador)


def observaciones_actuales(cuadro):
    observaciones = []
    for obj, estado in zip(cuadro.objetos, cuadro.estados):
        etiqueta = etiqueta_especie(estado)
        resultado = cuadro.resultados.get(obj["id"])
        obs = {"id": obj["id"], "tipo": etiqueta, "valida": resultado is not None,
               "validez": "Fuera de zona" if estado["perfil_activo"] else etiqueta}
        if resultado is not None:
            cal, peso = resultado["calibre"], resultado["peso"]
            obs.update(validez="Válida", ancho_px=obj["bbox"][2], ancho_mm=cal["ancho_mm"],
                       peso_g=peso["peso_g"], peso_estado=peso["estado"],
                       calibre=cal["categoria"] or cal["estado"], estado_calibre=cal["estado"],
                       madurez=resultado["madurez"]["label"], manchas=resultado["manchas"]["label"])
        observaciones.append(obs)
    for _ in cuadro.recortados:
        observaciones.append({"id": None, "tipo": "", "valida": False, "validez": "Máscara cortada por el borde"})
    return observaciones
