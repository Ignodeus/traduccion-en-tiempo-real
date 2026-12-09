"""Modelo de datos de la sesión: segmentos con marcas de tiempo."""
from __future__ import annotations

import itertools
import re
import threading
from dataclasses import dataclass, field

_ids = itertools.count(1)


@dataclass
class Segmento:
    inicio: float                 # segundos desde el inicio de la sesión
    fin: float
    fuente: str                   # "mic" | "sistema"
    original: str
    idioma: str | None = None     # idioma detectado o elegido
    traduccion: str = ""
    estado_traduccion: str = "pendiente"   # pendiente | ok | igual | sin_modelo | error
    editado: bool = False
    id: int = field(default_factory=lambda: next(_ids))


class Sesion:
    """Lista de segmentos protegida para uso desde varios hilos."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.segmentos: list[Segmento] = []

    def agregar(self, seg: Segmento) -> int:
        with self._lock:
            self.segmentos.append(seg)
            return len(self.segmentos) - 1

    def por_id(self, sid: int) -> Segmento | None:
        with self._lock:
            for s in self.segmentos:
                if s.id == sid:
                    return s
        return None

    def indice(self, sid: int) -> int:
        with self._lock:
            for i, s in enumerate(self.segmentos):
                if s.id == sid:
                    return i
        return -1

    def copia(self) -> list[Segmento]:
        with self._lock:
            return list(self.segmentos)

    def vaciar(self) -> None:
        with self._lock:
            self.segmentos.clear()


# ---------------------------------------------------------------------- división en frases
_FIN_FRASE = re.compile(r"(?<=[\.\?\!…;:])[\"'»”)\]]*\s+(?=[\"'«“¿¡(\[]?[A-ZÁÉÍÓÚÑÜÇÀÈÌÒÙÂÊÎÔÛ0-9])")
_ABREVIATURAS = {"sr.", "sra.", "dr.", "dra.", "etc.", "ej.", "p.", "pág.", "mr.", "mrs.", "dr.", "prof.",
                 "vs.", "nº.", "no.", "st.", "fig.", "art.", "e.g.", "i.e.", "approx."}


def dividir_frases(texto: str) -> list[str]:
    texto = " ".join(texto.split())
    if not texto:
        return []
    partes: list[str] = []
    pos = 0
    for m in _FIN_FRASE.finditer(texto):
        candidato = texto[pos:m.start()].strip()
        ultima = candidato.rsplit(" ", 1)[-1].lower() if candidato else ""
        if ultima in _ABREVIATURAS or len(candidato) < 2:
            continue
        partes.append(candidato)
        pos = m.end()
    resto = texto[pos:].strip()
    if resto:
        partes.append(resto)
    return partes


def repartir_tiempos(frases: list[str], inicio: float, fin: float) -> list[tuple[float, float]]:
    """Asigna marcas de tiempo proporcionales a la longitud de cada frase."""
    total = sum(len(f) for f in frases) or 1
    out = []
    t = inicio
    for f in frases:
        d = (fin - inicio) * len(f) / total
        out.append((t, t + d))
        t += d
    return out


def termina_frase(texto: str) -> bool:
    return bool(re.search(r"[\.\?\!…][\"'»”)\]]*\s*$", texto.strip()))


# ---------------------------------------------------------------------- anti-repetición
def _norm(p: str) -> str:
    return re.sub(r"[^\w]", "", p.lower())


def quitar_solape(previo: str, nuevo: str, max_palabras: int = 8) -> str:
    """Elimina del comienzo de «nuevo» las palabras que repiten el final de «previo».

    Útil cuando una frase se corta por longitud y el modelo vuelve a transcribir
    las últimas palabras del bloque anterior.
    """
    a = previo.split()
    b = nuevo.split()
    if not a or not b:
        return nuevo
    an = [_norm(x) for x in a[-max_palabras:]]
    bn = [_norm(x) for x in b[:max_palabras]]
    for k in range(min(len(an), len(bn)), 0, -1):
        if an[-k:] == bn[:k] and any(an[-k:]):
            return " ".join(b[k:])
    return nuevo


def es_alucinacion(texto: str) -> bool:
    """Filtra frases típicas que Whisper inventa en silencios o ruido."""
    t = _norm(texto)
    if not t:
        return True
    comunes = {
        "subtitulosrealizadosporlacomunidaddeamaraorg", "graciasporver", "thanksforwatching",
        "thankyouforwatching", "subtitlesbytheamaraorgcommunity", "suscribeteamicanal",
        "graciasporvereldeo", "subtítulosrealizadosporlacomunidaddeamaraorg", "amaraorg",
        "soustitrageparlacommunautédamaraorg", "untertitelimauftragdeszdf",
        "untertitelderamaraorgcommunity", "sottotitolicreatidallacomunitàamaraorg",
    }
    if t in comunes:
        return True
    palabras = texto.lower().split()
    # Repetición extrema de la misma palabra
    if len(palabras) >= 6 and len(set(palabras)) <= 2:
        return True
    return False
