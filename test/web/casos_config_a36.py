"""Casos de prueba de la interfaz web para A3.6: configuración guardada (RF10) y tablas de resultados.

Es una prueba de caja negra contra un servidor ya iniciado (misma idea que casos_controles_t362.py).
Guarda y restaura config/interfaz.json: si ya existía una configuración tuya, se devuelve al final.

Uso (dos terminales, con el entorno virtual activado):
    python -m web.server --puerto 8123
    python test/web/casos_config_a36.py --puerto 8123
"""

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import cv2

RAIZ = Path(__file__).resolve().parents[2]
CONFIG = RAIZ / "config" / "interfaz.json"


def main():
    # Los mensajes del servidor llevan tildes y símbolos (≤): la consola de Windows (cp1252) no los imprime.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Casos de A3.6 contra un servidor iniciado")
    parser.add_argument("--puerto", type=int, default=8000)
    base = f"http://127.0.0.1:{parser.parse_args().puerto}"
    resultados = []

    def pedir(ruta, metodo="POST", cuerpo=None):
        datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
        peticion = urllib.request.Request(base + ruta, data=datos, method=metodo)
        try:
            resp = urllib.request.urlopen(peticion, timeout=30)
            return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read())

    def verificar(nombre, condicion, detalle=""):
        resultados.append(bool(condicion))
        print(f"[{'OK   ' if condicion else 'FALLA'}] {nombre}" + (f"  ({detalle})" if detalle else ""))

    respaldo = CONFIG.read_bytes() if CONFIG.exists() else None
    try:
        # Estado limpio: sin sesión, cola vacía, sin archivo guardado.
        pedir("/api/detener")
        time.sleep(0.5)
        pedir("/api/cola/vaciar")
        CONFIG.unlink(missing_ok=True)

        codigo, r = pedir("/api/config/cargar")
        verificar("1. Cargar sin configuración guardada se rechaza con mensaje", codigo == 400, r["mensaje"])

        zona = [60, 50, 300, 200]
        pedir("/api/roi", cuerpo=dict(zip(("x", "y", "w", "h"), zona)))
        codigo, r = pedir("/api/config/guardar")
        guardado = json.loads(CONFIG.read_text(encoding="utf-8"))
        verificar("2. Guardar conserva la zona YOLO", codigo == 200 and guardado["zona"] == zona)

        pedir("/api/roi", cuerpo={"completa": True})
        # Configuración escrita por una versión anterior de la web.
        guardado.update(version=1, hsv={"min": [0, 70, 50], "max": [179, 255, 255]})
        CONFIG.write_text(json.dumps(guardado))
        codigo, r = pedir("/api/config/cargar")
        verificar("3. Cargar recupera la zona de una configuración anterior",
                  codigo == 200 and pedir("/api/estado", "GET")[1]["roi"]["personalizada"], r["mensaje"])

        CONFIG.write_text("{ no es json", encoding="utf-8")
        codigo, r = pedir("/api/config/cargar")
        verificar("4. Un archivo dañado se informa, sin romper el servidor", codigo == 400, r["mensaje"])

        CONFIG.write_text(json.dumps({"zona": [0, 0, -1, 2]}), encoding="utf-8")
        codigo, r = pedir("/api/config/cargar")
        verificar("5. Una zona inválida se rechaza", codigo == 400, r["mensaje"])
        pedir("/api/roi", cuerpo={"completa": True})

        cap = cv2.VideoCapture(str(RAIZ / "dataset/videos/tomates_sabana_gris_1.mp4"))
        try:
            ok, frame = cap.read()
            assert ok
        finally:
            cap.release()
        datos = cv2.imencode(".png", frame)[1].tobytes()
        peticion = urllib.request.Request(base + "/api/fuente/archivo?nombre=tomate.png", data=datos)
        with urllib.request.urlopen(peticion, timeout=30) as respuesta:
            assert respuesta.status == 200
        pedir("/api/iniciar")
        t0 = time.time()
        while time.time() - t0 < 60 and pedir("/api/estado", "GET")[1]["ocupado"]:
            time.sleep(0.3)
        codigo, r = pedir("/api/config/guardar")
        verificar("6. Guardar con una sesión terminada funciona", codigo == 200)
        estado = pedir("/api/estado", "GET")[1]
        fila = estado["registro"][0] if estado["registro"] else {}
        verificar("7. La fila del registro trae tipo, madurez y manchas",
                  all(fila.get(k) not in (None, "") for k in ("tipo", "madurez", "manchas")),
                  f"{fila.get('tipo')}, {fila.get('madurez')}, {fila.get('manchas')}")
        medida = [o for o in estado["observaciones"] if o["valida"]]
        verificar("8. Las observaciones actuales incluyen tipo y peso",
                  bool(medida) and "tipo" in medida[0] and "peso_g" in medida[0],
                  f"peso_g={medida[0].get('peso_g')} ({medida[0].get('peso_estado')})" if medida else "sin medida")
        pedir("/api/repetir")
        pedir("/api/cola/vaciar")
    finally:
        pedir("/api/roi", cuerpo={"completa": True})
        if respaldo is not None:
            CONFIG.write_bytes(respaldo)  # se devuelve la configuración que había antes
        else:
            CONFIG.unlink(missing_ok=True)

    fallas = resultados.count(False)
    print(f"\n{len(resultados) - fallas} de {len(resultados)} verificaciones OK")
    sys.exit(1 if fallas else 0)


if __name__ == "__main__":
    main()
