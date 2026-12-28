"""Utilidades compartidas: configuración del curso, lecciones, rutas, ffprobe y turno de Whisper."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

CURSO = Path(__file__).resolve().parents[1]
APUNTES = CURSO / "apuntes"
TRANSCRIPCIONES = APUNTES / "transcripciones"
TRADUCCIONES = APUNTES / "traducciones"
AUDIOS = APUNTES / "audios_es"
VIDEOS = APUNTES / "videos_es"
VERIFICACION = APUNTES / "verificacion"
LOGS = APUNTES / "logs"
REGISTRO = APUNTES / "originales.json"
LIBERADOS = APUNTES / "liberados.json"
PARAR = APUNTES / ".parar"
PERSONAL = Path(os.environ.get("DOBLAJE_HOME") or Path.home() / ".doblaje")
EXTENSIONES_VIDEO = {".mp4", ".m4v", ".mov", ".mkv", ".webm"}
CARPETAS_PROPIAS = {"apuntes", "herramientas", "descarga"}

DEFECTO = {
    "idioma_origen": "en",
    "voz": "es-MX-JorgeNeural",
    "voces": {},                       # {"S01_L03": "es-MX-DaliaNeural"}: excepciones por lección
    "ritmo": "+0%",
    "modelo_transcripcion": "medium",
    "modelo_verificacion": "small",
    "dispositivo": "cpu",              # "cuda" con una GPU NVIDIA
    "precision": "int8",               # "float16" suele convenir con cuda
    "hilos": 8,
    "lote": 4,
    "max_tempo": 1.25,
    "max_atraso": 2.0,
    "nombres_originales": True,        # S01_L01 - Título original.mp4; false: S01_L01_es.mp4
    "junto_al_original": False,        # true: el doblado va en la carpeta de su original, como «Título original_es.mp4»
    "borrar_originales": False,
}
ISO3 = {"en": "eng", "pt": "por", "fr": "fra", "de": "deu", "it": "ita", "ja": "jpn", "ko": "kor", "zh": "zho",
        "ru": "rus", "hi": "hin", "ar": "ara", "nl": "nld", "pl": "pol", "tr": "tur"}


def leer_json(ruta: Path) -> dict:
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.is_file() else {}


CONFIG = {**DEFECTO, **leer_json(CURSO / "doblaje.json")}
IDIOMA = CONFIG["idioma_origen"]
IDIOMA3 = ISO3.get(IDIOMA, "und")


def voz_de(clave: str) -> str:
    return CONFIG["voces"].get(clave, CONFIG["voz"])


def natural(texto: str) -> list:
    """Clave de orden natural: «10» va después de «9»."""
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", texto)]


def lecciones() -> list[tuple[str, Path]]:
    """[(clave, ruta)] en orden. Sale del registro que crea preparar.py."""
    return [(k, CURSO / v["ruta"]) for k, v in leer_json(REGISTRO).items()]


def nombre_final(clave: str, original: str) -> str:
    """«S02_L05 - Título original.mp4»: el código delante mantiene el orden; se quita el número que ya está en él."""
    titulo = Path(original).stem.strip()
    m = re.match(r"(?:\d+[.\-_])?(\d+)\s*[-.):_]*\s*(?=\S)", titulo)
    if m and int(m[1]) == int(clave.rsplit("_L", 1)[1]):
        titulo = titulo[m.end():]
    return f"{clave} - {titulo[:120].strip()}.mp4"


def video_es(clave: str) -> Path:
    """Ruta del MP4 doblado. Respeta el nombre corto de los cursos hechos antes de este cambio."""
    corto = VIDEOS / f"{clave}_es.mp4"
    reg = leer_json(REGISTRO).get(clave)
    if CONFIG["junto_al_original"] and reg:
        ruta = CURSO / reg["ruta"]
        return ruta.with_name(f"{ruta.stem}_es.mp4")
    if not CONFIG["nombres_originales"] or not reg or corto.is_file():
        return corto
    return VIDEOS / nombre_final(clave, reg["ruta"])


def esta_liberada(clave: str) -> bool:
    """El original se eliminó con liberar.py (su imagen y su audio siguen dentro del MP4 doblado)."""
    return clave in leer_json(LIBERADOS)


def fuente(clave: str, original: Path) -> tuple[Path, str]:
    """(archivo, pista) de donde sacar la imagen y el audio original, exista o no el archivo original."""
    if not original.is_file() and esta_liberada(clave):
        return video_es(clave), "0:a:1"
    return original, "0:a:0"


def ffprobe(path: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
                       capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(f"ffprobe no pudo leer {path.name}: {r.stderr.decode('utf-8', 'replace')[-200:]}")
    return json.loads(r.stdout.decode("utf-8"))


def duracion(path: Path) -> float:
    return float(ffprobe(path)["format"]["duration"])


def hash_pista(ruta: Path, pista: str) -> str:
    """SHA-256 de los datos comprimidos de una pista, sin recodificar."""
    out = subprocess.run(["ffmpeg", "-v", "error", "-i", str(ruta), "-map", pista, "-c", "copy",
                          "-f", "streamhash", "-hash", "sha256", "-"], capture_output=True, check=True).stdout
    filas = [l for l in out.decode("utf-8").splitlines() if l and not l.startswith("#")]
    if len(filas) != 1:
        raise RuntimeError(f"hash inesperado en {ruta.name} {pista}")
    _, tam, h = [x.strip() for x in filas[0].split(",")[:3]]
    if int(tam) <= 0 or len(h) != 64:
        raise RuntimeError(f"hash inválido en {ruta.name} {pista}")
    return f"{tam}:{h}"


def leer_audio(ruta: Path, pista: str = "0:a:0", rate: int = 16000):
    """Extrae una pista de audio a PCM mono como arreglo numpy float32."""
    import numpy as np

    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(ruta), "-map", pista, "-ac", "1", "-ar", str(rate),
                          "-f", "s16le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(pcm, np.int16).astype(np.float32) / 32768


def escribir_atomico(ruta: Path, texto: str) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_name(ruta.name + ".tmp")
    tmp.write_text(texto, encoding="utf-8", newline="\n")
    tmp.replace(ruta)


def salida_utf8() -> None:
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)


def cargar_whisper(modelo: str):
    from faster_whisper import WhisperModel

    return WhisperModel(modelo, device=CONFIG["dispositivo"], compute_type=CONFIG["precision"],
                        cpu_threads=int(CONFIG["hilos"]))


def _bloquear(f) -> bool:
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


class BloqueoWhisper:
    """Un solo Whisper trabajando a la vez en todo el equipo, aunque se doblen varios cursos.

    prioridad=True deja una marca para que la transcripción en serie ceda el turno al terminar la
    lección en curso (la usan las verificaciones y las pruebas de pronunciación, que son cortas).
    """

    RUTA = PERSONAL / "whisper.lock"
    MARCA = PERSONAL / "whisper.prioridad"

    def __init__(self, prioridad: bool = False):
        self.prioridad = prioridad
        self.f = None

    def __enter__(self):
        PERSONAL.mkdir(parents=True, exist_ok=True)
        if self.prioridad:
            self.MARCA.write_text(str(time.time()), encoding="utf-8")
        else:
            while self.MARCA.exists():
                try:
                    if time.time() - self.MARCA.stat().st_mtime > 3600:
                        break
                except OSError:
                    break
                time.sleep(3)
        self.RUTA.touch(exist_ok=True)
        self.f = open(self.RUTA, "r+b")
        while not _bloquear(self.f):
            if self.prioridad and not self.MARCA.exists():
                self.MARCA.write_text(str(time.time()), encoding="utf-8")
            time.sleep(2)
        return self

    def __exit__(self, *exc):
        try:
            if os.name == "nt":
                import msvcrt
                self.f.seek(0)
                msvcrt.locking(self.f.fileno(), msvcrt.LK_UNLCK, 1)
        finally:
            self.f.close()
            if self.prioridad:
                self.MARCA.unlink(missing_ok=True)
