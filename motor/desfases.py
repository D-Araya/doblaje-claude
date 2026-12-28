"""Busca tramos donde la traducción quedó corrida: el texto de una frase escrito en el id de otra.

    python herramientas/doblaje.py desfases            # todas las lecciones traducidas
    python herramientas/doblaje.py desfases S01_L03    # solo muestra estas (aprende de todas)

Las demás comprobaciones no lo ven, porque la voz sí coincide con su texto. Aprende del propio curso qué palabras
del original y del español suelen ir juntas, y busca si un tramo encaja mejor con las frases vecinas.
«+1»: el español suena una frase tarde; «-1»: una antes. Para corregirlo, recoloca los textos en <clave>_es.txt y usa
«rehacer». Con pocas lecciones aprende menos: que no señale nada no garantiza que no haya desfases cortos.
Solo lectura. Termina con código 1 si encuentra alguno.
"""
from __future__ import annotations

import math
import re
import sys
import unicodedata
from collections import Counter

from comun import TRADUCCIONES, leer_json, lecciones, salida_utf8

DESFASES = range(-4, 5)
CAMBIO = 2.0  # lo que cuesta suponer que cambia el desfase; evita falsas alarmas


def palabras(t: str) -> set[str]:
    t = "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")
    return {w[:6] for w in re.findall(r"[^\W_]+", t)}


def aprender(pares: list[tuple[set[str], set[str]]]) -> dict[tuple[str, str], float]:
    fo, fe = Counter(w for o, _ in pares for w in o), Counter(w for _, e in pares for w in e)
    juntas = Counter((a, b) for o, e in pares for a in o if fo[a] >= 3 for b in e if fe[b] >= 3)
    peso = {}
    for (a, b), c in juntas.items():
        if c >= 3:
            pmi, dice = math.log(c * len(pares) / (fo[a] * fe[b])), 2 * c / (fo[a] + fe[b])
            if pmi > 1.2 and dice > 0.08:
                peso[a, b] = dice * min(pmi, 6)
    return peso


def parecido(o: set[str], e: set[str], peso: dict) -> float:
    if not o or not e:
        return 0.0
    return sum(max(peso.get((a, b), 0.0) for b in e) for a in o) / math.sqrt(len(o) * len(e))


def buscar(orig: list[set[str]], esp: list[set[str]], peso: dict) -> list[tuple[int, int, int]]:
    """[(primero, último, desfase)] con el recorrido más probable (Viterbi)."""
    n = len(orig)
    punt = {d: [parecido(orig[j], esp[j + d], peso) if 0 <= j + d < n else 0.0 for j in range(n)] for d in DESFASES}
    mejor, atras = {d: -CAMBIO * (d != 0) for d in DESFASES}, []
    for j in range(n):
        previo = {d: max(DESFASES, key=lambda q: mejor[q] - CAMBIO * (q != d)) for d in DESFASES}
        mejor = {d: mejor[q] - CAMBIO * (q != d) + punt[d][j] for d, q in previo.items()}
        atras.append(previo)
    d, camino = max(DESFASES, key=mejor.get), []
    for previo in reversed(atras):
        camino.append(d)
        d = previo[d]
    camino.reverse()
    out, i = [], 0
    while i < n:
        j = i
        while j < n and camino[j] == camino[i]:
            j += 1
        if camino[i]:
            out.append((i, j - 1, camino[i]))
        i = j
    return out


def main() -> int:
    salida_utf8()
    if any(a.startswith("-") for a in sys.argv[1:]):
        print(__doc__)
        return 0
    datos = {k: s for k, _ in lecciones() if (s := leer_json(TRADUCCIONES / f"{k}_es.json").get("segments"))}
    if faltan := [k for k in sys.argv[1:] if k not in datos]:
        raise SystemExit(f"sin traducir o desconocidas: {', '.join(faltan)}")
    textos = {k: ([palabras(x["en"]) for x in s], [palabras(x["es"]) for x in s]) for k, s in datos.items()}
    peso = aprender([p for o, e in textos.values() for p in zip(o, e)])
    n = 0
    reloj = lambda t: f"{int(t) // 60}:{int(t) % 60:02d}"  # noqa: E731
    for k in sys.argv[1:] or datos:
        for a, b, d in buscar(*textos[k], peso):
            n += 1
            s = datos[k]
            print(f"{k} [{s[a]['id']}-{s[b]['id']}] {reloj(s[a]['start'])}-{reloj(s[b]['end'])}: español {d:+d}")
    print(f"DESFASES: {n} tramos en {len(sys.argv[1:]) or len(datos)} lecciones")
    return 1 if n else 0


if __name__ == "__main__":
    raise SystemExit(main())
