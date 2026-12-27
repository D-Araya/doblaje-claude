# Doblaje al español: guía para el agente

Este repositorio es una herramienta que usas tú. Si la persona te dio el enlace o abrió esta carpeta, quiere doblar videos.

1. Si solo tienes el enlace, clónalo en una carpeta estable, fuera del curso: `git clone https://github.com/D-Araya/doblaje-claude.git`.
2. En adelante, `MOTOR` es la carpeta `motor/` de esta copia. No necesitas instalar el complemento para empezar.
3. Lee y sigue la habilidad que corresponda:
   - Doblar o continuar: `skills/doblar/SKILL.md`
   - Corregir algo ya doblado: `skills/revisar/SKILL.md`
   - Pronunciación y glosario: `skills/pronunciacion/SKILL.md`
4. Si no te dieron la carpeta del curso o el enlace del video, pídelo. Es lo único imprescindible.

Reglas: no instales programas sin permiso, no elimines originales sin autorización expresa y no subas a este repositorio videos, transcripciones ni nada de un curso.

## Si vas a modificar la herramienta

- Los cursos usan una copia del motor en `<curso>/herramientas`. Se renueva con `python motor/preparar.py "CURSO" --actualizar`.
- `motor/glosario_base.json` lleva solo términos de uso general, probados.
- Pruebas: `python -m unittest discover -s tests`.
