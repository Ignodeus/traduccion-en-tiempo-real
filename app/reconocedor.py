"""Reconocimiento de voz local en tiempo (casi) real con faster-whisper en CPU.

Flujo por cada fuente de audio:
  audio 16 kHz → Segmentador (VAD Silero) → frases de voz completas («finales»)
                                          → vistas previas periódicas («provisionales»)
  → MotorASR (un único hilo y un único modelo Whisper compartido por las fuentes)

Para no perder ni repetir palabras entre bloques:
  * las frases se cortan en pausas detectadas por el VAD, no en bloques de tamaño fijo;
  * si una frase dura demasiado, se corta en el punto de menor energía de los últimos segundos
    y el resto pasa íntegro al bloque siguiente (sin solapamiento de audio);
  * aun así, se eliminan repeticiones de palabras en la frontera entre bloques.
"""
from __future__ import annotations

import queue
import re
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable

import numpy as np

from .audio import FS
from .idiomas import IDIOMAS
from .transcripcion import dividir_frases, es_alucinacion, quitar_solape, repartir_tiempos, termina_frase
from .vad import TRAMA, crear_vad


# ============================================================================ segmentador
SOLAPE = 1.0   # segundos de audio repetidos al inicio del bloque siguiente tras un corte forzado

@dataclass
class Fragmento:
    fuente: str
    audio: np.ndarray
    inicio: float          # s desde el inicio de la sesión
    fin: float
    final: bool            # False = vista previa provisional
    corte_forzado: bool = False
    solape_inicio: float = 0.0   # s del principio que repiten el final del bloque anterior


class Segmentador:
    def __init__(self, fuente: str, reloj: Callable[[], float], emitir: Callable[[Fragmento], None],
                 umbral: float = 0.5, silencio_fin_ms: int = 700, max_frase_s: float = 14.0,
                 provisional_cada_s: float = 1.5) -> None:
        self.fuente = fuente
        self.reloj = reloj
        self.emitir = emitir
        self.vad = crear_vad()
        self.umbral = umbral
        self.silencio_fin = silencio_fin_ms / 1000
        self.max_frase = max_frase_s
        self.prov_cada = provisional_cada_s
        self.provisional = True
        self._pend = np.zeros(0, np.float32)
        self._preroll: deque[np.ndarray] = deque(maxlen=10)        # ~320 ms antes de la voz
        self._voz: list[np.ndarray] = []
        self._en_voz = False
        self._tramas_voz = 0
        self._silencio = 0.0
        self._inicio = 0.0
        self._ult_prov = 0.0
        self._t_cursor = 0.0
        self._solape_bloque = 0.0   # solapamiento al inicio del bloque en curso
        self.prob = 0.0
        # alimentar() corre en el hilo de captura y vaciar() en el de la interfaz (pausar/detener)
        self._lock = threading.Lock()

    # duración del audio acumulado en la frase actual
    def _dur(self) -> float:
        return sum(len(x) for x in self._voz) / FS

    def alimentar(self, audio: np.ndarray) -> None:
        with self._lock:
            self._alimentar(audio)

    def _alimentar(self, audio: np.ndarray) -> None:
        ahora = self.reloj()
        # tiempo (de sesión) correspondiente al principio del audio pendiente
        self._t_cursor = ahora - (len(self._pend) + len(audio)) / FS
        self._pend = np.concatenate([self._pend, audio])
        n = len(self._pend) // TRAMA
        for i in range(n):
            tr = self._pend[i * TRAMA:(i + 1) * TRAMA]
            self._trama(tr, self._t_cursor + i * TRAMA / FS)
        self._pend = self._pend[n * TRAMA:]

    def _trama(self, tr: np.ndarray, t: float) -> None:
        p = self.vad(tr)
        self.prob = p
        dt = TRAMA / FS
        if not self._en_voz:
            self._preroll.append(tr)
            self._tramas_voz = self._tramas_voz + 1 if p >= self.umbral else 0
            if self._tramas_voz >= 3:            # ~100 ms de voz seguida
                self._en_voz = True
                self._voz = list(self._preroll)
                self._preroll.clear()
                self._inicio = max(0.0, t + dt - sum(len(x) for x in self._voz) / FS)
                self._silencio = 0.0
                self._solape_bloque = 0.0
                self._ult_prov = time.monotonic()
            return
        self._voz.append(tr)
        if p < self.umbral - 0.15:
            self._silencio += dt
        else:
            self._silencio = 0.0
        dur = self._dur()
        if self._silencio >= self.silencio_fin:
            self._cerrar(recortar_silencio=True)
        elif dur >= self.max_frase:
            self._corte_forzado()
        elif self.provisional and dur >= 1.0 and time.monotonic() - self._ult_prov >= self.prov_cada:
            self._ult_prov = time.monotonic()
            audio = np.concatenate(self._voz)
            self.emitir(Fragmento(self.fuente, audio, self._inicio, self._inicio + len(audio) / FS, False))

    def _cerrar(self, recortar_silencio: bool) -> None:
        audio = np.concatenate(self._voz) if self._voz else np.zeros(0, np.float32)
        if recortar_silencio:
            # deja 250 ms del silencio final
            quitar = max(0, int((self._silencio - 0.25) * FS))
            if quitar and quitar < len(audio):
                audio = audio[:-quitar]
        self._voz = []
        self._en_voz = False
        self._tramas_voz = 0
        self._silencio = 0.0
        solape, self._solape_bloque = self._solape_bloque, 0.0
        if len(audio) >= int(0.3 * FS) + int(solape * FS):
            self.emitir(Fragmento(self.fuente, audio, self._inicio, self._inicio + len(audio) / FS, True,
                                  solape_inicio=solape))

    def _corte_forzado(self) -> None:
        audio = np.concatenate(self._voz)
        # busca el punto de menor energía (ventanas de 100 ms) en los últimos 4 s
        ventana = FS // 10
        desde = max(int(len(audio) * 0.4), len(audio) - 4 * FS)
        mejor, pos = None, len(audio)
        for i in range(desde, len(audio) - ventana, ventana // 2):
            e = float(np.mean(audio[i:i + ventana] ** 2))
            if mejor is None or e < mejor:
                mejor, pos = e, i + ventana // 2
        primera, resto = audio[:pos], audio[pos:]
        inicio = self._inicio
        corte = inicio + len(primera) / FS
        # Solapamiento: el bloque siguiente empieza SOLAPE s antes del corte. El motor asigna cada
        # palabra a un solo bloque según el punto medio de su marca de tiempo, así una palabra partida
        # por el corte se toma entera del bloque siguiente y no se repite ni se pierde.
        solape = audio[max(0, pos - int(SOLAPE * FS)):pos]
        solape_previo = self._solape_bloque
        self._solape_bloque = len(solape) / FS
        self._inicio = corte - self._solape_bloque
        self._voz = [solape, resto] if len(resto) else []
        self._silencio = 0.0
        self.emitir(Fragmento(self.fuente, primera, inicio, corte, True, corte_forzado=True,
                              solape_inicio=solape_previo))

    def vaciar(self) -> None:
        """Cierra la frase en curso (al pausar o detener)."""
        with self._lock:
            self._vaciar()

    def _vaciar(self) -> None:
        if self._en_voz and self._voz:
            self._cerrar(recortar_silencio=False)
        self._pend = np.zeros(0, np.float32)
        self._preroll.clear()
        self.vad.reiniciar()


# ============================================================================ motor ASR
@dataclass
class Resultado:
    fuente: str
    frases: list[tuple[float, float, str]]   # (inicio, fin, texto)
    idioma: str | None
    final: bool
    duracion_proceso: float = 0.0
    duracion_audio: float = 0.0


@dataclass
class _SegPalabras:
    text: str
    start: float
    end: float


class ErrorModelo(Exception):
    pass


def es_error_memoria(e: BaseException) -> bool:
    t = str(e).lower()
    return isinstance(e, MemoryError) or any(k in t for k in ("bad_alloc", "bad allocation", "out of memory",
                                                              "memoria", "cannot allocate", "failed to allocate"))


class MotorASR(threading.Thread):
    """Hilo único que ejecuta Whisper. Prioriza frases finales sobre vistas previas."""

    def __init__(self, al_resultado: Callable[[Resultado], None], al_error: Callable[[str], None],
                 contexto_glosario: Callable[[], str]) -> None:
        super().__init__(daemon=True, name="motor-asr")
        self.al_resultado = al_resultado
        self.al_error = al_error
        self.contexto_glosario = contexto_glosario
        self.modelo = None
        self.nombre_modelo = ""
        self.idioma: str | None = None         # None = automático
        self.haz = 1
        self._finales: queue.Queue[Fragmento | None] = queue.Queue()
        self._provisional: dict[str, Fragmento] = {}
        self._lock = threading.Lock()
        self._evento = threading.Event()
        self._parar = threading.Event()
        self._ultimo_texto: dict[str, str] = {}
        self._ultimo_idioma: dict[str, str] = {}
        self._pendiente: dict[str, tuple[float, float, str]] = {}  # frase incompleta tras corte forzado
        self._fin_palabra: dict[str, float] = {}   # fin (s de sesión) de la última palabra conservada
        self.ocupado = False

    # ------------------------------------------------------------------ carga del modelo
    def cargar(self, carpeta: str, nombre: str, hilos: int) -> None:
        """Carga el modelo (bloqueante; llamar desde un hilo de trabajo)."""
        from faster_whisper import WhisperModel
        try:
            modelo = WhisperModel(carpeta, device="cpu", compute_type="int8", cpu_threads=hilos,
                                  num_workers=1, local_files_only=True)
        except Exception as e:  # noqa: BLE001
            if es_error_memoria(e):
                raise ErrorModelo("No hay memoria suficiente para cargar este modelo. "
                                  "Cierra programas o elige un modelo más pequeño.") from e
            raise ErrorModelo(f"No se pudo cargar el modelo: {e}") from e
        with self._lock:
            self.modelo = modelo
            self.nombre_modelo = nombre

    def descargar_modelo(self) -> None:
        with self._lock:
            self.modelo = None
            self.nombre_modelo = ""

    # ------------------------------------------------------------------ cola
    def encolar(self, frag: Fragmento) -> None:
        if frag.final:
            self._finales.put(frag)
            with self._lock:
                self._provisional.pop(frag.fuente, None)
        else:
            with self._lock:
                self._provisional[frag.fuente] = frag
        self._evento.set()

    def pendientes(self) -> int:
        return self._finales.qsize()

    def vaciar_pendiente(self, fuente: str | None = None) -> None:
        """Emite las frases incompletas retenidas (al detener la captura)."""
        for f in list(self._pendiente):
            if fuente is None or f == fuente:
                ini, fin, txt = self._pendiente.pop(f)
                self.al_resultado(Resultado(f, [(ini, fin, txt)], self._ultimo_idioma.get(f), True))

    def detener(self) -> None:
        self._parar.set()
        self._evento.set()

    def reiniciar_contexto(self) -> None:
        self._ultimo_texto.clear()
        self._ultimo_idioma.clear()
        self._fin_palabra.clear()
        self._pendiente.clear()

    # ------------------------------------------------------------------ bucle
    def run(self) -> None:
        while not self._parar.is_set():
            self._evento.wait(0.5)
            self._evento.clear()
            while not self._parar.is_set():
                try:
                    frag = self._finales.get_nowait()
                except queue.Empty:
                    with self._lock:
                        frag = None
                        if self._provisional:
                            _, frag = self._provisional.popitem()
                    if frag is None:
                        break
                if self.modelo is None:
                    continue
                try:
                    self.ocupado = True
                    self._procesar(frag)
                except Exception as e:  # noqa: BLE001
                    if es_error_memoria(e):
                        self.al_error("Memoria insuficiente durante la transcripción. Elige un modelo más pequeño.")
                    else:
                        self.al_error(f"Error de transcripción: {e}")
                finally:
                    self.ocupado = False

    def _elegir_idioma(self, frag: Fragmento) -> str | None:
        if self.idioma:
            return self.idioma
        previo = self._ultimo_idioma.get(frag.fuente)
        if not frag.final:
            return previo
        if previo and len(frag.audio) < 2 * FS:
            return previo          # frases muy cortas: la detección no es fiable
        return None

    def _procesar(self, frag: Fragmento) -> None:
        modelo = self.modelo
        if modelo is None:
            return
        t0 = time.monotonic()
        idioma = self._elegir_idioma(frag)
        prompt_partes = []
        glos = self.contexto_glosario()
        if glos:
            prompt_partes.append(glos + ".")
        previo = self._ultimo_texto.get(frag.fuente, "")
        # Contexto entre bloques: las últimas palabras ya transcritas. En un bloque con solapamiento esas
        # palabras también están en el audio, y si van en el prompt Whisper tiende a saltárselas.
        if previo and frag.solape_inicio == 0:
            prompt_partes.append(previo[-160:])
        prompt = " ".join(prompt_partes) or None
        opciones = dict(
            beam_size=self.haz if frag.final else 1,
            best_of=1,
            temperature=[0.0, 0.2, 0.4] if frag.final else 0.0,
            vad_filter=False,
            condition_on_previous_text=False,
            initial_prompt=prompt,
            without_timestamps=not frag.final,
            no_speech_threshold=0.6,
            log_prob_threshold=-1.0,
            compression_ratio_threshold=2.4,
            suppress_blank=True,
            word_timestamps=frag.final and (frag.corte_forzado or frag.solape_inicio > 0),
        )
        segs, info = modelo.transcribe(frag.audio, language=idioma, **opciones)
        segs = list(segs)
        det = info.language
        if not idioma:
            # Si detecta un idioma fuera de la lista, se fuerza el más probable de la lista
            if det not in IDIOMAS:
                probs = dict(info.all_language_probs or [])
                cand = max(IDIOMAS, key=lambda c: probs.get(c, 0.0))
                if probs.get(cand, 0) > 0:
                    det = cand
                    segs, info = modelo.transcribe(frag.audio, language=det, **opciones)
                    segs = list(segs)
            self._ultimo_idioma[frag.fuente] = det
        else:
            det = idioma
        segs = [s for s in segs if s.text.strip() and not (s.no_speech_prob > 0.8 and s.avg_logprob < -0.8)
                and not es_alucinacion(s.text.strip())]
        if opciones["word_timestamps"] and any(s.words for s in segs):
            # Bloque con solapamiento: cada palabra pertenece al bloque donde cae su punto medio.
            dur = len(frag.audio) / FS
            # Inicio: justo después de la última palabra que se quedó el bloque anterior (tiempo absoluto).
            lo = (self._fin_palabra.get(frag.fuente, frag.inicio) - frag.inicio - 0.25
                  if frag.solape_inicio > 0 else float("-inf"))
            hi = dur - SOLAPE / 2 if frag.corte_forzado else float("inf")
            palabras = [w for s in segs for w in (s.words or []) if lo <= (w.start + w.end) / 2 < hi]
            segs = []
            if palabras:
                self._fin_palabra[frag.fuente] = frag.inicio + palabras[-1].end
                texto = "".join(w.word for w in palabras).strip()
                segs = [_SegPalabras(texto, palabras[0].start, palabras[-1].end)]
        frases: list[tuple[float, float, str]] = []
        for s in segs:
            txt = s.text.strip()
            if not txt:
                continue
            partes = dividir_frases(txt)
            if not frag.final:
                frases.append((frag.inicio, frag.fin, txt))
                continue
            ini = frag.inicio + max(0.0, s.start)
            fin = min(frag.fin, frag.inicio + max(s.end, s.start + 0.2))
            for (a, b), p in zip(repartir_tiempos(partes, ini, fin), partes):
                frases.append((a, b, p))
        if not frag.final:
            if frases:
                texto = " ".join(f[2] for f in frases)
                pend = self._pendiente.get(frag.fuente)
                if pend:
                    texto = pend[2] + " " + texto
                self.al_resultado(Resultado(frag.fuente, [(frag.inicio, frag.fin, texto)], det, False))
            return
        # ---- respaldo: si no hubo marcas por palabra, quita palabras repetidas en la frontera del solape
        if frases and previo and frag.solape_inicio > 0:
            a, b, t = frases[0]
            t2 = quitar_solape(previo, t)
            frases[0] = (a, b, t2)
            frases = [f for f in frases if f[2].strip()]
        # ---- une una frase incompleta retenida con el comienzo de este bloque
        pend = self._pendiente.pop(frag.fuente, None)
        if pend:
            if frases:
                a, b, t = frases[0]
                frases[0] = (pend[0], b, (pend[2] + " " + t).strip())
            else:
                frases = [pend]
        # ---- si el corte fue forzado y la última frase está incompleta, se retiene
        if frag.corte_forzado and frases:
            a, b, t = frases[-1]
            t_limpio = re.sub(r"\s*(\.\.\.|…)\s*$", "", t)
            if t_limpio != t or not termina_frase(t):
                frases.pop()
                self._pendiente[frag.fuente] = (a, b, t_limpio)
        # Contexto para el bloque siguiente: las últimas palabras oídas (la frase retenida si la hay).
        # Sirve de «prompt» a Whisper y para eliminar las palabras repetidas por el solapamiento.
        if frag.fuente in self._pendiente:
            self._ultimo_texto[frag.fuente] = self._pendiente[frag.fuente][2]
        elif frases:
            self._ultimo_texto[frag.fuente] = frases[-1][2]
        dur_proc = time.monotonic() - t0
        self.al_resultado(Resultado(frag.fuente, frases, det, True, dur_proc, len(frag.audio) / FS))
