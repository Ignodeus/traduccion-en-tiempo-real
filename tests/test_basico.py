"""Pruebas sin audio ni modelos (se ejecutan con: .venv\\Scripts\\python -m unittest)."""
import socket
import unittest

from app import exportar, red
from app.glosario import Entrada, Glosario
from app.modelos import cargar_manifiesto
from app.transcripcion import Segmento, dividir_frases, es_alucinacion, quitar_solape, termina_frase


class TestFrases(unittest.TestCase):
    def test_dividir(self):
        t = "Buenos días a todos. Hoy hablamos del Dr. Pérez. ¿Alguna pregunta? Sí, claro"
        self.assertEqual(dividir_frases(t),
                         ["Buenos días a todos.", "Hoy hablamos del Dr. Pérez.", "¿Alguna pregunta?", "Sí, claro"])

    def test_solape(self):
        self.assertEqual(quitar_solape("vamos a ver la energía de las plantas", "de las plantas y cómo crecen"),
                         "y cómo crecen")
        self.assertEqual(quitar_solape("hola", "adiós amigo"), "adiós amigo")

    def test_fin_frase(self):
        self.assertTrue(termina_frase("Hola."))
        self.assertTrue(termina_frase("¿Qué tal?"))
        self.assertFalse(termina_frase("y entonces"))

    def test_alucinaciones(self):
        self.assertTrue(es_alucinacion("Subtítulos realizados por la comunidad de Amara.org"))
        self.assertFalse(es_alucinacion("La célula tiene núcleo."))


class TestExportar(unittest.TestCase):
    def test_srt_y_txt(self):
        segs = [Segmento(0.5, 2.25, "mic", "Hola a todos.", "es", "Hello everyone.", "ok"),
                Segmento(3661.0, 3662.5, "sistema", "Adiós.", "es", "Goodbye.", "ok")]
        srt = exportar.a_srt(segs, "traduccion")
        self.assertIn("1\n00:00:00,500 --> 00:00:02,250\nHello everyone.", srt)
        self.assertIn("2\n01:01:01,000 --> 01:01:02,500\nGoodbye.", srt)
        txt = exportar.a_txt(segs)
        self.assertIn("[00:00:00 - 00:00:02] (Micrófono, Español)", txt)
        self.assertIn("→ Goodbye.", txt)


class TestGlosario(unittest.TestCase):
    def test_proteger_restaurar(self):
        g = Glosario()
        g.reemplazar([Entrada("ciclo de Krebs", "Krebs cycle", "en"), Entrada("Martínez")])
        prot, finales = g.proteger("Hoy la profesora Martínez explica el ciclo de Krebs.", "en")
        self.assertNotIn("Krebs", prot)
        self.assertEqual(finales, ["Krebs cycle", "Martínez"])
        salida = Glosario.restaurar("Today professor ZX1XZ explains the ZX0XZ.", finales)
        self.assertEqual(salida, "Today professor Martínez explains the Krebs cycle.")
        # no se aplica a otro idioma de destino
        _, f2 = g.proteger("el ciclo de Krebs", "fr")
        self.assertEqual(f2, [])


class TestRed(unittest.TestCase):
    def test_bloqueo(self):
        red.establecer_sin_conexion(True)
        with self.assertRaises(red.RedBloqueada):
            socket.create_connection(("example.com", 443), timeout=2)
        with self.assertRaises(red.RedBloqueada):
            red.exigir_red()


class TestManifiesto(unittest.TestCase):
    def test_rutas(self):
        m = cargar_manifiesto()
        self.assertTrue(all(x.licencia in ("MIT", "Apache-2.0", "CC-BY-4.0") for x in m.asr + m.traduccion))
        idiomas = ["es", "en", "fr", "de", "eu", "it", "pt"]
        for o in idiomas:
            for d in idiomas:
                if o != d:
                    self.assertIsNotNone(m.ruta(o, d), f"sin ruta {o}->{d}")
        self.assertEqual(len(m.ruta("es", "en")), 1)
        self.assertEqual(len(m.ruta("pt", "de")), 2)   # pasa por inglés


class TestSegmentador(unittest.TestCase):
    def test_corte_forzado_con_solape(self):
        import numpy as np
        from app.reconocedor import SOLAPE, Segmentador
        from app.vad import VadEnergia
        frags = []
        t = [0.0]
        seg = Segmentador("mic", lambda: t[0], frags.append, max_frase_s=4)
        seg.vad = VadEnergia()
        seg.provisional = False
        rng = np.random.default_rng(1)
        audio = np.concatenate([np.zeros(16000, np.float32),
                                (0.2 * rng.standard_normal(16000 * 11)).astype(np.float32),
                                np.zeros(16000 * 2, np.float32)])
        for i in range(0, len(audio), 1600):
            t[0] = (i + 1600) / 16000
            seg.alimentar(audio[i:i + 1600])
        seg.vaciar()
        self.assertGreaterEqual(len(frags), 3)
        self.assertTrue(all(f.final for f in frags))
        for prev, sig in zip(frags, frags[1:]):
            # el bloque siguiente empieza SOLAPE s antes del corte y lo indica
            self.assertTrue(prev.corte_forzado)
            self.assertAlmostEqual(sig.solape_inicio, SOLAPE, places=2)
            self.assertAlmostEqual(sig.inicio, prev.fin - SOLAPE, places=2)
            # el audio solapado es idéntico
            n = int(SOLAPE * 16000)
            np.testing.assert_array_equal(prev.audio[-n:], sig.audio[:n])


class TestIdiomasPorDefecto(unittest.TestCase):
    def test_por_modo(self):
        from app.configuracion import Configuracion
        c = Configuracion()
        self.assertFalse(c.traducir)
        self.assertEqual(c.idioma_origen, "es")            # solo transcripción: español
        c.traducir = True
        self.assertEqual((c.idioma_origen, c.idioma_destino), ("en", "es"))   # traducción: inglés → español
        c.idioma_origen = "fr"                              # el usuario elige otro idioma en modo Traducción
        c.traducir = False
        self.assertEqual(c.idioma_origen, "es")             # la transcripción conserva el suyo
        c.idioma_origen = "de"
        c.traducir = True
        self.assertEqual(c.idioma_origen, "fr")

    def test_migracion_configuracion_antigua(self):
        import json
        import tempfile
        from pathlib import Path
        from unittest import mock
        from app import configuracion, paths
        with tempfile.TemporaryDirectory() as d:
            ruta = Path(d) / "configuracion.json"
            ruta.write_text(json.dumps({"idioma_origen": "auto", "idioma_destino": "en", "tam_letra": 18}),
                            encoding="utf-8")
            with mock.patch.object(paths, "CONFIG", ruta):
                c = configuracion.Configuracion.cargar()
        self.assertEqual((c.idioma_transcripcion, c.idioma_origen_traduccion, c.idioma_destino), ("es", "en", "es"))
        self.assertEqual(c.tam_letra, 18)                   # el resto de ajustes se conserva


class TestVocabularios(unittest.TestCase):
    def test_entradas_por_idioma(self):
        from app import vocabularios
        v = next(x for x in vocabularios.listar() if x.id == "electricidad")
        es = {e.termino: e for e in vocabularios.entradas(v, "es")}
        self.assertEqual(es["electroimán"].traduccion, "electromagnet")
        self.assertEqual(es["electroimanes"].traduccion, "electromagnets")      # plural
        self.assertEqual((es["bobina"].idioma, es["bobina"].idioma_destino, es["bobina"].vocabulario),
                         ("es", "en", "electricidad"))
        en = {e.termino: e for e in vocabularios.entradas(v, "en")}
        self.assertEqual(en["coil"].traduccion, "bobina")
        self.assertNotIn("turn", en)                                              # palabra inglesa demasiado común
        self.assertIn("espira", es)

    def test_todos_los_vocabularios_validos(self):
        from app import vocabularios
        vs = vocabularios.listar()
        self.assertGreaterEqual(len(vs), 9)
        for v in vs:
            for t in v.terminos:
                self.assertTrue(t["es"].strip() and t["en"].strip(), (v.id, t))

    def test_contexto_por_idioma_y_prioridad(self):
        from app import vocabularios
        from app.glosario import Entrada, Glosario
        g = Glosario()
        g.reemplazar([Entrada("Martínez")])
        v = next(x for x in vocabularios.listar() if x.id == "electricidad")
        g.anadir_vocabulario(vocabularios.entradas(v, "es"))
        g.anadir_vocabulario(vocabularios.entradas(v, "en"))
        ctx_es = g.texto_contexto("es")
        self.assertTrue(ctx_es.startswith("Martínez, electroimán"))             # manuales primero
        self.assertNotIn("coil", ctx_es)                                           # no mezcla idiomas
        self.assertIn("coil", g.texto_contexto("en"))
        self.assertEqual(g.texto_contexto(None), "Martínez")                      # automático: solo manuales
        self.assertLessEqual(len(ctx_es), 400)
        txt, fin = g.proteger("La bobina del estator", "en", "es")
        self.assertEqual(sorted(fin), ["coil", "stator"])
        txt, fin = g.proteger("The coil", "es", "en")
        self.assertEqual(fin, ["bobina"])
        g.quitar_vocabulario("electricidad", "en")
        self.assertNotIn("coil", g.texto_contexto("en"))


if __name__ == "__main__":
    unittest.main()
