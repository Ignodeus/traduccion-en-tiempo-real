"""Vocabularios técnicos por asignatura (español ↔ inglés), incluidos con la aplicación (licencia MIT).

Cada archivo JSON de esta carpeta tiene: id, nombre y una lista de términos {es, en, es_plural?, en_plural?,
solo_es?}. Al añadir un vocabulario al glosario se elige el idioma en que se habla la clase:
  * se habla español → los términos españoles orientan a Whisper y se traducen al inglés como indica la lista;
  * se habla inglés  → los términos ingleses orientan a Whisper y se traducen al español.
«solo_es» marca términos cuyo equivalente inglés es una palabra demasiado corriente (p. ej. «key»):
solo se usan cuando se habla español.
"""
from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from ..glosario import Entrada

CARPETA = Path(__file__).resolve().parent
IDIOMAS_VOCABULARIO = ("es", "en")


@dataclass
class Vocabulario:
    id: str
    nombre: str
    terminos: list[dict]


def listar() -> list[Vocabulario]:
    out = []
    for f in sorted(CARPETA.glob("*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            out.append(Vocabulario(d["id"], d["nombre"], list(d["terminos"])))
        except (OSError, ValueError, KeyError):
            continue
    return sorted(out, key=lambda v: unicodedata.normalize("NFD", v.nombre).encode("ascii", "ignore").lower())


def entradas(v: Vocabulario, idioma: str) -> list[Entrada]:
    """Entradas de glosario para una clase hablada en `idioma` («es» o «en»)."""
    if idioma not in IDIOMAS_VOCABULARIO:
        raise ValueError("Los vocabularios están en español e inglés.")
    otro = "en" if idioma == "es" else "es"
    out: list[Entrada] = []
    vistos: set[str] = set()
    for t in v.terminos:
        if idioma == "en" and t.get("solo_es"):
            continue
        pares = [(t[idioma], t[otro])]
        if t.get(f"{idioma}_plural") and t.get(f"{otro}_plural"):
            pares.append((t[f"{idioma}_plural"], t[f"{otro}_plural"]))
        for termino, traduccion in pares:
            if termino.lower() in vistos:
                continue
            vistos.add(termino.lower())
            out.append(Entrada(termino, traduccion, idioma_destino=otro, idioma=idioma, vocabulario=v.id))
    return out
