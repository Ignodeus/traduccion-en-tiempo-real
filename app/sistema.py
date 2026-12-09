"""Información del equipo (memoria, núcleos) sin dependencias externas."""
from __future__ import annotations

import ctypes
import os
import sys


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def memoria_gb() -> tuple[float, float]:
    """(total, disponible) en GB. (0, 0) si no se puede leer."""
    if sys.platform != "win32":
        try:
            pag = os.sysconf("SC_PAGE_SIZE")
            return (os.sysconf("SC_PHYS_PAGES") * pag / 2**30,
                    os.sysconf("SC_AVPHYS_PAGES") * pag / 2**30)
        except (ValueError, OSError, AttributeError):
            return (0.0, 0.0)
    st = _MEMORYSTATUSEX()
    st.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
        return (0.0, 0.0)
    return st.ullTotalPhys / 2**30, st.ullAvailPhys / 2**30


def nucleos() -> int:
    return os.cpu_count() or 4


def hilos_recomendados() -> int:
    # Deja núcleos libres para la interfaz, la captura y la traducción.
    return max(2, min(8, nucleos() - 2))


def recomendar_modelo_asr(instalados: set[str] | None = None) -> str:
    """Modelo Whisper recomendado para este equipo (pensado para CPU)."""
    total, _ = memoria_gb()
    if total and total < 6:
        orden = ["whisper-base", "whisper-tiny"]
    elif total and total < 12:
        orden = ["whisper-small", "whisper-base", "whisper-tiny"]
    else:  # 16 GB o más (portátil típico)
        orden = ["whisper-small", "whisper-base", "whisper-medium", "whisper-tiny"]
        # Medium es más preciso con un archivo, pero en directo (frases cortas, cada una cuesta lo mismo que
        # 30 s de audio) se midió a 0,6× tiempo real en una clase real con 16 hilos: se iría retrasando.
        # Por eso se recomienda small; medium queda como opción si prima la precisión sobre el retraso.
    if instalados:
        for m in orden:
            if m in instalados:
                return m
    return orden[0]


def info_gpu() -> tuple[bool, str]:
    """Indica si hay GPU NVIDIA y por qué se usa (o no) la CPU.

    Devuelve (usar_gpu, explicación). La aplicación usa siempre CPU: faster-whisper/CTranslate2
    solo pueden usar la GPU con cuBLAS de NVIDIA (cublas64_12.dll), que es software propietario,
    y el requisito del proyecto es usar únicamente software libre.
    """
    try:
        import ctranslate2
        n = ctranslate2.get_cuda_device_count()
    except Exception:  # noqa: BLE001
        n = 0
    if n == 0:
        return False, "No hay GPU NVIDIA compatible: se usa la CPU."
    import ctypes.util
    cublas = ctypes.util.find_library("cublas64_12")
    motivo = ("necesitaría cuBLAS/cuDNN de NVIDIA, que son software propietario"
              + ("" if cublas else " (y cublas64_12.dll no está instalado)"))
    return False, f"GPU NVIDIA detectada ({n}), pero no se usa: {motivo}. Se usa la CPU."


def nombre_gpu() -> str:
    """Nombre de la GPU según Windows (solo informativo; sin red)."""
    if sys.platform != "win32":
        return ""
    import subprocess
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "(Get-CimInstance Win32_VideoController | Where-Object Name -match 'NVIDIA').Name"],
            capture_output=True, text=True, timeout=8, creationflags=0x08000000)
        return out.stdout.strip().splitlines()[0] if out.stdout.strip() else ""
    except Exception:  # noqa: BLE001
        return ""
