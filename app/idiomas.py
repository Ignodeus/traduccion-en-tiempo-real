"""Idiomas soportados por la interfaz."""
from __future__ import annotations

IDIOMAS = {
    "es": "Español",
    "en": "Inglés",
    "fr": "Francés",
    "de": "Alemán",
    "eu": "Euskera",
    "it": "Italiano",
    "pt": "Portugués",
}

AUTO = "auto"


def nombre(codigo: str | None) -> str:
    if not codigo:
        return "?"
    if codigo == AUTO:
        return "Automático"
    return IDIOMAS.get(codigo, codigo)
