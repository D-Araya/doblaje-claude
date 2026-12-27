"""Revisión posterior: reúne en apuntes/REVISION.md todo lo que conviene escuchar o corregir. Solo lee lo demás.

    python herramientas/doblaje.py revisar [S01_L01 ...]

Usa los reportes de verificar.py (lo que Whisper oyó en la pista española) y busca:
  1. frases ausentes o cortadas;
  2. términos que no se reconocen, estén o no en el glosario;
  3. frases muy aceleradas o atrasadas;
  4. tramos del original con sonido y sin texto (los busca huecos.py);
  5. cinco momentos para escuchar primero.
"""
from __future__ import annotations

import collections
import difflib
import json
import re
import sys
import time

from comun import APUNTES, LOGS, TRADUCCIONES, VERIFICACION, escribir_atomico, lecciones, salida_utf8
from glosario import para_voz, regla_de
from verificar import normalizar

TOKEN = re.compile(r"[@.]?[A-Za-zÁÉÍÓÚÑáéíóúñü][\wÁÉÍÓÚÑáéíóúñü]*(?:[._/-][A-Za-z0-9_]+)*")
PARECIDO = 0.85  # más bajo daba por buenas lecturas como «echadule» por «scheduler»
MARCA = re.compile(r"^\[(\d+):([\d.]+)\] (.*)$")


def mmss(t: float) -> str:
    return f"{int(t) // 60}:{int(t) % 60:02d}"


def tecnicos(es: str, original: str) -> list[str]:
    """Palabras que la traducción dejó igual que en el original, o que parecen código."""
    en = {w.lower() for w in TOKEN.findall(original)}
    out = []
    for m in TOKEN.finditer(es):
        w = m[0].rstrip(".")
        codigo = bool(re.search(r"[_@./]|[a-z][A-Z]|\d", w)) or (w.isupper() and len(w) > 1)
        if codigo or (len(w) >= 4 and w.lower() in en and w.isascii()):
            out.append(w)
    return out


def reconocida(termino: str, oido: str) -> bool:
    """¿Aparece algo parecido en lo oído cerca de esa frase? Primero la regla del glosario; si no, por parecido."""
    o = normalizar(oido)
    r = regla_de(termino)
    if r and re.search(r[2], o):
        return True
    t = re.sub(r"[^a-z0-9]", "", normalizar(termino))
    c = re.sub(r"[^a-z0-9]", "", o)
    if t in c:
        return True
    n = len(t)
    if n < 4:
        return False
    return any(difflib.SequenceMatcher(None, t, c[i:i + n]).ratio() >= PARECIDO for i in range(max(1, len(c) - n + 1)))


def extracto(frase: str, oido: str) -> str:
    """La parte de lo oído que más se parece a la frase (Whisper devuelve bloques largos)."""
    pal, buscadas = oido.split(), set(normalizar(frase).split())
    n = len(frase.split()) + 6
    if len(pal) <= n:
        return oido
    hay = [normalizar(w) in buscadas for w in pal]
    i = max(0, max(range(len(pal) - n + 1), key=lambda i: sum(hay[i:i + n - 5])) - 1)
    return ("…" if i else "") + " ".join(pal[i:i + n]) + ("…" if i + n < len(pal) else "")


def main() -> int:
    salida_utf8()
    pedidas = sys.argv[1:]
    term = collections.defaultdict(lambda: {"veces": 0, "bien": 0, "fallas": []})
    dudosas, rapidas, sin_reporte, momentos = [], [], [], []
    vistas = 0
    for k, _ in lecciones():
        if pedidas and k not in pedidas:
            continue
        j, rep = TRADUCCIONES / f"{k}_es.json", VERIFICACION / f"{k}.txt"
        if not (j.is_file() and rep.is_file()):
            sin_reporte.append(k)
            continue
        d = json.loads(j.read_text(encoding="utf-8"))
        if "montaje" not in d:
            sin_reporte.append(k)
            continue
        vistas += 1
        plan = {p["id"]: p for p in d["montaje"]["segmentos"]}
        texto = rep.read_text(encoding="utf-8")
        oidas = [(int(m[1]) * 60 + float(m[2]), m[3]) for m in map(MARCA.match, texto.splitlines()) if m]
        malos = {int(m[1]) for m in re.finditer(r"^  \[(\d+)\] \d+% (?!->)", texto.split("Segunda pasada")[0], re.M)}
        for s in d["segments"]:
            p = plan[s["id"]]
            # texto oído que empieza hasta 30 s antes y no después del final de la frase (bloques de Whisper)
            cerca = " ".join(t for i, (a, t) in enumerate(oidas)
                             if a <= p["voz_fin"] + 1 and (oidas[i + 1][0] if i + 1 < len(oidas) else 1e9) >= p["voz_inicio"] - 1)
            fallos = 0
            for w in tecnicos(s["es"], s["en"]):
                e = term[w]
                e["veces"] += 1
                if reconocida(w, cerca):
                    e["bien"] += 1
                else:
                    fallos += 1
                    e["fallas"].append((k, p["voz_inicio"], s["es"], cerca))
            if s["id"] in malos:
                dudosas.append((k, p["voz_inicio"], s["es"]))
            if p["tempo"] >= 1.2 or p["atraso"] >= 1.5:
                rapidas.append((k, p["voz_inicio"], p["tempo"], p["atraso"], s["es"]))
            momentos.append((fallos + 3 * (s["id"] in malos) + (p["tempo"] >= 1.2), k, p["voz_inicio"], s["es"]))

    flojos = sorted(((w, e) for w, e in term.items() if e["bien"] < e["veces"]),
                    key=lambda x: (x[1]["bien"] - x[1]["veces"], x[0].lower()))
    L = ["# Revisión del doblaje", "", f"Generado: {time.strftime('%Y-%m-%d %H:%M')} · {vistas} lecciones revisadas", "",
         "Es una comprobación automática: un término «no reconocido» puede sonar bien. Sirve para decidir qué "
         "escuchar y qué probar con `doblaje.py pronunciacion`.", ""]
    if sin_reporte:
        L += [f"**Sin montar o sin verificar:** {', '.join(sin_reporte)}", ""]
    L += ["## 1. Frases ausentes o cortadas", ""]
    L += [f"- **{k} {mmss(t)}** {es}" for k, t, es in dudosas] or ["Ninguna."]
    L += ["", "## 2. Términos que no siempre se reconocen", ""]
    if flojos:
        L += ["| Término | Reconocido | Se lee como | En el glosario | Ejemplo |", "|---|---|---|---|---|"]
        for w, e in flojos[:60]:
            k, t, _, _ = e["fallas"][0]
            L.append(f"| `{w}` | {e['bien']} de {e['veces']} | {para_voz(w).replace('|', '/')} | "
                     f"{'sí' if regla_de(w) else 'no'} | {k} {mmss(t)} |")
        L += ["", "### Qué se oyó en cada caso", ""]
        for w, e in flojos[:25]:
            k, t, es, o = e["fallas"][0]
            L += [f"- `{w}` ({k} {mmss(t)})", f"  - texto: {es}", f"  - oído: {extracto(es, o)}"]
    else:
        L.append("Todos se reconocieron.")
    L += ["", "## 3. Frases muy aceleradas o atrasadas", ""]
    L += [f"- **{k} {mmss(t)}** {tp:.2f}×, atraso {at:.1f} s: {es}" for k, t, tp, at, es in rapidas[:40]] or ["Ninguna."]
    h = LOGS / "huecos.log"
    L += ["", "## 4. Tramos del original sin transcribir", "",
          h.read_text(encoding="utf-8").strip() if h.is_file() else "Sin revisar: ejecuta `python herramientas/doblaje.py huecos`."]
    L += ["", "## 5. Cinco momentos para escuchar primero", ""]
    elegidos, usadas = [], set()
    for n, k, t, es in sorted(momentos, key=lambda m: (-m[0], m[1])):
        if k not in usadas or len(usadas) >= vistas:
            elegidos.append(f"{len(elegidos) + 1}. **{k} {mmss(t)}** {es}")
            usadas.add(k)
        if len(elegidos) == 5:
            break
    L += elegidos
    # casos listos para completar con formas y pasar a «pronunciacion lote»
    casos = ["# frase con {}|término|forma 1|forma 2   (completa las formas y pruébalas con «pronunciacion lote»)"]
    for w, e in flojos[:40]:
        es = e["fallas"][0][2]
        if es.count(w) == 1 and "|" not in es:
            casos.append(f"{es.replace(w, '{}')}|{w}|{para_voz(w)}")
    escribir_atomico(APUNTES / "REVISION.md", "\n".join(L) + "\n")
    escribir_atomico(LOGS / "lote_sugerido.txt", "\n".join(casos) + "\n")
    print(f"apuntes/REVISION.md: {len(dudosas)} frases dudosas, {len(flojos)} términos por mirar, {len(rapidas)} frases "
          f"rápidas. Casos para probar: apuntes/logs/lote_sugerido.txt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
