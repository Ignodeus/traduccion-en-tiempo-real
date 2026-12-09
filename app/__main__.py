"""Punto de entrada: python -m app"""
import sys

from . import red  # noqa: F401  (activa el bloqueo de red antes de importar nada más)


def _rutas_dll() -> None:
    """ctranslate2 (compilado sin MKL) usa el OpenMP de Visual C++ (vcomp140.dll). PySide6 ya
    incluye esa DLL: se añade su carpeta por si el equipo no tiene el Visual C++ Redistributable."""
    import os
    from importlib.util import find_spec
    for paquete in ("PySide6", "shiboken6"):
        spec = find_spec(paquete)
        if spec and spec.submodule_search_locations and hasattr(os, "add_dll_directory"):
            for carpeta in spec.submodule_search_locations:
                if os.path.isfile(os.path.join(carpeta, "vcomp140.dll")):
                    os.add_dll_directory(carpeta)
                    return


def main() -> int:
    _rutas_dll()
    try:
        from .ui.ventana import ejecutar
    except ImportError as e:
        print("Faltan dependencias. Ejecuta iniciar.bat para instalarlas.\n", e, file=sys.stderr)
        return 1
    return ejecutar()


if __name__ == "__main__":
    sys.exit(main())
