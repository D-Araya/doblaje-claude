"""Valida la traducción escrita por el agente y genera <clave>_es.json, _es.md y _es.srt.

La traducción se escribe en apuntes/traducciones/<clave>_es.txt, una línea por segmento:
    [id] texto en español

Uso:
    python herramientas/doblaje.py traducir S01_L01 [S01_L02 ...]   # valida y genera
    python herramientas/doblaje.py traducir --pendientes            # lista transcritas sin traducir
    python herramientas/doblaje.py traducir --cps S01_L01           # muestra densidad por segmento
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys

from comun import TRADUCCIONES, TRANSCRIPCIONES, escribir_atomico, lecciones

LINEA = re.compile(r"^\[(\d+)\]\s*(.*?)\s*$")
CPS_MAX = 15.0


def hash_textos(segs: list[dict]) -> str:
    return hashlib.sha256("\n".join(f"{s['id']}|{s['es']}" for s in segs).encode("utf-8")).hexdigest()


def mmss(t: float) -> str:
    return f"{int(t) // 60:02d}:{t % 60:04.1f}"


def srt_t(t: float) -> str:
    ms = max(0, int(round(t * 1000)))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def leer_txt(clave: str) -> dict[int, str]:
    ruta = TRADUCCIONES / f"{clave}_es.txt"
    textos: dict[int, str] = {}
    for n, linea in enumerate(ruta.read_text(encoding="utf-8").splitlines(), 1):
        if not linea.strip() or linea.startswith("#"):
            continue
        m = LINEA.match(linea)
        if not m:
            raise ValueError(f"{ruta.name}:{n}: línea sin formato [id] texto")
        i = int(m[1])
        if i in textos:
            raise ValueError(f"{ruta.name}:{n}: id {i} repetido")
        textos[i] = m[2]
    return textos


def ventanas(segs: list[dict], duracion: float) -> list[float]:
    """Tiempo disponible para la voz de cada segmento: hasta el inicio del siguiente."""
    out = []
    for i, s in enumerate(segs):
        fin = segs[i + 1]["start"] if i + 1 < len(segs) else duracion - 0.3
        out.append(max(0.5, fin - s["start"]))
    return out


def generar(clave: str) -> int:
    en = json.loads((TRANSCRIPCIONES / f"{clave}_en.json").read_text(encoding="utf-8"))
    textos = leer_txt(clave)
    ids_en = [s["id"] for s in en["segments"]]
    faltan = [i for i in ids_en if i not in textos]
    sobran = [i for i in textos if i not in ids_en]
    vacios = [i for i, t in textos.items() if not t.strip()]
    if faltan or sobran or vacios:
        print(f"[traducir] {clave}: ERROR faltan={faltan} sobran={sobran} vacios={vacios}")
        return 1
    segs = []
    for s in en["segments"]:
        segs.append({"id": s["id"], "start": s["start"], "end": s["end"], "en": s["en"], "es": textos[s["id"]]})
    datos = {
        "key": clave,
        "source": en["source"],
        "duration": en["duration"],
        "translator": "agente de IA, a partir de la transcripción",
        "segments": segs,
        "textos_sha256": hash_textos(segs),
    }
    anterior = TRADUCCIONES / f"{clave}_es.json"
    if anterior.is_file():  # conservar el montaje si los textos no cambiaron
        viejo = json.loads(anterior.read_text(encoding="utf-8"))
        if viejo.get("textos_sha256") == datos["textos_sha256"] and "montaje" in viejo:
            datos["montaje"] = viejo["montaje"]
    escribir_atomico(anterior, json.dumps(datos, ensure_ascii=False, indent=1))

    md = [f"<!-- source: {en['source']} -->", f"# {clave} — Transcripción en español", "",
          "Traducción escrita por un agente de IA a partir de la transcripción de Whisper.", "",
          "## Transcript (ES)", ""]
    srt = []
    for n, s in enumerate(segs, 1):
        md.append(f"[{mmss(s['start'])} - {mmss(s['end'])}] {s['es']}")
        fin = s["end"]
        if n < len(segs):
            fin = min(max(fin, s["start"] + 1.0), segs[n]["start"])
        srt += [str(n), f"{srt_t(s['start'])} --> {srt_t(fin)}", s["es"], ""]
    escribir_atomico(TRADUCCIONES / f"{clave}_es.md", "\n".join(md) + "\n")
    escribir_atomico(TRADUCCIONES / f"{clave}_es.srt", "\n".join(srt))
    densos = [(s["id"], len(s["es"]) / v) for s, v in zip(segs, ventanas(segs, en["duration"]))]
    altos = [f"{i}:{c:.1f}" for i, c in densos if c > CPS_MAX * 1.2]
    print(f"[traducir] {clave}: OK {len(segs)} segmentos" + (f"; densos (>18 c/s): {altos}" if altos else ""))
    return 0


def cps(clave: str) -> None:
    datos = json.loads((TRADUCCIONES / f"{clave}_es.json").read_text(encoding="utf-8"))
    segs = datos["segments"]
    for s, v in zip(segs, ventanas(segs, datos["duration"])):
        print(f"{s['id']:4d} {v:5.1f}s {len(s['es']):4d}c {len(s['es']) / v:5.1f}c/s  {s['es'][:70]}")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("claves", nargs="*")
    ap.add_argument("--pendientes", action="store_true")
    ap.add_argument("--cps", action="store_true")
    a = ap.parse_args()
    if a.pendientes:
        for k, _ in lecciones():
            if (TRANSCRIPCIONES / f"{k}_en.json").is_file() and not (TRADUCCIONES / f"{k}_es.txt").is_file():
                print(k)
        return 0
    if a.cps:
        for k in a.claves:
            cps(k)
        return 0
    return max([generar(k) for k in a.claves] or [0])


if __name__ == "__main__":
    raise SystemExit(main())
