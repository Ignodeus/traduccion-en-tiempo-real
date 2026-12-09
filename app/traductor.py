"""Traducción local con modelos OPUS-MT convertidos a CTranslate2 (CPU, int8).

Sin red: solo lee los modelos ya instalados en modelos/traduccion/<id>/ct2.
Si no hay modelo directo, traduce pasando por inglés (si ambos modelos están instalados).
"""
from __future__ import annotations

import threading
from collections import OrderedDict

from . import concordancia
from .glosario import Glosario
from .modelos import Manifiesto, ModeloMT, Par
from .transcripcion import dividir_frases


class SinModelo(Exception):
    pass


class _Cargado:
    def __init__(self, modelo: ModeloMT, hilos: int) -> None:
        import ctranslate2
        import sentencepiece as spm
        d = modelo.carpeta_ct2
        self.translator = ctranslate2.Translator(str(d), device="cpu", compute_type="int8",
                                                 inter_threads=1, intra_threads=hilos)
        self.sp_src = spm.SentencePieceProcessor(model_file=str(d / "source.spm"))
        self.sp_tgt = spm.SentencePieceProcessor(model_file=str(d / "target.spm"))

    def traducir(self, frases: list[str], par: Par) -> list[str]:
        if not frases:
            return []
        lotes = []
        for f in frases:
            toks = self.sp_src.encode(f, out_type=str)[:400]
            if par.prefijo:
                toks = [par.prefijo] + toks
            lotes.append(toks + ["</s>"])
        res = self.translator.translate_batch(
            lotes, beam_size=2, max_decoding_length=512, repetition_penalty=1.1,
            no_repeat_ngram_size=4)
        out = []
        for r in res:
            toks = [t for t in r.hypotheses[0] if not (t.startswith(">>") and t.endswith("<<"))]
            out.append(self.sp_tgt.decode(toks).strip())
        return out


class Traductor:
    def __init__(self, manifiesto: Manifiesto, glosario: Glosario, hilos: int = 2, max_cargados: int = 3) -> None:
        self.man = manifiesto
        self.glosario = glosario
        self.hilos = hilos
        self._max = max_cargados
        self._cache: OrderedDict[str, _Cargado] = OrderedDict()
        self._lock = threading.Lock()

    def _obtener(self, modelo: ModeloMT) -> _Cargado:
        with self._lock:
            c = self._cache.get(modelo.id)
            if c is not None:
                self._cache.move_to_end(modelo.id)
                return c
        c = _Cargado(modelo, self.hilos)
        with self._lock:
            self._cache[modelo.id] = c
            while len(self._cache) > self._max:
                self._cache.popitem(last=False)
        return c

    def descargar_de_memoria(self) -> None:
        with self._lock:
            self._cache.clear()

    def disponible(self, origen: str, destino: str) -> bool:
        return origen == destino or self.man.ruta_instalada(origen, destino) is not None

    def descripcion_ruta(self, origen: str, destino: str) -> str:
        if origen == destino:
            return "sin traducción (mismo idioma)"
        r = self.man.ruta_instalada(origen, destino)
        if not r:
            return "sin modelo instalado"
        return " + ".join(m.id for m, _ in r)

    def traducir(self, texto: str, origen: str, destino: str) -> str:
        texto = texto.strip()
        if not texto or origen == destino:
            return texto
        ruta = self.man.ruta_instalada(origen, destino)
        if not ruta:
            raise SinModelo(f"No hay modelo local instalado para {origen}→{destino}.")
        # Términos escritos a mano: se fuerzan siempre. Términos de vocabularios por asignatura: solo
        # si el modelo no los ha traducido ya como indica la lista (así se conserva su gramática).
        presentes = self.glosario.presentes(texto, destino, origen)
        forzados = [e for e in presentes if not e.vocabulario]
        salida = self._traducir_protegiendo(texto, ruta, forzados, destino)
        faltan = [e for e in presentes if e.vocabulario and e.traduccion.strip()
                  and not Glosario._patron(e.traduccion).search(salida)]
        if faltan:
            # se fijan también los términos que ya estaban bien, para que no cambien en la nueva pasada
            de_vocab = [e for e in presentes if e.vocabulario and e.traduccion.strip()]
            salida = self._traducir_protegiendo(texto, ruta, forzados + de_vocab, destino)
            salida = concordancia.ajustar(salida, [e.traduccion for e in de_vocab], destino)
        salida = self.glosario.corregir_en_texto(salida, destino, origen, forzados)
        if salida and texto[0].isupper() and salida[0].islower():
            salida = salida[0].upper() + salida[1:]       # término del glosario al principio de la frase
        return salida

    def _traducir_protegiendo(self, texto: str, ruta, entradas: list, destino: str) -> str:
        protegido, finales = self.glosario.proteger(texto, destino, entradas=entradas)
        frases = dividir_frases(protegido) or [protegido]
        for modelo, par in ruta:
            frases = self._obtener(modelo).traducir(frases, par)
        return Glosario.restaurar(" ".join(f for f in frases if f), finales)
