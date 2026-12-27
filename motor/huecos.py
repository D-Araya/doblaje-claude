"""Busca tramos del audio original con sonido y sin texto (posibles omisiones de Whisper). Solo lee.

    python herramientas/doblaje.py huecos [claves]

El resultado queda también en apuntes/logs/huecos.log. No todo hueco es voz: puede ser música o teclado.
"""
import json
import subprocess
import sys

import numpy as np

from comun import LOGS, TRANSCRIPCIONES, escribir_atomico, fuente, lecciones, salida_utf8

salida_utf8()
L = []
for k, original in lecciones():
    p = TRANSCRIPCIONES / f"{k}_en.json"
    if not p.is_file() or (len(sys.argv) > 1 and k not in sys.argv[1:]):
        continue
    d = json.loads(p.read_text(encoding="utf-8"))
    ruta, pista = fuente(k, original)
    fin, ant = 0.0, ""
    for w in d["words"] + [{"start": d["duration"], "end": d["duration"], "word": ""}]:
        if w["start"] - fin > 1.5:
            crudo = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{fin:.3f}", "-t", f"{w['start'] - fin:.3f}", "-i", str(ruta),
                                    "-map", pista, "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], capture_output=True).stdout
            t = np.abs(np.frombuffer(crudo, np.int16) / 32768)
            n = len(t) // 1600
            son = float((t[:n * 1600].reshape(n, 1600).max(1) > 0.1).sum() / 10) if n else 0.0
            if son > 0.8:
                L.append(f"- {k} {fin:.1f}-{w['start']:.1f} s: {son:.1f} s con sonido, después de «{ant.strip()}»")
        if w["end"] - w["start"] > 2.5:
            L.append(f"- {k} {w['start']:.1f}-{w['end']:.1f} s: la palabra «{w['word'].strip()}» dura demasiado; puede esconder otras")
        if w["end"] >= fin:
            fin, ant = w["end"], w["word"]
texto = "\n".join(L) or "Ningún tramo sospechoso."
print(texto)
if len(sys.argv) == 1:
    escribir_atomico(LOGS / "huecos.log", texto + "\n")
