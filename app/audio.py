"""Captura de audio local con SoundCard (WASAPI en Windows).

* Micrófono: el dispositivo de entrada que elija el usuario.
* Audio del sistema: captura «loopback» de WASAPI sobre el dispositivo de salida elegido.
  Capta lo que Windows reproduce por ese altavoz/auricular (Zoom, Teams, Discord, navegador...).
  No es una integración con esos programas.

El audio NO se graba en disco: solo se pasa en memoria al reconocedor y se descarta.
Cada fuente se ejecuta en su propio hilo con COM inicializado en modo MTA.
"""
from __future__ import annotations

import ctypes
import sys
import threading
import time
from dataclasses import dataclass
from typing import Callable

import numpy as np

FS = 16000           # frecuencia que espera Whisper
BLOQUE = 1600        # 100 ms


@dataclass
class Dispositivo:
    id: str
    nombre: str
    predeterminado: bool = False


class _COM:
    """Inicializa COM (MTA) en el hilo actual mientras dura el bloque."""

    def __enter__(self):
        self.ok = False
        if sys.platform == "win32":
            hr = ctypes.windll.ole32.CoInitializeEx(None, 0)  # COINIT_MULTITHREADED
            self.ok = hr in (0, 1)  # S_OK o S_FALSE
        return self

    def __exit__(self, *a):
        if self.ok:
            ctypes.windll.ole32.CoUninitialize()


_sc = None
_sc_lock = threading.Lock()


def _soundcard():
    """Importa SoundCard en un hilo propio que se mantiene vivo.

    SoundCard inicializa COM (MTA) al importarse y falla si el hilo ya tenía COM
    inicializado; además, el hilo de la interfaz Qt usa STA. Por eso se importa en un hilo
    dedicado que no termina, manteniendo vivo el apartamento MTA del proceso.
    """
    global _sc
    with _sc_lock:
        if _sc is not None:
            return _sc
        listo = threading.Event()
        res: dict = {}

        def run():
            try:
                import warnings
                import soundcard
                warnings.filterwarnings("ignore", message="data discontinuity")
                res["m"] = soundcard
            except BaseException as e:  # noqa: BLE001
                res["e"] = e
            listo.set()
            if "m" in res:
                threading.Event().wait()   # mantiene vivo el hilo (y COM MTA)

        threading.Thread(target=run, daemon=True, name="soundcard-com").start()
        listo.wait(20)
        if "e" in res:
            raise res["e"]
        if "m" not in res:
            raise TimeoutError("El sistema de audio de Windows no responde.")
        _sc = res["m"]
        return _sc


def _en_hilo_com(func):
    """Ejecuta func() en un hilo auxiliar con COM MTA (no toca el hilo de la interfaz)."""
    res: dict = {}

    def run():
        try:
            _soundcard()
            with _COM():
                res["v"] = func()
        except BaseException as e:  # noqa: BLE001
            res["e"] = e

    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(15)
    if "e" in res:
        raise res["e"]
    if "v" not in res:
        raise TimeoutError("El sistema de audio de Windows no responde.")
    return res["v"]


def listar_dispositivos() -> tuple[list[Dispositivo], list[Dispositivo]]:
    """(micrófonos, salidas). Lanza excepción si el sistema de audio no está disponible."""
    def _listar():
        sc = _soundcard()
        try:
            dmic = sc.default_microphone().id
        except Exception:  # noqa: BLE001
            dmic = None
        try:
            dsal = sc.default_speaker().id
        except Exception:  # noqa: BLE001
            dsal = None
        mics = [Dispositivo(m.id, m.name, m.id == dmic) for m in sc.all_microphones(include_loopback=False)]
        sals = [Dispositivo(s.id, s.name, s.id == dsal) for s in sc.all_speakers()]
        return mics, sals
    return _en_hilo_com(_listar)


def explicar_error(e: BaseException, fuente: str) -> str:
    txt = str(e)
    low = txt.lower()
    if "0x80070005" in low or "access" in low and "denied" in low:
        return ("Windows ha denegado el acceso al micrófono. Abre Configuración > Privacidad y seguridad > "
                "Micrófono y activa «Permitir que las aplicaciones de escritorio accedan al micrófono».")
    if "0x88890004" in low or "invalidated" in low:
        return "El dispositivo se ha desconectado o ha cambiado. Vuelve a elegirlo y pulsa Iniciar."
    if "0x8889000a" in low or "in use" in low or "0x88890008" in low:
        return "El dispositivo está en uso en modo exclusivo por otro programa o no admite este formato."
    if isinstance(e, (IndexError, KeyError)) or "no device" in low or "not found" in low:
        return ("No se encuentra el dispositivo seleccionado. Puede que esté desconectado. "
                "Pulsa «Actualizar dispositivos».")
    nombre = "micrófono" if fuente == "mic" else "audio del sistema"
    return f"Error en la captura de {nombre}: {txt or type(e).__name__}"


class Captura(threading.Thread):
    """Hilo de captura de una fuente. Entrega bloques float32 mono a 16 kHz."""

    def __init__(self, fuente: str, dispositivo_id: str,
                 al_audio: Callable[[str, np.ndarray], None],
                 al_estado: Callable[[str, str, str], None]) -> None:
        super().__init__(daemon=True, name=f"captura-{fuente}")
        self.fuente = fuente                  # "mic" | "sistema"
        self.dispositivo_id = dispositivo_id
        self.al_audio = al_audio
        self.al_estado = al_estado            # (fuente, estado, mensaje)
        self._parar = threading.Event()
        self._pausa = threading.Event()
        self.nivel = 0.0                      # nivel RMS reciente (0..1) para el vúmetro
        self.nivel_db = -120.0                # RMS suavizado en dBFS
        self.pico = 0.0                       # pico reciente (0..1)
        self.saturado_hasta = 0.0             # time.monotonic() hasta el que se muestra «saturación»
        self.formato = ""                     # descripción del formato de captura
        self.nombre_dispositivo = ""

    def pausar(self, valor: bool) -> None:
        if valor:
            self._pausa.set()
        else:
            self._pausa.clear()

    @property
    def pausado(self) -> bool:
        return self._pausa.is_set()

    def detener(self) -> None:
        self._parar.set()

    def run(self) -> None:
        try:
            _soundcard()
            with _COM():
                self._capturar()
        except Exception as e:  # noqa: BLE001
            self.al_estado(self.fuente, "error", explicar_error(e, self.fuente))
            return
        self.al_estado(self.fuente, "detenido", "")

    def _capturar(self) -> None:
        sc = _soundcard()
        dev = sc.get_microphone(self.dispositivo_id, include_loopback=(self.fuente == "sistema"))
        canales = min(2, max(1, int(getattr(dev, "channels", 2) or 2)))
        # Se piden 2 canales cuando es posible: WASAPI puede devolver datos erróneos con 1 canal.
        self.nombre_dispositivo = dev.name
        # Windows (WASAPI, modo compartido) convierte del formato nativo del dispositivo a 16 kHz;
        # aquí se mezclan los canales a mono.
        self.formato = f"{canales} canal{'es' if canales > 1 else ''} → mono · 16 kHz · float32"
        with dev.recorder(samplerate=FS, channels=canales, blocksize=BLOQUE) as rec:
            self.al_estado(self.fuente, "capturando", dev.name)
            ceros_desde = None
            while not self._parar.is_set():
                datos = rec.record(numframes=BLOQUE)
                if self._parar.is_set():
                    break
                if datos.ndim == 2:
                    mono = datos.mean(axis=1)
                else:
                    mono = datos
                mono = np.ascontiguousarray(mono, dtype=np.float32)
                self.nivel = float(np.sqrt(np.mean(mono * mono))) if mono.size else 0.0
                db = 20 * np.log10(self.nivel + 1e-9)
                # subida rápida y bajada lenta, como un vúmetro
                self.nivel_db = db if db > self.nivel_db else 0.8 * self.nivel_db + 0.2 * db
                pk = float(np.max(np.abs(datos))) if datos.size else 0.0
                self.pico = max(pk, self.pico * 0.85)
                if pk >= 0.99:
                    self.saturado_hasta = time.monotonic() + 2.0
                # Un micrófono bloqueado por privacidad suele entregar ceros exactos.
                if self.fuente == "mic":
                    if mono.size and not np.any(mono):
                        ceros_desde = ceros_desde or time.monotonic()
                        if time.monotonic() - ceros_desde > 4:
                            self.al_estado(self.fuente, "aviso",
                                           "El micrófono entrega silencio absoluto. Comprueba que no esté "
                                           "silenciado y el permiso en Configuración > Privacidad > Micrófono.")
                            ceros_desde = time.monotonic() + 30
                    else:
                        ceros_desde = None
                if self._pausa.is_set():
                    continue
                self.al_audio(self.fuente, mono)
