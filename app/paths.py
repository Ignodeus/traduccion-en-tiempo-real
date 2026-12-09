"""Rutas de la aplicación. Todo se guarda dentro de la carpeta del proyecto."""
from __future__ import annotations

from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
MODELOS = RAIZ / "modelos"
MANIFIESTO = MODELOS / "manifiesto.json"
MODELOS_ASR = MODELOS / "asr"
MODELOS_MT = MODELOS / "traduccion"
DATOS = RAIZ / "datos"
CONFIG = DATOS / "configuracion.json"
GLOSARIO = DATOS / "glosario.json"
EXPORTACIONES = RAIZ / "exportaciones"
VENV_CONVERSOR_PY = RAIZ / ".venv-conversor" / "Scripts" / "python.exe"
SCRIPT_CONVERSOR = RAIZ / "herramientas" / "convertir_opus_mt.py"


def asegurar_carpetas() -> None:
    for p in (MODELOS_ASR, MODELOS_MT, DATOS):
        p.mkdir(parents=True, exist_ok=True)
