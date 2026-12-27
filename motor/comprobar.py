"""Comprueba que el equipo pueda doblar: programas, espacio, voz e internet. No cambia nada."""
import asyncio
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from comun import CONFIG, CURSO, lecciones, salida_utf8

salida_utf8()
mal = 0


def linea(ok: bool, texto: str) -> None:
    global mal
    mal += not ok
    print(("OK    " if ok else "FALTA ") + texto)


linea(sys.version_info >= (3, 10), f"Python {sys.version.split()[0]} (mínimo 3.10)")
for p in ("ffmpeg", "ffprobe"):
    linea(bool(shutil.which(p)), p)
if shutil.which("ffmpeg"):
    linea(b"libmp3lame" in subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True).stdout, "ffmpeg con MP3")
linea(bool(lecciones()), f"{len(lecciones())} lecciones registradas")
g = shutil.disk_usage(CURSO).free >> 30
linea(g >= 5, f"{g} GB libres en el disco del curso")
g = shutil.disk_usage(Path.home()).free >> 30
linea(g >= 4, f"{g} GB libres en el disco del usuario (modelos de Whisper)")
try:
    import faster_whisper  # noqa: F401
    linea(True, "faster-whisper")
except Exception as exc:
    linea(False, f"faster-whisper: {exc}")
try:
    import edge_tts

    async def voz():
        voces = {v["ShortName"] for v in await edge_tts.list_voices()}
        faltan = {CONFIG["voz"], *CONFIG["voces"].values()} - voces
        with tempfile.TemporaryDirectory() as d:
            await edge_tts.Communicate("Prueba de voz.", CONFIG["voz"]).save(f"{d}/v.mp3")
            return faltan, Path(f"{d}/v.mp3").stat().st_size
    faltan, tam = asyncio.run(voz())
    linea(not faltan and tam > 500, f"voz {CONFIG['voz']}" + (f"; no existen: {faltan}" if faltan else ""))
except Exception as exc:
    linea(False, f"voz de edge-tts (necesita internet): {type(exc).__name__}")
print("TODO LISTO" if not mal else f"Hay {mal} puntos por resolver")
raise SystemExit(bool(mal))
