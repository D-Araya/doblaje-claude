---
name: revisar
description: Revisa y mejora un doblaje ya hecho. Aplica las correcciones de quien lo escuchó, encuentra frases ausentes o mal pronunciadas y rehace solo lo necesario. Usar cuando digan que algo suena mal, que falta una frase, «revisa cómo quedó» o «aplica mis correcciones».
---

# Revisar un doblaje terminado

Trabaja en la carpeta del curso (la que tiene `doblaje.json`). Todas las órdenes: `python herramientas/doblaje.py <orden>`.

`MOTOR` es `${CLAUDE_PLUGIN_ROOT}/motor`. Si esa ruta no aparece resuelta (trabajas con una copia del repositorio), es la carpeta `motor/` que está dos niveles sobre este archivo. Aquí solo hace falta para renovar unas herramientas antiguas: `python "MOTOR/preparar.py" "CURSO" --actualizar`.

## 1. Reunir qué corregir

1. Lee `apuntes/correcciones.md` y lo que la persona haya dicho en la conversación. **Lo que oyó una persona pesa más que lo que diga Whisper.**
2. Ejecuta `huecos` (voz original sin transcribir) y luego `revisar`; lee `apuntes/REVISION.md`.
3. Ubica cada caso: `donde S02_L05 3:10`, o `donde --texto "LangGraph"`.

## 2. Decidir la causa

| Qué pasa | Dónde se corrige |
|---|---|
| Término mal pronunciado | Glosario: habilidad `pronunciacion` |
| Traducción errónea o poco natural | `fijar S02_L05 '8=Texto nuevo'` |
| Frase muy rápida, atrasada o cortada | Acortarla con `fijar` |
| Falta una frase y el original la tiene | `transcribir --only S02_L05 --force`; luego `ver S02_L05` y ajustar `S02_L05_es.txt`, porque los `id` pueden cambiar |
| La voz no conviene en una lección | `"voces": {"S02_L05": "es-MX-DaliaNeural"}` en `doblaje.json` |
| Mismo término traducido de varias formas | Decidir una, anotarla en `apuntes/CRITERIOS_TRADUCCION.md` y corregir todas |

No todo aviso es un error. Un término «no reconocido» puede sonar bien y un hueco puede ser música.

## 3. Rehacer y comprobar

1. `rehacer --lista` muestra qué lecciones cambiaron; `rehacer` las monta de nuevo. Guarda la versión anterior hasta comprobar la nueva.
2. `verificar leccion <claves>` y lee los reportes de las frases corregidas.
3. `auditar`. Debe terminar con código 0.
4. Marca cada fila de `apuntes/correcciones.md` como hecha, o explica por qué no.
5. `pronunciacion guardar` para que el próximo curso ya empiece con lo aprendido.

Cuenta qué cambiaste, en qué lección y minuto conviene volver a escuchar, y qué quedó pendiente.
