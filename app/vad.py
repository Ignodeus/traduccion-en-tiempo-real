"""Detección de voz (VAD) en tiempo real.

Usa el modelo Silero VAD (licencia MIT) que viene incluido en el paquete faster-whisper
(faster_whisper/assets/silero_vad_v6.onnx) y se ejecuta con onnxruntime en CPU.
Si no se puede cargar, se usa un detector sencillo por energía.
"""
from __future__ import annotations

import os

import numpy as np

TRAMA = 512          # 32 ms a 16 kHz
CONTEXTO = 64


class VadSilero:
    nombre = "Silero VAD v6 (MIT)"

    def __init__(self) -> None:
        import onnxruntime
        from faster_whisper.utils import get_assets_path
        ruta = os.path.join(get_assets_path(), "silero_vad_v6.onnx")
        opts = onnxruntime.SessionOptions()
        opts.inter_op_num_threads = 1
        opts.intra_op_num_threads = 1
        opts.log_severity_level = 4
        self._s = onnxruntime.InferenceSession(ruta, providers=["CPUExecutionProvider"], sess_options=opts)
        self.reiniciar()

    def reiniciar(self) -> None:
        self._h = np.zeros((1, 1, 128), dtype=np.float32)
        self._c = np.zeros((1, 1, 128), dtype=np.float32)
        self._ctx = np.zeros((CONTEXTO,), dtype=np.float32)

    def __call__(self, trama: np.ndarray) -> float:
        x = np.concatenate([self._ctx, trama.astype(np.float32, copy=False)])[None, :]
        out, self._h, self._c = self._s.run(None, {"input": x, "h": self._h, "c": self._c})
        self._ctx = trama[-CONTEXTO:].astype(np.float32, copy=True)
        return float(np.asarray(out).reshape(-1)[0])


class VadEnergia:
    """Alternativa sin modelo: umbral adaptativo sobre la energía."""
    nombre = "VAD por energía (respaldo)"

    def __init__(self) -> None:
        self.reiniciar()

    def reiniciar(self) -> None:
        self._ruido = 1e-3

    def __call__(self, trama: np.ndarray) -> float:
        e = float(np.sqrt(np.mean(trama * trama)) + 1e-9)
        if e < self._ruido * 2:
            self._ruido = 0.95 * self._ruido + 0.05 * e
        r = e / max(self._ruido, 1e-4)
        return float(min(1.0, max(0.0, (r - 2.0) / 4.0)))


def crear_vad():
    try:
        return VadSilero()
    except Exception:  # noqa: BLE001
        return VadEnergia()
