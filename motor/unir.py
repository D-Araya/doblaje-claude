"""Une todas las lecciones dobladas en un solo MP4 con marcas de capítulo, sin recodificar.

    python herramientas/doblaje.py unir [salida.mp4]     (por defecto apuntes/video_completo_es.mp4)

Títulos en español: apuntes/capitulos_es.json, {"S01_L01": "título", ...}; si falta alguno usa el original.
Pensado para un video dividido en capítulos: todas las partes deben tener el mismo formato.
"""
import json
import sys
from pathlib import Path

from comun import APUNTES, CURSO, IDIOMA3, VIDEOS, duracion, ffprobe, leer_json, lecciones, salida_utf8
from doblar import run

salida_utf8()
salida = Path(sys.argv[1]) if len(sys.argv) > 1 else APUNTES / "video_completo_es.mp4"
titulos = leer_json(APUNTES / "capitulos_es.json")
items = [(k, VIDEOS / f"{k}_es.mp4", titulos.get(k) or p.stem.split(". ", 1)[-1]) for k, p in lecciones()]
if faltan := [k for k, v, _ in items if not v.is_file()]:
    raise SystemExit(f"faltan lecciones dobladas: {faltan}")
formatos = {tuple((s.get("codec_name"), s.get("width"), s.get("height"), s.get("sample_rate"), s.get("channels"))
                  for s in ffprobe(v)["streams"][:3]) for _, v, _ in items}
if len(formatos) > 1:
    raise SystemExit("las lecciones tienen formatos distintos (tamaño o audio): no se pueden unir sin recodificar")
esc = lambda s: "".join("\\" + c if c in "=;#\\" else c for c in s)  # noqa: E731
durs = [duracion(v) for _, v, _ in items]
t = sum(durs)
cortes = leer_json(CURSO / "descarga" / "cortes.json").get("capitulos")
if cortes and len(cortes) == len(items):  # tiempos originales del video
    marcas = [c["start_time"] for c in cortes] + [t]
else:
    marcas = [sum(durs[:i]) for i in range(len(durs) + 1)]
meta = [";FFMETADATA1"]
for (_, _, titulo), a, b in zip(items, marcas, marcas[1:]):
    meta += ["[CHAPTER]", "TIMEBASE=1/1000", f"START={round(a * 1000)}", f"END={round(b * 1000)}", f"title={esc(titulo)}"]
f_lista, f_meta, tmp = APUNTES / ".unir.txt", APUNTES / ".unir.meta", salida.with_name(salida.stem + ".tmp.mp4")
f_lista.write_text("".join("file '" + v.as_posix().replace("'", "'\\''") + "'\n" for _, v, _ in items), encoding="utf-8")
f_meta.write_text("\n".join(meta) + "\n", encoding="utf-8")


def paquetes(f: Path) -> list[int]:
    d = json.loads(run(["ffprobe", "-v", "error", "-count_packets", "-show_entries", "stream=codec_type,nb_read_packets",
                        "-of", "json", str(f)]))
    return [int(s["nb_read_packets"]) for s in d["streams"] if s["codec_type"] in ("video", "audio")]


try:
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(f_lista), "-i", str(f_meta),
         "-map", "0:v:0", "-map", "0:a:0", "-map", "0:a:1", "-map", "0:s:0", "-map_metadata", "1", "-map_chapters", "1",
         "-c", "copy", "-metadata:s:a:0", "language=spa", "-metadata:s:a:0", "title=Español (doblaje TTS)",
         "-metadata:s:a:1", f"language={IDIOMA3}", "-metadata:s:a:1", "title=Original",
         "-metadata:s:s:0", "language=spa", "-metadata:s:s:0", "title=Español",
         "-disposition:a:0", "default", "-disposition:a:1", "0", "-disposition:s:0", "0",
         "-movflags", "+faststart", "-f", "mp4", str(tmp)])
    if abs(duracion(tmp) - t) > 1.0:
        raise SystemExit(f"duración inesperada: {duracion(tmp):.1f} s en vez de {t:.1f} s")
    suma = [sum(c) for c in zip(*(paquetes(v) for _, v, _ in items))]
    if paquetes(tmp) != suma:
        raise SystemExit(f"paquetes distintos: {paquetes(tmp)} frente a {suma}")
    tmp.replace(salida)
finally:
    for f in (f_lista, f_meta, tmp):
        f.unlink(missing_ok=True)
print(f"UNION OK: {len(items)} partes, {t / 60:.1f} min, {salida.stat().st_size >> 20} MB")
