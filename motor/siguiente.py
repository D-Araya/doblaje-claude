"""Espera (máx. 9 min) a que haya N lecciones transcritas sin traducir y las muestra (hasta 28 000 caracteres).

    python herramientas/doblaje.py siguiente [N] [--ya]      (--ya: no espera)

Formato: id|máximo de caracteres recomendado|texto original. También muestra los avisos nuevos de los servicios.
"""
import io
import json
import re
import shutil
import sys
import time

from comun import CURSO, LOGS, TRADUCCIONES, TRANSCRIPCIONES, lecciones, salida_utf8
from traducir import ventanas

salida_utf8()
nums = [a for a in sys.argv[1:] if a.isdigit()]
n = int(nums[0]) if nums else 1
t0 = time.time()
sin_txt = lambda: [k for k, _ in lecciones() if not (TRADUCCIONES / f"{k}_es.txt").is_file()]  # noqa: E731
pend = lambda: [k for k in sin_txt() if (TRANSCRIPCIONES / f"{k}_transcripcion.md").is_file()]  # noqa: E731
while len(pend()) < min(n, len(sin_txt())) and time.time() - t0 < 540 and "--ya" not in sys.argv:
    time.sleep(5)
LOGS.mkdir(parents=True, exist_ok=True)
marca = LOGS / ".leido.json"
leido = json.loads(marca.read_text()) if marca.is_file() else {}
for nom, pat in (("trabajador.log", r"NO CABE|acortar|ERROR|FALLA|densos"), ("verificacion.log", r"REVISAR|ERROR|Error"),
                 ("transcripcion.log", r"ERROR|Error|FIN|hueco")):
    p = LOGS / nom
    ls = p.read_text(encoding="utf-8", errors="replace").splitlines() if p.is_file() else []
    for l in ls[leido.get(nom, 0):]:
        if re.search(pat, l):
            print("!!", l[:600])
    leido[nom] = len(ls)
marca.write_text(json.dumps(leido))
lista = pend()
print(f"Libre: {shutil.disk_usage(CURSO).free >> 30} GB · sin traducir: {len(sin_txt())} · ya transcritas: {' '.join(lista) or '-'}")
usado = 0
for k in lista:
    d = json.loads((TRANSCRIPCIONES / f"{k}_en.json").read_text(encoding="utf-8"))
    b = io.StringIO()
    print(f"## {k} {d['source']} ({d['duration']:.0f}s)", file=b)
    for s, v in zip(d["segments"], ventanas(d["segments"], d["duration"])):
        print(f"{s['id']}|{int(v * 15)}|{s['en']}", file=b)
    t = b.getvalue()
    if usado and usado + len(t) > 28000:
        break
    print(t, end="")
    usado += len(t)
