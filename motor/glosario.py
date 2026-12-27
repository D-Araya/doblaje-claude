"""Glosario de pronunciación: cambia SOLO el texto que lee la voz.

Los .md, .srt y .json conservan siempre la escritura correcta («Claude», «Docker»).

    para_voz("Conectamos Claude con Supabase")  ->  "Conectamos Clod con Súpabeis"

Capas, de mayor a menor prioridad:
  1. apuntes/glosario.json      reglas de este curso (se editan con `doblaje.py pronunciacion agregar`)
  2. apuntes/glosario_personal.json   copia de tu glosario personal, tomada al preparar el curso
  3. herramientas/glosario_base.json  reglas que trae la herramienta

Dentro de cada capa el orden importa: lo específico va antes que lo general.
Cada regla: patrón (expresión regular), voz (cómo se lee) y esperado (cómo debe reconocerlo Whisper).
"""
from __future__ import annotations

import re
from pathlib import Path

from comun import APUNTES, leer_json

BASE = Path(__file__).with_name("glosario_base.json")
CAPA_PERSONAL = APUNTES / "glosario_personal.json"
CAPA_CURSO = APUNTES / "glosario.json"

EXTENSIONES: dict[str, str] = {}
PIEZAS: dict[str, str] = {}          # palabras dentro de identificadores: generate_password
REGLAS: list[tuple[str, str, str]] = []
_vistos: set[str] = set()
for _ruta in (CAPA_CURSO, CAPA_PERSONAL, BASE):
    _capa = leer_json(_ruta)
    for _k, _v in _capa.get("extensiones", {}).items():
        EXTENSIONES.setdefault(_k, _v)
    for _k, _v in _capa.get("piezas", {}).items():
        PIEZAS.setdefault(_k, _v)
    for _r in _capa.get("reglas", []):
        if _r["patron"] not in _vistos:
            _vistos.add(_r["patron"])
            REGLAS.append((_r["patron"], _r["voz"], _r.get("esperado") or _r["patron"]))

_ARCHIVO = re.compile(r"\b([\w-]+)\.(" + "|".join(map(re.escape, EXTENSIONES)) + r")\b")
_IDENT = re.compile(r"(?<![\w/])[A-Za-z]+(?:_[A-Za-z0-9]+)+\b")
_BORDES = re.compile(r"(?<!\w)_+(?=[A-Za-z])|(?<=[A-Za-z])_+(?!\w)")  # _load_csv: el guion inicial no se lee
_GUION_BAJO = re.compile(r"(?<=\w)_(?=\w)")
_COMPILADAS = [(re.compile(p), voz) for p, voz, _ in REGLAS]

# Formas fonéticas que nunca deben aparecer en .md, .srt ni .json (las revisa auditar.py).
FONETICAS = sorted({voz.strip() for _, voz, _ in REGLAS} | {f"punto {v}" for v in EXTENSIONES.values()}
                   | set(PIEZAS.values()))


def _piezas(nombre: str) -> str:
    return " ".join(PIEZAS.get(p.lower(), p) for p in nombre.split("_"))


def para_voz(texto: str) -> str:
    """Devuelve el texto tal como debe leerlo la voz."""
    hechos: list[str] = []

    def guardar(voz: str) -> str:  # lo ya resuelto se aparta para que otra regla no lo vuelva a tocar
        hechos.append(voz)
        return f"\x00{len(hechos) - 1}\x00"

    def archivo(m: re.Match) -> str:
        propia = next((voz for patron, voz in _COMPILADAS if patron.fullmatch(m[0])), None)
        if propia:
            return guardar(propia)
        nombre = _piezas(m[1])
        if nombre == m[1]:  # docker-compose.yml: también valen las reglas del glosario
            for patron, voz in _COMPILADAS:
                nombre = patron.sub(lambda _, v=voz: v, nombre) if patron.search(m[1]) else nombre
        return guardar(f"{nombre} punto {EXTENSIONES[m[2]]}")

    texto = _ARCHIVO.sub(archivo, texto)
    for patron, voz in _COMPILADAS:
        texto = patron.sub(lambda m, v=voz: guardar(v), texto)
    texto = _BORDES.sub("", texto)
    texto = _IDENT.sub(lambda m: _piezas(m[0]), texto)
    texto = _GUION_BAJO.sub(" ", texto)
    return re.sub(r"\x00(\d+)\x00", lambda m: hechos[int(m[1])], texto)


def regla_de(termino: str) -> tuple[str, str, str] | None:
    """La regla que se aplica a un término escrito tal cual, si hay alguna."""
    return next(((p, v, e) for p, v, e in REGLAS if re.search(p, termino)), None)
