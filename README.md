# Doblaje al español con Claude Code

Convierte un curso en video, una carpeta de grabaciones o un video de YouTube en su versión **doblada al español**. Claude Code traduce y coordina; todo lo pesado se hace en tu computador. **No necesita claves de API ni servicios de pago aparte de tu plan de Claude Code.**

Por cada video obtienes:

- Un **MP4 con la imagen original intacta**, voz en español como audio predeterminado, el audio original como segunda pista y subtítulos en español.
- La transcripción original y la traducción, en texto con minutos.
- El audio en español en MP3.
- Un reporte de lo que realmente se oye en el doblaje.

> ¿Usas Antigravity? Este mismo motor está en [doblaje-antigravity](https://github.com/D-Araya/doblaje-antigravity).

## Índice

1. [Empezar con el enlace](#1-empezar-con-el-enlace)
2. [Requisitos](#2-requisitos)
3. [Instalación](#3-instalación)
4. [Doblar un curso, paso a paso](#4-doblar-un-curso-paso-a-paso)
5. [Dejarlo trabajando solo](#5-dejarlo-trabajando-solo)
6. [Qué queda en tu carpeta](#6-qué-queda-en-tu-carpeta)
7. [Revisión posterior: mejorar el doblaje](#7-revisión-posterior-mejorar-el-doblaje)
8. [Pronunciación y glosario](#8-pronunciación-y-glosario)
9. [Cómo funciona y dónde se gastan los tokens](#9-cómo-funciona-y-dónde-se-gastan-los-tokens)
10. [Configuración](#10-configuración)
11. [Originales y espacio en disco](#11-originales-y-espacio-en-disco)
12. [Todas las órdenes](#12-todas-las-órdenes)
13. [Problemas frecuentes](#13-problemas-frecuentes)
14. [Límites, privacidad y derechos](#14-límites-privacidad-y-derechos)

## 1. Empezar con el enlace

Abre Claude Code y pega esto, con la ruta de tu curso:

```text
Usa https://github.com/D-Araya/doblaje-claude para doblar al español el curso que está en "RUTA/DE/MI/CURSO".
Clona el repositorio, lee su CLAUDE.md y síguelo.
```

También sirve con un video:

```text
Usa https://github.com/D-Araya/doblaje-claude para doblar al español este video: ENLACE_DE_YOUTUBE
Clona el repositorio, lee su CLAUDE.md y síguelo.
```

El agente descarga la herramienta, comprueba tu equipo, muestra las lecciones que encontró y empieza. Si falta un programa, te lo dirá antes de instalar nada.

## 2. Requisitos

| Necesitas | Para qué | Windows | macOS | Linux |
|---|---|---|---|---|
| Claude Code, con una cuenta que lo incluya | Traducir y coordinar | [instalación](https://code.claude.com/docs/en/setup) | igual | igual |
| Python 3.10 o superior | Ejecutar el motor | `winget install Python.Python.3.12` | `brew install python` | paquete `python3` |
| ffmpeg | Audio y video | `winget install Gyan.FFmpeg` | `brew install ffmpeg` | paquete `ffmpeg` |
| uv | Preparar faster-whisper, edge-tts y yt-dlp sin instalarlos en el sistema | `winget install astral-sh.uv` | `brew install uv` | [guía de uv](https://docs.astral.sh/uv/) |
| Git | Descargar este repositorio | `winget install Git.Git` | `brew install git` | paquete `git` |

Además:

- **Internet**, para generar la voz y descargar los modelos de Whisper la primera vez.
- **Disco:** unos 2 GB para los modelos y, para cada curso, algo más de lo que ocupa el curso original. El agente se detiene si quedan menos de 5 GB.
- **No hace falta tarjeta gráfica.** Con una NVIDIA la transcripción puede ir más rápido: mira [Configuración](#10-configuración).

En macOS y Linux escribe `python3` donde aquí dice `python`. Después de instalar programas, abre una terminal nueva.

## 3. Instalación

Puedes saltarte este paso y usar solo [el enlace](#1-empezar-con-el-enlace). Instalarlo como complemento de Claude Code lo deja disponible en todas tus carpetas.

En una terminal:

```bash
claude plugin marketplace add D-Araya/doblaje-claude
claude plugin install doblaje@doblaje-claude
```

O dentro de Claude Code:

```text
/plugin marketplace add D-Araya/doblaje-claude
/plugin install doblaje@doblaje-claude
```

Abre una sesión nueva y tendrás:

| Comando | Para qué |
|---|---|
| `/doblaje:doblar` | Doblar un curso, una carpeta o un enlace, o continuar uno a medias |
| `/doblaje:revisar` | Aplicar tus correcciones y mejorar un doblaje terminado |
| `/doblaje:pronunciacion` | Probar términos y ampliar el glosario |

También se activan al pedirlo con palabras normales. Ejemplo: `/doblaje:doblar "D:/Cursos/Mi curso"`.

**Actualizar:** `claude plugin marketplace update doblaje-claude` y luego `claude plugin update doblaje@doblaje-claude`.
**Quitar:** `claude plugin uninstall doblaje@doblaje-claude`. Tus cursos no se tocan.

**Para usar los comandos a mano** (`python motor/…`), descarga una copia:

```bash
git clone https://github.com/D-Araya/doblaje-claude.git
cd doblaje-claude
```

## 4. Doblar un curso, paso a paso

Lo normal es pedírselo al agente con `/doblaje:doblar`. Esto es lo que ocurre, por si quieres hacerlo a mano o entenderlo.

**1. Ver qué lecciones detecta.** No escribe nada.

```bash
python motor/preparar.py "RUTA/DE/MI/CURSO" --ver
```

A cada video se le da una clave `SXX_LYY` (sección y lección), en orden natural: la 10 va después de la 9. Entiende carpetas y archivos como `1 - Introducción/3. Título.mp4`, `2.3 Título.mp4` o nombres sin número. Los originales no se renombran.

**2. Preparar.** Copia las herramientas al curso y registra la huella (SHA-256) de cada original.

```bash
python motor/preparar.py "RUTA/DE/MI/CURSO"
```

Opciones: `--idioma pt` si el original no está en inglés, `--voz es-MX-DaliaNeural` para otra voz.

¿Es un video de YouTube? Descárgalo antes. Los de más de 20 minutos se dividen por capítulos, cortando entre frases; al final se pueden volver a unir.

```bash
python motor/youtube.py "ENLACE" "CARPETA_NUEVA"
python motor/preparar.py "CARPETA_NUEVA"
```

**3. Comprobar el equipo.** Desde aquí, todo se ejecuta **dentro de la carpeta del curso**.

```bash
python herramientas/doblaje.py comprobar
```

**4. Encender los servicios.** Transcriben, montan y verifican en segundo plano.

```bash
python herramientas/doblaje.py servicios iniciar
```

**5. Traducir.** Es el trabajo del agente. `siguiente` le muestra cada frase con su largo máximo y él escribe `apuntes/traducciones/S01_L01_es.txt`:

```text
[0] Hola a todos y bienvenidos al curso.
[1] Hoy instalaremos Docker y ejecutaremos el primer contenedor.
```

Al guardarse el archivo, esa lección se dobla y se verifica sola.

**6. Piloto.** El agente termina primero unas pocas lecciones completas y corrige la pronunciación antes de seguir. **Es el mejor momento para que escuches una**: una corrección ahí mejora todo el curso.

**7. Cerrar cada sección y auditar.**

```bash
python herramientas/doblaje.py cerrar S01
python herramientas/doblaje.py auditar
```

El curso está terminado cuando la última línea dice `AUDITORIA: 40/40 OK, originales intactos o liberados con copia verificada` (con tu número de lecciones).

**8. Unir (opcional).** Si era un solo video dividido:

```bash
python herramientas/doblaje.py unir
```

## 5. Dejarlo trabajando solo

Para un curso largo, abre una terminal en la carpeta ya preparada:

```bash
python herramientas/lanzar.py                 # muestra qué hará, no inicia nada
python herramientas/lanzar.py --ejecutar
```

Abre Claude Code con un `/goal`: Claude sigue trabajando hasta que la auditoría completa da OK.

| Opción | Efecto |
|---|---|
| `--modelo sonnet` | Elige el modelo. Conviene comparar antes una lección con cada uno |
| *(sin opción)* | Permisos `auto`: trabaja sin preguntar y un clasificador revisa cada acción |
| `--sin-permisos` | Nada se revisa (`--dangerously-skip-permissions`). Solo si aceptas ese riesgo |

Antes de irte:

1. Responde si aparece la pregunta de confianza en la carpeta.
2. Espera a ver que empezó a trabajar.
3. Evita que el equipo se suspenda y déjalo enchufado.

Si alcanzas el límite de uso de tu plan, el trabajo queda guardado: vuelve a ejecutar la misma orden cuando se renueve. Para ver el avance, abre `apuntes/PROGRESO.md` o ejecuta `python herramientas/doblaje.py estado` en otra terminal.

## 6. Qué queda en tu carpeta

```text
MI CURSO/
├── (tus videos originales, sin cambios)
├── doblaje.json              configuración
├── PLAN_DOBLAJE.md           instrucciones que sigue el agente
├── herramientas/             copia del motor
└── apuntes/
    ├── videos_es/            ← LOS VIDEOS DOBLADOS
    │   └── S01_L01 - Título original.mp4
    ├── audios_es/            voz en español, MP3
    ├── transcripciones/      texto original con minutos
    ├── traducciones/         traducción (.txt, .md y subtítulos .srt)
    ├── verificacion/         lo que se oyó en cada doblaje
    ├── glosario.json         pronunciaciones de este curso
    ├── correcciones.md       ← AQUÍ ANOTAS LO QUE OIGAS MAL
    ├── REVISION.md           lo que conviene escuchar o corregir
    ├── CRITERIOS_TRADUCCION.md   vocabulario acordado
    ├── PROGRESO.md           avance por sección
    ├── dudas.md              pasajes dudosos
    └── INFORME_FINAL.md      resumen al terminar
```

Para cambiar entre español y audio original usa el menú de pistas del reproductor. En VLC: *Audio → Pista de audio*.

## 7. Revisión posterior: mejorar el doblaje

Un doblaje automático queda bien a la primera en la mayoría de las frases, no en todas. Esta es la parte que marca la diferencia, y se puede repetir cuando quieras, incluso meses después.

### El ciclo

```text
escuchar o medir → encontrar la causa → corregir → rehacer solo eso → comprobar → guardar lo aprendido
```

### Paso 1. Reunir los problemas

**Lo que oyes tú.** Escucha primero los cinco momentos sugeridos en `apuntes/INFORME_FINAL.md` o `apuntes/REVISION.md`. Anota en `apuntes/correcciones.md`, sin preocuparte por ser exacto:

| Lección | Minuto | Qué se oye o qué está mal | Cómo debería ser | Estado |
|---|---|---|---|---|
| S02_L05 | 3:10 | dice «doquer» | dóker | |
| S03_L01 | 0:45 | «correr el código» suena raro | ejecutar el código | |

Después pide:

```text
/doblaje:revisar aplica mis correcciones
```

**Lo que mide la herramienta.** Whisper vuelve a escuchar el doblaje y lo compara con lo que debía decir:

```bash
python herramientas/doblaje.py huecos      # voz del original que nunca se transcribió
python herramientas/doblaje.py revisar     # crea apuntes/REVISION.md
```

`REVISION.md` reúne frases ausentes o cortadas, términos que no se reconocen, frases demasiado rápidas, posibles omisiones y qué escuchar primero.

### Paso 2. Ubicar la frase

```bash
python herramientas/doblaje.py donde S02_L05 3:10
python herramientas/doblaje.py donde --texto "LangGraph"
```

Muestra el original, la traducción, lo que lee la voz y lo que se oyó.

### Paso 3. Corregir según la causa

| Qué pasa | Cómo se corrige |
|---|---|
| Un término se pronuncia mal | Con el glosario: [sección 8](#8-pronunciación-y-glosario) |
| La traducción es incorrecta o poco natural | `python herramientas/doblaje.py fijar S02_L05 "8=Texto nuevo"` |
| La frase va muy rápida, atrasada o cortada | Se acorta, también con `fijar` |
| Falta una frase que sí está en el original | `python herramientas/doblaje.py transcribir --only S02_L05 --force`; después el agente ajusta la traducción |
| Quieres otra voz en una lección | `"voces": {"S02_L05": "es-MX-DaliaNeural"}` en `doblaje.json` |
| Un término se tradujo de varias formas | Se decide una, se anota en `CRITERIOS_TRADUCCION.md` y se corrigen todas |

El número `8` es el identificador de la frase, que muestra `donde`.

### Paso 4. Rehacer solo lo que cambió

```bash
python herramientas/doblaje.py rehacer --lista     # qué lecciones cambiaron
python herramientas/doblaje.py rehacer             # las vuelve a montar
```

Detecta por sí solo a qué lecciones afecta una traducción, una regla del glosario o una voz nueva. La versión anterior se conserva hasta comprobar la nueva; si algo falla, se restaura.

### Paso 5. Comprobar

```bash
python herramientas/doblaje.py verificar leccion S02_L05
python herramientas/doblaje.py auditar
```

### Paso 6. Guardar lo aprendido

```bash
python herramientas/doblaje.py pronunciacion guardar
```

El próximo curso empezará con esas pronunciaciones.

> **Tu oído manda.** Whisper mide si algo se *entiende*, no si suena *bien*. Un término marcado puede sonar perfecto y uno aprobado puede sonar extraño.

## 8. Pronunciación y glosario

La voz es española: lee `Docker` o `main.py` como si fueran palabras nuestras. El glosario le dice cómo leerlas, **sin tocar los subtítulos ni la traducción**:

| En el texto y los subtítulos | Lo que lee la voz |
|---|---|
| Docker | dóker |
| pipeline | páiplain |
| `main.py` | méin punto pi uai |

### Tres capas

| Prioridad | Archivo | Qué contiene |
|---|---|---|
| 1 | `apuntes/glosario.json` | Reglas de este curso |
| 2 | `~/.doblaje/glosario.json` | Tu glosario personal, se acumula entre cursos |
| 3 | `herramientas/glosario_base.json` | 242 reglas y 150 piezas incluidas, sobre todo de programación e inteligencia artificial |

Al preparar un curso se copia tu glosario personal como `apuntes/glosario_personal.json`, para que ese curso no cambie si más adelante modificas el tuyo.

### Crear una regla

**1. Prueba varias formas** en una frase real. `{}` marca el lugar del término:

```bash
python herramientas/doblaje.py pronunciacion probar "Usamos {} para desplegar." Docker dóker "dó ker"
```

La herramienta genera el audio de cada forma, lo transcribe y muestra qué se entendió.

**2. Agrega la que gane**, solo si supera a la forma original:

```bash
python herramientas/doblaje.py pronunciacion agregar Docker dóker --nota "suena mejor que la original"
```

**3. Aplícala:** `python herramientas/doblaje.py rehacer`

### Probar muchos términos a la vez

`revisar` deja preparado `apuntes/logs/lote_sugerido.txt`. Cópialo como `lote1.txt` y completa las formas, una línea por término:

```text
Usamos {} para desplegar.|Docker|dóker|dó ker
El {} procesa los datos.|pipeline|páiplain|paip lain
```

```bash
python herramientas/doblaje.py pronunciacion lote apuntes/logs/lote1.txt
```

### Consejos para escribir formas

- Escribe el sonido como lo leería alguien que habla español, con tilde en la sílaba fuerte.
- Si la voz se come una parte, sepárala con un espacio: `dó ker`.
- Para siglas que lee mal, escribe las letras: `ese cu ele`.
- Los nombres de archivos y funciones se arman por piezas. Para `get_order`: `pronunciacion agregar --pieza order órder`.
- Si la palabra también existe en otro contexto, usa un patrón propio con `--regex`.

### Administrar el glosario

```bash
python herramientas/doblaje.py pronunciacion buscar Docker
python herramientas/doblaje.py pronunciacion quitar Docker
python herramientas/doblaje.py pronunciacion guardar
```

Para compartir tu glosario o llevarlo a otro computador, copia `~/.doblaje/glosario.json`.

## 9. Cómo funciona y dónde se gastan los tokens

```mermaid
flowchart LR
    A[Video original] --> B[Transcripción<br/>Whisper medium, local]
    B --> C[Traducción<br/>Claude Code]
    C --> D[Glosario de<br/>pronunciación]
    D --> E[Voz en español<br/>edge-tts]
    E --> F[Montaje<br/>ffmpeg, local]
    F --> G[Verificación<br/>Whisper small, local]
    G --> H[Auditoría]
    G -. correcciones .-> C
    G -. términos .-> D
```

| Paso | Herramienta | Dónde corre | ¿Gasta tokens? |
|---|---|---|---|
| Transcribir | faster-whisper `medium` | Tu computador | No |
| **Traducir** | **Claude Code** | **Tu plan** | **Sí, el gasto principal** |
| Pronunciar | Glosario | Tu computador | No |
| Generar la voz | edge-tts | Servicio de Microsoft, gratis | No |
| Montar el video | ffmpeg | Tu computador | No |
| Verificar | faster-whisper `small` | Tu computador | No |
| Coordinar, corregir y revisar | Claude Code | Tu plan | Sí, menor |

El gasto depende de **cuánto se habla**, no del tamaño ni de la resolución del video.

**Ajuste al tiempo.** Cada frase empieza junto a la original. Si no cabe, se acelera hasta 1.25 veces como máximo; si aun así no cabe, se rechaza y el agente la acorta.

**Qué comprueba la auditoría.** Que cada lección tenga todos sus archivos, que la duración coincida, que estén las pistas y subtítulos, que no falten frases, que el video corresponda a la última traducción y glosario, y que los originales sigan intactos o tengan copia comprobada.

## 10. Configuración

En `doblaje.json`, dentro del curso:

| Opción | Valor inicial | Para qué |
|---|---|---|
| `idioma_origen` | `en` | Idioma del original, en dos letras |
| `voz` | `es-MX-JorgeNeural` | Voz del doblaje |
| `voces` | `{}` | Voz distinta para lecciones concretas |
| `ritmo` | `+0%` | Velocidad general de la voz, por ejemplo `+5%` |
| `modelo_transcripcion` | `medium` | `small` es más rápido y menos preciso; `large-v3`, al revés |
| `modelo_verificacion` | `small` | Modelo que escucha el resultado |
| `dispositivo` | `cpu` | `cuda` con una tarjeta NVIDIA y sus bibliotecas CUDA |
| `precision` | `int8` | `float16` suele convenir con `cuda` |
| `hilos` | `8` | Hilos de CPU: bájalo si el computador queda lento |
| `lote` | `4` | Fragmentos a la vez: bájalo si falta memoria |
| `max_tempo` | `1.25` | Aceleración máxima de una frase |
| `max_atraso` | `2.0` | Atraso máximo de una frase, en segundos |
| `nombres_originales` | `true` | Los videos salen como `S01_L01 - Título original.mp4`; con `false`, `S01_L01_es.mp4` |
| `junto_al_original` | `false` | Con `true`, cada video doblado queda en la carpeta de su original, como `Título original_es.mp4` (`preparar.py --junto-al-original`) |
| `borrar_originales` | `false` | Autoriza a eliminar originales ya doblados |

Para ver las voces disponibles: `uvx edge-tts --list-voices` (las españolas empiezan con `es-`). Después de cambiar la voz, ejecuta `rehacer`.

## 11. Originales y espacio en disco

**Por defecto no se elimina nada.** Si te falta espacio y tienes un respaldo, puedes autorizarlo al preparar:

```bash
python motor/preparar.py "RUTA/DE/MI/CURSO" --borrar-originales
```

Con esa opción, al cerrar cada sección se elimina un original solo si es exactamente el registrado, si la lección pasó la auditoría completa y si el MP4 doblado contiene la misma imagen y el mismo audio original, comparados por huella digital.

Después **todavía puedes corregir el doblaje**: la imagen y el audio original siguen dentro del MP4. Por eso, no borres `apuntes/videos_es/`.

## 12. Todas las órdenes

Desde la carpeta del curso, `python herramientas/doblaje.py ORDEN`:

| Orden | Qué hace |
|---|---|
| `comprobar` | Revisa programas, espacio y conexión de voz |
| `servicios iniciar` / `estado` / `detener` | Controla el trabajo en segundo plano |
| `siguiente` | Muestra lo que falta traducir y los avisos |
| `ver S01_L01` | Muestra una lección para traducir |
| `traducir` | Valida una traducción y crea los subtítulos |
| `fijar S01_L01 "8=Texto"` | Cambia frases sueltas |
| `doblar S01_L01` | Genera la voz y monta el video |
| `verificar leccion S01_L01` | Escucha el doblaje y lo compara |
| `huecos` | Busca voz original sin transcribir |
| `desfases` | Busca tramos donde la traducción quedó corrida respecto del original |
| `revisar` | Crea el informe de revisión |
| `donde S01_L01 3:10` | Ubica una frase por minuto o por texto |
| `pronunciacion …` | Prueba términos y administra el glosario |
| `rehacer` | Vuelve a montar lo que cambió |
| `cerrar S01` | Audita una sección |
| `auditar` | Auditoría completa, solo lectura |
| `estado` | Actualiza `PROGRESO.md` |
| `unir` | Une las lecciones en un video con capítulos |
| `transcribir`, `liberar`, `trabajador` | Pasos internos, por si hacen falta sueltos |

Desde este repositorio:

| Orden | Qué hace |
|---|---|
| `python motor/preparar.py "CURSO"` | Prepara un curso |
| `python motor/preparar.py "CURSO" --actualizar` | Renueva las herramientas de un curso y conserva tu trabajo |
| `python motor/youtube.py "ENLACE" "CARPETA"` | Descarga y divide un video |
| `python -m unittest discover -s tests` | Ejecuta las pruebas |

## 13. Problemas frecuentes

| Problema | Solución |
|---|---|
| Se cerró la terminal o se reinició el equipo | Pide «continúa el doblaje de esta carpeta». Lo terminado no se repite |
| `faltan` faster-whisper, edge-tts o yt-dlp | Instala uv y abre una terminal nueva |
| No encuentra ffmpeg recién instalado | Abre una terminal nueva |
| La primera transcripción tarda en empezar | Está descargando el modelo, solo la primera vez |
| `NO CABE` | La frase es larga: el agente la acorta con `fijar` |
| Falla la voz | edge-tts necesita internet. Espera y ejecuta `servicios iniciar` |
| El computador queda lento | Baja `hilos` y `lote` en `doblaje.json` |
| Dos cursos a la vez | Se puede: se turnan para usar Whisper |
| YouTube no deja descargar | Vuelve a intentarlo. Los videos privados o restringidos no sirven |
| Detecta mal el orden de las lecciones | Numera carpetas y archivos, y repite `--ver` |
| Un término sigue sonando mal | Prueba más formas ([sección 8](#8-pronunciación-y-glosario)) |
| No aparecen los comandos `/doblaje:…` | Abre una sesión nueva y mira `claude plugin list` |

## 14. Límites, privacidad y derechos

- **Una voz por lección.** No clona la voz original, no distingue a varias personas y no sincroniza los labios.
- El doblaje reemplaza todo el audio de esa pista: la música y los efectos quedan solo en la pista original.
- El texto que aparece en pantalla no se traduce.
- **Qué sale de tu computador:** el texto transcrito va al modelo de Claude Code para traducirlo y el texto en español va a Microsoft para generar la voz. Los videos no se suben. No lo uses con material confidencial si eso no es aceptable.
- edge-tts es un proyecto no oficial que usa el servicio de voz de Microsoft Edge: puede cambiar o dejar de funcionar.
- **Derechos:** dobla solo contenido que puedas usar y no publiques el resultado sin permiso de quien lo creó.
- Se ha probado en Windows 11. El código está pensado también para macOS y Linux, pero ahí no se ha probado.

Hecho con [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [edge-tts](https://github.com/rany2/edge-tts), [ffmpeg](https://ffmpeg.org/), [yt-dlp](https://github.com/yt-dlp/yt-dlp) y [uv](https://docs.astral.sh/uv/).
