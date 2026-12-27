#!/usr/bin/env python3
"""Abre Claude Code en el curso con el objetivo de doblarlo completo (/goal), para dejarlo trabajando solo.

    python herramientas/lanzar.py                    # muestra qué ejecutaría y no inicia nada
    python herramientas/lanzar.py --ejecutar [--modelo sonnet] [--sin-permisos]

Por defecto usa el modo de permisos «auto»: Claude trabaja sin preguntar y un clasificador revisa sus acciones.
--sin-permisos usa --dangerously-skip-permissions: nada se revisa. Úsalo solo si aceptas ese riesgo.
La primera vez, Claude Code pregunta si confías en la carpeta: hay que responder antes de dejarlo solo.
"""
import argparse
import os
import shutil
import subprocess
import sys

from comun import CONFIG, CURSO, lecciones

sys.stdout.reconfigure(encoding="utf-8")
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--ejecutar", action="store_true")
ap.add_argument("--modelo", help="opus, sonnet, haiku… (por defecto, el de tu configuración)")
ap.add_argument("--sin-permisos", action="store_true")
a = ap.parse_args()
n = len(lecciones())
if not n:
    raise SystemExit("primero ejecuta preparar.py en este curso")
borrado = ("Autorizo eliminar cada original ya doblado y comprobado, solo con la orden «cerrar»."
           if CONFIG["borrar_originales"] else "No se elimina ningún original.")
objetivo = (
    f"/goal Lee PLAN_DOBLAJE.md completo y ejecútalo de principio a fin, sin hacerme preguntas: transcribir, traducir y "
    f"doblar al español las {n} lecciones de esta carpeta. {borrado} La traducción la escribes tú, sin API de pago. Si "
    f"algo se corta, continúa desde lo ya terminado. El objetivo se cumple solo cuando, después del último cambio, se "
    f"muestre en la conversación la salida completa de «python herramientas/doblaje.py auditar» con código de salida 0 y "
    f"la línea final 'AUDITORIA: {n}/{n} OK, originales intactos o liberados con copia verificada', y exista "
    f"apuntes/INFORME_FINAL.md con su contenido mostrado. No relajes las comprobaciones. Detente también si una lección "
    f"sigue fallando tras 3 intentos y ya terminaste las demás, si falta espacio en disco, o si un bloqueo externo "
    f"distinto del límite de uso impide avanzar durante 2 horas; en ese caso muestra la auditoría real y explica qué falta.")
cmd = [shutil.which("claude") or "claude"]
cmd += ["--dangerously-skip-permissions"] if a.sin_permisos else ["--permission-mode", "auto"]
if a.modelo:
    cmd += ["--model", a.modelo]
print(f"Carpeta: {CURSO}\nOrden: {' '.join(cmd)} \"/goal …\"\n\n{objetivo}\n")
if not a.ejecutar:
    print("No se inició nada. Agrega --ejecutar para comenzar.")
    raise SystemExit
if not shutil.which("claude"):
    raise SystemExit("no se encontró el comando claude; instala Claude Code")
# una sesión nueva no debe heredar las variables de otra que la haya lanzado
entorno = {k: v for k, v in os.environ.items() if k != "CLAUDECODE" and not k.startswith(("CLAUDE_CODE_", "CLAUDE_AGENT_"))}
raise SystemExit(subprocess.run([*cmd, objetivo], cwd=CURSO, env=entorno).returncode)
