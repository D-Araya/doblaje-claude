"""Transcripción, montaje y verificación en segundo plano.

    python herramientas/doblaje.py servicios iniciar | estado | detener

Los tres siguen trabajando aunque termine el turno del agente o se cierre la terminal. Mientras tanto el
agente solo traduce: cada <clave>_es.txt nuevo se monta y se verifica solo. «detener» no corta nada a la
fuerza: cada proceso termina la lección que tiene en curso y sale. Registros en apuntes/logs/.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

from comun import CURSO, LOGS, PARAR, _bloquear, salida_utf8

SERVICIOS = {"transcripcion": ["transcribir"], "trabajador": ["trabajador"],
             "verificacion": ["verificar", "pendientes", "--esperar"]}


def activo(nombre: str) -> bool:
    """Cada servicio mantiene bloqueado su archivo mientras vive; no dependemos de números de proceso."""
    f = LOGS / f".{nombre}.lock"
    if not f.is_file():
        return False
    with open(f, "r+b") as h:
        return not _bloquear(h)


def ejecutar(nombre: str) -> int:
    f = open(LOGS / f".{nombre}.lock", "a+b")
    if not _bloquear(f):
        return 0
    with open(LOGS / f"{nombre}.log", "ab") as log:
        return subprocess.run([sys.executable, str(Path(__file__).with_name("doblaje.py")), *SERVICIOS[nombre]],
                              cwd=CURSO, stdout=log, stderr=log, stdin=subprocess.DEVNULL).returncode


def iniciar() -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    PARAR.unlink(missing_ok=True)
    for n in SERVICIOS:
        if activo(n):
            print(f"{n}: ya estaba activo")
            continue
        cmd = [sys.executable, str(Path(__file__).resolve()), "_ejecutar", n]
        op = {"cwd": CURSO, "stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        if os.name == "nt":
            base = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
            try:  # fuera del grupo de la terminal, para que no muera con ella
                subprocess.Popen(cmd, creationflags=base | 0x01000000, **op)
            except OSError:
                subprocess.Popen(cmd, creationflags=base, **op)
        else:
            subprocess.Popen(cmd, start_new_session=True, **op)
        print(f"{n}: iniciado")


def main() -> int:
    salida_utf8()
    orden = sys.argv[1] if len(sys.argv) > 1 else ""
    if orden == "_ejecutar":
        return ejecutar(sys.argv[2])
    if orden == "iniciar":
        iniciar()
        time.sleep(2)
    elif orden == "detener":
        PARAR.touch()
        print("Cada servicio terminará la lección en curso y saldrá.")
    elif orden != "estado":
        print(__doc__)
        return 2
    for n in SERVICIOS:
        log = LOGS / f"{n}.log"
        ult = log.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-1:] if log.is_file() else []
        print(f"{n:14} {'ACTIVO ' if activo(n) else 'parado '} {ult[0][:160] if ult else ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
