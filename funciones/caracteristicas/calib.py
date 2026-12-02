"""
MÓDULO DE CALIBRACIÓN (Actividad A2.5)

¿CÓMO TRABAJAR AQUÍ?
1. Mide un objeto patrón (o un tomate con pie de metro) en el video a la altura fija definida.
2. Calcula cuántos píxeles mide de ancho en la imagen y divídelo por su medida real en milímetros.
3. Actualiza ese valor en el archivo `config/calib.json` bajo la llave `"px_per_mm"`.
"""

import json
from pathlib import Path


class Calibrator:
    def __init__(self, config_path="config/calib.json", fuente=None):
        self.scale_px_per_mm = 8.5  # Valor por defecto
        self.valid_roi = [50, 50, 540, 380]  # [x, y, ancho, alto]

        self.validated = False
        self.camera_height_mm = 900

        self.montaje = None
        self.resolucion = None
        if Path(config_path).exists():
            with open(config_path, "r", encoding="utf-8") as f:
                config = json.load(f)
                self.validated = bool(config.get("validated", False))
                self.camera_height_mm = config.get("camera_height_mm") or 900
                self.scale_px_per_mm = config.get("px_per_mm", self.scale_px_per_mm)
                self.valid_roi = config.get("valid_zone_bbox", self.valid_roi)

            nombre = Path(fuente).name.casefold() if fuente else ""
            for montaje, datos in config.get("montajes", {}).items():
                eje = "ancho" if "ancho_px_por_video" in datos else "longitud"
                medidas_px = {k.casefold(): v for k, v in datos[f"{eje}_px_por_video"].items()}
                if nombre in medidas_px:
                    self.montaje = montaje
                    self.scale_px_per_mm = medidas_px[nombre] / datos[f"{eje}_banda_mm"]
                    self.camera_height_mm = datos["camera_height_mm"]
                    self.resolucion = tuple(datos["resolucion"])
                    self.validated = datos.get("validated", False)
                    break

    def altura_para_calibre(self, perfil_calibre):
        # Una altura explícita del perfil (o de la CLI) tiene prioridad.
        altura = perfil_calibre.get("altura_camara_mm")
        return self.camera_height_mm if altura is None and self.montaje else altura

    def pixels_to_mm(self, width_px):
        """Convierte un ancho en píxeles a milímetros usando la escala calibrada."""
        if self.scale_px_per_mm <= 0:
            raise ValueError("Escala de calibración inválida (debe ser > 0).")
        return round(width_px / self.scale_px_per_mm, 2)

    def is_inside_valid_zone(self, centroid):
        """Verifica si el centroide (cx, cy) del tomate está dentro de la zona sin distorsión."""
        cx, cy = centroid
        rx, ry, rw, rh = self.valid_roi
        return (rx <= cx <= rx + rw) and (ry <= cy <= ry + rh)
