"""Ubica una frase por minuto o por texto y muestra todo lo que se sabe de ella.

    python herramientas/doblaje.py donde S02_L05 3:10        (lo que suena en ese momento)
    python herramientas/doblaje.py donde --texto "LangGraph" (en qué lecciones aparece)
"""
import json
import re
import sys

from comun import TRADUCCIONES, VERIFICACION, lecciones, salida_utf8
from glosario import para_voz

salida_utf8()
a = sys.argv[1:]
if len(a) == 2 and a[0] == "--texto":
    n = 0
    for k, _ in lecciones():
        j = TRADUCCIONES / f"{k}_es.json"
        for s in json.loads(j.read_text(encoding="utf-8"))["segments"] if j.is_file() else []:
            if a[1].lower() in s["es"].lower():
                n += 1
                print(f"{k} {int(s['start']) // 60}:{int(s['start']) % 60:02d} [{s['id']}] {s['es']}")
    print(f"{n} frases")
    raise SystemExit
if len(a) != 2:
    raise SystemExit(__doc__)
k = a[0].upper()
t = 0.0
for p in a[1].split(":"):
    t = t * 60 + float(p)
d = json.loads((TRADUCCIONES / f"{k}_es.json").read_text(encoding="utf-8"))
plan = {p["id"]: p for p in d.get("montaje", {}).get("segmentos", [])}
inicio = lambda s: plan.get(s["id"], {}).get("voz_inicio", s["start"])  # noqa: E731
i = max((n for n, s in enumerate(d["segments"]) if inicio(s) <= t + 0.5), default=0)
for s in d["segments"][max(0, i - 1): i + 2]:
    p = plan.get(s["id"])
    print(f"{'>>' if s is d['segments'][i] else '  '} [{s['id']}] {s['start']:.1f}-{s['end']:.1f} s")
    print(f"     original: {s['en']}\n     español:  {s['es']}\n     se lee:   {para_voz(s['es'])}")
    if p:
        print(f"     voz: {p['voz_inicio']:.1f}-{p['voz_fin']:.1f} s, {p['tempo']:.2f}x, atraso {p['atraso']:.1f} s")
rep = VERIFICACION / f"{k}.txt"
if rep.is_file():
    o = [(int(m[1]) * 60 + float(m[2]), m[3]) for m in re.finditer(r"^\[(\d+):([\d.]+)\] (.*)$", rep.read_text(encoding="utf-8"), re.M)]
    cerca = [x for n, x in enumerate(o) if x[0] <= t + 6 and (o[n + 1][0] if n + 1 < len(o) else 1e9) >= t - 6]
    print("   Whisper oyó: " + " ".join(x[1] for x in cerca))
