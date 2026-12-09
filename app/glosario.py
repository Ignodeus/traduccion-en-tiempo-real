"""Glosario local editable (datos/glosario.json).

Cada entrada tiene:
  * termino: cómo aparece en el idioma original (nombre propio, término técnico...).
  * traduccion: cómo debe aparecer en la traducción (vacío = mantener el término tal cual).
  * idioma_destino: opcional; si se indica, solo se aplica a ese idioma de destino.
  * idioma: opcional; idioma en que está escrito el término (solo se usa cuando se habla ese idioma).
  * vocabulario: id del vocabulario por asignatura del que procede (vacío = añadido a mano).

Usos:
  1. Los términos se pasan a Whisper como contexto («hotwords»/prompt) para mejorar el reconocimiento.
  2. En la traducción se protegen con marcadores y se sustituyen por la traducción indicada.
"""
from __future__ import annotations

import json
import re
import threading
from dataclasses import asdict, dataclass

from . import paths


@dataclass
class Entrada:
    termino: str
    traduccion: str = ""
    idioma_destino: str = ""
    idioma: str = ""
    vocabulario: str = ""


CAMPOS = ("termino", "traduccion", "idioma_destino", "idioma", "vocabulario")


class Glosario:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.entradas: list[Entrada] = []

    # ------------------------------------------------------------------ persistencia
    def cargar(self) -> None:
        try:
            datos = json.loads(paths.GLOSARIO.read_text(encoding="utf-8"))
            entradas = [Entrada(**{k: str(v) for k, v in d.items() if k in CAMPOS})
                        for d in datos if d.get("termino")]
        except (OSError, ValueError, TypeError):
            entradas = []
        with self._lock:
            self.entradas = entradas

    def guardar(self) -> None:
        paths.DATOS.mkdir(parents=True, exist_ok=True)
        with self._lock:
            datos = [asdict(e) for e in self.entradas if e.termino.strip()]
        tmp = paths.GLOSARIO.with_suffix(".tmp")
        tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(paths.GLOSARIO)

    def reemplazar(self, entradas: list[Entrada]) -> None:
        with self._lock:
            self.entradas = [e for e in entradas if e.termino.strip()]

    # ------------------------------------------------------------------ usos
    def terminos(self, idioma: str | None = None) -> list[str]:
        """Términos para el idioma hablado: primero los añadidos a mano, después los de vocabularios.

        Con idioma None (detección automática) solo se usan los términos sin idioma, para no inclinar
        la detección hacia el idioma de un vocabulario."""
        with self._lock:
            es = [e for e in self.entradas if e.termino.strip()
                  and (e.idioma == "" or (idioma is not None and e.idioma == idioma))]
        es.sort(key=lambda e: e.vocabulario != "")          # orden estable: manuales primero
        vistos, out = set(), []
        for e in es:
            t = e.termino.strip()
            if t.lower() not in vistos:
                vistos.add(t.lower())
                out.append(t)
        return out

    def texto_contexto(self, idioma: str | None = None, max_chars: int = 400) -> str:
        """Lista de términos para orientar a Whisper (cabe en su contexto junto al texto anterior)."""
        out = ""
        for t in self.terminos(idioma):
            add = (", " if out else "") + t
            if len(out) + len(add) > max_chars:
                break
            out += add
        return out

    def _aplicables(self, destino: str, origen: str | None = None) -> list[Entrada]:
        with self._lock:
            es = [e for e in self.entradas if e.termino.strip()
                  and (not e.idioma_destino or e.idioma_destino == destino)
                  and (not e.idioma or origen is None or e.idioma == origen)]
        return sorted(es, key=lambda e: len(e.termino), reverse=True)

    @staticmethod
    def _patron(termino: str) -> re.Pattern:
        return re.compile(r"(?<!\w)" + re.escape(termino.strip()) + r"(?!\w)", re.IGNORECASE)

    def presentes(self, texto: str, destino: str, origen: str | None = None) -> list[Entrada]:
        """Entradas aplicables cuyo término aparece en el texto."""
        return [e for e in self._aplicables(destino, origen) if self._patron(e.termino).search(texto)]

    def proteger(self, texto: str, destino: str, origen: str | None = None,
                 entradas: list[Entrada] | None = None) -> tuple[str, list[str]]:
        """Sustituye términos del glosario por marcadores numéricos.

        Devuelve el texto con marcadores y la lista de textos finales para cada marcador.
        """
        finales: list[str] = []
        lista = self._aplicables(destino, origen) if entradas is None else             sorted(entradas, key=lambda e: len(e.termino), reverse=True)
        for e in lista:
            pat = self._patron(e.termino)
            if not pat.search(texto):
                continue
            idx = len(finales)
            finales.append(e.traduccion.strip() or e.termino.strip())
            texto = pat.sub(lambda _m, k=_marcador(idx): k, texto)
        return texto, finales

    @staticmethod
    def restaurar(traducido: str, finales: list[str]) -> str:
        for i, final in enumerate(finales):
            pat = re.compile(r"Z\s*X\s*" + str(i) + r"\s*X\s*Z", re.IGNORECASE)
            traducido = pat.sub(lambda _m, f=final: f, traducido)
        return traducido

    def corregir_en_texto(self, texto: str, destino: str, origen: str | None = None,
                          entradas: list[Entrada] | None = None) -> str:
        """Plan B: si el término original apareció sin traducir en la salida, aplica la traducción."""
        for e in (self._aplicables(destino, origen) if entradas is None else entradas):
            if e.traduccion.strip():
                texto = self._patron(e.termino).sub(lambda _m, t=e.traduccion.strip(): t, texto)
        return texto


    # ------------------------------------------------------------------ vocabularios por asignatura
    def vocabularios_cargados(self) -> dict[tuple[str, str], int]:
        """{(id de vocabulario, idioma): nº de términos}"""
        out: dict[tuple[str, str], int] = {}
        with self._lock:
            for e in self.entradas:
                if e.vocabulario:
                    k = (e.vocabulario, e.idioma)
                    out[k] = out.get(k, 0) + 1
        return out

    def quitar_vocabulario(self, vid: str, idioma: str | None = None) -> None:
        with self._lock:
            self.entradas = [e for e in self.entradas
                             if not (e.vocabulario == vid and (idioma is None or e.idioma == idioma))]

    def anadir_vocabulario(self, entradas: list[Entrada]) -> int:
        """Añade (o reemplaza) las entradas de un vocabulario; no duplica términos ya escritos a mano."""
        if not entradas:
            return 0
        vid, idioma = entradas[0].vocabulario, entradas[0].idioma
        self.quitar_vocabulario(vid, idioma)
        with self._lock:
            ya = {(e.termino.strip().lower(), e.idioma_destino) for e in self.entradas}
            nuevas = [e for e in entradas if (e.termino.strip().lower(), e.idioma_destino) not in ya]
            self.entradas.extend(nuevas)
        return len(nuevas)


def _marcador(i: int) -> str:
    return f"ZX{i}XZ"
