"""Gestión de modelos: manifiesto aprobado, estado de instalación, descarga explícita,
verificación de hashes y conversión de modelos de traducción a CTranslate2.

La aplicación solo descarga los archivos listados en modelos/manifiesto.json, desde la
revisión (commit) fijada y comprobando el hash de cada archivo.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import paths, red

MARCA = ".verificado.json"
HF = "https://huggingface.co"


class Cancelado(Exception):
    pass


@dataclass
class Archivo:
    path: str
    size: int
    sha256: str | None = None
    git_sha1: str | None = None


@dataclass
class ModeloASR:
    id: str
    nombre: str
    repo: str
    revision: str
    licencia: str
    licencia_fuente: str
    ram_gb: float
    velocidad: int
    calidad: int
    nota: str
    archivos: list[Archivo]

    @property
    def carpeta(self) -> Path:
        return paths.MODELOS_ASR / self.id

    @property
    def tam_total(self) -> int:
        return sum(a.size for a in self.archivos)

    def instalado(self) -> bool:
        return _marca_ok(self.carpeta, self.revision)


@dataclass
class Par:
    origen: str
    destino: str
    prefijo: str | None


@dataclass
class ModeloMT:
    id: str
    repo: str
    revision: str
    licencia: str
    licencia_fuente: str
    atribucion: str
    pares: list[Par]
    archivos: list[Archivo]

    @property
    def carpeta(self) -> Path:
        return paths.MODELOS_MT / self.id

    @property
    def carpeta_original(self) -> Path:
        return self.carpeta / "original"

    @property
    def carpeta_ct2(self) -> Path:
        return self.carpeta / "ct2"

    @property
    def tam_total(self) -> int:
        return sum(a.size for a in self.archivos)

    def descargado(self) -> bool:
        return _marca_ok(self.carpeta_original, self.revision)

    def instalado(self) -> bool:
        return _marca_ok(self.carpeta_ct2, self.revision) and (self.carpeta_ct2 / "model.bin").exists()

    def descripcion_pares(self) -> str:
        from .idiomas import nombre
        return ", ".join(f"{nombre(p.origen)} → {nombre(p.destino)}" for p in self.pares)


@dataclass
class Manifiesto:
    asr: list[ModeloASR] = field(default_factory=list)
    traduccion: list[ModeloMT] = field(default_factory=list)

    def asr_por_id(self, mid: str | None) -> ModeloASR | None:
        return next((m for m in self.asr if m.id == mid), None)

    def mt_por_id(self, mid: str) -> ModeloMT | None:
        return next((m for m in self.traduccion if m.id == mid), None)

    def asr_instalados(self) -> set[str]:
        return {m.id for m in self.asr if m.instalado()}

    # ------------------------------------------------------------- rutas de traducción
    def modelo_directo(self, origen: str, destino: str) -> tuple[ModeloMT, Par] | None:
        for m in self.traduccion:
            for p in m.pares:
                if p.origen == origen and p.destino == destino:
                    return m, p
        return None

    def ruta(self, origen: str, destino: str) -> list[tuple[ModeloMT, Par]] | None:
        """Modelos necesarios para traducir origen→destino (directo o pasando por inglés)."""
        d = self.modelo_directo(origen, destino)
        if d:
            return [d]
        if "en" not in (origen, destino):
            a = self.modelo_directo(origen, "en")
            b = self.modelo_directo("en", destino)
            if a and b:
                return [a, b]
        return None

    def ruta_instalada(self, origen: str, destino: str) -> list[tuple[ModeloMT, Par]] | None:
        """Como ruta(), pero solo con modelos ya instalados (prefiere el directo)."""
        d = self.modelo_directo(origen, destino)
        if d and d[0].instalado():
            return [d]
        if "en" not in (origen, destino):
            a = self.modelo_directo(origen, "en")
            b = self.modelo_directo("en", destino)
            if a and b and a[0].instalado() and b[0].instalado():
                return [a, b]
        return None


def cargar_manifiesto() -> Manifiesto:
    datos = json.loads(paths.MANIFIESTO.read_text(encoding="utf-8"))
    man = Manifiesto()
    for d in datos.get("asr", []):
        man.asr.append(ModeloASR(
            id=d["id"], nombre=d["nombre"], repo=d["repo"], revision=d["revision"],
            licencia=d["licencia"], licencia_fuente=d["licencia_fuente"], ram_gb=d["ram_gb"],
            velocidad=d["velocidad"], calidad=d["calidad"], nota=d["nota"],
            archivos=[Archivo(**a) for a in d["archivos"]]))
    for d in datos.get("traduccion", []):
        man.traduccion.append(ModeloMT(
            id=d["id"], repo=d["repo"], revision=d["revision"], licencia=d["licencia"],
            licencia_fuente=d["licencia_fuente"], atribucion=d.get("atribucion", ""),
            pares=[Par(**p) for p in d["pares"]],
            archivos=[Archivo(**a) for a in d["archivos"]]))
    return man


# ---------------------------------------------------------------------------- hashes
def hash_archivo(ruta: Path, arch: Archivo, progreso: Callable[[int], None] | None = None) -> bool:
    if not ruta.exists() or ruta.stat().st_size != arch.size:
        return False
    if arch.sha256:
        h = hashlib.sha256()
        esperado = arch.sha256
    else:
        h = hashlib.sha1()
        h.update(f"blob {arch.size}\0".encode())
        esperado = arch.git_sha1
    with open(ruta, "rb") as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b)
            if progreso:
                progreso(len(b))
    return h.hexdigest() == esperado


def _marca_ok(carpeta: Path, revision: str) -> bool:
    try:
        d = json.loads((carpeta / MARCA).read_text(encoding="utf-8"))
        return d.get("revision") == revision
    except (OSError, ValueError):
        return False


def _escribir_marca(carpeta: Path, modelo, extra: dict | None = None) -> None:
    d = {"repo": modelo.repo, "revision": modelo.revision, "licencia": modelo.licencia,
         "archivos": [a.__dict__ for a in modelo.archivos]}
    if extra:
        d.update(extra)
    (carpeta / MARCA).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def url_archivo(modelo, arch: Archivo) -> str:
    return f"{HF}/{modelo.repo}/resolve/{modelo.revision}/{arch.path}"


def verificar_carpeta(modelo, carpeta: Path, progreso: Callable[[int], None] | None = None) -> list[str]:
    """Devuelve la lista de archivos que faltan o no coinciden con el hash."""
    malos = []
    for a in modelo.archivos:
        if not hash_archivo(carpeta / a.path, a, progreso):
            malos.append(a.path)
    return malos


# ---------------------------------------------------------------------------- descarga
def descargar(modelo, carpeta: Path, progreso: Callable[[str, int, int], None],
              cancelado: Callable[[], bool]) -> None:
    """Descarga y verifica los archivos del modelo. Solo se llama a petición del usuario."""
    red.exigir_red()
    carpeta.mkdir(parents=True, exist_ok=True)
    total = modelo.tam_total
    hecho = 0
    for a in modelo.archivos:
        destino = carpeta / a.path
        if hash_archivo(destino, a):
            hecho += a.size
            progreso(a.path, hecho, total)
            continue
        parcial = destino.with_name(destino.name + ".part")
        req = urllib.request.Request(url_archivo(modelo, a))
        try:
            with urllib.request.urlopen(req, timeout=60) as r, open(parcial, "wb") as f:
                while True:
                    if cancelado():
                        raise Cancelado()
                    b = r.read(1 << 18)
                    if not b:
                        break
                    f.write(b)
                    hecho += len(b)
                    progreso(a.path, hecho, total)
        except Cancelado:
            parcial.unlink(missing_ok=True)
            raise
        if not hash_archivo(parcial, a):
            parcial.unlink(missing_ok=True)
            raise ValueError(f"El archivo {a.path} no coincide con el hash del manifiesto. "
                             "Se ha descartado. Vuelve a intentarlo.")
        os.replace(parcial, destino)
    _escribir_marca(carpeta, modelo)


def instalar_desde_carpeta(modelo, origen: Path) -> list[str]:
    """Instalación manual: copia y verifica archivos descargados a mano en «origen»."""
    destino = modelo.carpeta if isinstance(modelo, ModeloASR) else modelo.carpeta_original
    destino.mkdir(parents=True, exist_ok=True)
    for a in modelo.archivos:
        src = origen / a.path
        if src.exists() and src.resolve() != (destino / a.path).resolve():
            shutil.copy2(src, destino / a.path)
    malos = verificar_carpeta(modelo, destino)
    if not malos:
        _escribir_marca(destino, modelo)
    return malos


# ---------------------------------------------------------------------------- conversión
def conversor_disponible() -> bool:
    return paths.VENV_CONVERSOR_PY.exists()


def convertir(modelo: ModeloMT, registro: Callable[[str], None]) -> None:
    """Convierte el modelo descargado (Transformers/Marian) a CTranslate2 int8.

    Se ejecuta en un proceso aparte con el entorno «.venv-conversor» (PyTorch + Transformers),
    que solo hace falta durante la instalación de modelos. No usa la red.
    """
    if not modelo.descargado():
        raise RuntimeError("Primero hay que descargar el modelo.")
    if not conversor_disponible():
        raise RuntimeError("Falta el conversor. Ejecuta «instalar_conversor.bat» (una sola vez, con Internet).")
    salida = modelo.carpeta_ct2
    tmp = modelo.carpeta / "ct2_tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    env = dict(os.environ, PYTHONIOENCODING="utf-8", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
    cmd = [str(paths.VENV_CONVERSOR_PY), "-I", str(paths.SCRIPT_CONVERSOR),
           str(modelo.carpeta_original), str(tmp)]
    flags = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
                         text=True, encoding="utf-8", errors="replace", creationflags=flags)
    assert p.stdout is not None
    for linea in p.stdout:
        registro(linea.rstrip())
    if p.wait() != 0 or not (tmp / "model.bin").exists():
        shutil.rmtree(tmp, ignore_errors=True)
        raise RuntimeError("La conversión ha fallado. Revisa el registro.")
    shutil.rmtree(salida, ignore_errors=True)
    tmp.rename(salida)
    _escribir_marca(salida, modelo, {"convertido": "CTranslate2 int8"})


def borrar(modelo) -> None:
    shutil.rmtree(modelo.carpeta, ignore_errors=True)


def borrar_originales(modelo: ModeloMT) -> None:
    """Tras convertir, los pesos originales (≈300 MB) ya no son necesarios."""
    for a in modelo.archivos:
        if a.path in ("pytorch_model.bin", "model.safetensors"):
            (modelo.carpeta_original / a.path).unlink(missing_ok=True)
    (modelo.carpeta_original / MARCA).unlink(missing_ok=True)


def tam_legible(n: float) -> str:
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024 or u == "GB":
            return f"{n:.0f} {u}" if u in ("B", "KB") else f"{n:.1f} {u}"
        n /= 1024
    return f"{n:.1f} GB"
