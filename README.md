# Real-Time Translation — 100% Local

![Platform: Windows 10/11](https://img.shields.io/badge/platform-Windows%2010%2F11-0078D6)
![Python 3.12–3.14](https://img.shields.io/badge/python-3.12%E2%80%933.14-3776AB)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Offline](https://img.shields.io/badge/processing-100%25%20local-success)

**English | [Español](README.es.md)**

An open-source Windows desktop application for live speech transcription and translation from your microphone or system audio, designed for classes, meetings and everyday multilingual communication. No cloud services, external APIs, accounts, advertising or telemetry are required during use.

> Audio and text are processed locally. Internet access is needed for initial setup and explicitly approved model downloads only. The current application interface is in Spanish.

## Features

- Capture microphone and system audio independently or simultaneously using WASAPI loopback. Works with audio played by Zoom, Teams, Discord and browsers, without direct integration.
- Speech recognition with [Whisper](https://github.com/openai/whisper) via [faster-whisper](https://github.com/SYSTRAN/faster-whisper), translation with [OPUS-MT](https://github.com/Helsinki-NLP/Opus-MT), and Silero voice activity detection.
- Transcription-only mode by default; optional translation.
- Automatic or manual source language selection, timestamps, provisional text, sentence editing and retranslation.
- Editable local glossary and nine bilingual technical subject vocabularies.
- TXT and SRT export. Audio is processed in memory and never recorded by the application.
- CPU inference with INT8 quantization, selectable model profiles and hardware-based recommendations.
- Offline mode enabled by default; pinned model revisions and hash verification.

## Requirements

- Windows 10 or 11 (64-bit).
- Python 3.12–3.14 (3.13 recommended).
- At least 8 GB RAM; 16 GB recommended.
- Approximately 0.5 GB for the application, plus model storage and around 1.5 GB for the optional translation converter.
- No NVIDIA GPU required. The current application runs on CPU.

## Installation

Initial setup requires an Internet connection. Install Python 3.13 using the Python install manager (`py install 3.13`) or from [python.org](https://www.python.org/downloads/windows/).

Clone or download the repository:

```powershell
git clone https://github.com/Ignodeus/traduccion-en-tiempo-real.git
cd traduccion-en-tiempo-real
```

1. **Recommended for a free-software inference build:** run `herramientas\compilar_ctranslate2.bat` to build CTranslate2 without Intel MKL or NVIDIA CUDA/cuDNN. This requires Git, Visual Studio's Desktop development with C++ workload and the Windows SDK. Skip if the custom wheel already exists in `ruedas/`.
2. Run `iniciar.bat`. On first launch, approve the creation of the Python virtual environment and dependency installation.
3. For translation, run `instalar_conversor.bat` once. The converter installs CPU PyTorch and Transformers separately in `.venv-conversor`.
4. In the application, disable **Modo sin conexión** (Offline mode), confirm, and open **Modelos…** (Models).
5. In **Reconocimiento de voz** (Speech recognition), select a Whisper model and click **Descargar e instalar…** (Download and install). Review the files, URLs, sizes and licenses before approving.
6. For translation, select the required source and target languages under **Traducción** (Translation), choose the suggested models and download them. Conversion takes place locally.
7. Re-enable offline mode. You can now disconnect from the Internet.

Models are not bundled with the repository.

## Using the application

| Spanish UI label | English meaning |
|---|---|
| Micrófono | Microphone |
| Audio del sistema | System audio |
| Idioma que se habla | Spoken language |
| Traducir a | Translate to |
| Iniciar / Pausar / Detener | Start / Pause / Stop |
| Glosario | Glossary |
| Probar entrada | Test input |
| Volver a traducir | Retranslate |
| Exportar | Export |

Select the audio sources and devices. For an online class or meeting, choose system audio and the actual speaker or headset playing the meeting. Set the spoken language manually when known, and enable translation only if needed. Start capture, edit sentences by double-clicking them, and export your transcript before closing. Nothing is exported automatically.

The input test displays signal levels without transcription or recording. Subject vocabularies can improve recognition of technical terms; select only the relevant subject. Automatic language detection does not use these subject vocabularies.

## Supported languages

Speech recognition supports Spanish, English, French, German, Basque, Italian and Portuguese. All 42 ordered translation pairs are supported offline, directly or through English, provided the required models have been installed.

| Source / Target | Spanish | English | French | German | Basque | Italian | Portuguese |
|---|---|---|---|---|---|---|---|
| Spanish | — | es-en | es-fr | es-de | es-eu | es-it | itc-itc |
| English | en-es | — | en-fr | en-de | en-eu | en-it | en-ROMANCE |
| French | fr-es | fr-en | — | fr-de | fr-en + en-eu | fr-en + en-it | itc-itc |
| German | de-es | de-en | de-fr | — | de-eu | de-it | de-en + en-ROMANCE |
| Basque | eu-es | eu-en | eu-en + en-fr | eu-de | — | eu-en + en-it | eu-en + en-ROMANCE |
| Italian | it-es | it-en | it-fr | it-de | it-en + en-eu | — | itc-itc |
| Portuguese | itc-itc | ROMANCE-en | itc-itc | ROMANCE-en + en-de | ROMANCE-en + en-eu | itc-itc | — |

Translation model names use the prefix `opus-mt-`. For transcription only, install a Whisper model; for English-to-Spanish translation, add `opus-mt-en-es`. Basque recognition is less accurate; medium or large-v3-turbo models and a fixed source language are recommended.

## Model profiles

Approximate values from the existing project documentation; actual speed and memory usage depend on hardware.

| Model | Download | Approx. RAM | Recommended use |
|---|---:|---:|---|
| whisper-tiny | 75 MB | 0.6 GB | Very limited hardware; low accuracy |
| whisper-base | 141 MB | 0.8 GB | Lightweight transcription |
| whisper-small | 464 MB | 1.5 GB | Balanced general use |
| whisper-medium | 1.4 GB | 3 GB | Accents, Basque and higher accuracy |
| whisper-large-v3-turbo | 1.5 GB | 3.5 GB | Powerful CPUs |
| whisper-large-v3 | 2.9 GB | 5.5 GB | Maximum quality; not recommended for CPU real-time use |
| OPUS-MT (each model) | 215–330 MB | 0.3 GB | Translation; around 80 MB after conversion |

If processing falls behind, choose a smaller model, reduce beam size to 1, disable provisional text or fix the source language.

## Manual model management

The approved manifest at [modelos/manifiesto.json](modelos/manifiesto.json) specifies model repositories, revisions, licenses, file sizes and hashes. The application rejects files whose hashes do not match.

```powershell
.venv\Scripts\python herramientas\modelos_cli.py ruta fr eu
.venv\Scripts\python herramientas\modelos_cli.py urls whisper-small opus-mt-en-es
.venv\Scripts\python herramientas\modelos_cli.py instalar-carpeta whisper-small C:\Users\YOUR_USER\Downloads\small
.venv\Scripts\python herramientas\modelos_cli.py convertir opus-mt-en-es
.venv\Scripts\python herramientas\modelos_cli.py verificar
```

Check the license on each model card before installing. Maintainers can regenerate the approved manifest with `python herramientas\generar_manifiesto.py`.

## Privacy and licensing

Offline mode blocks non-local socket connections at the application level and configures Hugging Face and Transformers for offline use. The application has no automatic updater. Settings and glossaries are stored locally under `datos/`; transcripts are saved only when explicitly exported.

The application code is MIT-licensed. Third-party libraries and weights retain their own licenses:

| Component | License |
|---|---|
| Whisper / faster-whisper | MIT |
| Silero VAD | MIT |
| CTranslate2 | MIT |
| OPUS-MT models | Apache-2.0, except en-de (CC-BY-4.0) |
| PySide6 / Qt | LGPL-3.0 or applicable GPL options |
| SoundCard | BSD-3-Clause |
| ONNX Runtime | MIT |
| SentencePiece | Apache-2.0 |

OPUS-MT English-to-German attribution: University of Helsinki, Tiedemann and Thottingal (2020).

**Important:** local processing is not the same as a fully free dependency stack. The official Windows CTranslate2 wheel includes proprietary runtime components; the project provides a custom CPU build to avoid them. The optional Windows PyTorch converter also includes non-free Intel components and can be removed after conversion. Windows and the Microsoft build tools are proprietary. See the [complete dependency and model license inventory](README.es.md#tabla-de-licencias) for versions, build flags, additional transitive dependencies and verification notes.

## Troubleshooting

| Problem | Suggested action |
|---|---|
| Microphone denied or silent | Check Windows microphone privacy permissions and mute settings. |
| System audio is silent | Select the actual playback device and check application volume. |
| Poor transcription during online meetings | Use system audio instead of the laptop microphone; set the spoken language manually. |
| Text appears in an unexpected language | Disable automatic source language detection and select the correct language. |
| No local speech or translation model | Install the required model through Modelos… or manually. |
| Insufficient RAM or excessive delay | Use a smaller model, beam size 1 or disable provisional text. |
| Python not found | Install Python 3.13. |
| Converter missing | Run `instalar_conversor.bat`. |

## Limitations

Transcription and translation are not perfect. Whisper can hallucinate text during noise or music; automatic language detection is unreliable for very short phrases. Basque recognition is weaker than other supported languages. Translation through English adds latency and can lose nuance. OPUS-MT translates individual sentences without broader lesson context. Both audio sources share one speech model, so overlapping speech can cause delays. Current UI labels and source filenames remain in Spanish.

## Project structure

```text
iniciar.bat                 Application launcher
instalar_conversor.bat      Optional translation model converter setup
requirements.txt            Application dependencies
requirements-conversor.txt  Converter dependencies
app/                        Audio, recognition, translation, glossary and Qt UI
herramientas/               Model management and build tools
modelos/manifiesto.json     Approved model manifest
tests/                      Automated tests
```

Run the tests from the project directory:

```powershell
.venv\Scripts\python -m unittest
```

## Contributing

Issues and pull requests are welcome. Please include your Windows version, model, audio source and error details in bug reports. Preserve offline operation and use dependencies with verifiable free licenses. Do not commit model weights, recordings, transcripts or personal data.

Potential improvements include additional languages, subject vocabularies, Linux/macOS support and executable packaging.

## Author

A personal open-source project by [Ignodeus](https://github.com/Ignodeus), originally created to follow classes in other languages without cloud services. Idea, requirements, design decisions and real-world testing by the author; code and documentation developed with AI assistance and reviewed by the author.

For the original detailed benchmarks, full dependency inventory and build instructions, see the [Spanish documentation](README.es.md).

## License

[MIT](LICENSE) for the application code; third-party components retain their respective licenses.
