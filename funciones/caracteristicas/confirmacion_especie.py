"""Confirmación de especie por ID y resolución de perfil (OE4, T4.5.2).

Problema que resuelve: `YoloSegmenter` entrega `tipo_detectado`/`confianza` por
CUADRO, sin memoria entre cuadros. Mostrar esa predicción cruda junto al ID no es
lo mismo que "confirmar" una especie para un tracked-ID, y no existía ninguna
selección de perfil según la especie detectada (solo hay perfil calibrado para
tomate en config/perfiles/).

Qué hace esta clase:
- Mantiene, por ID de seguimiento, una racha de cuadros consecutivos en que el
  modelo propuso la MISMA especie con confianza >= umbral. Al llegar a
  `frames_confirmacion`, el ID pasa de "pendiente" a "confirmado" para esa
  especie (y se queda así; no se re-abre una vez confirmado, salvo que el ID
  se reasigne, lo cual el tracker ya maneja como un ID nuevo).
- Resuelve qué perfil corresponde a la especie confirmada. Si no existe un
  perfil calibrado para esa especie (hoy, cualquiera que no sea "tomate"),
  cae explícitamente al perfil por defecto y lo marca como `fallback=True`,
  en vez de fingir que hay una calibración que no existe.

Qué NO hace (a propósito): no cambia qué evaluador de calibre/peso/madurez
usa el pipeline. Los evaluadores (`Evaluadores` en main_test.py) siguen
calibrados solo para tomate; esta clase decide y expone qué perfil
"correspondería" usar, para que main_test.py lo muestre y lo registre, sin
inventar una calibración física que no existe para manzana/uva/frutilla/pimentón.

ACTUALIZACIÓN (especies_v3): el modelo ahora puede predecir una 6ª clase,
"no_reconocido" (objetos de la cinta que no son ninguna de las 5 especies,
entrenada con ejemplos reales de cebolla/limón). Para esa clase NO tiene
sentido resolver un perfil de fallback -- no es "una especie sin perfil
propio", es "no es ninguna fruta/verdura reconocida". Por eso se trata aparte:
`_estado_confirmado` detecta esta clase y devuelve `perfil_activo=None`,
`no_identificado=True`, sin tocar `_resolver_perfil` ni el aviso de fallback.
"""
from funciones.caracteristicas.perfiles import Perfil, PerfilInvalido, PERFILES_DIR

ESPECIE_NO_RECONOCIDA = "no_reconocido"


class ConfirmadorEspecie:
    def __init__(
        self,
        directorio_perfiles=PERFILES_DIR,
        frames_confirmacion=5,
        umbral_confianza=0.6,
        perfil_por_defecto="tomate",
    ):
        self.directorio_perfiles = directorio_perfiles
        self.frames_confirmacion = frames_confirmacion
        self.umbral_confianza = umbral_confianza
        self.perfil_por_defecto = perfil_por_defecto

        self._racha = {}  # id -> {"especie": str, "cuadros": int}
        self._confirmados = {}  # id -> especie confirmada
        self._cache_perfiles = {}  # especie -> Perfil | None (None = no existe)
        self._avisados = set()  # especies ya avisadas por consola como sin perfil

    def actualizar(self, obj):
        """Procesa un objeto trackeado de un cuadro (dict con 'id' y,
        si viene de YoloSegmenter, 'tipo_detectado'/'confianza').

        Devuelve un dict:
            confirmado: bool
            especie: str | None           (lo que hay, confirmado o no)
            confianza: float | None        (solo mientras está pendiente)
            perfil_activo: str | None      (tipo del perfil a usar, solo si confirmado)
            fallback: bool                 (True si perfil_activo != especie confirmada)
        """
        oid = obj["id"]
        especie = obj.get("tipo_detectado")
        confianza = obj.get("confianza")

        if oid in self._confirmados:
            return self._estado_confirmado(oid)

        if especie is None or confianza is None:
            # Segmentador clásico (sin modelo de especie): nada que confirmar.
            return {
                "confirmado": False,
                "especie": None,
                "confianza": None,
                "perfil_activo": None,
                "fallback": False,
                "no_identificado": False,
            }

        racha = self._racha.get(oid)
        if racha is None or racha["especie"] != especie:
            racha = {"especie": especie, "cuadros": 0}
        if confianza >= self.umbral_confianza:
            racha["cuadros"] += 1
        else:
            racha["cuadros"] = 0
        self._racha[oid] = racha

        if racha["cuadros"] >= self.frames_confirmacion:
            self._confirmados[oid] = especie
            self._racha.pop(oid, None)
            return self._estado_confirmado(oid)

        return {
            "confirmado": False,
            "especie": especie,
            "confianza": confianza,
            "perfil_activo": None,
            "fallback": False,
            "no_identificado": False,
        }

    def _estado_confirmado(self, oid):
        especie = self._confirmados[oid]

        if especie == ESPECIE_NO_RECONOCIDA:
            return {
                "confirmado": True,
                "especie": especie,
                "confianza": None,
                "perfil_activo": None,
                "fallback": False,
                "no_identificado": True,
            }

        perfil, es_fallback = self._resolver_perfil(especie)
        return {
            "confirmado": True,
            "especie": especie,
            "confianza": None,
            "perfil_activo": perfil.tipo if perfil else None,
            "fallback": es_fallback,
            "no_identificado": False,
        }

    def _resolver_perfil(self, especie):
        if especie not in self._cache_perfiles:
            try:
                self._cache_perfiles[especie] = Perfil.cargar(
                    tipo=especie, directorio=self.directorio_perfiles
                )
            except PerfilInvalido:
                self._cache_perfiles[especie] = None

        perfil = self._cache_perfiles[especie]
        if perfil is not None:
            return perfil, False

        if especie not in self._avisados:
            print(
                f"[AVISO] No hay perfil calibrado para '{especie}'; "
                f"se usa '{self.perfil_por_defecto}' por defecto.",
                flush=True,
            )
            self._avisados.add(especie)

        if self.perfil_por_defecto not in self._cache_perfiles:
            try:
                self._cache_perfiles[self.perfil_por_defecto] = Perfil.cargar(
                    tipo=self.perfil_por_defecto, directorio=self.directorio_perfiles
                )
            except PerfilInvalido:
                self._cache_perfiles[self.perfil_por_defecto] = None

        return self._cache_perfiles[self.perfil_por_defecto], True