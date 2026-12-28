#!/usr/bin/env python3
"""Puerta única a las herramientas. Se ejecuta desde la carpeta del curso:

    python herramientas/doblaje.py <orden> [argumentos]

  comprobar      revisa programas, espacio y conexión de voz
  servicios      iniciar | estado | detener: transcripción, montaje y verificación en segundo plano
  siguiente [N]  muestra lo que falta traducir y los avisos nuevos
  ver            muestra lecciones concretas para traducir
  traducir       valida <clave>_es.txt y genera .json, .md y .srt
  fijar          cambia frases sueltas de una traducción
  doblar         genera la voz y monta el video
  verificar      leccion <claves> | pendientes: transcribe el doblaje y lo compara
  huecos         busca tramos del original que quedaron sin transcribir
  desfases       busca tramos donde la traducción quedó corrida respecto del original
  pronunciacion  probar | lote | agregar | quitar | buscar | guardar
  revisar        reúne en apuntes/REVISION.md lo que conviene escuchar o corregir
  donde          ubica una frase por minuto o por texto
  rehacer        vuelve a montar lo que cambió (traducción, glosario o voz)
  cerrar S01     audita una sección y, si está autorizado, libera sus originales
  auditar        auditoría final completa (solo lectura)
  estado         actualiza apuntes/PROGRESO.md
  unir           une todas las lecciones en un solo video con capítulos

También: transcribir, liberar, trabajador. Cada orden acepta --help o se explica al inicio de su archivo.
"""
from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
DEPS = {  # orden: (archivo, paquetes de Python que necesita)
    "transcribir": ("transcribir.py", ("faster-whisper",)),
    "verificar": ("verificar.py", ("faster-whisper",)),
    "pronunciacion": ("pronunciacion.py", ("faster-whisper", "edge-tts")),
    "huecos": ("huecos.py", ("numpy",)),
    "doblar": ("doblar.py", ("edge-tts",)),
    "trabajador": ("trabajador.py", ("edge-tts",)),
    "rehacer": ("rehacer.py", ("edge-tts",)),
    "comprobar": ("comprobar.py", ("edge-tts", "faster-whisper")),
    **{o: (f"{o}.py", ()) for o in ("servicios", "siguiente", "ver", "traducir", "fijar", "revisar", "donde",
                                    "cerrar", "auditar", "desfases", "liberar", "estado", "unir")},
}
MODULO = {"faster-whisper": "faster_whisper", "edge-tts": "edge_tts", "numpy": "numpy"}


def comando(orden: str, args: list[str]) -> list[str]:
    """Usa este Python si ya tiene lo necesario; si no, uv lo prepara en un entorno aparte, sin instalar nada global."""
    archivo, deps = DEPS[orden]
    guion = [str(AQUI / archivo), *args]
    faltan = [d for d in deps if importlib.util.find_spec(MODULO[d]) is None]
    if not faltan:
        return [sys.executable, *guion]
    if not shutil.which("uv"):
        raise SystemExit(f"Falta {', '.join(faltan)}. Instala uv (https://docs.astral.sh/uv/) o ejecuta: "
                         f"python -m pip install {' '.join(faltan)}")
    con = [x for d in deps for x in ("--with", d)]
    return ["uv", "run", "--no-project", "--quiet", *con, "python", *guion]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help", "ayuda"):
        print(__doc__)
        return 0
    orden = sys.argv[1]
    if orden not in DEPS:
        print(f"orden desconocida: {orden}\n{__doc__}")
        return 2
    entorno = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1",
               "HF_HUB_DISABLE_SYMLINKS_WARNING": "1"}
    return subprocess.run(comando(orden, sys.argv[2:]), cwd=AQUI.parent, env=entorno).returncode


if __name__ == "__main__":
    raise SystemExit(main())
