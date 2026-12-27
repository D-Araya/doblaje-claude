"""Muestra lecciones para traducir: id|máx. de caracteres recomendado (15 c/s)|inglés.

Uso: python herramientas/doblaje.py ver S01_L01 [...]
"""
import json
import sys

from comun import TRANSCRIPCIONES
from traducir import ventanas

sys.stdout.reconfigure(encoding="utf-8")
for k in sys.argv[1:]:
    d = json.loads((TRANSCRIPCIONES / f"{k}_en.json").read_text(encoding="utf-8"))
    print(f"## {k} {d['source'].split('/')[-1][:-4]} ({d['duration']:.0f}s)")
    for s, v in zip(d["segments"], ventanas(d["segments"], d["duration"])):
        print(f"{s['id']}|{int(v * 15)}|{s['en']}")
