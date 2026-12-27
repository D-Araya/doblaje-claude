"""Genera la voz en español (edge-tts) y monta el video doblado.

Uso (desde la carpeta del curso):
    python herramientas/doblaje.py doblar S01_L01 [...] [--force]

Por lección:
  - sintetiza cada segmento (caché por texto en apuntes/.cache_tts/), con un máximo de
    5 solicitudes simultáneas y reintentos con espera creciente;
  - coloca cada frase en su tiempo; si no cabe, acelera hasta max_tempo; el atraso máximo es max_atraso;
  - si algo no cabe, NO monta el video y lista los segmentos que hay que acortar;
  - escribe audios_es/<clave>_es.mp3 (la pista española completa, alineada con el video)
    y videos_es/<clave>_es.mp4 (-c:v copy; audio 1 spa predeterminado, audio 2 original, subtítulos spa),
    primero en un temporal de la misma carpeta, que se valida antes de renombrarlo.
"""
from __future__ import annotations

import argparse
import array
import asyncio
import hashlib
import json
import subprocess
import sys
import time
import wave
from pathlib import Path

from comun import (APUNTES, AUDIOS, CONFIG, CURSO, IDIOMA3, TRADUCCIONES, VIDEOS, escribir_atomico, ffprobe,
                   fuente, voz_de)
from glosario import para_voz
from traducir import hash_textos

RATE = CONFIG["ritmo"]
PCM_RATE = 24000
MAX_TEMPO = float(CONFIG["max_tempo"])
MAX_ATRASO = float(CONFIG["max_atraso"])
PAUSA_MIN = 0.08          # respiración mínima entre frases
MARGEN_FINAL = 0.25       # la voz debe terminar al menos esto antes del fin del video
CACHE = APUNTES / ".cache_tts"


def run(cmd: list[str]) -> bytes:
    p = subprocess.run(cmd, capture_output=True)
    if p.returncode != 0:
        raise RuntimeError(f"{cmd[0]} falló: {p.stderr.decode('utf-8', 'replace')[-600:]}")
    return p.stdout


async def tts(texto: str, voz: str, destino: Path, sem: asyncio.Semaphore, intentos: int = 6) -> None:
    import edge_tts

    if destino.is_file() and destino.stat().st_size > 500:
        return
    async with sem:
        for n in range(1, intentos + 1):
            tmp = destino.with_suffix(".part")
            try:
                await edge_tts.Communicate(text=texto, voice=voz, rate=RATE).save(str(tmp))
                if tmp.stat().st_size < 500:
                    raise RuntimeError("salida vacía")
                tmp.replace(destino)
                return
            except Exception as exc:
                if n == intentos:
                    raise RuntimeError(f"edge-tts falló tras {intentos} intentos: {exc}") from None
                await asyncio.sleep(min(60, 2 ** n))


def ruta_cache(texto_voz: str, voz: str) -> Path:
    h = hashlib.sha256(f"{voz}|{RATE}|{texto_voz}".encode("utf-8")).hexdigest()[:24]
    return CACHE / h[:2] / f"{h}.mp3"


def huella_voz(clave: str, segs: list[dict]) -> str:
    """Identifica lo que lee la voz: cambia si cambian el texto, el glosario, la voz o el ritmo."""
    t = chr(10).join(para_voz(s["es"]) for s in segs)
    return hashlib.sha256(f"{voz_de(clave)}|{RATE}|{t}".encode("utf-8")).hexdigest()


def atempo(t: float) -> str:
    return f"atempo={t:.4f}"


def pcm(mp3: Path, tempo: float = 1.0) -> array.array:
    cmd = ["ffmpeg", "-v", "error", "-i", str(mp3)]
    if abs(tempo - 1.0) > 0.001:
        cmd += ["-af", atempo(tempo)]
    cmd += ["-ac", "1", "-ar", str(PCM_RATE), "-f", "s16le", "-"]
    a = array.array("h")
    a.frombytes(run(cmd))
    return a


def recortar(a: array.array, umbral: int = 200, pad_ms: int = 30) -> array.array:
    n = len(a)
    i = 0
    while i < n and abs(a[i]) < umbral:
        i += 1
    if i == n:
        return array.array("h")
    j = n - 1
    while j > i and abs(a[j]) < umbral:
        j -= 1
    pad = int(PCM_RATE * pad_ms / 1000)
    return a[max(0, i - pad): min(n, j + pad)]


def planificar(segs: list[dict], durs: list[float], duracion: float) -> tuple[list[dict], list[dict]]:
    """Calcula inicio, tempo y fin de cada frase. Devuelve (plan, problemas)."""
    plan, problemas = [], []
    cursor = 0.0
    limite_final = duracion - MARGEN_FINAL
    for i, (s, d) in enumerate(zip(segs, durs)):
        inicio = max(s["start"], cursor)
        siguiente = segs[i + 1]["start"] if i + 1 < len(segs) else limite_final
        siguiente = min(siguiente, limite_final)
        disponible = siguiente - inicio - PAUSA_MIN
        tempo = 1.0
        if d > disponible:
            tempo = min(MAX_TEMPO, d / max(disponible, 0.05))
            if tempo < 1.02:
                tempo = 1.0
        fin = inicio + d / tempo
        atraso = inicio - s["start"]
        plan.append({"id": s["id"], "voz_inicio": round(inicio, 3), "voz_fin": round(fin, 3),
                     "tempo": round(tempo, 4), "atraso": round(atraso, 3), "voz_dur": round(d, 3)})
        if atraso > MAX_ATRASO:
            problemas.append({"id": s["id"], "motivo": f"atraso {atraso:.2f} s"})
        cursor = fin + PAUSA_MIN
    if plan and plan[-1]["voz_fin"] > limite_final:
        problemas.append({"id": plan[-1]["id"], "motivo": f"la voz termina en {plan[-1]['voz_fin']:.2f} s, "
                                                         f"después del límite {limite_final:.2f} s"})
    return plan, problemas


def sobrecargados(segs, durs, duracion) -> list[str]:
    """Segmentos cuya voz necesitaría más de MAX_TEMPO en su propia ventana (pistas para acortar)."""
    out = []
    for i, (s, d) in enumerate(zip(segs, durs)):
        fin = segs[i + 1]["start"] if i + 1 < len(segs) else duracion - MARGEN_FINAL
        v = fin - s["start"] - PAUSA_MIN
        if d / MAX_TEMPO > v:
            sobra = d / MAX_TEMPO - v
            out.append(f"{s['id']}(+{sobra:.1f}s, {len(s['es'])}c en {v:.1f}s)")
    return out


def doblar(clave: str, force: bool) -> int:
    t0 = time.monotonic()
    ruta_json = TRADUCCIONES / f"{clave}_es.json"
    datos = json.loads(ruta_json.read_text(encoding="utf-8"))
    segs = datos["segments"]
    if datos.get("textos_sha256") != hash_textos(segs):
        print(f"[doblar] {clave}: ERROR el hash de textos no coincide; ejecuta traducir.py")
        return 1
    src, pista_en = fuente(clave, CURSO / datos["source"])
    srt = TRADUCCIONES / f"{clave}_es.srt"
    out_mp4 = VIDEOS / f"{clave}_es.mp4"
    out_mp3 = AUDIOS / f"{clave}_es.mp3"
    m = datos.get("montaje")
    textos_voz = [para_voz(s["es"]) for s in segs]
    voz = voz_de(clave)
    voz_sha = huella_voz(clave, segs)
    if (not force and m and m.get("textos_sha256") == datos["textos_sha256"] and m.get("voz_sha256") == voz_sha
            and out_mp4.is_file() and out_mp3.is_file()
            and m.get("mp4_tamano") == out_mp4.stat().st_size):
        print(f"[doblar] {clave}: ya montado, se omite")
        return 0

    info = ffprobe(src)
    duracion = float(info["format"]["duration"])
    mp3s = [ruta_cache(t, voz) for t in textos_voz]
    for p in mp3s:
        p.parent.mkdir(parents=True, exist_ok=True)

    async def sintetizar():
        sem = asyncio.Semaphore(5)
        await asyncio.gather(*(tts(t, voz, p, sem) for t, p in zip(textos_voz, mp3s)))

    asyncio.run(sintetizar())
    crudos = [recortar(pcm(p)) for p in mp3s]
    durs = [len(a) / PCM_RATE for a in crudos]
    vacios = [s["id"] for s, d in zip(segs, durs) if d < 0.1]
    if vacios:
        print(f"[doblar] {clave}: ERROR audio vacío en segmentos {vacios}")
        return 1
    plan, problemas = planificar(segs, durs, duracion)
    if problemas:
        print(f"[doblar] {clave}: NO CABE. Problemas: {problemas}")
        print(f"[doblar] {clave}: acortar: {', '.join(sobrecargados(segs, durs, duracion))}")
        return 2

    # línea de tiempo PCM con la duración exacta del video
    total = int(round(duracion * PCM_RATE))
    linea = array.array("h", bytes(total * 2))
    for p, cr, pl in zip(mp3s, crudos, plan):
        a = recortar(pcm(p, pl["tempo"])) if pl["tempo"] != 1.0 else cr
        ini = int(round(pl["voz_inicio"] * PCM_RATE))
        fin = min(total, ini + len(a))
        linea[ini:fin] = a[: fin - ini]
        pl["voz_fin"] = round(ini / PCM_RATE + len(a) / PCM_RATE, 3)
    ultimo_fin = max(pl["voz_fin"] for pl in plan)
    if ultimo_fin > duracion - MARGEN_FINAL / 2:
        print(f"[doblar] {clave}: ERROR la voz termina en {ultimo_fin:.2f} s y el video en {duracion:.2f} s")
        return 2

    VIDEOS.mkdir(parents=True, exist_ok=True)
    AUDIOS.mkdir(parents=True, exist_ok=True)
    wav = VIDEOS / f"{clave}_es.tmp.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(PCM_RATE)
        w.writeframes(linea.tobytes())
    try:
        tmp_mp3 = AUDIOS / f"{clave}_es.tmp.mp3"
        run(["ffmpeg", "-y", "-v", "error", "-i", str(wav), "-c:a", "libmp3lame", "-b:a", "96k",
             "-f", "mp3", str(tmp_mp3)])
        tmp_mp4 = VIDEOS / f"{clave}_es.tmp.mp4"
        run([
            "ffmpeg", "-y", "-v", "error", "-i", str(src), "-i", str(wav), "-i", str(srt),
            "-map", "0:v:0", "-map", "1:a:0", "-map", pista_en, "-map", "2:s:0",
            "-c:v", "copy", "-c:a:0", "aac", "-b:a:0", "128k", "-ar:a:0", "44100", "-ac:a:0", "2",
            "-c:a:1", "copy", "-c:s", "mov_text",
            "-metadata:s:a:0", "language=spa", "-metadata:s:a:0", "title=Español (doblaje TTS)",
            "-metadata:s:a:1", f"language={IDIOMA3}", "-metadata:s:a:1", "title=Original",
            "-metadata:s:s:0", "language=spa", "-metadata:s:s:0", "title=Español",
            "-disposition:a:0", "default", "-disposition:a:1", "0", "-disposition:s:0", "0",
            "-movflags", "+faststart", "-f", "mp4", str(tmp_mp4),
        ])
        # validar el temporal antes de renombrar
        pi = ffprobe(tmp_mp4)
        tipos = [s["codec_type"] for s in pi["streams"]]
        d_out = float(pi["format"]["duration"])
        if tipos != ["video", "audio", "audio", "subtitle"] or abs(d_out - duracion) > 1.0:
            raise RuntimeError(f"MP4 temporal inválido: {tipos}, {d_out:.2f}s vs {duracion:.2f}s")
        tmp_mp3.replace(out_mp3)
        tmp_mp4.replace(out_mp4)
    finally:
        wav.unlink(missing_ok=True)
        for t in (AUDIOS / f"{clave}_es.tmp.mp3", VIDEOS / f"{clave}_es.tmp.mp4"):
            t.unlink(missing_ok=True)

    datos["montaje"] = {
        "voz": voz, "rate": RATE, "textos_sha256": datos["textos_sha256"], "voz_sha256": voz_sha,
        "duracion_video": duracion, "voz_termina": ultimo_fin,
        "max_tempo": max(pl["tempo"] for pl in plan), "max_atraso": max(pl["atraso"] for pl in plan),
        "acelerados": sum(pl["tempo"] > 1.0 for pl in plan),
        "mp4_tamano": out_mp4.stat().st_size, "segmentos": plan,
    }
    escribir_atomico(ruta_json, json.dumps(datos, ensure_ascii=False, indent=1))
    mt = datos["montaje"]
    print(f"[doblar] {clave}: OK en {time.monotonic() - t0:.0f} s; {out_mp4.stat().st_size >> 20} MB; "
          f"acelerados {mt['acelerados']}/{len(plan)}, tempo máx {mt['max_tempo']:.2f}x, "
          f"atraso máx {mt['max_atraso']:.2f} s, voz termina {ultimo_fin:.1f}/{duracion:.1f} s")
    return 0


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("claves", nargs="+")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    res = 0
    for k in a.claves:
        try:
            res = max(res, doblar(k, a.force))
        except Exception as exc:
            print(f"[doblar] {k}: ERROR {type(exc).__name__}: {exc}")
            res = max(res, 1)
    return res


if __name__ == "__main__":
    raise SystemExit(main())
