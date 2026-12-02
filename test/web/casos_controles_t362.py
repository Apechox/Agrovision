"""Casos de prueba de controles y avisos de la interfaz web (T3.6.2, RF8 y RF11).

Es una prueba de caja negra: llama a la API HTTP de un servidor ya iniciado y verifica
cómo responde ante fallos de la fuente. No modifica el código del proyecto.

Uso (en dos terminales, con el entorno virtual activado):
    python -m web.server --puerto 8123
    python test/web/casos_controles_t362.py --puerto 8123

Cada caso imprime OK o FALLA. El código de salida es 1 si algún caso falla.
Los archivos de prueba (video corto, corrupto y truncado) se generan en una carpeta
temporal a partir de un video del dataset; no se agrega nada al repositorio.
"""

import argparse
import csv
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import cv2

RAIZ = Path(__file__).resolve().parents[2]
VIDEO_BASE = RAIZ / "dataset" / "videos" / "tomates_sabana_gris_1.mp4"
MUESTRA = RAIZ / "dataset" / "fotos" / "summerlast.png"


class Cliente:
    """Llamadas mínimas a la API de web/server.py."""

    def __init__(self, puerto):
        self.base = f"http://127.0.0.1:{puerto}"

    def pedir(self, ruta, metodo="POST", datos=None):
        peticion = urllib.request.Request(self.base + ruta, data=datos, method=metodo)
        if datos is not None:
            peticion.add_header("Content-Type", "application/octet-stream")
        try:
            resp = urllib.request.urlopen(peticion, timeout=30)
            codigo, cuerpo = resp.status, resp.read()
        except urllib.error.HTTPError as exc:
            codigo, cuerpo = exc.code, exc.read()
        try:
            return codigo, json.loads(cuerpo)
        except ValueError:
            return codigo, cuerpo

    def estado(self):
        return self.pedir("/api/estado", "GET")[1]

    def subir(self, ruta):
        ruta = Path(ruta)
        return self.pedir("/api/fuente/archivo?nombre=" + urllib.parse.quote(ruta.name),
                          datos=ruta.read_bytes())

    def esperar(self, condicion, limite=90):
        """Consulta el estado hasta que se cumpla la condición o venza el límite (s)."""
        t0 = time.time()
        while time.time() - t0 < limite:
            estado = self.estado()
            if condicion(estado):
                return estado
            time.sleep(0.3)
        return self.estado()

    def terminar(self, limite=90):
        return self.esperar(lambda e: not e["ocupado"], limite)

    def limpiar(self):
        self.pedir("/api/detener")
        time.sleep(0.5)
        self.pedir("/api/cola/vaciar")
        self.pedir("/api/repetir")


def crear_archivos(carpeta):
    """Genera el video corto, un archivo corrupto, un video truncado y una imagen corrupta."""
    carpeta = Path(carpeta)
    entrada = cv2.VideoCapture(str(VIDEO_BASE))
    ancho, alto = int(entrada.get(cv2.CAP_PROP_FRAME_WIDTH)), int(entrada.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = entrada.get(cv2.CAP_PROP_FPS) or 25
    corto = carpeta / "corto.mp4"
    salida = cv2.VideoWriter(str(corto), cv2.VideoWriter_fourcc(*"mp4v"), fps, (ancho, alto))
    for indice in range(60):
        ok, cuadro = entrada.read()
        if not ok:
            break
        if indice == 0:
            cv2.imwrite(str(carpeta / "tomate.png"), cuadro)
        salida.write(cuadro)
    salida.release()
    entrada.release()

    (carpeta / "corrupto.mp4").write_bytes(os.urandom(50_000))
    original = VIDEO_BASE.read_bytes()
    (carpeta / "truncado.mp4").write_bytes(original[: int(len(original) * 0.3)])
    (carpeta / "mala.png").write_bytes(os.urandom(20_000))
    return carpeta


def filas_medidas(datos):
    lector = csv.DictReader(io.StringIO(datos.decode("utf-8-sig")), delimiter=";")
    return [{k: v for k, v in fila.items() if k not in ("Hora", "Sesión", "Fuente")} for fila in lector]


def incidencias(estado):
    return [f"{i['origen']}: {i['causa']}" for i in estado["incidencias"]]


def main():
    # La consola de Windows (cp1252) no imprime todos los símbolos de los mensajes del servidor.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Casos de T3.6.2 contra un servidor iniciado")
    parser.add_argument("--puerto", type=int, default=8000)
    args = parser.parse_args()

    cliente = Cliente(args.puerto)
    resultados = []

    def verificar(nombre, condicion, detalle=""):
        resultados.append(bool(condicion))
        print(f"[{'OK   ' if condicion else 'FALLA'}] {nombre}" + (f"  ({detalle})" if detalle else ""))

    with tempfile.TemporaryDirectory() as tmp:
        archivos = crear_archivos(tmp)

        cliente.limpiar()
        codigo, _ = cliente.pedir("/api/iniciar")
        verificar("1. Iniciar sin fuente se rechaza", codigo == 400)

        codigo_pausa, _ = cliente.pedir("/api/pausa")
        codigo_stop, _ = cliente.pedir("/api/detener")
        verificar("2. Pausar y detener sin sesión se rechazan", codigo_pausa == 400 and codigo_stop == 400)

        cliente.subir(archivos / "tomate.png")
        cliente.pedir("/api/iniciar")
        e = cliente.terminar()
        verificar("3. Foto con tomate confirmado termina y deja un registro",
                  e["cola"][0]["estado"] == "Listo" and len(e["registro"]) == 1, e["mensaje"])

        cliente.limpiar()
        cliente.subir(archivos / "corto.mp4")
        cliente.pedir("/api/iniciar")
        e = cliente.terminar()
        verificar("4. Video completo termina sin interrupción",
                  e["cola"][0]["estado"] == "Listo" and not e["interrumpida"] and e["cuadros"] == 60,
                  f"{e['cuadros']} cuadros")

        referencia = archivos / "consola.csv"
        subprocess.run([sys.executable, "main_test.py", str(archivos / "corto.mp4"),
                        "--segmentador", "yolo", "--modelo-yolo", "modelo/pesos/especies_v3_best.pt",
                        "--sin-ventanas", "--salida-csv", str(referencia)], cwd=RAIZ, check=True)
        codigo, exportado = cliente.pedir("/api/registro.csv?formato=operador", "GET")
        verificar("4b. La web reproduce los IDs, cuadros y medidas de YOLO por consola",
                  codigo == 200 and referencia.is_file() and
                  filas_medidas(exportado) == filas_medidas(referencia.read_bytes()))

        cliente.limpiar()
        cliente.subir(archivos / "corrupto.mp4")
        cliente.pedir("/api/iniciar")
        e = cliente.terminar()
        verificar("5. Video corrupto queda Interrumpido con causa",
                  e["cola"][0]["estado"] == "Interrumpido" and e["interrumpida"]
                  and any("No se pudo abrir" in i for i in incidencias(e)))

        cliente.limpiar()
        cliente.subir(archivos / "truncado.mp4")
        cliente.pedir("/api/iniciar")
        e = cliente.terminar()
        verificar("6. Video truncado se informa como archivo incompleto (RF11)",
                  e["cola"][0]["estado"] == "Interrumpido" and e["interrumpida"]
                  and any("Archivo incompleto" in i for i in incidencias(e)), e["mensaje"])

        cliente.limpiar()
        cliente.subir(archivos / "mala.png")
        cliente.pedir("/api/fuente/muestra")
        cliente.pedir("/api/iniciar")
        e = cliente.terminar()
        textos = incidencias(e)
        verificar("7a. Imagen corrupta queda en Error y la válida se procesa",
                  [c["estado"] for c in e["cola"]] == ["Error", "Listo"])
        verificar("7b. La incidencia nombra el archivo original, no la copia temporal",
                  any("mala.png" in t for t in textos) and not any("fuente_" in t for t in textos), "; ".join(textos))

        cliente.limpiar()
        cliente.pedir("/api/fuente/camara?n=9")
        cliente.pedir("/api/iniciar")
        e = cliente.terminar(20)
        verificar("8. Cámara inexistente queda Interrumpida",
                  e["cola"][0]["estado"] == "Interrumpido" and e["interrumpida"])

        cliente.limpiar()
        cliente.subir(archivos / "corto.mp4")
        cliente.pedir("/api/iniciar")
        time.sleep(1.0)
        cliente.pedir("/api/pausa")
        time.sleep(0.5)
        en_pausa = cliente.estado()["cuadros"]
        time.sleep(1.0)
        verificar("9a. En pausa no avanzan los cuadros", cliente.estado()["cuadros"] == en_pausa)
        cliente.pedir("/api/pausa")
        e = cliente.terminar()
        verificar("9b. Al continuar el video llega al final", e["cuadros"] == 60, f"{e['cuadros']} cuadros")

        cliente.limpiar()
        cliente.subir(archivos / "corto.mp4")
        cliente.pedir("/api/iniciar")
        cliente.esperar(lambda s: s["cuadros"] >= 45, 30)
        cliente.pedir("/api/detener")
        e = cliente.terminar(20)
        formato = cliente.pedir("/api/registro.csv?formato=tecnico", "GET")[0]
        verificar("10. Detener conserva lo registrado y permite exportar el CSV",
                  e["cola"][0]["estado"] == "Detenido" and len(e["registro"]) >= 1 and formato == 200)

        codigo, _ = cliente.pedir("/api/repetir")
        e = cliente.estado()
        verificar("11. Repetir deja la cola en espera y sin resultados",
                  codigo == 200 and e["cola"][0]["estado"] == "En espera" and not e["registro"])

        cliente.limpiar()
        cliente.subir(archivos / "corto.mp4")
        cliente.subir(archivos / "corrupto.mp4")
        cliente.subir(archivos / "corto.mp4")
        cliente.pedir("/api/iniciar")
        e = cliente.terminar(120)
        verificar("12. Un archivo malo no detiene el resto de la cola",
                  [c["estado"] for c in e["cola"]] == ["Listo", "Interrumpido", "Listo"])
        csv_operador = cliente.pedir("/api/registro.csv?formato=operador", "GET")[0]
        verificar("13. Tras la interrupción se puede exportar el CSV", csv_operador == 200)
        cliente.limpiar()

    fallas = resultados.count(False)
    print(f"\n{len(resultados) - fallas} de {len(resultados)} verificaciones OK")
    sys.exit(1 if fallas else 0)


if __name__ == "__main__":
    main()
