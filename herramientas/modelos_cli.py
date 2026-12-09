"""Gestión manual de modelos desde la consola (alternativa a la ventana «Modelos»).

Uso (desde la carpeta del proyecto):
  .venv\\Scripts\\python herramientas\\modelos_cli.py listar
  .venv\\Scripts\\python herramientas\\modelos_cli.py urls whisper-small          (qué descargar a mano)
  .venv\\Scripts\\python herramientas\\modelos_cli.py ruta es fr                    (modelos para un par de idiomas)
  .venv\\Scripts\\python herramientas\\modelos_cli.py descargar whisper-small opus-mt-es-en   (necesita Internet)
  .venv\\Scripts\\python herramientas\\modelos_cli.py instalar-carpeta whisper-small C:\\Descargas\\small
  .venv\\Scripts\\python herramientas\\modelos_cli.py convertir opus-mt-es-en       (sin red; necesita .venv-conversor)
  .venv\\Scripts\\python herramientas\\modelos_cli.py verificar                     (comprueba hashes de lo instalado)
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import modelos, red  # noqa: E402
from app.idiomas import nombre  # noqa: E402
from app.modelos import ModeloASR, ModeloMT, tam_legible  # noqa: E402


def _buscar(man, mid):
    m = man.asr_por_id(mid) or man.mt_por_id(mid)
    if m is None:
        sys.exit(f"Modelo desconocido: {mid}. Usa «listar».")
    return m


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 0
    man = modelos.cargar_manifiesto()
    cmd, args = argv[0], argv[1:]
    if cmd == "listar":
        print("RECONOCIMIENTO DE VOZ")
        for m in man.asr:
            print(f"  {m.id:26} {tam_legible(m.tam_total):>9}  RAM~{m.ram_gb} GB  {m.licencia:10} "
                  f"{'INSTALADO' if m.instalado() else '-'}")
        print("TRADUCCIÓN")
        for m in man.traduccion:
            est = "INSTALADO" if m.instalado() else ("DESCARGADO (falta convertir)" if m.descargado() else "-")
            print(f"  {m.id:26} {tam_legible(m.tam_total):>9}  {m.licencia:10} {est:12} {m.descripcion_pares()}")
    elif cmd == "urls":
        for mid in args:
            m = _buscar(man, mid)
            destino = m.carpeta if isinstance(m, ModeloASR) else m.carpeta_original
            print(f"# {m.id} — licencia {m.licencia} ({m.licencia_fuente}) — revisión {m.revision}")
            print(f"# Guarda los archivos en: {destino}")
            for a in m.archivos:
                h = f"sha256={a.sha256}" if a.sha256 else f"git-sha1={a.git_sha1}"
                print(f"{modelos.url_archivo(m, a)}\n    {a.path}  {a.size} bytes  {h}")
    elif cmd == "ruta":
        o, d = args
        r = man.ruta(o, d)
        if not r:
            print(f"{nombre(o)} → {nombre(d)}: no disponible sin conexión.")
        else:
            for m, p in r:
                print(f"{m.id}  ({nombre(p.origen)} → {nombre(p.destino)})  {'instalado' if m.instalado() else 'falta'}")
    elif cmd == "descargar":
        red.establecer_sin_conexion(False)
        for mid in args:
            m = _buscar(man, mid)
            destino = m.carpeta if isinstance(m, ModeloASR) else m.carpeta_original
            print(f"Descargando {m.id} ({tam_legible(m.tam_total)}) desde huggingface.co/{m.repo} …")
            ultimo = [-1]

            def prog(f, h, t):
                pc = h * 100 // max(t, 1)
                if pc != ultimo[0] and pc % 5 == 0:
                    ultimo[0] = pc
                    print(f"  {pc:3d}%  {f}", flush=True)
            modelos.descargar(m, destino, prog, lambda: False)
            print("  hashes verificados.")
            if isinstance(m, ModeloMT) and modelos.conversor_disponible():
                modelos.convertir(m, lambda l: None)
                modelos.borrar_originales(m)
                print("  convertido a CTranslate2.")
        red.establecer_sin_conexion(True)
    elif cmd == "instalar-carpeta":
        m = _buscar(man, args[0])
        malos = modelos.instalar_desde_carpeta(m, Path(args[1]))
        print("Correcto: instalado y verificado." if not malos else "Fallan: " + ", ".join(malos))
        return 1 if malos else 0
    elif cmd == "convertir":
        for mid in args:
            m = _buscar(man, mid)
            if not isinstance(m, ModeloMT):
                sys.exit(f"{mid} no es un modelo de traducción.")
            modelos.convertir(m, print)
            modelos.borrar_originales(m)
            print(f"{mid}: convertido.")
    elif cmd == "verificar":
        lista = [_buscar(man, a) for a in args] or [m for m in man.asr + man.traduccion
                                                    if m.instalado() or getattr(m, "descargado", lambda: False)()]
        fallos = 0
        for m in lista:
            if isinstance(m, ModeloASR):
                malos = modelos.verificar_carpeta(m, m.carpeta)
            elif m.descargado():
                malos = modelos.verificar_carpeta(m, m.carpeta_original)
            else:
                print(f"{m.id}: convertido desde archivos verificados (originales borrados).")
                continue
            fallos += bool(malos)
            print(f"{m.id}: " + ("OK, todos los hashes coinciden" if not malos else "FALLAN " + ", ".join(malos)))
        return 1 if fallos else 0
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
