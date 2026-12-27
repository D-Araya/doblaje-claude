"""Libera espacio: elimina el video original de lecciones terminadas (solo si el usuario lo autorizó).

Uso (desde la carpeta del curso):
    python herramientas/doblaje.py liberar S01_L01 [...]              # solo comprueba, no borra
    python herramientas/doblaje.py liberar S01_L01 [...] --ejecutar   # comprueba y elimina el original

Un original se elimina solo si: su SHA-256 es el del registro, la lección pasa auditar.py completa y
el MP4 doblado contiene exactamente la misma imagen y el mismo audio original (mismo hash por pista).
Además exige "borrar_originales": true en doblaje.json. La ficha queda antes en apuntes/liberados.json. Es la única herramienta que puede borrar originales.
"""
from __future__ import annotations

import argparse
import json
import sys
import time

from auditar import auditar
from comun import CONFIG, CURSO, EXTENSIONES_VIDEO, LIBERADOS, REGISTRO, VIDEOS, escribir_atomico, ffprobe, hash_pista, leer_json


def liberar(clave: str, ejecutar: bool) -> int:
    reg = leer_json(REGISTRO).get(clave)
    if not reg:
        print(f"[liberar] {clave}: ERROR no está en el registro")
        return 1
    original = (CURSO / reg["ruta"]).resolve()
    if original.suffix.lower() not in EXTENSIONES_VIDEO or not original.is_relative_to(CURSO) or original.is_relative_to(CURSO / "apuntes"):
        print(f"[liberar] {clave}: ERROR ruta inesperada {original}")
        return 1
    if not original.is_file():
        print(f"[liberar] {clave}: el original ya no está")
        return 0
    problemas = auditar(clave, original, reg)  # incluye el SHA-256 del original
    if problemas:
        print(f"[liberar] {clave}: NO se elimina: {'; '.join(problemas)}")
        return 1
    doblado = VIDEOS / f"{clave}_es.mp4"
    hv, ha = hash_pista(original, "0:v:0"), hash_pista(original, "0:a:0")
    if hash_pista(doblado, "0:v:0") != hv or hash_pista(doblado, "0:a:1") != ha:
        print(f"[liberar] {clave}: NO se elimina: el video doblado no contiene una copia idéntica")
        return 1
    if not ejecutar:
        print(f"[liberar] {clave}: apto ({reg['tamano'] >> 20} MB); no se borró nada")
        return 0
    lib = leer_json(LIBERADOS)
    lib[clave] = {"ruta": reg["ruta"], "tamano": reg["tamano"], "sha256": reg["sha256"], "hash_video": hv,
                  "hash_audio": ha, "ficha": ffprobe(original), "fecha": time.strftime("%Y-%m-%d %H:%M:%S")}
    escribir_atomico(LIBERADOS, json.dumps(lib, ensure_ascii=False, indent=1))
    original.unlink()
    print(f"[liberar] {clave}: original eliminado, {reg['tamano'] >> 20} MB libres")
    return 0


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("claves", nargs="+")
    ap.add_argument("--ejecutar", action="store_true")
    a = ap.parse_args()
    if a.ejecutar and not CONFIG["borrar_originales"]:
        print("[liberar] doblaje.json tiene borrar_originales en false: no se elimina nada")
        return 1
    res = 0
    for k in a.claves:
        try:
            res = max(res, liberar(k, a.ejecutar))
        except Exception as exc:
            print(f"[liberar] {k}: ERROR, no se elimina: {type(exc).__name__}: {exc}")
            res = 1
    return res


if __name__ == "__main__":
    raise SystemExit(main())
