---
name: pronunciacion
description: Crea y mejora el glosario de pronunciación de un doblaje, probando formas de leer un término técnico en inglés con la voz española y midiendo cuál se entiende. Usar cuando una palabra suene mal, cuando pidan un glosario o cuando empiece un tema con términos nuevos.
---

# Glosario de pronunciación

La voz española lee «Docker» o `main.py` como si fueran palabras españolas. El glosario cambia **solo lo que lee la voz**: los subtítulos y la traducción conservan la escritura correcta.

Trabaja en la carpeta del curso. `MOTOR` es `${CLAUDE_PLUGIN_ROOT}/motor`. Si esa ruta no aparece resuelta (trabajas con una copia del repositorio), es la carpeta `motor/` que está dos niveles sobre este archivo.

## Método

1. **Encontrar.** `python herramientas/doblaje.py revisar` llena la sección 2 de `apuntes/REVISION.md` y deja casos en `apuntes/logs/lote_sugerido.txt`.
2. **Proponer** dos o tres formas escritas como las leería un hispanohablante:
   - Sonido aproximado con tilde en la sílaba fuerte: Docker → `dóker`; pipeline → `páiplain`.
   - Siglas: `API` suele leerse bien; si no, letra a letra: `ese cu ele`.
   - Si se come el final, separa: `dó ker`.
   - Archivos y funciones se arman por piezas: `get_order` usa las piezas `get` y `order`.
3. **Probar** dentro de una frase real, nunca la palabra sola:
   `python herramientas/doblaje.py pronunciacion probar "Usamos {} para desplegar." Docker dóker "dó ker"`
   Muchos a la vez: copia `lote_sugerido.txt` a `lote1.txt`, complétalo y usa `pronunciacion lote apuntes/logs/lote1.txt`.
4. **Elegir.** Incluye siempre la forma original en la prueba. Agrega una regla solo si gana a la original. Si empatan, no agregues nada.
5. **Agregar.** `pronunciacion agregar Docker dóker --nota "lote1"`. Para una pieza de identificador: `agregar --pieza order órder`.
6. **Aplicar.** `rehacer --lista` y después `rehacer`: solo se rehacen las lecciones que usan el término.
7. **Conservar.** `pronunciacion guardar` copia las reglas a tu glosario personal, que usarán los cursos siguientes.

## Cuidado

- Whisper reconoce, no opina: puede entender una forma fea o fallar en una buena. Si una persona dice que suena mal, suena mal.
- Un término corto o ambiguo (`with`, `Path`) puede ser también una palabra normal: usa `--regex` con contexto.
- Lo específico va antes que lo general: «Claude Code» antes que «Claude».
- No edites `herramientas/glosario_base.json`: se reemplaza al actualizar. Las reglas del curso van en `apuntes/glosario.json`.
