"""Prueba formas de leer un término y administra el glosario del curso.

  Comparar formas de escribir un término dentro de una frase ({} es el lugar del término):
    python herramientas/doblaje.py pronunciacion probar "Usamos {} hoy." Docker dóker "dó ker"
  Probar muchos a la vez (archivo con líneas  frase con {}|término|forma 1|forma 2):
    python herramientas/doblaje.py pronunciacion lote apuntes/logs/lote1.txt
  Guardar la mejor en el glosario del curso (el término se escribe tal como aparece en el texto):
    python herramientas/doblaje.py pronunciacion agregar Docker dóker --nota "lote1"
    python herramientas/doblaje.py pronunciacion agregar --pieza order órder      (dentro de get_order)
    python herramientas/doblaje.py pronunciacion agregar --regex "\\bv(?=\\d)" "ve "   (patrón propio)
  Ver, quitar y conservar para los próximos cursos:
    python herramientas/doblaje.py pronunciacion buscar Docker
    python herramientas/doblaje.py pronunciacion quitar Docker
    python herramientas/doblaje.py pronunciacion guardar      (copia las reglas del curso a tu glosario personal)
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import tempfile
import time
from pathlib import Path

from comun import CONFIG, LOGS, PERSONAL, BloqueoWhisper, cargar_whisper, escribir_atomico, leer_audio, leer_json, \
    salida_utf8
from glosario import CAPA_CURSO, CAPA_PERSONAL, para_voz, regla_de
from verificar import normalizar

REGISTRO_PRUEBAS = LOGS / "pronunciacion.log"
MIO = PERSONAL / "glosario.json"


def patron_de(termino: str) -> str:
    """Expresión que encuentra el término exacto, con límites aunque empiece o termine en símbolo."""
    ini = r"\b" if re.match(r"\w", termino) else r"(?<!\w)"
    fin = r"\b" if re.search(r"\w$", termino) else r"(?!\w)"
    return ini + re.escape(termino).replace(r"\ ", " ").replace(r"\-", "-") + fin


def compacto(texto: str) -> str:
    return re.sub(r"[^a-z0-9ñ]", "", normalizar(texto))


def leer_casos(ruta: str) -> list[tuple[str, list[str]]]:
    casos = []
    for n, l in enumerate(Path(ruta).read_text(encoding="utf-8").splitlines(), 1):
        if not l.strip() or l.startswith("#"):
            continue
        frase, *formas = [x.strip() for x in l.split("|")]
        if "{}" not in frase or not formas:
            raise SystemExit(f"línea {n}: se espera «frase con {{}}|término|forma 1|forma 2»")
        casos.append((frase, formas))
    return casos


def probar(casos: list[tuple[str, list[str]]]) -> int:
    """La primera forma de cada caso es el término original: contra él se compara lo que oye Whisper."""
    import edge_tts

    lineas = [f"\n# {time.strftime('%Y-%m-%d %H:%M')} · {CONFIG['voz']}"]
    with tempfile.TemporaryDirectory() as tmp:
        audios = [(c, i, f, Path(tmp) / f"{c}_{i}.mp3") for c, (_, fs) in enumerate(casos) for i, f in enumerate(fs)]

        async def sintetizar():
            sem = asyncio.Semaphore(5)

            async def uno(c, forma, mp3):
                async with sem:
                    for n in range(5):
                        try:
                            await edge_tts.Communicate(casos[c][0].replace("{}", forma), CONFIG["voz"],
                                                       rate=CONFIG["ritmo"]).save(str(mp3))
                            return
                        except Exception:
                            if n == 4:
                                raise
                            await asyncio.sleep(2 ** n)
            await asyncio.gather(*(uno(c, f, p) for c, _, f, p in audios))

        asyncio.run(sintetizar())
        with BloqueoWhisper(prioridad=True):
            w = cargar_whisper(CONFIG["modelo_verificacion"])
            for c, i, forma, mp3 in audios:
                if i == 0:
                    lineas.append("")
                segs, _ = w.transcribe(leer_audio(mp3), language="es", beam_size=5)
                oido = " ".join(s.text.strip() for s in segs)
                marca = "✔" if compacto(casos[c][1][0]) in compacto(oido) else " "
                lineas.append(f"{marca} {forma:28} -> {oido}")
                print(lineas[-1], flush=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    with open(REGISTRO_PRUEBAS, "a", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lineas) + "\n")
    print("\n✔ = Whisper escribió el término original. Sin ✔ puede sonar bien igual: lee la frase oída.")
    return 0


def guardar_capa(ruta: Path, capa: dict) -> None:
    reglas = ",\n  ".join(json.dumps(r, ensure_ascii=False) for r in capa.get("reglas", []))
    texto = ('{\n "extensiones": ' + json.dumps(capa.get("extensiones", {}), ensure_ascii=False)
             + ',\n "reglas": [\n  ' + reglas + '\n ],\n "piezas": '
             + json.dumps(capa.get("piezas", {}), ensure_ascii=False, indent=2) + "\n}\n")
    json.loads(texto)
    escribir_atomico(ruta, texto)


def agregar(a) -> int:
    voz = a.voz.strip()
    if not voz:
        raise SystemExit("falta la forma en que debe leerse")
    capa = leer_json(CAPA_CURSO)
    if a.pieza:
        capa.setdefault("piezas", {})[a.termino.lower()] = voz
        guardar_capa(CAPA_CURSO, capa)
        print(f"pieza {a.termino.lower()} -> {voz}")
        return 0
    if voz.lower() == a.termino.lower():
        raise SystemExit("la forma es igual al término: no hace falta una regla")
    patron = a.termino if a.regex else patron_de(a.termino)
    re.compile(patron)
    regla = {"patron": patron, "voz": voz, "esperado": a.esperado or re.escape(normalizar(a.termino))}
    re.compile(regla["esperado"])
    if a.nota:
        regla["nota"] = a.nota
    reglas = [r for r in capa.get("reglas", []) if r["patron"] != patron]
    # lo específico va primero: una regla nueva se coloca antes de la primera que ya atrapa parte del término
    pos = next((i for i, r in enumerate(reglas) if not a.regex and re.search(r["patron"], a.termino)), len(reglas))
    reglas.insert(pos, regla)
    capa["reglas"] = reglas
    guardar_capa(CAPA_CURSO, capa)
    print(f"{patron} -> {voz}\nPara aplicarla a lo ya montado: python herramientas/doblaje.py rehacer")
    return 0


def quitar(termino: str) -> int:
    capa = leer_json(CAPA_CURSO)
    antes = len(capa.get("reglas", [])) + len(capa.get("piezas", {}))
    capa["reglas"] = [r for r in capa.get("reglas", []) if r["patron"] not in (termino, patron_de(termino))]
    capa.setdefault("piezas", {}).pop(termino.lower(), None)
    guardar_capa(CAPA_CURSO, capa)
    n = antes - len(capa["reglas"]) - len(capa["piezas"])
    print(f"{n} reglas del curso quitadas" + ("" if n else " (las de la base se reemplazan agregando una propia)"))
    return 0 if n else 1


def guardar() -> int:
    """Une las reglas del curso a ~/.doblaje/glosario.json. Las del curso ganan si se repiten."""
    curso, mio = leer_json(CAPA_CURSO), leer_json(MIO)
    nuevas = {r["patron"] for r in curso.get("reglas", [])}
    mio["reglas"] = curso.get("reglas", []) + [r for r in mio.get("reglas", []) if r["patron"] not in nuevas]
    mio["piezas"] = {**mio.get("piezas", {}), **curso.get("piezas", {})}
    mio["extensiones"] = {**mio.get("extensiones", {}), **curso.get("extensiones", {})}
    guardar_capa(MIO, mio)
    print(f"{MIO}: {len(mio['reglas'])} reglas y {len(mio['piezas'])} piezas. Se usarán en los próximos cursos.")
    return 0


def buscar(termino: str) -> int:
    r = regla_de(termino)
    print(f"«{termino}» se lee «{para_voz(termino)}»" + (f"  (regla {r[0]})" if r else "  (sin regla propia)"))
    for nombre, ruta in (("curso", CAPA_CURSO), ("personal", CAPA_PERSONAL)):
        for x in leer_json(ruta).get("reglas", []):
            if re.search(x["patron"], termino):
                print(f"  capa {nombre}: {x['patron']} -> {x['voz']} {x.get('nota', '')}")
    if REGISTRO_PRUEBAS.is_file():
        for l in REGISTRO_PRUEBAS.read_text(encoding="utf-8").splitlines():
            if termino.lower() in l.lower():
                print("  prueba:", l)
    return 0


def main() -> int:
    salida_utf8()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="orden", required=True)
    p = sub.add_parser("probar")
    p.add_argument("frase")
    p.add_argument("formas", nargs="+")
    sub.add_parser("lote").add_argument("archivo")
    g = sub.add_parser("agregar")
    g.add_argument("termino")
    g.add_argument("voz")
    g.add_argument("--esperado", help="expresión regular de cómo lo escribe Whisper cuando suena bien")
    g.add_argument("--nota")
    g.add_argument("--regex", action="store_true")
    g.add_argument("--pieza", action="store_true")
    sub.add_parser("quitar").add_argument("termino")
    sub.add_parser("buscar").add_argument("termino")
    sub.add_parser("guardar")
    a = ap.parse_args()
    if a.orden == "probar":
        if "{}" not in a.frase:
            raise SystemExit("la frase debe llevar {} donde va el término")
        return probar([(a.frase, a.formas)])
    if a.orden == "lote":
        return probar(leer_casos(a.archivo))
    return {"agregar": lambda: agregar(a), "quitar": lambda: quitar(a.termino), "buscar": lambda: buscar(a.termino),
            "guardar": guardar}[a.orden]()


if __name__ == "__main__":
    raise SystemExit(main())
