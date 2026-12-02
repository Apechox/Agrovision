"""Confirma el tipo por ID antes de habilitar los atributos del perfil de tomate."""


class ConfirmadorEspecie:
    def __init__(self, frames_confirmacion=5, umbral_confianza=0.6, umbral_tomate=0.6):
        self.frames_confirmacion = frames_confirmacion
        self.umbral_confianza = umbral_confianza
        self.umbral_tomate = umbral_tomate
        self._rachas = {}
        self._descartados = {}

    def clasificar_cuadro(self, objetos):
        """Una ausencia interrumpe la racha aunque el rastreador conserve el ID."""
        presentes = {obj["id"] for obj in objetos}
        for oid in self._descartados.keys() - presentes:
            del self._descartados[oid]
        for oid in self._rachas.keys() - presentes:
            del self._rachas[oid]
        return [self.actualizar(obj) for obj in objetos]

    def actualizar(self, obj):
        oid = obj["id"]
        especie = obj.get("tipo_detectado")
        if "candidato_tomate_clasico" in obj:
            especie = "tomate" if obj["candidato_tomate_clasico"] else "no_reconocido"
        else:
            umbral = self.umbral_tomate if especie == "tomate" else self.umbral_confianza
            if not (umbral <= (obj.get("confianza") or 0) <= 1):
                especie = None

        if oid in self._descartados:
            especie = self._descartados[oid]
            confirmado = True
        else:
            anterior, cuadros = self._rachas.get(oid, (None, 0))
            cuadros = cuadros + 1 if especie == anterior else 1
            self._rachas[oid] = (especie, cuadros)
            confirmado = especie is not None and cuadros >= self.frames_confirmacion
            if confirmado and especie != "tomate":
                self._descartados[oid] = especie
        return {
            "especie": especie,
            "confirmado": confirmado,
            "confianza": obj.get("confianza"),
            "propuesta": obj.get("tipo_detectado"),
            "perfil_activo": "tomate" if confirmado and especie == "tomate" else None,
        }


def etiqueta_especie(estado):
    if not estado["confirmado"]:
        if estado["propuesta"] and estado["confianza"] is not None:
            return f'Pendiente ({estado["propuesta"]} {estado["confianza"]:.2f})'
        return "Pendiente"
    if estado["perfil_activo"]:
        return "Tomate"
    especie = estado["especie"]
    return "No interés" if especie == "no_reconocido" else f"No interés ({especie})"
