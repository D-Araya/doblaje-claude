#!/usr/bin/env python3
"""Descarga un video (YouTube u otro sitio compatible con yt-dlp) y lo deja listo para preparar.py.

    python motor/youtube.py URL "CARPETA/NUEVA" [--altura 1080] [--idioma en]

Si dura más de 20 minutos lo divide por sus capítulos (o cada 10 minutos si no tiene), sin recodificar y
cortando entre frases. Descarga solo contenido que tengas derecho a usar, y no publiques el doblaje sin permiso.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True
from comun import DEFECTO, BloqueoWhisper, cargar_whisper, duracion, escribir_atomico, leer_audio  # noqa: E402

VENTANA = 60.0


def limpio(t: str) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", t).strip(" .")[:90] or "Video"


def descargar(url: str, d: Path, altura: int) -> None:
    js = next((x for x in ("deno", "node") if shutil.which(x)), None)
    cmd = [sys.executable, "-m", "yt_dlp", "--no-playlist", "--no-progress", "--write-info-json",
           "-f", f"bv*[height<={altura}][vcodec^=avc1]+ba[ext=m4a]/bv*[height<={altura}]+ba/b[height<={altura}]/b",
           "--merge-output-format", "mp4", "-o", str(d / "original.%(ext)s")]
    if js:
        cmd += ["--js-runtimes", js]
    subprocess.run([*cmd, "--", url], check=True)


def cortar(orig: Path, dest: Path, caps: list[dict], idioma: str, apuntes: Path) -> None:
    import numpy as np
    from faster_whisper import BatchedInferencePipeline

    filas = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time,flags",
                            "-of", "csv=p=0", str(orig)], capture_output=True, check=True, text=True).stdout.splitlines()
    claves = np.array([float(f.split(",")[0]) for f in filas if "K" in f.split(",")[1]])
    audio = leer_audio(orig)
    cortes: list[float] = []
    with BloqueoWhisper(prioridad=True):
        modelo = BatchedInferencePipeline(cargar_whisper(DEFECTO["modelo_verificacion"]))
        for c in caps[1:]:
            obj = c["start_time"]
            ini = max(0.0, obj - VENTANA)
            segs, _ = modelo.transcribe(audio[int(ini * 16000): int((obj + VENTANA) * 16000)], language=idioma, beam_size=5,
                                        word_timestamps=True, vad_filter=True, batch_size=4)
            pal = [(w.start + ini, w.end + ini, w.word.strip()) for s in segs for w in s.words]
            finales = [(p[1], q[0]) for p, q in zip(pal, pal[1:]) if p[2][-1:] in ".?!"]
            cerca = [t for t in claves if abs(t - obj) <= VENTANA - 5 and t > (cortes[-1] if cortes else 0) + 5]
            if not cerca:
                raise SystemExit(f"no hay dónde cortar cerca de {obj:.0f} s")
            # distancia de cada fotograma clave al hueco que sigue a un fin de frase; a igualdad, el más cercano al capítulo
            dist = lambda t: min((max(a - t, t - b, 0.0) for a, b in finales), default=9.0)  # noqa: E731
            t = float(min(cerca, key=lambda t: (max(0.0, dist(t) - 0.12), abs(t - obj))))
            cortes.append(t)
            print(f"{c['title']}: {obj:.0f} s -> corte en {t:.2f} s, a {dist(t):.2f} s de un fin de frase", flush=True)
    dest.mkdir()
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(orig), "-map", "0:v:0", "-map", "0:a:0", "-c", "copy", "-f", "segment",
                    "-segment_times", ",".join(f"{t - 0.005:.3f}" for t in cortes), "-reset_timestamps", "1",
                    "-segment_start_number", "1", str(dest / "parte%03d.mp4")], check=True)
    partes = sorted(dest.glob("parte*.mp4"))
    if len(partes) != len(caps) or abs(sum(map(duracion, partes)) - duracion(orig)) > 1.0:
        raise SystemExit("la división no coincide con el original; revisa la carpeta y vuelve a intentar")
    for i, (p, c) in enumerate(zip(partes, caps), 1):
        p.rename(dest / f"{i}. {limpio(c['title'])}.mp4")
    escribir_atomico(apuntes, json.dumps({"cortes": cortes, "capitulos": caps}, ensure_ascii=False, indent=1))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("url")
    ap.add_argument("carpeta")
    ap.add_argument("--altura", type=int, default=1080)
    ap.add_argument("--idioma", default="en")
    a = ap.parse_args()
    if importlib.util.find_spec("yt_dlp") is None or importlib.util.find_spec("faster_whisper") is None:
        if not shutil.which("uv") or os.environ.get("DOBLAJE_UV"):
            raise SystemExit("faltan yt-dlp y faster-whisper; instala uv (https://docs.astral.sh/uv/)")
        return subprocess.run(["uv", "run", "--no-project", "--quiet", "--with", "yt-dlp", "--with", "faster-whisper",
                               "python", __file__, *sys.argv[1:]], env={**os.environ, "DOBLAJE_UV": "1", "PYTHONUTF8": "1"}).returncode
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    base = Path(a.carpeta).resolve()
    orig = base / "descarga" / "original.mp4"
    orig.parent.mkdir(parents=True, exist_ok=True)
    if not orig.is_file():
        descargar(a.url, orig.parent, a.altura)
    info = json.loads((orig.parent / "original.info.json").read_text(encoding="utf-8"))
    titulo = limpio(info.get("title") or "Video")
    dest = base / f"1 - {titulo}"
    if dest.exists():
        raise SystemExit(f"ya existe {dest}; no se vuelve a dividir")
    dur = duracion(orig)
    caps = [c for c in info.get("chapters") or [] if c["start_time"] < dur - 30]
    if dur <= 1200:
        dest.mkdir()
        shutil.copy2(orig, dest / f"1. {titulo}.mp4")
    else:
        if len(caps) < 2:
            n = round(dur / 600)
            caps = [{"title": f"Parte {i + 1}", "start_time": i * dur / n, "end_time": (i + 1) * dur / n} for i in range(n)]
        cortar(orig, dest, caps, a.idioma, base / "descarga" / "cortes.json")
    print(f"LISTO: {titulo} ({dur / 60:.0f} min). Ahora: python motor/preparar.py \"{base}\"")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
