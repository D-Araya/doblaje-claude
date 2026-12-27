"""Monta en segundo plano las lecciones cuyo <clave>_es.txt es nuevo o cambió (traducir.py + doblar.py).

Un fallo no se repite hasta que cambie el .txt. Lo inicia servicios.py; termina con «servicios detener» o
cuando nada cambia en 2 horas con todo montado (24 horas si aún faltan lecciones).
"""
import subprocess
import sys
import time
from pathlib import Path

from comun import PARAR, TRADUCCIONES, VIDEOS, lecciones, salida_utf8

salida_utf8()


def paso(guion: str, k: str) -> int:
    """Proceso nuevo cada vez, para usar siempre el glosario actual."""
    return subprocess.run([sys.executable, str(Path(__file__).with_name(guion)), k]).returncode


intentado: dict[str, int] = {}
quieto, completo = time.monotonic(), False
while time.monotonic() - quieto < (2 if completo else 24) * 3600 and not PARAR.exists():
    completo = True
    for k, _ in lecciones():
        t, mp4 = TRADUCCIONES / f"{k}_es.txt", VIDEOS / f"{k}_es.mp4"
        completo &= mp4.is_file()
        if PARAR.exists() or not t.is_file() or time.time() - t.stat().st_mtime < 5:
            continue
        m = t.stat().st_mtime_ns
        if intentado.get(k) == m or (mp4.is_file() and mp4.stat().st_mtime_ns > m):
            continue
        intentado[k] = m
        quieto = time.monotonic()
        try:
            r = paso("traducir.py", k) or paso("doblar.py", k)
            if r == 1:  # red u otro fallo pasajero: un reintento
                time.sleep(20)
                r = paso("doblar.py", k)
            print(f"[trabajador] {k}: {'LISTA' if r == 0 else 'FALLA'}")
        except Exception as exc:
            print(f"[trabajador] {k}: FALLA {type(exc).__name__}: {exc}")
    time.sleep(5)
