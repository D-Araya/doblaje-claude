"""Cierra secciones: las audita y, solo si todo da OK y doblaje.json lo permite, libera sus originales.

    python herramientas/doblaje.py cerrar S01 [S02 ...]
"""
import re
import subprocess
import sys
from pathlib import Path

from comun import CONFIG, CURSO, LOGS, lecciones, salida_utf8

salida_utf8()
H = Path(__file__).parent
res = 0
if len(sys.argv) < 2:
    raise SystemExit(__doc__)


def correr(*args: str) -> str:
    return subprocess.run([sys.executable, *args], capture_output=True, cwd=CURSO).stdout.decode("utf-8")


for sec in sys.argv[1:]:
    claves = [k for k, _ in lecciones() if k.startswith(sec + "_")]
    if not claves:
        print(f"{sec}: no existe")
        res = 1
        continue
    out = correr(str(H / "auditar.py"), "--claves", *claves)
    LOGS.mkdir(parents=True, exist_ok=True)
    (LOGS / f"auditoria_{sec}.log").write_text(out, encoding="utf-8")
    ok = re.findall(r"^(S\d+_L\d+) OK\s*$", out, re.M)
    print(f"{sec}: {len(ok)}/{len(claves)} OK")
    if len(ok) != len(claves):
        print("\n".join(l for l in out.splitlines() if "FALLA" in l))
        res = 1
    elif CONFIG["borrar_originales"]:
        out = correr(str(H / "liberar.py"), *claves, "--ejecutar")
        print(f"{sec}: {out.count('original eliminado')} originales liberados")
        print("\n".join(l for l in out.splitlines() if "original eliminado" not in l))
raise SystemExit(res)
