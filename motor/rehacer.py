"""Vuelve a montar las lecciones cuya traducción, glosario o voz cambió, sin arriesgar la copia anterior.

    python herramientas/doblaje.py rehacer --lista      # solo muestra cuáles
    python herramientas/doblaje.py rehacer [claves]     # las rehace (todas las desfasadas si no se indica ninguna)

Guarda antes el MP4 anterior. Lo descarta solo si el nuevo se montó bien y, cuando el original ya se
eliminó, si la imagen y el audio original siguen siendo idénticos a la ficha; si no, lo restaura.
"""
import json
import os
import shutil
import sys

from comun import LIBERADOS, TRADUCCIONES, VIDEOS, hash_pista, leer_json, lecciones, salida_utf8
from doblar import doblar, huella_voz
from traducir import generar, leer_txt

salida_utf8()
solo_lista = "--lista" in sys.argv
pedidas = [a for a in sys.argv[1:] if not a.startswith("--")]
lib = leer_json(LIBERADOS)


def motivo(k: str) -> str:
    j = TRADUCCIONES / f"{k}_es.json"
    d = leer_json(j)
    if "montaje" not in d:
        return ""
    if leer_txt(k) != {s["id"]: s["es"] for s in d["segments"]}:
        return "cambió la traducción"
    return "cambió la lectura" if huella_voz(k, d["segments"]) != d["montaje"]["voz_sha256"] else ""


fallos = hechas = 0
for k, _ in lecciones():
    if (pedidas and k not in pedidas) or not (m := motivo(k)):
        continue
    print(f"{k}: {m}")
    if solo_lista:
        continue
    mp4, previa = VIDEOS / f"{k}_es.mp4", VIDEOS / f"{k}_es.previa"
    if previa.exists():
        print(f"{k}: hay una copia de un intento cortado ({previa.name}); revísala antes de seguir")
        fallos += 1
        continue
    ficha = TRADUCCIONES / f"{k}_es.json"
    antes = ficha.read_bytes()
    try:
        os.link(mp4, previa)
    except OSError:  # sistemas de archivos sin enlaces duros
        shutil.copy2(mp4, previa)
    try:
        bien = generar(k) == 0 and doblar(k, False) == 0
        if bien and k in lib:
            bien = all(hash_pista(mp4, p) == lib[k][c] for p, c in (("0:v:0", "hash_video"), ("0:a:1", "hash_audio")))
    except Exception as exc:
        print(f"{k}: {type(exc).__name__}: {exc}")
        bien = False
    if bien:
        previa.unlink()
        hechas += 1
    else:
        os.replace(previa, mp4)
        ficha.write_bytes(antes)
        print(f"{k}: FALLA; se restauró el video anterior")
        fallos += 1
print(f"FIN: {hechas} rehechas, {fallos} fallos" + ("" if solo_lista or not hechas else
      ". Falta verificarlas: python herramientas/doblaje.py verificar pendientes"))
raise SystemExit(bool(fallos))
