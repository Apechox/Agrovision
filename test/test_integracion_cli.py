"""El filtro de integración debe actuar antes de medir y de construir la fila CSV."""
import unittest
from unittest.mock import patch

from funciones.caracteristicas.calib import Calibrator
from funciones.caracteristicas.confirmacion_especie import ConfirmadorEspecie
from funciones.caracteristicas.perfiles import Perfil
from funciones.inspeccion import Evaluadores, evaluar_tomates_en_zona


class IntegracionTomateTests(unittest.TestCase):
    def test_solo_el_tomate_confirmado_en_zona_llega_a_los_evaluadores(self):
        for tomate, otro in (
            ({"candidato_tomate_clasico": True}, {"candidato_tomate_clasico": False}),
            ({"tipo_detectado": "tomate", "confianza": 0.91},
             {"tipo_detectado": "no_reconocido", "confianza": 0.90}),
        ):
            with self.subTest(prediccion=tomate):
                ev = Evaluadores(Perfil.cargar("tomate"), Calibrator(), "prueba")
                ev.calibrator.valid_roi = (50, 50, 100, 100)
                confirmador = ConfirmadorEspecie()
                producto = dict(tomate, id=1, centroid=(100, 100))
                objetos = [dict(otro, id=2, centroid=(110, 100)), producto,
                           dict(tomate, id=3, centroid=(0, 0))]
                with patch("funciones.inspeccion.evaluate_instances", return_value=["medido"]) as medir:
                    for _ in range(4):
                        _, resultados = evaluar_tomates_en_zona(None, objetos, ev, confirmador)
                        self.assertEqual(resultados, {})
                    medir.assert_not_called()
                    estados, resultados = evaluar_tomates_en_zona(None, objetos, ev, confirmador)
                    self.assertTrue(estados[0]["confirmado"])
                    self.assertIsNone(estados[0]["perfil_activo"])
                    self.assertEqual(resultados, {1: "medido"})
                    medir.assert_called_once_with(None, [producto], ev)
