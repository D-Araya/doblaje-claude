"""Transcribe el audio original con faster-whisper y corta en segmentos de 3 a 12 s.

Uso (desde la carpeta del curso):
    python herramientas/doblaje.py transcribir [--only S01_L01 ...]

Salida por lección (se omite si ya existe y es válida):
    apuntes/transcripciones/<clave>_en.json        segmentos con tiempos decimales y palabras
    apuntes/transcripciones/<clave>_transcripcion.md
"""
from __future__ import annotations

import argparse
import json
import sys
import time

from comun import (BloqueoWhisper, CONFIG, CURSO, IDIOMA, PARAR, TRANSCRIPCIONES, cargar_whisper, duracion,
                   escribir_atomico, fuente, leer_audio, lecciones)

# Sin initial_prompt: en modo por lotes hacía perder las últimas palabras de algunos bloques.
MIN_SEG, MAX_SEG, PAUSA = 3.0, 12.0, 0.6
FIN_FRASE = (".", "?", "!")


def segmentar(palabras: list[dict]) -> list[dict]:
    """Agrupa palabras en segmentos: corta por fin de frase o pausa, entre 3 y 12 s."""
    segs: list[list[dict]] = []
    actual: list[dict] = []
    for i, w in enumerate(palabras):
        if actual and w["end"] - actual[0]["start"] > MAX_SEG:
            # buscar el mejor punto de corte dentro del segmento actual
            mejor, puntaje = len(actual), -1.0
            for j in range(1, len(actual)):
                dur = actual[j - 1]["end"] - actual[0]["start"]
                if dur < MIN_SEG:
                    continue
                txt = actual[j - 1]["word"].strip()
                gap = actual[j]["start"] - actual[j - 1]["end"]
                p = gap + (2.0 if txt.endswith(FIN_FRASE) else 0) + (1.0 if txt.endswith((",", ";", ":")) else 0)
                if p >= puntaje:
                    mejor, puntaje = j, p
            segs.append(actual[:mejor])
            actual = actual[mejor:]
        actual.append(w)
        dur = w["end"] - actual[0]["start"]
        sig = palabras[i + 1] if i + 1 < len(palabras) else None
        gap = (sig["start"] - w["end"]) if sig else 99.0
        txt = w["word"].strip()
        if dur >= MIN_SEG and (txt.endswith(FIN_FRASE) or gap >= PAUSA):
            segs.append(actual)
            actual = []
        elif gap >= 2.5 and dur < MIN_SEG and actual:
            # pausa larga: no unir con lo que viene mucho después
            segs.append(actual)
            actual = []
    if actual:
        segs.append(actual)

    # unir segmentos muy cortos con un vecino si cabe en 12 s y la pausa es corta
    unidos: list[list[dict]] = []
    for s in segs:
        if unidos:
            prev = unidos[-1]
            dur_s = s[-1]["end"] - s[0]["start"]
            dur_p = prev[-1]["end"] - prev[0]["start"]
            gap = s[0]["start"] - prev[-1]["end"]
            total = s[-1]["end"] - prev[0]["start"]
            if (dur_s < MIN_SEG or dur_p < MIN_SEG) and total <= MAX_SEG and gap < 2.0:
                unidos[-1] = prev + s
                continue
        unidos.append(s)

    salida = []
    for s in unidos:
        texto = "".join(w["word"] for w in s).strip()
        salida.append({
            "id": len(salida),
            "start": round(s[0]["start"], 2),
            "end": round(s[-1]["end"], 2),
            "en": " ".join(texto.split()),
        })
    return salida


def mmss(t: float) -> str:
    return f"{int(t) // 60:02d}:{t % 60:04.1f}"


def valido(clave: str) -> bool:
    j = TRANSCRIPCIONES / f"{clave}_en.json"
    m = TRANSCRIPCIONES / f"{clave}_transcripcion.md"
    if not (j.is_file() and m.is_file()):
        return False
    try:
        d = json.loads(j.read_text(encoding="utf-8"))
        return bool(d["segments"]) and all(s["en"].strip() for s in d["segments"])
    except Exception:
        return False


def rellenar_huecos(modelo, audio, palabras: list[dict], dur: float) -> list[dict]:
    """El modo por lotes a veces omite un tramo entero.

    Los tramos de más de 1,2 s sin palabras pero con sonido se transcriben de nuevo, aislados.
    """
    puntos = [0.0] + [x for w in palabras for x in (w["start"], w["end"])] + [dur]
    nuevas = []
    for a, b in zip(puntos[::2], puntos[1::2]):
        if b - a <= 1.2:
            continue
        tramo = audio[int(a * 16000):int(b * 16000)]
        bloques = [abs(tramo[i:i + 1600]).max() > 0.1 for i in range(0, len(tramo) - 1600, 1600)]
        if sum(bloques) < 8:  # menos de 0,8 s con sonido
            continue
        segs, _ = modelo.model.transcribe(tramo, language=IDIOMA, beam_size=5, word_timestamps=True,
                                          condition_on_previous_text=False)
        halladas = [{"start": round(a + w.start, 2), "end": round(min(b, a + w.end), 2), "word": w.word}
                    for s in segs if s.no_speech_prob < 0.6 for w in s.words or []]
        halladas = [w for w in halladas if w["start"] < w["end"]]
        if len(halladas) < 3:  # «you», «thank you»: invenciones de Whisper sobre ruido
            continue
        print(f"[transcribir] hueco {a:.1f}-{b:.1f} s: «{''.join(w['word'] for w in halladas).strip()}»", flush=True)
        nuevas += halladas
    return sorted(palabras + nuevas, key=lambda w: w["start"])


def transcribir(modelo, clave: str, mp4) -> None:
    t0 = time.monotonic()
    origen, pista = fuente(clave, mp4)
    audio = leer_audio(origen, pista)
    dur = duracion(origen)
    segmentos, info = modelo.transcribe(
        audio, language=IDIOMA, beam_size=5, word_timestamps=True, vad_filter=True,
        batch_size=int(CONFIG["lote"]),
    )
    palabras, crudos = [], []
    for s in segmentos:
        crudos.append({"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()})
        for w in s.words or []:
            palabras.append({"start": round(w.start, 2), "end": round(w.end, 2), "word": w.word})
    palabras = rellenar_huecos(modelo, audio, palabras, dur)
    segs = segmentar(palabras)
    datos = {
        "key": clave,
        "source": mp4.relative_to(CURSO).as_posix(),
        "duration": dur,
        "model": f"faster-whisper {CONFIG['modelo_transcripcion']} {CONFIG['precision']}",
        "segments": segs,
        "whisper_segments": crudos,
        "words": palabras,
    }
    md = [f"<!-- source: {datos['source']} -->", f"# {clave} — {mp4.stem}", "",
          f"Duración: {dur:.1f} s · {len(segs)} segmentos", "", "## Transcript", ""]
    for s in segs:
        md.append(f"[{mmss(s['start'])} - {mmss(s['end'])}] ({s['id']}) {s['en']}")
    escribir_atomico(TRANSCRIPCIONES / f"{clave}_en.json", json.dumps(datos, ensure_ascii=False, indent=1))
    escribir_atomico(TRANSCRIPCIONES / f"{clave}_transcripcion.md", "\n".join(md) + "\n")
    print(f"[transcribir] {clave}: {len(segs)} segmentos, {dur:.0f} s de audio en "
          f"{time.monotonic() - t0:.0f} s", flush=True)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    TRANSCRIPCIONES.mkdir(parents=True, exist_ok=True)
    pendientes = [(k, p) for k, p in lecciones()
                  if (not args.only or k in args.only) and (args.force or not valido(k))]
    print(f"[transcribir] {len(pendientes)} lecciones pendientes", flush=True)
    if not pendientes:
        return 0
    from faster_whisper import BatchedInferencePipeline

    modelo = BatchedInferencePipeline(cargar_whisper(CONFIG["modelo_transcripcion"]))
    fallos = 0
    for clave, mp4 in pendientes:
        if PARAR.exists():
            print("[transcribir] detenido por petición", flush=True)
            break
        try:
            with BloqueoWhisper():
                transcribir(modelo, clave, mp4)
        except Exception as exc:  # seguir con las demás
            fallos += 1
            print(f"[transcribir] {clave}: ERROR {type(exc).__name__}: {exc}", flush=True)
    print(f"[transcribir] FIN ({fallos} fallos)", flush=True)
    return 1 if fallos else 0


if __name__ == "__main__":
    raise SystemExit(main())
