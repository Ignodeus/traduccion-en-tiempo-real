"""Genera modelos/manifiesto.json a partir de la API pública de Hugging Face.

Herramienta para MANTENEDORES (no la usa la aplicación). Requiere Internet.
Para cada repositorio aprobado:
  * fija la revisión (commit) actual,
  * lee la licencia declarada en la ficha del modelo y comprueba que no tiene acceso restringido,
  * anota tamaño y hash (SHA-256 para archivos LFS, SHA-1 de git para el resto) de cada archivo.

Si la licencia declarada no está en LICENCIAS_ACEPTADAS, el modelo se descarta.

Uso:  python herramientas\\generar_manifiesto.py
"""
from __future__ import annotations

import datetime as _dt
import json
import sys
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
SALIDA = RAIZ / "modelos" / "manifiesto.json"
API = "https://huggingface.co/api/models/"

LICENCIAS_ACEPTADAS = {"mit", "apache-2.0", "cc-by-4.0", "bsd-3-clause", "cc0-1.0"}
NOMBRE_LICENCIA = {"mit": "MIT", "apache-2.0": "Apache-2.0", "cc-by-4.0": "CC-BY-4.0",
                   "bsd-3-clause": "BSD-3-Clause", "cc0-1.0": "CC0-1.0"}

# --------------------------------------------------------------------------- ASR
ASR = [
    # id, repo, nombre, RAM aprox (GB, int8 CPU), velocidad, calidad, nota
    ("whisper-tiny", "Systran/faster-whisper-tiny", "Whisper tiny", 0.6, 5, 1,
     "Muy rápido, calidad baja. Solo para equipos muy limitados o pruebas."),
    ("whisper-base", "Systran/faster-whisper-base", "Whisper base", 0.8, 4, 2,
     "Rápido. Comete errores con acentos, nombres propios y euskera."),
    ("whisper-small", "Systran/faster-whisper-small", "Whisper small", 1.5, 3, 3,
     "Equilibrado. Recomendado para portátiles con 16 GB de RAM."),
    ("whisper-medium", "Systran/faster-whisper-medium", "Whisper medium", 3.0, 2, 4,
     "Mejor calidad; en CPU puede ir con retraso en equipos de 4 núcleos."),
    ("whisper-large-v3-turbo", "dropbox-dash/faster-whisper-large-v3-turbo", "Whisper large-v3-turbo", 3.5, 2, 5,
     "Alta calidad y más rápido que large-v3. Necesita CPU potente (8+ núcleos)."),
    ("whisper-large-v3", "Systran/faster-whisper-large-v3", "Whisper large-v3", 5.5, 1, 5,
     "Máxima calidad, muy lento en CPU. No recomendado para tiempo real sin GPU."),
]

# --------------------------------------------------------------------------- MT (OPUS-MT, Helsinki-NLP)
# repo -> lista de (origen, destino, prefijo de idioma o None)
MT = {
    "Helsinki-NLP/opus-mt-en-es": [("en", "es", None)],
    "Helsinki-NLP/opus-mt-es-en": [("es", "en", None)],
    "Helsinki-NLP/opus-mt-en-fr": [("en", "fr", None)],
    "Helsinki-NLP/opus-mt-fr-en": [("fr", "en", None)],
    "Helsinki-NLP/opus-mt-en-de": [("en", "de", None)],
    "Helsinki-NLP/opus-mt-de-en": [("de", "en", None)],
    "Helsinki-NLP/opus-mt-en-it": [("en", "it", None)],
    "Helsinki-NLP/opus-mt-it-en": [("it", "en", None)],
    "Helsinki-NLP/opus-mt-en-eu": [("en", "eu", None)],
    "Helsinki-NLP/opus-mt-eu-en": [("eu", "en", None)],
    "Helsinki-NLP/opus-mt-en-ROMANCE": [("en", "pt", ">>pt<<")],
    "Helsinki-NLP/opus-mt-ROMANCE-en": [("pt", "en", None)],
    "Helsinki-NLP/opus-mt-es-fr": [("es", "fr", None)],
    "Helsinki-NLP/opus-mt-fr-es": [("fr", "es", None)],
    "Helsinki-NLP/opus-mt-es-de": [("es", "de", None)],
    "Helsinki-NLP/opus-mt-de-es": [("de", "es", None)],
    "Helsinki-NLP/opus-mt-es-it": [("es", "it", None)],
    "Helsinki-NLP/opus-mt-it-es": [("it", "es", None)],
    "Helsinki-NLP/opus-mt-es-eu": [("es", "eu", None)],
    "Helsinki-NLP/opus-mt-eu-es": [("eu", "es", None)],
    "Helsinki-NLP/opus-mt-fr-de": [("fr", "de", None)],
    "Helsinki-NLP/opus-mt-de-fr": [("de", "fr", None)],
    "Helsinki-NLP/opus-mt-de-it": [("de", "it", None)],
    "Helsinki-NLP/opus-mt-it-de": [("it", "de", None)],
    "Helsinki-NLP/opus-mt-it-fr": [("it", "fr", None)],
    "Helsinki-NLP/opus-mt-de-eu": [("de", "eu", None)],
    "Helsinki-NLP/opus-mt-eu-de": [("eu", "de", None)],
    "Helsinki-NLP/opus-mt-itc-itc": [
        ("es", "pt", ">>por<<"), ("pt", "es", ">>spa<<"),
        ("fr", "pt", ">>por<<"), ("pt", "fr", ">>fra<<"),
        ("it", "pt", ">>por<<"), ("pt", "it", ">>ita<<"),
    ],
}

ARCHIVOS_ASR = {"config.json", "model.bin", "tokenizer.json", "vocabulary.txt", "vocabulary.json",
                "preprocessor_config.json", "README.md"}
ARCHIVOS_MT = {"config.json", "generation_config.json", "source.spm", "target.spm", "vocab.json",
               "tokenizer_config.json", "special_tokens_map.json", "README.md"}


def _get(url: str):
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def _info(repo: str) -> dict:
    d = _get(API + repo)
    lic = ((d.get("cardData") or {}).get("license") or "").lower()
    if d.get("gated"):
        raise ValueError(f"{repo}: acceso restringido (gated)")
    if lic not in LICENCIAS_ACEPTADAS:
        raise ValueError(f"{repo}: licencia '{lic}' no aceptada o no declarada")
    tree = _get(f"{API}{repo}/tree/{d['sha']}")
    return {"sha": d["sha"], "licencia": NOMBRE_LICENCIA[lic], "tree": tree}


def _files(tree: list, wanted: set, weights: tuple[str, ...] = ()) -> list:
    out = []
    names = {t["path"] for t in tree}
    weight = next((w for w in weights if w in names), None)
    for t in tree:
        p = t["path"]
        if t.get("type") != "file" or (p not in wanted and p != weight):
            continue
        e = {"path": p, "size": t["size"]}
        if t.get("lfs"):
            e["sha256"] = t["lfs"]["oid"]
        else:
            e["git_sha1"] = t["oid"]
        out.append(e)
    if weights and weight is None:
        raise ValueError("no se encontraron pesos")
    return sorted(out, key=lambda e: e["path"])


def main() -> int:
    manifest = {
        "formato": 1,
        "generado": _dt.date.today().isoformat(),
        "nota": "Generado por herramientas/generar_manifiesto.py. Hashes: sha256 (archivos LFS) o git_sha1 (blob de git).",
        "asr": [],
        "traduccion": [],
    }
    for mid, repo, nombre, ram, vel, cal, nota in ASR:
        try:
            i = _info(repo)
            files = _files(i["tree"], ARCHIVOS_ASR)
        except Exception as e:  # noqa: BLE001
            print("DESCARTADO", e, file=sys.stderr)
            continue
        manifest["asr"].append({
            "id": mid, "nombre": nombre, "repo": repo, "revision": i["sha"],
            "licencia": i["licencia"],
            "licencia_fuente": f"https://huggingface.co/{repo}",
            "licencia_pesos_origen": "OpenAI Whisper: código y pesos bajo MIT (https://github.com/openai/whisper#license)",
            "ram_gb": ram, "velocidad": vel, "calidad": cal, "nota": nota,
            "archivos": files,
        })
        print("ok", repo, i["licencia"])
    for repo, pares in MT.items():
        try:
            i = _info(repo)
            files = _files(i["tree"], ARCHIVOS_MT, ("model.safetensors", "pytorch_model.bin"))
        except Exception as e:  # noqa: BLE001
            print("DESCARTADO", e, file=sys.stderr)
            continue
        manifest["traduccion"].append({
            "id": repo.split("/")[1], "repo": repo, "revision": i["sha"],
            "licencia": i["licencia"],
            "licencia_fuente": f"https://huggingface.co/{repo}",
            "atribucion": "OPUS-MT, Language Technology Research Group, Universidad de Helsinki (Tiedemann y Thottingal, 2020)",
            "pares": [{"origen": s, "destino": t, "prefijo": p} for s, t, p in pares],
            "archivos": files,
        })
        print("ok", repo, i["licencia"])
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    SALIDA.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Escrito", SALIDA)
    return 0


if __name__ == "__main__":
    sys.exit(main())
