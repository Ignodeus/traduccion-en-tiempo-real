"""Exportación a TXT y SRT."""
from __future__ import annotations

from pathlib import Path

from .idiomas import nombre
from .transcripcion import Segmento

FUENTES = {"mic": "Micrófono", "sistema": "Audio del sistema"}


def hms(t: float) -> str:
    t = max(0.0, t)
    h, r = divmod(int(t), 3600)
    m, s = divmod(r, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def srt_tiempo(t: float) -> str:
    t = max(0.0, t)
    ms = int(round(t * 1000))
    h, r = divmod(ms, 3_600_000)
    m, r = divmod(r, 60_000)
    s, ms = divmod(r, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def a_txt(segmentos: list[Segmento], incluir_traduccion: bool = True) -> str:
    lineas = []
    for s in segmentos:
        cab = f"[{hms(s.inicio)} - {hms(s.fin)}] ({FUENTES.get(s.fuente, s.fuente)}, {nombre(s.idioma)})"
        lineas.append(cab)
        lineas.append(s.original)
        if incluir_traduccion and s.traduccion and s.estado_traduccion == "ok":
            lineas.append("  → " + s.traduccion)
        lineas.append("")
    return "\n".join(lineas)


def a_srt(segmentos: list[Segmento], campo: str = "original") -> str:
    bloques = []
    n = 0
    for s in segmentos:
        texto = s.original if campo == "original" else s.traduccion
        if not texto.strip():
            continue
        n += 1
        fin = s.fin if s.fin > s.inicio else s.inicio + 1.0
        bloques.append(f"{n}\n{srt_tiempo(s.inicio)} --> {srt_tiempo(fin)}\n{texto.strip()}\n")
    return "\n".join(bloques)


def guardar(texto: str, ruta: str | Path) -> None:
    # utf-8-sig para que el Bloc de notas y reproductores de Windows detecten bien los acentos
    Path(ruta).write_text(texto, encoding="utf-8-sig")
