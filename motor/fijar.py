"""Reemplaza el texto de segmentos concretos en apuntes/traducciones/<clave>_es.txt.

Uso: python herramientas/doblaje.py fijar S01_L03 '8=Nuevo texto' '24=Otro texto'
"""
import re
import sys

from comun import TRADUCCIONES

sys.stdout.reconfigure(encoding="utf-8")
clave, cambios = sys.argv[1], dict(a.split("=", 1) for a in sys.argv[2:])
ruta = TRADUCCIONES / f"{clave}_es.txt"
lineas = ruta.read_text(encoding="utf-8").splitlines()
hechos = set()
for n, l in enumerate(lineas):
    m = re.match(r"^\[(\d+)\]", l)
    if m and m[1] in cambios:
        lineas[n] = f"[{m[1]}] {cambios[m[1]].strip()}"
        hechos.add(m[1])
faltan = set(cambios) - hechos
if faltan:
    raise SystemExit(f"ids no encontrados: {sorted(faltan)}")
ruta.write_text("\n".join(lineas) + "\n", encoding="utf-8", newline="\n")
print(f"{clave}: {len(hechos)} segmentos cambiados")
