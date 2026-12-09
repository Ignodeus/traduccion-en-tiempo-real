# Traducción en tiempo real (100 % local)

![Plataforma: Windows 10/11](https://img.shields.io/badge/plataforma-Windows%2010%2F11-0078D6)
![Python 3.12–3.14](https://img.shields.io/badge/python-3.12%E2%80%933.14-3776AB)
![Licencia: MIT](https://img.shields.io/badge/licencia-MIT-green)
![Sin conexión](https://img.shields.io/badge/procesamiento-100%25%20local-success)

**[English summary below](#english-summary)**

Aplicación de escritorio para Windows 10/11 que **transcribe y traduce audio en directo** (micrófono y/o el audio que reproduce Windows: Zoom, Teams, Discord, navegador…) **sin enviar nada a Internet**. Pensada para seguir clases y reuniones en otro idioma: usa [Whisper](https://github.com/openai/whisper) (vía [faster-whisper](https://github.com/SYSTRAN/faster-whisper)) para reconocer la voz y [OPUS-MT](https://github.com/Helsinki-NLP/Opus-MT) para traducir, todo en la CPU de tu equipo.

> 🔒 **Procesamiento local: no se envía audio ni texto a Internet.**
> Sin nube, sin APIs externas, sin telemetría, sin cuentas, sin anuncios, sin actualizaciones automáticas.
> La red solo se usa cuando **tú** descargas un modelo, y la app muestra antes qué archivo, desde dónde y cuánto ocupa.

---

## Índice

1. [Qué hace](#qué-hace)
2. [Requisitos](#requisitos)
3. [Instalación (con Internet, una sola vez)](#instalación-con-internet-una-sola-vez)
4. [Uso sin conexión](#uso-sin-conexión)
5. [Idiomas disponibles sin conexión](#idiomas-disponibles-sin-conexión)
6. [Modelos: perfiles, memoria y espacio](#modelos-perfiles-memoria-y-espacio)
7. [Descarga manual y verificación de licencias y hashes](#descarga-manual-y-verificación-de-licencias-y-hashes)
8. [Tabla de licencias](#tabla-de-licencias)
9. [Privacidad y modo sin conexión](#privacidad-y-modo-sin-conexión)
10. [Solución de problemas](#solución-de-problemas)
11. [Limitaciones](#limitaciones)
12. [Estructura del código](#estructura-del-código)
13. [Sobre el proyecto y autoría](#sobre-el-proyecto-y-autoría)
14. [Cómo colaborar](#cómo-colaborar)
15. [Licencia](#licencia)
16. [English summary](#english-summary)

---

## Qué hace

- **Dos fuentes de audio**, a la vez o por separado:
  1. 🎤 **Micrófono** que elijas.
  2. 🔊 **Audio del sistema** mediante captura **WASAPI Loopback** del dispositivo de salida que elijas.
     Loopback capta **lo que Windows reproduce por ese altavoz o auricular**. No es una integración con Zoom, Discord o Teams: si el programa reproduce por otro dispositivo, elige ese dispositivo.
- Estado visible de cada fuente (capturando, en pausa, error, nivel de señal) y botones grandes **Iniciar / Pausar / Detener**.
- **El audio no se graba ni se guarda**: se procesa en memoria y se descarta.
- Dos paneles: **Original** y **Traducción**, con marca de tiempo, fuente (🎤/🔊) e idioma detectado de cada frase.
- Idioma de origen **automático o manual**; idioma de destino a elegir.
- **Detección de voz (VAD)** con Silero: los silencios no se procesan.
- Las frases se cortan en **pausas naturales**. Si alguien habla mucho sin pausa, se corta en el punto más silencioso y el bloque siguiente **repite 1 s de audio** (solapamiento). Cada palabra se asigna a un único bloque según su marca de tiempo: una palabra partida se toma entera del bloque siguiente y no se repite (en la prueba, con cortes forzados cada 5 s, el error fue el mismo que sin cortes: 2–3 %).
- **Texto provisional** (en cursiva gris) mientras se habla; la traducción se hace cuando la frase está completa.
- **Corregir** cualquier frase (doble clic) y **volver a traducirla**.
- **Glosario local** editable (nombres propios, vocabulario técnico): orienta el reconocimiento y fuerza cómo aparecen en la traducción.
- **Exportar** a TXT (original + traducción) y a SRT (original o traducción).
- **Perfiles de modelo** (rápido ↔ calidad) con la RAM y el espacio que necesita cada uno; **recomendación automática** según tu equipo.
- Siempre muestra qué **motor y modelo** están activos y que el proceso es local.

## Requisitos

- Windows 10 u 11 (64 bits). Funciona **solo con CPU**; no necesita tarjeta NVIDIA.
- 8 GB de RAM como mínimo; **16 GB recomendados**.
- **Python 3.12, 3.13 o 3.14** (recomendado 3.13). *Python 3.15 todavía no sirve porque `onnxruntime` no publica versión para él.*
  - Si tienes el «Python install manager» (comando `py`), basta con: `py install 3.13`
  - O descárgalo de <https://www.python.org/downloads/windows/>
- Espacio en disco: ~0,5 GB para la app + lo que ocupen los modelos (ver tabla de modelos). El conversor de traducción ocupa ~1,5 GB más (se puede borrar después).

## Instalación (con Internet, una sola vez)

Descarga el proyecto (botón verde **Code → Download ZIP** en GitHub y descomprímelo) o clónalo con Git:

```powershell
git clone https://github.com/Ignodeus/traduccion-en-tiempo-real.git
cd traduccion-en-tiempo-real
```

Los modelos **no** van incluidos en el repositorio (ocupan varios GB): se descargan desde la propia app y se verifican con hash.

0. **(Recomendado, para usar solo software libre)** Ejecuta `herramientas\compilar_ctranslate2.bat` para compilar ctranslate2 sin Intel MKL (unos 40 min; requisitos en «ctranslate2 sin componentes no libres»). Si ya existe `ruedas\ctranslate2-4.9.2-*.whl`, este paso ya está hecho.
1. **Doble clic en `iniciar.bat`.** La primera vez te pregunta y crea el entorno `.venv` con las bibliotecas de `requirements.txt` (~400 MB desde PyPI). Después abre la aplicación.
2. **Doble clic en `instalar_conversor.bat`** (solo si quieres traducir). Instala en `.venv-conversor` PyTorch (CPU) y Transformers (~1 GB), que se usan *únicamente* para convertir los modelos de traducción al formato rápido CTranslate2. La app no los usa para trabajar.
3. En la app, **desmarca «Modo sin conexión»** (arriba a la derecha) y confirma.
4. Pulsa **«Modelos…»**:
   - Pestaña **Reconocimiento de voz**: selecciona el modelo recomendado (★, normalmente *Whisper small*) y pulsa **«Descargar e instalar…»**. Antes de descargar verás la lista de archivos, la URL de cada uno, su tamaño, la licencia y la revisión fijada. Cada archivo se comprueba con su hash.
   - Pestaña **Traducción**: usa «¿Qué necesito para traducir de … a …?» → **«Seleccionar esos modelos»** → **«Descargar e instalar…»**. Se descargan y se convierten automáticamente en tu equipo (sin red) y se borran los pesos originales para ahorrar espacio.
5. **Vuelve a marcar «Modo sin conexión».** Ya puedes desconectar el Wi-Fi.

### Qué descargar para cada combinación (ejemplos)

| Uso | Descargar |
|---|---|
| Clase en inglés → leer en español | `whisper-small` + `opus-mt-en-es` |
| Clase en español → traducir a inglés | `whisper-small` + `opus-mt-es-en` |
| Clase en euskera → español | `whisper-medium` (o `large-v3-turbo`) + `opus-mt-eu-es` |
| Clase en francés → euskera | `whisper-small` + `opus-mt-fr-en` + `opus-mt-en-eu` (pasa por inglés) |
| Solo transcribir (sin traducir) | solo un modelo Whisper; deja desmarcado «Traducir a:» (es lo predeterminado) |

La tabla completa está en [Idiomas disponibles sin conexión](#idiomas-disponibles-sin-conexión). También puedes consultarlo desde consola:

```powershell
.venv\Scripts\python herramientas\modelos_cli.py ruta fr eu
```

## Uso sin conexión

1. Desconecta el Wi-Fi si quieres (la app no lo necesita).
2. Doble clic en **`iniciar.bat`** (ya no descarga nada; solo inicia).
3. **Fuentes de audio**: marca 🎤 Micrófono y/o 🔊 Audio del sistema y elige los dispositivos.
   Para captar una clase de Zoom/Teams/Discord: marca *Audio del sistema* y elige el **altavoz o auricular por el que oyes la clase**.
4. **Idiomas**: «Idioma que se habla» (Automático o uno fijo) y «Traducir a». La línea de al lado indica si la traducción local está disponible y con qué modelo.
5. **Modelo de voz**: el instalado y recomendado se carga solo al abrir (verás «Cargando…» y luego «✅ Activo: …»).
6. Pulsa **▶ Iniciar**. **⏸ Pausar** deja de procesar audio (sin cerrar los dispositivos). **⏹ Detener** cierra la captura y termina las frases pendientes.
7. **Corregir**: doble clic en una frase → corrige el original → «Volver a traducir» → Guardar.
8. **Glosario**: añade nombres y términos (p. ej. `Krebs`, `profesora Martínez`, `mitocondria → mitochondria`).
9. **Traducción**: está **desactivada por defecto**; la app solo transcribe en el idioma original. Marca «Traducir a:» para activarla. Si el destino coincide con el idioma hablado, verás «No hace falta traducir».
   - **Idiomas por defecto:** solo transcripción → se habla **español**; modo Traducción → se habla **inglés** y se traduce a **español**.
   - Son solo valores iniciales: en los dos modos puedes elegir otros idiomas, y cada modo recuerda el último que elegiste. Al marcar o desmarcar «Traducir a:», el idioma hablado cambia al de ese modo; si estás capturando, comprueba que sigue siendo el de la clase.
10. **Vocabulario técnico por asignatura**: en «📖 Glosario» pulsa **«Añadir vocabulario de asignatura…»**, elige la asignatura y el idioma en que se habla la clase (español o inglés) y pulsa Guardar. Hay 9 vocabularios bilingües incluidos (electricidad y electromagnetismo, electrónica, automatización y control, máquinas y fabricación mecánica, informática, matemáticas, física, química y biología; unos 35–50 términos cada uno, con plurales).
   - **Reconocimiento**: a Whisper se le pasan como contexto los términos del idioma hablado (unos 400 caracteres; primero los escritos a mano). En una clase real de electromagnetismo corrigió «tampos logíticos» → «campos magnéticos» e «imágenes» → «imanes».
   - **Traducción**: primero se traduce normalmente; solo si un término no sale como indica la lista se vuelve a traducir fijándolo, y se ajustan los artículos (el/la, un/una, del/de la, a/an). Así «finales de carrera» → «limit switches» (antes «finals of the race») y «feed rate» → «velocidad de avance».
   - **Añade solo la asignatura de la clase**: en las pruebas, una lista de otro tema hizo que Whisper cambiara «electroimán» por «electromagnetismo», la palabra parecida que sí estaba en la lista. Con detección automática de idioma no se usan los vocabularios.
   - Los términos que escribes a mano se fuerzan siempre en la traducción. Puede quedar algún verbo sin concordar («the limit switches stops»).
11. **Comprobación de entrada**: antes de transcribir, pulsa **🎚 Probar entrada**. Se abren las fuentes marcadas y se muestra el nivel en dBFS **sin transcribir ni grabar**. El recuadro azul resume el dispositivo, la señal, el formato (canales → mono, 16 kHz), el idioma y el modelo. Voz normal: entre −35 y −10 dBFS; «SATURACIÓN» si llega a 0 dBFS.
12. **Exportar**: TXT o SRT, en la carpeta `exportaciones` (o donde elijas). **Nada se guarda automáticamente**: exporta antes de cerrar.

Consejos: elige *Automático* solo si se mezclan idiomas; si sabes el idioma, fíjalo (es más rápido y fiable, sobre todo con frases cortas y con euskera).

## Idiomas disponibles sin conexión

**Reconocimiento de voz** (Whisper, multilingüe): español, inglés, francés, alemán, italiano, portugués y euskera.
La calidad en **euskera es claramente inferior** (Whisper se entrenó con pocos datos en euskera): usa `whisper-medium` o `whisper-large-v3-turbo` y fija el idioma de origen a *Euskera*.

**Traducción** (OPUS-MT): las 42 combinaciones entre los 7 idiomas están disponibles sin conexión, directamente o pasando por inglés (más lento y con algo más de pérdida de calidad). Cada celda indica qué modelos (`opus-mt-…`) hay que instalar:

| Origen \ Destino | Español | Inglés | Francés | Alemán | Euskera | Italiano | Portugués |
|---|---|---|---|---|---|---|---|
| **Español** | — | es-en | es-fr | es-de | es-eu | es-it | itc-itc |
| **Inglés** | en-es | — | en-fr | en-de | en-eu | en-it | en-ROMANCE |
| **Francés** | fr-es | fr-en | — | fr-de | fr-en + en-eu | fr-en + en-it | itc-itc |
| **Alemán** | de-es | de-en | de-fr | — | de-eu | de-it | de-en + en-ROMANCE |
| **Euskera** | eu-es | eu-en | eu-en + en-fr | eu-de | — | eu-en + en-it | eu-en + en-ROMANCE |
| **Italiano** | it-es | it-en | it-fr | it-de | it-en + en-eu | — | itc-itc |
| **Portugués** | itc-itc | ROMANCE-en | itc-itc | ROMANCE-en + en-de | ROMANCE-en + en-eu | itc-itc | — |

Notas:
- `itc-itc` es un modelo multilingüe de lenguas romances (español, francés, italiano, portugués…); `en-ROMANCE` / `ROMANCE-en` igual con el inglés. La app añade automáticamente la etiqueta de idioma de destino que requieren (`>>por<<`, `>>pt<<`…).
- Whisper también podría traducir al inglés, pero no se usa: la traducción la hace siempre OPUS-MT para que el panel «Original» conserve el texto original.
- Con origen *Automático*, si se detecta un idioma para el que no tienes modelo, la frase aparece con «⚠ Sin modelo local». Nunca se recurre a un servicio en línea.

## Modelos: perfiles, memoria y espacio

Todos los modelos se ejecutan en CPU con cuantización int8 (CTranslate2). Los valores de RAM son aproximados (modelo cargado + trabajo) y la velocidad depende mucho de tu procesador.

| Perfil | Modelo | Descarga | RAM aprox. | Velocidad en CPU | Calidad | Cuándo usarlo |
|---|---|---|---|---|---|---|
| Mínimo | `whisper-tiny` | 75 MB | 0,6 GB | ●●●●● | ●○○○○ | Equipos muy limitados o pruebas. Muchos errores. |
| Rápido | `whisper-base` | 141 MB | 0,8 GB | ●●●●○ | ●●○○○ | Portátiles modestos; inglés/español claros. |
| **Equilibrado (recomendado 16 GB)** | `whisper-small` | 464 MB | 1,5 GB | ●●●○○ | ●●●○○ | Uso general en clase. |
| Calidad | `whisper-medium` | 1,4 GB | 3 GB | ●●○○○ | ●●●●○ | CPU de 6–8 núcleos; euskera, acentos. Puede ir con retraso en CPU de 4 núcleos. |
| Alta calidad | `whisper-large-v3-turbo` | 1,5 GB | 3,5 GB | ●●○○○ | ●●●●● | CPU potente (8+ núcleos). Mejor que medium y similar en velocidad. |
| Máxima | `whisper-large-v3` | 2,9 GB | 5,5 GB | ●○○○○ | ●●●●● | No recomendado en tiempo real sin GPU; útil para frases sueltas. |
| Traducción | cada `opus-mt-…` | 215–330 MB al descargar → ~80 MB convertido | ~0,3 GB por modelo cargado | rápido (≈0,1–0,5 s/frase) | buena en pares con inglés/español; algo peor en euskera y pasando por inglés | — |

Recomendación automática: con 16 GB de RAM se recomienda **whisper-small**; con menos de 12 GB, *small* o *base*; con menos de 6 GB, *base*. En **Ajustes** puedes cambiar hilos de CPU, *beam* (1 = rápido, 5 = preciso), pausa que cierra una frase, longitud máxima de bloque, sensibilidad del VAD, texto provisional y tamaño de letra. Si ves «N frases en cola (el modelo no da abasto)», usa un modelo más pequeño, *beam 1* o desactiva el texto provisional.

**Medido en este equipo** (CPU de 16 hilos, 31 GB de RAM; 8 hilos para Whisper; *beam* 1; español fijo; misma grabación de voz clara de 23 s capturada por Loopback):

| Modelo | Palabras erróneas | Velocidad | Retraso típico tras una frase de 5 s | RAM del proceso (en uso / pico) |
|---|---|---|---|---|
| whisper-base | 2 % | ~14× tiempo real | ~0,4 s | ~170 MB / ~320 MB |
| whisper-small | 3 % | ~5× tiempo real | ~1 s | ~340 MB / ~700 MB |
| whisper-medium | 0 % | ~1,7–2,5× tiempo real | ~2–3 s | ~840 MB / ~1,7 GB |

Con voz clara los tres aciertan casi todo; la diferencia aparece con nombres propios, acentos, ruido y voz lejana, donde los modelos mayores son claramente mejores. En este equipo se recomienda **medium** si prima la precisión y **small** si prima la rapidez. `large-v3-turbo` y `large-v3` no se han medido aquí: la app no los recomienda automáticamente.

**GPU**: el equipo tiene una NVIDIA RTX 5060 Laptop (8 GB). faster-whisper solo puede usarla con **cuBLAS/cuDNN de NVIDIA** (`cublas64_12.dll`), que son software propietario y no están instalados, así que la app usa siempre la CPU y lo indica en la barra de estado. La GPU solo aceleraría el cálculo: **no arregla una fuente de audio incorrecta**.

## Descarga manual y verificación de licencias y hashes

El archivo **`modelos/manifiesto.json`** es la lista cerrada de modelos aprobados. Para cada modelo fija:
el repositorio, la **revisión exacta (commit)**, la **licencia declarada**, y para cada archivo el **tamaño y el hash** (SHA-256 para archivos grandes LFS; SHA-1 de git para los pequeños). La app **solo** descarga esos archivos desde `https://huggingface.co/<repo>/resolve/<revisión>/<archivo>` y descarta cualquier archivo cuyo hash no coincida.

### Procedimiento manual (sin usar la descarga de la app)

1. Lista las URL, tamaños y hashes de un modelo:
   ```powershell
   .venv\Scripts\python herramientas\modelos_cli.py urls whisper-small opus-mt-en-es
   ```
2. **Comprueba la licencia** abriendo la ficha del modelo (URL `licencia_fuente` del manifiesto, p. ej. <https://huggingface.co/Systran/faster-whisper-small>) y su `README.md` (también se descarga). Debe decir `license: mit`, `apache-2.0` o `cc-by-4.0` y no tener acceso restringido.
3. Descarga los archivos con tu navegador a una carpeta.
4. Instálalos verificando los hashes:
   ```powershell
   .venv\Scripts\python herramientas\modelos_cli.py instalar-carpeta whisper-small C:\Users\TU_USUARIO\Downloads\small
   ```
   (o en la app: «Modelos…» → selecciona el modelo → «Instalar desde carpeta…»).
5. Para modelos de traducción, conviértelos (sin red):
   ```powershell
   .venv\Scripts\python herramientas\modelos_cli.py convertir opus-mt-en-es
   ```
6. En cualquier momento puedes **volver a verificar** todo lo instalado:
   ```powershell
   .venv\Scripts\python herramientas\modelos_cli.py verificar
   ```
   Para comprobar un hash a mano: `Get-FileHash .\model.bin -Algorithm SHA256` y compáralo con el manifiesto.

Para **regenerar** el manifiesto (mantenedores, con Internet): `python herramientas\generar_manifiesto.py`. Ese script consulta la API pública de Hugging Face, **descarta** cualquier modelo con acceso restringido o con una licencia fuera de la lista aceptada (MIT, Apache-2.0, CC-BY-4.0, BSD-3-Clause, CC0) y fija revisiones y hashes.

## Tabla de licencias

Comprobadas el 2026-12-09 en PyPI (metadatos del paquete), en los repositorios oficiales y en las fichas de Hugging Face. Ninguna tiene cláusulas no comerciales ni de acceso restringido. Todas permiten usar, modificar y ejecutar localmente.

### Modelos y pesos

| Componente | Función | Licencia de los pesos | Fuente de descarga |
|---|---|---|---|
| Whisper tiny/base/small/medium/large-v3 (conversión CTranslate2 de SYSTRAN) | Reconocimiento de voz | **MIT** (ficha HF `license: mit`; OpenAI declara que «el código y los pesos de Whisper» son MIT) | `huggingface.co/Systran/faster-whisper-{tiny,base,small,medium,large-v3}` |
| Whisper large-v3-turbo (conversión CTranslate2) | Reconocimiento de voz | **MIT** (ficha HF; pesos originales de OpenAI, MIT) | `huggingface.co/dropbox-dash/faster-whisper-large-v3-turbo` |
| Silero VAD v6 (ONNX) | Detección de voz | **MIT** (archivo LICENSE del repositorio `snakers4/silero-vad`) | Incluido dentro del paquete `faster-whisper` (`faster_whisper/assets/silero_vad_v6.onnx`) |
| OPUS-MT (27 modelos `Helsinki-NLP/opus-mt-…`) | Traducción | **Apache-2.0** | `huggingface.co/Helsinki-NLP/opus-mt-…` |
| OPUS-MT `Helsinki-NLP/opus-mt-en-de` | Traducción inglés→alemán | **CC-BY-4.0** (exige atribución: «OPUS-MT, Univ. de Helsinki — Tiedemann y Thottingal, 2020») | `huggingface.co/Helsinki-NLP/opus-mt-en-de` |

**Descartado — Argos Translate (modelos `.argosmodel`)**: el *código* es MIT/CC0, pero **ni el índice de paquetes ni los repositorios declaran la licencia de los pesos** de los modelos. Al no poder comprobarla, no se integra (tampoco su paquete Python, que además depende de `minisbd`, AGPL-3.0, y de PyTorch/Stanza en tiempo de ejecución).
También se descartaron NLLB y SeamlessM4T (licencia no comercial).

### Bibliotecas de la aplicación (`.venv`)

| Biblioteca | Versión | Función | Licencia |
|---|---|---|---|
| faster-whisper | 1.2.1 | Motor de reconocimiento de voz | MIT |
| ctranslate2 | 4.9.2 (compilado localmente) | Inferencia rápida en CPU (Whisper y OPUS-MT) | MIT. Se usa una rueda **compilada sin Intel MKL, sin libiomp5 y sin CUDA/cuDNN**, con oneDNN 3.1.1 (Apache-2.0). Ver «ctranslate2 sin componentes no libres» abajo |
| onnxruntime | 1.32.0 | Ejecuta Silero VAD | MIT |
| sentencepiece | 0.2.3 | Tokenización de OPUS-MT | Apache-2.0 |
| tokenizers | 0.23.3 | Tokenización de Whisper | Apache-2.0 |
| SoundCard | 0.4.6 | Captura de micrófono y WASAPI Loopback | BSD-3-Clause |
| cffi / pycparser | 2.1.1 / 3.12 | Acceso a WASAPI desde SoundCard | MIT-0 / BSD-3-Clause |
| numpy | 2.5.5 | Procesado de audio | BSD-3-Clause (+0BSD, MIT, Zlib, CC0 en partes) |
| PySide6-Essentials / shiboken6 | 6.12.1 | Interfaz gráfica (Qt) | **LGPL-3.0** (o GPL-2.0/3.0) |
| av (PyAV) | 19.0.2 | Dependencia obligatoria de faster-whisper (decodificar archivos; la app no la usa para capturar) | BSD-3-Clause; incluye FFmpeg 9.0.2 compilado como **LGPL-3.0+** (según sus metadatos) y bibliotecas de códecs como x264/x265 (**GPL-2.0+**) |
| huggingface_hub, hf-xet, httpx2, httpcore2, anyio, h11, idna, truststore, fsspec, filelock | — | Dependencias de faster-whisper para descargar modelos. **La app no las usa**: carga modelos desde carpetas locales y bloquea la red | Apache-2.0 / BSD-3-Clause / MIT |
| tqdm | 4.70.1 | Dependencia (barras de progreso) | MPL-2.0 y MIT |
| PyYAML, flatbuffers, protobuf, packaging, click, colorama, typing_extensions | — | Dependencias | MIT / Apache-2.0 / BSD-3-Clause / Apache-2.0 o BSD-2 / BSD-3 / BSD-3 / PSF-2.0 |

### Conversor (`.venv-conversor`, solo durante la instalación de modelos de traducción)

| Biblioteca | Función | Licencia |
|---|---|---|
| torch 2.15 (CPU) | Cargar los pesos originales de OPUS-MT | Código BSD-3-Clause; **⚠ el binario de Windows enlaza Intel MKL y libiomp5 (no libres)**. Es el único componente no libre que queda, y solo durante la conversión: no se usa al transcribir ni al traducir. Puedes borrar `.venv-conversor` después de convertir |
| transformers 5.27 | Leer el formato Marian/Transformers | Apache-2.0 |
| safetensors, regex, sympy, networkx, jinja2, pydantic, rich, typer… | Dependencias | Apache-2.0 / BSD / MIT / ISC |

### Otros

| Componente | Función | Licencia |
|---|---|---|
| Python 3.13 | Intérprete | PSF-2.0 |
| Esta aplicación | — | MIT (ver `LICENSE`) |
| Vocabularios por asignatura (`app/vocabularios/*.json`) | Términos técnicos español ↔ inglés | MIT: escritos para esta aplicación, no copiados de diccionarios de terceros |

### ctranslate2 sin componentes no libres

La rueda oficial de `ctranslate2` para Windows en PyPI **lleva Intel MKL enlazado** y trae `libiomp5md.dll` (Intel) y `cudnn64_9.dll` (NVIDIA), que no son software libre. Se comprobó el 2026-12-09 inspeccionando `ctranslate2.dll`; una versión anterior de este README lo describía por error como solo MIT.

Por eso la app usa una rueda compilada desde el código fuente con `herramientas\compilar_ctranslate2.bat`:
- CTranslate2 v4.9.2 (commit `270f605b`, MIT) y oneDNN v3.1.1 (commit `64f6bcbc`, Apache-2.0, el mismo que usa la rueda oficial).
- `-DWITH_MKL=OFF -DWITH_DNNL=ON -DWITH_CUDA=OFF -DWITH_CUDNN=OFF -DOPENMP_RUNTIME=COMP`.
- Resultado: `ruedas\ctranslate2-4.9.2-cp313-cp313-win_amd64.whl` (sha256 `add42b2f…bcef60`). `iniciar.bat` e `instalar_conversor.bat` la instalan automáticamente si existe.
- Comprobado: ninguna coincidencia de MKL, libiomp5, cuDNN ni cuBLAS en las DLL. Solo depende de `KERNEL32` y de las bibliotecas de ejecución de Visual C++ (`vcruntime140`, `msvcp140`, `vcomp140`), que son bibliotecas del sistema; PySide6 y Python ya las incluyen.
- Mismo resultado y misma velocidad que la rueda oficial en este equipo (AMD Ryzen AI 7 350): whisper-base 40× y whisper-small 14× tiempo real, traducción 47 ms/frase, texto idéntico. En procesadores AMD la rueda oficial ya calculaba con oneDNN y no con MKL; en procesadores Intel la versión sin MKL podría ser algo más lenta (no medido).
- Sin CUDA: no hay aceleración por GPU, que de todas formas requería bibliotecas propietarias de NVIDIA.
- Para compilar hace falta Visual Studio con «Desarrollo para el escritorio con C++» y el SDK de Windows (herramientas de Microsoft que no son libres; solo se usan para compilar, no se incluyen en la app), Git, e Internet durante la compilación (unos 40 min). La carpeta `compilacion\` se puede borrar después.
- Para volver a la rueda oficial: `.venv\Scripts\python -m pip install --force-reinstall --no-deps ctranslate2==4.9.2`.

**Licencias fuera de la lista inicial (MIT/BSD/Apache/CC0) y por qué se aceptan:**
- **LGPL-3.0 (Qt/PySide6, FFmpeg dentro de PyAV)** y **GPL-2.0+ (x264/x265 dentro de PyAV)**: son licencias de software libre que permiten usar, modificar y ejecutar localmente sin restricciones. Solo imponen condiciones al *redistribuir* binarios (aquí no se redistribuyen: pip los instala desde PyPI en tu equipo). PyAV es obligatoria para `faster-whisper`; la alternativa sería no usar faster-whisper.
- **MPL-2.0 (tqdm)**: licencia libre de copyleft débil por archivo.
- **CC-BY-4.0 (opus-mt-en-de)**: licencia libre que solo exige atribución (incluida arriba y en el `README.md` del modelo, que se descarga con él). Si prefieres evitarla, no instales `opus-mt-en-de`: inglés→alemán quedará sin traducción directa.

## Privacidad y modo sin conexión

- **Modo sin conexión** (activado por defecto): la app bloquea a nivel de *socket* cualquier conexión que no sea a la propia máquina (127.0.0.1). Aunque una biblioteca intentara conectarse, fallaría. Además se fijan `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1` y `HF_HUB_DISABLE_TELEMETRY=1`.
- En modo sin conexión **no se descarga nada** ni se comprueban actualizaciones (la app no tiene ninguna función de actualización).
- Al iniciar **no se descarga nada**: solo se carga el modelo ya instalado desde el disco.
- Para descargar modelos hay que desmarcar el modo sin conexión y **confirmar cada descarga** tras ver archivos, URL y tamaños.
- No se graba audio. La configuración (`datos/configuracion.json`) y el glosario (`datos/glosario.json`) se guardan solo en la carpeta del proyecto. Las transcripciones solo se guardan si las exportas.

## Solución de problemas

| Mensaje / síntoma | Qué hacer |
|---|---|
| «Windows ha denegado el acceso al micrófono» o «El micrófono entrega silencio absoluto» | Configuración → Privacidad y seguridad → Micrófono → activa «Acceso al micrófono» y «Permitir que las aplicaciones de escritorio accedan al micrófono». Comprueba que no esté silenciado. |
| «No se encuentra el dispositivo seleccionado» / «El dispositivo se ha desconectado» | Conecta el dispositivo, pulsa **Actualizar dispositivos**, elígelo y pulsa Iniciar. |
| Loopback no capta nada | Elige el dispositivo de salida por el que **realmente** suena la clase (auriculares Bluetooth, USB, HDMI…). Si el volumen del programa está a 0 o silenciado, no hay nada que captar. |
| El texto sale muy mal con el micrófono | Si la clase llega por Zoom/Teams/Discord/navegador, **usa Audio del sistema (Loopback)**, no el micrófono: el micrófono integrado del portátil cancela el sonido de su propio altavoz y capta ruido y voces de la sala (en la prueba de este equipo: 100 % de error por micrófono frente a 0–3 % por Loopback con el mismo audio). Fija el idioma hablado (no «Automático») y usa small o medium. |
| Aparece texto en otro idioma (parece una traducción) | El idioma estaba en «Automático» y Whisper creyó oír otro idioma, así que escribió en ese idioma. Elige el idioma hablado (p. ej. Español): entonces no se detecta nada. |
| No aparece mi micrófono externo | La app muestra lo que Windows ve. Comprueba en Configuración › Sistema › Sonido › Entrada que aparece y está habilitado, y pulsa «Actualizar dispositivos». |
| «No hay ningún modelo de voz instalado» | Abre **Modelos…** y descarga uno (con Internet), o instálalo manualmente. |
| «⚠ Sin modelo local xx→yy» | Falta el modelo de traducción de ese par; mira la tabla de idiomas. |
| «No hay memoria suficiente para cargar este modelo» | Cierra programas o elige un modelo más pequeño (la app avisa antes de cargar si la RAM libre no alcanza). |
| El texto llega con mucho retraso | Modelo más pequeño, *beam* 1, desactivar el texto provisional, o fijar el idioma de origen. |
| `iniciar.bat` dice que no encuentra Python | `py install 3.13` (o instala Python 3.13 desde python.org). |
| Falta el conversor | Ejecuta `instalar_conversor.bat` una vez con Internet. |

## Limitaciones

- **Las traducciones y transcripciones no son perfectas.** Revisa siempre lo importante.
- Whisper puede **inventar frases** con ruido o música (p. ej. «Gracias por ver»); la app filtra las más típicas, pero no todas.
- Euskera: reconocimiento notablemente peor que el resto, sobre todo con modelos pequeños.
- Frases muy cortas con idioma *Automático*: la detección es poco fiable; la app reutiliza el último idioma detectado de esa fuente. Fíjalo si puedes.
- Traducción pasando por inglés: el doble de tiempo y algo más de pérdida de matices.
- OPUS-MT traduce frase a frase sin contexto de la clase; el glosario ayuda con términos concretos.
- Las marcas de tiempo de cada frase dentro de un bloque se reparten de forma proporcional a su longitud (precisión de ±1 s aprox.).
- El retraso típico es la pausa de fin de frase (0,7 s) + el tiempo de proceso del modelo.
- Con las dos fuentes activas se usa un único modelo para ambas: si hablan a la vez, una espera a la otra.

## Estructura del código

```
iniciar.bat                 Crea el entorno la primera vez e inicia la app
instalar_conversor.bat      Instala el conversor de modelos de traducción (opcional, una vez)
requirements.txt            Dependencias fijadas de la app
requirements-conversor.txt  Dependencias del conversor
app/
  __main__.py               Punto de entrada (python -m app)
  red.py                    Bloqueo de red / modo sin conexión
  audio.py                  Captura WASAPI (micrófono y loopback) con SoundCard
  vad.py                    Detección de voz Silero (onnxruntime) en tiempo real
  reconocedor.py            Segmentador por pausas + motor Whisper (faster-whisper)
  traductor.py              Traducción OPUS-MT con CTranslate2 (+ ruta vía inglés)
  glosario.py               Glosario local
  transcripcion.py          Segmentos, división en frases, anti-repetición
  exportar.py               TXT y SRT
  modelos.py                Manifiesto, descarga verificada, conversión
  sistema.py                RAM, núcleos y recomendación de modelo
  configuracion.py          Ajustes persistentes
  ui/                       Interfaz Qt (ventana principal y diálogos)
herramientas/
  modelos_cli.py            Gestión manual de modelos (listar, urls, verificar…)
  convertir_opus_mt.py      Conversión a CTranslate2 (se ejecuta en .venv-conversor)
  generar_manifiesto.py     Regenera modelos/manifiesto.json (mantenedores)
modelos/manifiesto.json     Lista cerrada de modelos aprobados (licencia, revisión, hashes)
tests/                      Pruebas automáticas:  .venv\Scripts\python -m unittest
```

Carpetas que se crean en tu equipo y **no** se publican en el repositorio: `.venv/`, `.venv-conversor/`, `modelos/asr/`, `modelos/traduccion/`, `datos/` (tus ajustes y tu glosario), `exportaciones/`, `ruedas/` y `compilacion/`.

## Sobre el proyecto y autoría

Proyecto personal de **[Ignodeus](https://github.com/Ignodeus)**, creado para poder seguir clases en otros idiomas sin depender de servicios en la nube.

- **Idea, requisitos, diseño, decisiones (privacidad, licencias, modelos) y pruebas en uso real**: Ignodeus.
- **Código y documentación**: escritos con la ayuda de un asistente de IA, revisados y probados por el autor.
- Las cifras de rendimiento de este README se midieron en el equipo de desarrollo (Windows, CPU AMD de 16 hilos); en otros equipos pueden variar.

## Cómo colaborar

Las contribuciones son bienvenidas:

1. Abre un [*issue*](https://github.com/Ignodeus/traduccion-en-tiempo-real/issues) para avisar de un error o proponer una mejora. Si es un error, indica versión de Windows, modelo usado, fuente de audio y el mensaje que aparece.
2. Para cambiar código: haz un *fork*, crea una rama (`git checkout -b mi-mejora`), haz tus cambios y abre un *pull request* explicando qué cambia y por qué.
3. Antes de enviarlo, ejecuta las pruebas: `.venv\Scripts\python -m unittest`.
4. Mantén los principios del proyecto: **nada sale a Internet durante el uso**, y cualquier modelo o biblioteca nueva debe tener una **licencia libre verificable** (ver [Tabla de licencias](#tabla-de-licencias)).
5. No incluyas modelos, audio, transcripciones ni datos personales en los *commits*.

Ideas abiertas: más idiomas y vocabularios por asignatura, soporte para Linux/macOS, empaquetado como ejecutable.

## Licencia

El código de esta aplicación se publica bajo la licencia **MIT** (ver [`LICENSE`](LICENSE)). Los modelos y las bibliotecas de terceros conservan sus propias licencias, detalladas en la [Tabla de licencias](#tabla-de-licencias).

---

## English summary

**Real-time translation (100 % local)** is a Windows 10/11 desktop app that **transcribes and translates live audio** — from a microphone and/or whatever Windows is playing (Zoom, Teams, Discord, browser…) via WASAPI loopback — **without sending anything to the Internet**. The user interface is in Spanish.

**Features**
- Speech recognition with Whisper (faster-whisper / CTranslate2, int8 on CPU) and Silero VAD; translation with OPUS-MT.
- Spanish, English, French, German, Italian, Portuguese and Basque; all 42 translation pairs work offline (directly or via English).
- Original and translation panels with timestamps, provisional text, sentence correction and re-translation.
- Editable local glossary and bundled bilingual subject vocabularies (electricity, electronics, maths, physics, chemistry, biology…).
- Export to TXT and SRT. Audio is never recorded or stored.
- Offline mode (on by default) blocks every non-local socket connection. Models are only downloaded when you ask, from a closed manifest with pinned revisions, licences and hashes.

**Quick start**
1. Install Python 3.13 (`py install 3.13`).
2. Clone the repository and double-click `iniciar.bat` (creates `.venv` and installs `requirements.txt`).
3. Optional, for translation: run `instalar_conversor.bat` once.
4. In the app, turn off *Modo sin conexión*, open **Modelos…** and download a Whisper model (and OPUS-MT models if you want to translate). Turn offline mode back on.
5. Run the tests with `.venv\Scripts\python -m unittest`.

**Authorship**: personal project by [Ignodeus](https://github.com/Ignodeus) (idea, requirements, design decisions and real-world testing); code and documentation written with the help of an AI assistant and reviewed and tested by the author.

**Contributing**: issues and pull requests are welcome — please keep the app fully offline and use only verifiable free-licensed models and libraries.

**License**: MIT for this application's code. Third-party models and libraries keep their own licences (see the licence tables above).
