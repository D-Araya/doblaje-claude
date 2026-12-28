#!/usr/bin/env python3
"""Prepara un curso o un video para doblarlo. No modifica los videos.

    python motor/preparar.py "RUTA/DEL/CURSO" [--idioma en] [--voz es-MX-JorgeNeural] [--borrar-originales]
    python motor/preparar.py "RUTA/DEL/CURSO" --actualizar     (solo renueva herramientas/; conserva apuntes/)

Crea en la carpeta del curso:
    doblaje.json        configuración
    PLAN_DOBLAJE.md     instrucciones para el agente
    herramientas/       copia de este motor
    apuntes/            todo el trabajo; originales.json registra cada video con su SHA-256
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

MOTOR = Path(__file__).resolve().parent
sys.path.insert(0, str(MOTOR))
sys.dont_write_bytecode = True
from comun import CARPETAS_PROPIAS, DEFECTO, EXTENSIONES_VIDEO, PERSONAL, escribir_atomico, ffprobe, natural  # noqa: E402

PLANTILLAS = MOTOR.parent / "plantillas"


def numero(nombre: str) -> int | None:
    """«4 - Título», «04. Título», «Section 4: Título», «Lección 4»."""
    m = re.match(r"^\s*(?:(?:section|secci[oó]n|module|m[oó]dulo|chapter|cap[ií]tulo|lesson|lecci[oó]n|part|parte|clase|week|semana)\s*)?"
                 r"(\d{1,4})(?=\D|$)", nombre, re.I)
    return int(m[1]) if m else None


def buscar_videos(curso: Path) -> list[Path]:
    out = []
    for p in curso.rglob("*"):
        rel = p.relative_to(curso)
        if p.suffix.lower() not in EXTENSIONES_VIDEO or not p.is_file():
            continue
        if any(x in CARPETAS_PROPIAS or x.startswith(".") for x in rel.parts[:-1]) or p.stem.endswith("_es"):
            continue
        out.append(p)
    return sorted(out, key=lambda p: [natural(x) for x in p.relative_to(curso).parts])


def asignar_claves(curso: Path, videos: list[Path]) -> dict[str, Path]:
    """Da a cada video una clave SXX_LYY. Prueba, en orden: «2.3 Título», carpetas numeradas, y orden natural."""
    dobles = [re.match(r"^\s*(\d+)[.\-_](\d+)(?=\D|$)", p.stem) for p in videos]
    if videos and all(dobles):
        claves = [(int(m[1]), int(m[2])) for m in dobles]
        if len(set(claves)) == len(claves):
            return {f"S{s:02d}_L{l:02d}": p for (s, l), p in sorted(zip(claves, videos), key=lambda x: x[0])}
    carpetas = sorted({p.parent for p in videos}, key=lambda c: [natural(x) for x in c.relative_to(curso).parts])
    nums = [numero(c.name) if c != curso else 1 for c in carpetas]
    if None in nums or len(set(nums)) != len(nums):
        nums = list(range(1, len(carpetas) + 1))
    out: dict[str, Path] = {}
    for c, s in sorted(zip(carpetas, nums), key=lambda x: x[1]):
        suyos = [p for p in videos if p.parent == c]
        ls = [numero(p.stem) for p in suyos]
        if None in ls or len(set(ls)) != len(ls):
            ls = list(range(1, len(suyos) + 1))
        for l, p in sorted(zip(ls, suyos), key=lambda x: x[0]):
            out[f"S{s:02d}_L{l:02d}"] = p
    return out


def ficha(curso: Path, p: Path) -> dict:
    info = ffprobe(p)
    tipos = [s["codec_type"] for s in info["streams"]]
    if "video" not in tipos or "audio" not in tipos:
        return {"sin_audio": True}
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(8 << 20), b""):
            h.update(b)
    st = p.stat()
    return {"ruta": p.relative_to(curso).as_posix(), "tamano": st.st_size, "mtime": st.st_mtime,
            "sha256": h.hexdigest(), "duracion": float(info["format"]["duration"])}


def copiar_motor(curso: Path) -> None:
    destino = curso / "herramientas"
    destino.mkdir(exist_ok=True)
    for f in MOTOR.iterdir():
        if f.is_file() and f.suffix in (".py", ".json"):
            shutil.copy2(f, destino / f.name)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("curso")
    ap.add_argument("--idioma", default=DEFECTO["idioma_origen"], help="idioma original, en dos letras: en, pt, fr…")
    ap.add_argument("--voz", default=DEFECTO["voz"])
    ap.add_argument("--borrar-originales", action="store_true",
                    help="permite que liberar.py elimine cada original ya doblado y comprobado")
    ap.add_argument("--junto-al-original", action="store_true",
                    help="deja cada video doblado en la carpeta de su original, como «Título original_es.mp4»")
    ap.add_argument("--ver", action="store_true", help="solo muestra qué lecciones detecta; no escribe nada")
    ap.add_argument("--actualizar", action="store_true", help="solo renueva la copia de las herramientas")
    a = ap.parse_args()
    curso = Path(a.curso).resolve()
    if not curso.is_dir():
        raise SystemExit(f"no existe la carpeta {curso}")
    for prog in ("ffmpeg", "ffprobe"):
        if not shutil.which(prog):
            raise SystemExit(f"falta {prog}: instala FFmpeg y vuelve a intentar")
    if a.actualizar:
        if not (curso / "doblaje.json").is_file():
            raise SystemExit("ese curso todavía no está preparado")
        copiar_motor(curso)
        print("herramientas/ actualizada; apuntes/ y doblaje.json no se tocaron")
        return 0
    if (curso / "apuntes" / "originales.json").exists():
        print("El curso ya está preparado: no se cambia nada. Para renovar las herramientas usa --actualizar.")
        return 0
    claves = asignar_claves(curso, buscar_videos(curso))
    if not claves:
        raise SystemExit("no se encontraron videos (.mp4, .mkv, .webm, .mov, .m4v)")
    if a.ver:
        for k, p in claves.items():
            print(k, p.relative_to(curso).as_posix())
        print(f"{len(claves)} lecciones")
        return 0
    if (curso / "herramientas").exists() or (curso / "apuntes").exists():
        raise SystemExit("la carpeta ya tiene «herramientas» o «apuntes» de otro origen; no se sobrescriben")
    print(f"{len(claves)} videos; calculando huellas…")
    with ThreadPoolExecutor(4) as ex:
        fichas = dict(zip(claves, ex.map(lambda p: ficha(curso, p), claves.values())))
    mudos = [claves[k].name for k, f in fichas.items() if f.get("sin_audio")]
    fichas = {k: f for k, f in fichas.items() if not f.get("sin_audio")}
    if not fichas:
        raise SystemExit("ningún video tiene audio")
    ap_dir = curso / "apuntes"
    (ap_dir / "logs").mkdir(parents=True)
    copiar_motor(curso)
    cfg = {**DEFECTO, "idioma_origen": a.idioma, "voz": a.voz, "borrar_originales": a.borrar_originales,
           "junto_al_original": a.junto_al_original}
    escribir_atomico(curso / "doblaje.json", json.dumps(cfg, ensure_ascii=False, indent=2) + "\n")
    if (PERSONAL / "glosario.json").is_file():
        shutil.copy2(PERSONAL / "glosario.json", ap_dir / "glosario_personal.json")
        print("Se incluyó tu glosario personal")
    seg = sum(f["duracion"] for f in fichas.values())
    secciones = sorted({k.split("_")[0] for k in fichas})
    pilotos = [next(iter(fichas))]
    pilotos += [k for k in fichas if k not in pilotos][len(fichas) // 2 - 1:][:1]
    datos = {"TOTAL": len(fichas), "DURACION": f"{int(seg // 3600)} h {int(seg % 3600 // 60)} min",
             "SECCIONES": ", ".join(secciones), "PILOTOS": " y ".join(pilotos), "IDIOMA": a.idioma,
             "EJEMPLO_CLAVE": pilotos[-1], "EJEMPLO_RUTA": fichas[pilotos[-1]]["ruta"],
             "UBICACION": ("| Carpeta de cada original | `<título original>_es.mp4`" if a.junto_al_original else
                           "| `videos_es/` | `<clave> - <título original>.mp4`"),
             "BORRADO": ("El usuario **autorizó** eliminar cada original ya doblado y comprobado, solo con "
                         "`doblaje.py cerrar`." if a.borrar_originales else
                         "**No se elimina ningún original.** `doblaje.json` lo tiene desactivado: no lo cambies.")}
    for origen, destino in (("PLAN_DOBLAJE.md", curso / "PLAN_DOBLAJE.md"),
                            ("CRITERIOS_TRADUCCION.md", ap_dir / "CRITERIOS_TRADUCCION.md"),
                            ("correcciones.md", ap_dir / "correcciones.md"), ("dudas.md", ap_dir / "dudas.md")):
        t = (PLANTILLAS / origen).read_text(encoding="utf-8")
        for k, v in datos.items():
            t = t.replace("{{" + k + "}}", str(v))
        escribir_atomico(destino, t)
    # se escribe al final: su presencia significa que la preparación terminó
    escribir_atomico(ap_dir / "originales.json", json.dumps(fichas, ensure_ascii=False, indent=2))
    print(f"LISTO: {len(fichas)} lecciones, {datos['DURACION']}, secciones {datos['SECCIONES']}")
    if mudos:
        print(f"Sin audio, no se doblan: {', '.join(mudos)}")
    print(f"Espacio libre en el disco del curso: {shutil.disk_usage(curso).free >> 30} GB "
          f"(se necesitan unos {max(1, round(1.15 * sum(f['tamano'] for f in fichas.values()) / 2**30))} GB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
