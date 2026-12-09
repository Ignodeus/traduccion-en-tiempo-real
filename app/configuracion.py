"""Configuración persistente (JSON local en datos/configuracion.json)."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields

from . import paths


@dataclass
class Configuracion:
    microfono_id: str | None = None
    salida_id: str | None = None
    usar_microfono: bool = True
    usar_sistema: bool = False
    # Idiomas por defecto según el modo (el usuario puede elegir otros; cada modo recuerda el suyo):
    #   solo transcripción → se habla español
    #   modo Traducción    → se habla inglés y se traduce a español
    idioma_transcripcion: str = "es"        # idioma hablado cuando NO se traduce («auto» = detectar)
    idioma_origen_traduccion: str = "en"    # idioma hablado en modo Traducción
    idioma_destino: str = "es"              # idioma al que se traduce
    traducir: bool = False                  # la traducción solo se ejecuta si el usuario la activa
    modelo_asr: str | None = None          # None = recomendado automáticamente
    hilos_cpu: int = 0                      # 0 = automático
    haz_busqueda: int = 1                   # beam size (1 = más rápido)
    silencio_fin_ms: int = 700              # pausa que cierra una frase
    max_frase_s: float = 14.0               # corte forzado de frases muy largas
    umbral_vad: float = 0.5
    mostrar_provisional: bool = True
    sin_conexion: bool = True
    tam_letra: int = 15
    extra: dict = field(default_factory=dict)

    @property
    def idioma_origen(self) -> str:
        """Idioma hablado del modo activo."""
        return self.idioma_origen_traduccion if self.traducir else self.idioma_transcripcion

    @idioma_origen.setter
    def idioma_origen(self, valor: str) -> None:
        if self.traducir:
            self.idioma_origen_traduccion = valor
        else:
            self.idioma_transcripcion = valor

    @classmethod
    def cargar(cls) -> "Configuracion":
        try:
            datos = json.loads(paths.CONFIG.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        validos = {f.name for f in fields(cls)}
        if "idioma_transcripcion" not in datos:
            # configuración de una versión anterior (un solo idioma de origen): se aplican los nuevos
            # valores por defecto de idiomas (es; en → es)
            datos.pop("idioma_destino", None)
        return cls(**{k: v for k, v in datos.items() if k in validos})

    def guardar(self) -> None:
        paths.DATOS.mkdir(parents=True, exist_ok=True)
        tmp = paths.CONFIG.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(paths.CONFIG)
