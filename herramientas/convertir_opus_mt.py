"""Convierte un modelo OPUS-MT (formato Transformers/Marian) descargado localmente a CTranslate2 int8.

Se ejecuta con el entorno del conversor (.venv-conversor), que incluye PyTorch y Transformers.
No usa Internet: lee solo la carpeta indicada.

Uso: python convertir_opus_mt.py <carpeta_modelo_original> <carpeta_salida>
"""
import os
import sys

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    origen, salida = sys.argv[1], sys.argv[2]
    import ctranslate2
    from ctranslate2.converters import TransformersConverter

    copiar = [f for f in ("source.spm", "target.spm", "README.md") if os.path.exists(os.path.join(origen, f))]
    print("Convirtiendo", origen, "->", salida, "(int8)", flush=True)
    conv = TransformersConverter(origen, copy_files=copiar, low_cpu_mem_usage=True)
    conv.convert(salida, quantization="int8", force=True)
    print("CTranslate2", ctranslate2.__version__, "conversión terminada", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
