"""Auditor de solo lectura del doblaje. No escribe ningún archivo.

Uso (desde la carpeta del curso):
    python herramientas/doblaje.py auditar                    # completa
    python herramientas/doblaje.py auditar --claves S01_L01  # parcial, nunca vale como final

Imprime una línea por lección y termina con código 0 solo si todo se cumple. La última línea
es «AUDITORIA: N/N OK, originales intactos o liberados con copia verificada» o «AUDITORIA: FALLA» seguida de los problemas.
"""
from __future__ import annotations

import array
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

from comun import (APUNTES, AUDIOS, CONFIG, CURSO, IDIOMA3, LIBERADOS, TRADUCCIONES, TRANSCRIPCIONES, VERIFICACION,
                   VIDEOS, ffprobe, hash_pista, leer_json, lecciones)
from glosario import FONETICAS

MAX_TEMPO = float(CONFIG["max_tempo"])
MAX_ATRASO = float(CONFIG["max_atraso"])
TOL_DURACION = 1.0
RATE = 8000
SRT_T = re.compile(r"^(\d\d):(\d\d):(\d\d),(\d\d\d) --> (\d\d):(\d\d):(\d\d),(\d\d\d)$")


def archivos(k: str) -> dict[str, Path]:
    return {
        "en.json": TRANSCRIPCIONES / f"{k}_en.json",
        "transcripcion.md": TRANSCRIPCIONES / f"{k}_transcripcion.md",
        "es.json": TRADUCCIONES / f"{k}_es.json",
        "es.md": TRADUCCIONES / f"{k}_es.md",
        "es.srt": TRADUCCIONES / f"{k}_es.srt",
        "es.mp3": AUDIOS / f"{k}_es.mp3",
        "es.mp4": VIDEOS / f"{k}_es.mp4",
        "verificacion.txt": VERIFICACION / f"{k}.txt",
    }


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(8 << 20), b""):
            h.update(b)
    return h.hexdigest()


def hash_textos(segs: list[dict]) -> str:
    return hashlib.sha256("\n".join(f"{s['id']}|{s['es']}" for s in segs).encode("utf-8")).hexdigest()


def pista(mp4: Path, idx: int) -> array.array:
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(mp4), "-map", f"0:{idx}", "-ac", "1",
                        "-ar", str(RATE), "-f", "s16le", "-"], capture_output=True)
    if r.returncode != 0:
        raise RuntimeError("no se pudo decodificar la pista española")
    a = array.array("h")
    a.frombytes(r.stdout)
    return a


def fin_de_voz(a: array.array, umbral: int = 300) -> float | None:
    j = len(a) - 1
    while j >= 0 and abs(a[j]) < umbral:
        j -= 1
    return None if j < 0 else (j + 1) / RATE


def buscar_foneticas(texto: str) -> list[str]:
    bajo = texto.lower()
    return sorted({f for f in FONETICAS if re.search(r"(?<!\w)" + re.escape(f.lower()) + r"(?!\w)", bajo)})


def revisar_srt(p: Path) -> tuple[list[str], int]:
    try:
        texto = p.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        return ["SRT no está en UTF-8"], 0
    prob, previo, n = [], -1.0, 0
    for linea in texto.splitlines():
        m = SRT_T.match(linea.strip())
        if not m:
            continue
        g = list(map(int, m.groups()))
        a = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
        b = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
        n += 1
        if b <= a or a < previo:
            prob.append(f"SRT con tiempos no crecientes en el bloque {n}")
            break
        previo = a
    if n == 0:
        prob.append("SRT sin bloques de tiempo")
    return prob, n


def auditar(k: str, original: Path, reg: dict | None) -> list[str]:
    prob: list[str] = []
    lib = None if original.is_file() else leer_json(LIBERADOS).get(k)
    if not original.is_file() and not lib:
        return ["falta el original y no consta como liberado"]
    rutas = archivos(k)
    for nombre, p in rutas.items():
        if not p.is_file() or p.stat().st_size == 0:
            prob.append(f"falta o está vacío {nombre}")
    if prob:
        return prob

    # transcripción y traducción
    try:
        en = json.loads(rutas["en.json"].read_text(encoding="utf-8"))
        es = json.loads(rutas["es.json"].read_text(encoding="utf-8"))
    except Exception as exc:
        return [f"JSON ilegible: {exc}"]
    ids_en = [s["id"] for s in en.get("segments", [])]
    ids_es = [s["id"] for s in es.get("segments", [])]
    if not ids_en:
        prob.append("transcripción sin segmentos")
    if ids_en != ids_es:
        prob.append(f"ids distintos en el original ({len(ids_en)}) y español ({len(ids_es)})")
    if any(not str(s.get("en", "")).strip() for s in en.get("segments", [])):
        prob.append("texto original vacío")
    if any(not str(s.get("es", "")).strip() for s in es.get("segments", [])):
        prob.append("texto español vacío")
    en_por_id = {s["id"]: s for s in en.get("segments", [])}
    if any(abs(s["start"] - en_por_id.get(s["id"], s)["start"]) > 1e-6 for s in es.get("segments", [])):
        prob.append("tiempos del JSON español distintos de la transcripción")
    if not all(isinstance(s.get("start"), float) for s in en.get("segments", [])):
        prob.append("tiempos sin decimales en la transcripción")

    # formas fonéticas en los textos
    textos = {
        "es.json": " ".join(s.get("es", "") for s in es.get("segments", [])),
        "es.md": rutas["es.md"].read_text(encoding="utf-8"),
        "es.srt": rutas["es.srt"].read_text(encoding="utf-8", errors="replace"),
    }
    for nombre, t in textos.items():
        f = buscar_foneticas(t)
        if f:
            prob.append(f"formas fonéticas en {nombre}: {f}")
    p_srt, n_srt = revisar_srt(rutas["es.srt"])
    prob += p_srt
    if n_srt and n_srt != len(ids_es):
        prob.append(f"SRT con {n_srt} bloques para {len(ids_es)} segmentos")

    # montaje: atraso y aceleración
    m = es.get("montaje")
    if not m:
        prob.append("sin datos de montaje")
    else:
        if m.get("textos_sha256") != hash_textos(es["segments"]) or es.get("textos_sha256") != m.get("textos_sha256"):
            prob.append("el montaje no corresponde a la traducción actual")
        if m.get("mp4_tamano") != rutas["es.mp4"].stat().st_size:
            prob.append("el montaje no corresponde al MP4 actual")
        plan = m.get("segmentos", [])
        if [p["id"] for p in plan] != ids_es:
            prob.append("el montaje no cubre todos los segmentos")
        seg_es = {s["id"]: s for s in es["segments"]}
        for p in plan:
            atraso = p["voz_inicio"] - seg_es.get(p["id"], {"start": p["voz_inicio"]})["start"]
            if atraso > MAX_ATRASO + 1e-6:
                prob.append(f"atraso de {atraso:.2f} s en el segmento {p['id']}")
                break
        for p in plan:
            if p["tempo"] > MAX_TEMPO + 1e-6:
                prob.append(f"aceleración {p['tempo']:.2f}x en el segmento {p['id']}")
                break
        fines = [p["voz_inicio"] for p in plan]
        if fines != sorted(fines):
            prob.append("frases del montaje fuera de orden")

    # video doblado
    try:
        po = lib["ficha"] if lib else ffprobe(original)
        pd = ffprobe(rutas["es.mp4"])
    except Exception as exc:
        return prob + [str(exc)]
    vo = next(s for s in po["streams"] if s["codec_type"] == "video")
    vids = [s for s in pd["streams"] if s["codec_type"] == "video"]
    auds = [s for s in pd["streams"] if s["codec_type"] == "audio"]
    subs = [s for s in pd["streams"] if s["codec_type"] == "subtitle"]
    lang = lambda s: s.get("tags", {}).get("language")  # noqa: E731
    if len(vids) != 1:
        prob.append(f"{len(vids)} pistas de video")
    else:
        v = vids[0]
        for c in ("codec_name", "width", "height", "profile", "pix_fmt"):
            if v.get(c) != vo.get(c):
                prob.append(f"video distinto del original en {c}: {v.get(c)} vs {vo.get(c)}")
    if len(auds) != 2 or lang(auds[0]) != "spa" or lang(auds[1]) != IDIOMA3:
        prob.append(f"pistas de audio incorrectas: {[lang(a) for a in auds]}")
    else:
        if auds[0].get("disposition", {}).get("default") != 1:
            prob.append("el audio español no es el predeterminado")
        if auds[1].get("disposition", {}).get("default") == 1:
            prob.append("el audio original también está marcado como predeterminado")
    if len(subs) != 1 or lang(subs[0]) != "spa":
        prob.append(f"subtítulos incorrectos: {[lang(s) for s in subs]}")
    d_o, d_d = float(po["format"]["duration"]), float(pd["format"]["duration"])
    if abs(d_o - d_d) > TOL_DURACION:
        prob.append(f"duración {d_d:.2f} s vs original {d_o:.2f} s")

    # pista española: sonido y fin de la voz
    if auds and lang(auds[0]) == "spa":
        try:
            a = pista(rutas["es.mp4"], auds[0]["index"])
            pico = max(a) if len(a) else 0
            fin = fin_de_voz(a)
            if pico < 2000 or fin is None:
                prob.append("la pista española no tiene sonido")
            elif fin >= d_o - 0.05:
                prob.append(f"la voz termina en {fin:.2f} s, no antes del video ({d_o:.2f} s)")
            elif m and abs(fin - m.get("voz_termina", fin)) > 1.0:
                prob.append(f"fin de voz medido {fin:.2f} s distinto del montaje {m.get('voz_termina'):.2f} s")
        except Exception as exc:
            prob.append(str(exc))

    # verificación por transcripción del audio español
    ver = rutas["verificacion.txt"].read_text(encoding="utf-8", errors="replace")
    if f"MP4_TAMANO: {rutas['es.mp4'].stat().st_size}" not in ver:
        prob.append("la verificación no corresponde al MP4 actual")
    elif "RESULTADO: OK" not in ver:
        prob.append("la verificación por transcripción no dio OK")

    # original intacto
    if reg is None:
        prob.append("el original no está en originales.json")
    elif lib:
        if lib["sha256"] != reg["sha256"] or lib["tamano"] != reg["tamano"]:
            prob.append("la ficha del original liberado no coincide con el registro")
        for pista_d, campo in (("0:v:0", "hash_video"), ("0:a:1", "hash_audio")):
            if hash_pista(rutas["es.mp4"], pista_d) != lib[campo]:
                prob.append(f"la copia del original liberado no es idéntica ({campo})")
    else:
        if original.stat().st_size != reg["tamano"]:
            prob.append("el original cambió de tamaño")
        elif sha256(original) != reg["sha256"]:
            prob.append("el SHA-256 del original cambió")
    return prob


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parcial = sys.argv[2:] if len(sys.argv) > 2 and sys.argv[1] == "--claves" else None
    problemas: list[str] = []
    try:
        registro = json.loads((APUNTES / "originales.json").read_text(encoding="utf-8"))
    except Exception:
        registro = {}
        problemas.append("no se pudo leer apuntes/originales.json")
    lista = lecciones()
    TOTAL = len(lista)
    if not TOTAL:
        problemas.append("no hay lecciones registradas; ejecuta preparar.py")
    for k in registro:
        if not (CURSO / registro[k]["ruta"]).is_file() and k not in leer_json(LIBERADOS):
            problemas.append(f"{k}: falta el original {registro[k]['ruta']}")
    ok = 0
    originales_ok = True
    fallas = 0
    if parcial:  # comprobación parcial: nunca declara la auditoría completa
        for k, mp4 in lista:
            if k in parcial:
                prob = auditar(k, mp4, registro.get(k))
                fallas += bool(prob)
                print(f"{k} " + ("OK" if not prob else "FALLA: " + "; ".join(prob)))
        print("AUDITORIA PARCIAL (no válida como auditoría final)")
        return 1 if fallas else 0
    for k, mp4 in lista:
        try:
            prob = auditar(k, mp4, registro.get(k))
        except Exception as exc:
            prob = [f"error al auditar: {type(exc).__name__}: {exc}"]
        if any("original" in p for p in prob):
            originales_ok = False
        if prob:
            print(f"{k} FALLA: " + "; ".join(prob), flush=True)
            problemas += [f"{k}: {p}" for p in prob]
        else:
            ok += 1
            print(f"{k} OK", flush=True)
    if not problemas and ok == TOTAL and originales_ok:
        print(f"AUDITORIA: {ok}/{TOTAL} OK, originales intactos o liberados con copia verificada")
        return 0
    print(f"AUDITORIA: FALLA ({ok}/{TOTAL} OK)")
    for p in problemas:
        print(f"  - {p}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
