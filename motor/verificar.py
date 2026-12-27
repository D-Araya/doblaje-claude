"""Comprueba cómo suena la voz: transcribe el audio español con Whisper y lo compara.

Desde la carpeta del curso:

  Verificar lecciones ya montadas (pista española del MP4) y guardar apuntes/verificacion/<clave>.txt:
    python herramientas/doblaje.py verificar leccion S01_L01 [...]

  Verificar todas las lecciones con MP4 nuevo o reporte desactualizado (espera a que haya trabajo):
    python herramientas/doblaje.py verificar pendientes [--esperar]
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
import time
import unicodedata
from pathlib import Path

from comun import (CONFIG, PARAR, TRADUCCIONES, VERIFICACION, VIDEOS, BloqueoWhisper, cargar_whisper as _cargar,
                   escribir_atomico, leer_audio, lecciones)
from glosario import REGLAS

COBERTURA_MIN = 0.5   # fracción mínima de palabras de contenido reconocidas por segmento
_MODELO = None


def cargar_whisper():
    global _MODELO
    if _MODELO is None:
        _MODELO = _cargar(CONFIG["modelo_verificacion"])
    return _MODELO


def normalizar(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in sin_tildes if unicodedata.category(c) != "Mn")


NUMEROS = {
    "cero": "0", "uno": "1", "una": "1", "un": "1", "dos": "2", "tres": "3", "cuatro": "4", "cinco": "5",
    "seis": "6", "siete": "7", "ocho": "8", "nueve": "9", "diez": "10", "once": "11", "doce": "12",
    "quince": "15", "veinte": "20", "treinta": "30", "cuarenta": "40", "cincuenta": "50", "cien": "100",
}


def palabras(texto: str) -> list[str]:
    """Palabras normalizadas; los números escritos con letras se comparan como dígitos."""
    out = []
    for w in re.findall(r"[a-z0-9ñ]+", normalizar(texto)):
        w = NUMEROS.get(w, w)
        out.append(str(int(w)) if w.isdigit() else w)
    return out


_INICIO_FRASE = re.compile(r"(^|[.?!¿¡«:;]\s*)$")


def contenido(texto: str) -> list[str]:
    """Palabras de contenido en español. Se excluyen los nombres propios y de productos
    (con mayúscula fuera del inicio de frase): Whisper en español los escribe de mil maneras
    y su pronunciación ya la controla la tabla del glosario."""
    utiles = []
    for m in re.finditer(r"[\wÁÉÍÓÚÑáéíóúñü]+", texto):
        w = m[0]
        if any(c.isupper() for c in w) and not _INICIO_FRASE.search(texto[: m.start()]):
            continue
        utiles.append(w)
    return [w for w in palabras(" ".join(utiles)) if len(w) >= 4 or w.isdigit()]


def parecida(w: str, oidas: set[str]) -> bool:
    if w in oidas:
        return True
    if len(w) >= 4 and any(len(o) >= 4 and (o.startswith(w) or w.startswith(o)) for o in oidas):
        return True  # flexión: «pasar» / «pasarlas»
    return any(difflib.SequenceMatcher(None, w, o).ratio() >= 0.8 for o in oidas if abs(len(o) - len(w)) <= 3)


def estado_actual(clave: str) -> tuple[Path, int] | None:
    mp4 = VIDEOS / f"{clave}_es.mp4"
    return (mp4, mp4.stat().st_size) if mp4.is_file() else None


def reporte_vigente(clave: str) -> bool:
    est = estado_actual(clave)
    rep = VERIFICACION / f"{clave}.txt"
    return bool(est and rep.is_file() and f"MP4_TAMANO: {est[1]}" in rep.read_text(encoding="utf-8"))


def leccion(clave: str) -> int:
    est = estado_actual(clave)
    if not est:
        print(f"[verificar] {clave}: no hay MP4 doblado")
        return 2
    mp4, tamano = est
    datos = json.loads((TRADUCCIONES / f"{clave}_es.json").read_text(encoding="utf-8"))
    plan = {p["id"]: p for p in datos["montaje"]["segmentos"]}
    t0 = time.monotonic()
    audio = leer_audio(mp4, "0:a:0")
    with BloqueoWhisper(prioridad=True):
        from faster_whisper import BatchedInferencePipeline

        segs, _ = BatchedInferencePipeline(cargar_whisper()).transcribe(
            audio, language="es", beam_size=5, word_timestamps=True, vad_filter=True, batch_size=int(CONFIG["lote"]))
        segs = list(segs)
    oidas = [(w.start, w.end, w.word) for s in segs for w in (s.words or [])]
    oido_total = normalizar(" ".join(s.text for s in segs))

    lineas = [f"VERIFICACION {clave}", f"MP4: {mp4.name}", f"MP4_TAMANO: {tamano}",
              f"Modelo: faster-whisper {CONFIG['modelo_verificacion']} sobre la pista 1 (español) del MP4", ""]
    # 1) frases ausentes o cortadas
    dudosos, segunda = [], []
    for s in datos["segments"]:
        p = plan[s["id"]]
        esperadas = contenido(s["es"])
        if len(esperadas) < 3:
            continue
        ventana = {w for a, b, t in oidas if (a + b) / 2 >= p["voz_inicio"] - 1.0 and (a + b) / 2 <= p["voz_fin"] + 1.0
                   for w in palabras(t)}
        cob = sum(parecida(w, ventana) for w in esperadas) / len(esperadas)
        if cob < COBERTURA_MIN:
            # Segunda pasada: Whisper a veces se salta frases en la transcripción larga;
            # se vuelve a transcribir solo el tramo de esa frase, aislado.
            a = int(max(0.0, p["voz_inicio"] - 0.5) * 16000)
            b = int((p["voz_fin"] + 0.5) * 16000)
            with BloqueoWhisper(prioridad=True):
                ss, _ = cargar_whisper().transcribe(audio[a:b], language="es", beam_size=5)
                texto2 = " ".join(x.text for x in ss)
            cob2 = sum(parecida(w, set(palabras(texto2))) for w in esperadas) / len(esperadas)
            segunda.append((s["id"], cob, cob2, texto2.strip()))
            if cob2 < COBERTURA_MIN:
                dudosos.append((s["id"], cob2, s["es"]))
    lineas.append(f"Segmentos con poca coincidencia (< {COBERTURA_MIN:.0%}): {len(dudosos)}")
    for i, cob, t in dudosos:
        lineas.append(f"  [{i}] {cob:.0%} {t}")
    if segunda:
        lineas.append("Segunda pasada (tramo aislado) de los segmentos que la transcripción larga no reconoció:")
        for i, c1, c2, t in segunda:
            lineas.append(f"  [{i}] {c1:.0%} -> {c2:.0%}: {t}")
    # 2) términos del glosario
    lineas += ["", f"{'Término':28}{'en texto':>9}{'oído':>6}"]
    avisos, restante = 0, " ".join(s["es"] for s in datos["segments"])
    for patron, _, esperado in REGLAS:
        veces = len(re.findall(patron, restante))
        if not veces:
            continue
        termino = re.search(patron, restante)[0]
        restante = re.sub(patron, " ", restante)
        n = len(re.findall(esperado, oido_total))
        avisos += n < veces
        lineas.append(f"{termino:28}{veces:>9}{n:>6}{'   <- aviso: escuchar' if n < veces else ''}")
    lineas.append(f"Avisos de pronunciación: {avisos} (no son necesariamente errores)")
    lineas += ["", "## Transcripción completa de la pista española", ""]
    for s in segs:
        lineas.append(f"[{int(s.start) // 60:02d}:{s.start % 60:04.1f}] {s.text.strip()}")
    resultado = "OK" if not dudosos else "REVISAR"
    lineas += ["", f"RESULTADO: {resultado}"]
    VERIFICACION.mkdir(parents=True, exist_ok=True)
    escribir_atomico(VERIFICACION / f"{clave}.txt", "\n".join(lineas) + "\n")
    print(f"[verificar] {clave}: {resultado} ({len(dudosos)} dudosos, {avisos} avisos) en "
          f"{time.monotonic() - t0:.0f} s", flush=True)
    return 0 if resultado == "OK" else 1


def pendientes(esperar: bool) -> int:
    inactivo = 0.0
    while True:
        lista = [k for k, _ in lecciones() if estado_actual(k) and not reporte_vigente(k)]
        for k in lista:
            try:
                leccion(k)
            except Exception as exc:
                print(f"[verificar] {k}: ERROR {type(exc).__name__}: {exc}", flush=True)
        hechas = sum(reporte_vigente(k) for k, _ in lecciones())
        if not esperar or hechas == len(lecciones()) or PARAR.exists():
            print(f"[verificar] {hechas} reportes vigentes", flush=True)
            return 0
        if lista:
            inactivo = 0.0
        else:
            inactivo += 30
            if inactivo > 4 * 3600:
                print("[verificar] 4 h sin trabajo; termino", flush=True)
                return 0
        time.sleep(30)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="orden", required=True)
    a = sub.add_parser("leccion")
    a.add_argument("claves", nargs="+")
    c = sub.add_parser("pendientes")
    c.add_argument("--esperar", action="store_true")
    args = ap.parse_args()
    if args.orden == "leccion":
        return max(leccion(k) for k in args.claves)
    return pendientes(args.esperar)


if __name__ == "__main__":
    raise SystemExit(main())
