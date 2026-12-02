"""Calibración por montaje en los videos originales de la cinta."""
import unittest

from funciones.caracteristicas.calib import Calibrator
from funciones.caracteristicas.calibre import CalibreEvaluator
from web.inspeccion import CONFIG_CALIB


class CalibracionMontajesTests(unittest.TestCase):
    objeto = {"bbox": (100, 100, 38, 37), "centroid": (119, 118)}

    def test_escala_horizontal_y_altura_de_cada_clip(self):
        for nombre, longitud_px in (
            ("SET2-CEBOLLAS-LIMONES-TOMATES.mp4", 623),
            ("SET2-CEBOLLAS-TOMATES.mp4", 650),
            ("SET2-CEBOLLAS-TOMATES-2.mp4", 649),
        ):
            with self.subTest(nombre=nombre):
                cal = Calibrator(CONFIG_CALIB, "videos/" + nombre)
                resultado = CalibreEvaluator().evaluate(self.objeto, cal, (640, 360))
                plano = 38 * 1220 / longitud_px
                self.assertAlmostEqual(resultado["ancho_mm"], plano / (1 + plano / 2120), places=1)
                self.assertTrue(resultado["altura_corregida"])
                self.assertFalse(resultado["calibracion_validada"])

    def test_set1_usa_el_tramo_horizontal_visible_y_altura_del_montaje(self):
        for nombre in ("SET1-CEBOLLAS-TOMATES.mp4", "SET1-SOLO-TOMATES.mp4", "SET1-SOLO-TOMATES-2.mp4"):
            with self.subTest(nombre=nombre):
                cal = Calibrator(CONFIG_CALIB, nombre)
                resultado = CalibreEvaluator().evaluate(self.objeto, cal, (640, 360))
                self.assertAlmostEqual(cal.scale_px_per_mm, 640 / 930)
                plano = 38 * 930 / 640
                self.assertAlmostEqual(resultado["ancho_mm"], plano / (1 + plano / 1650), places=1)
                self.assertTrue(resultado["altura_corregida"])
                self.assertFalse(resultado["calibracion_validada"])

    def test_video_sin_montaje_conserva_la_calibracion_general(self):
        cal = Calibrator(CONFIG_CALIB, "muestra.mp4")
        general = Calibrator(CONFIG_CALIB)
        resultado = CalibreEvaluator().evaluate(self.objeto, cal, (640, 360))
        self.assertEqual(resultado["ancho_mm"], general.pixels_to_mm(38))
        self.assertFalse(resultado["altura_corregida"])

    def test_otro_tamano_de_imagen_no_hereda_la_escala_en_pixeles(self):
        cal = Calibrator(CONFIG_CALIB, "SET2-CEBOLLAS-LIMONES-TOMATES.mp4")
        resultado = CalibreEvaluator().evaluate(self.objeto, cal, (320, 180))
        self.assertIsNone(resultado["ancho_mm"])
        self.assertIn("resolución", resultado["causa"])
