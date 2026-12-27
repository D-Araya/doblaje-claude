"""Escribe apuntes/PROGRESO.md con el estado de cada lección, a partir de los archivos en disco."""
from __future__ import annotations

import json
import sys
import time

from comun import LIBERADOS, APUNTES, AUDIOS, TRADUCCIONES, TRANSCRIPCIONES, VERIFICACION, VIDEOS, escribir_atomico, leer_json, lecciones


def estado(k: str) -> tuple[str, ...]:
    t = (TRANSCRIPCIONES / f"{k}_en.json").is_file()
    tr = (TRADUCCIONES / f"{k}_es.json").is_file()
    v = (VIDEOS / f"{k}_es.mp4").is_file() and (AUDIOS / f"{k}_es.mp3").is_file()
    ver = "-"
    rep = VERIFICACION / f"{k}.txt"
    if rep.is_file() and v:
        txt = rep.read_text(encoding="utf-8")
        vigente = f"MP4_TAMANO: {(VIDEOS / f'{k}_es.mp4').stat().st_size}" in txt
        ver = ("OK" if "RESULTADO: OK" in txt else "REVISAR") if vigente else "desactualizada"
    seg = ""
    if t:
        seg = str(len(json.loads((TRANSCRIPCIONES / f"{k}_en.json").read_text(encoding="utf-8"))["segments"]))
    return ("sí" if t else "no", seg, "sí" if tr else "no", "sí" if v else "no", ver)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    filas = [(k, *estado(k)) for k, _ in lecciones()]
    TOTAL = len(filas)
    lineas = ["# Progreso del doblaje", "", f"Actualizado: {time.strftime('%Y-%m-%d %H:%M')}", "",
              "| Lección | Transcrita | Segmentos | Traducida | Doblada | Verificación |",
              "|---|---|---|---|---|---|"]
    lineas += [f"| {' | '.join(f)} |" for f in filas]
    tot = lambda i, v: sum(f[i] == v for f in filas)  # noqa: E731
    lineas += ["", f"Transcritas {tot(1, 'sí')}/{TOTAL} · Traducidas {tot(3, 'sí')}/{TOTAL} · "
                   f"Dobladas {tot(4, 'sí')}/{TOTAL} · Verificadas OK {tot(5, 'OK')}/{TOTAL} · Originales liberados {len(leer_json(LIBERADOS))}", "",
               "Para retomar: `doblaje.py siguiente` muestra lo que falta traducir; "
               "los demás pasos omiten lo ya terminado."]
    escribir_atomico(APUNTES / "PROGRESO.md", "\n".join(lineas) + "\n")
    print(lineas[-3])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
