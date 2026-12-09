"""Ajuste de artículos delante de los términos del glosario insertados en una traducción.

Al proteger un término con un marcador, el modelo de traducción no conoce su género ni su número
y puede escribir «el velocidad de avance» o «a electromagnet». Aquí se corrige el artículo que
precede a cada término insertado. Es una regla sencilla (no un analizador gramatical): solo toca
el artículo inmediatamente anterior al término.
"""
from __future__ import annotations

import re

# Sustantivos masculinos terminados en -a (excepciones a la regla general)
_MASC_A = {"día", "mapa", "problema", "sistema", "programa", "tema", "esquema", "diagrama", "clima", "idioma",
           "planeta", "teorema", "dilema", "axioma", "prisma", "poema", "plasma", "cometa", "sofá", "magma"}
_FEM_OTRAS = {"mano", "foto", "moto", "radio", "flor", "red", "ley", "luz", "piel", "sal", "miel", "torre", "base",
              "fase", "frecuencia", "fuente", "corriente", "clave", "llave", "nube", "carne", "leche", "muerte"}
_TERM_FEM = ("a", "ión", "ion", "dad", "tad", "tud", "umbre", "sis", "itis")


def _genero_numero_es(termino: str) -> tuple[str, bool]:
    """('m'|'f', plural) según la primera palabra del término (regla aproximada)."""
    nucleo = termino.split()[0].lower()
    if nucleo.endswith("sis") or nucleo.endswith("itis"):
        return "f", False
    if nucleo.endswith("us"):
        return "m", False
    plural = nucleo.endswith("s") and len(nucleo) > 3
    singular = nucleo
    if plural:
        # «imanes» → «iman», «finales» → «final», «redes» → «red»; pero «fases» → «fase», «bobinas» → «bobina»
        if nucleo.endswith("es") and nucleo[-3] in "lnrdzjy":
            singular = nucleo[:-2]
        else:
            singular = nucleo[:-1]
    sin_tilde = singular.translate(str.maketrans("áéíóú", "aeiou"))
    if singular in _MASC_A or sin_tilde in _MASC_A or singular == "ion":
        return "m", plural
    if singular in _FEM_OTRAS or sin_tilde.endswith(tuple(t.translate(str.maketrans("áéíóú", "aeiou"))
                                                            for t in _TERM_FEM)):
        return "f", plural
    return "m", plural


_ART_ES = {
    # artículo encontrado → (masc. sing., fem. sing., masc. pl., fem. pl.)
    "el": ("el", "la", "los", "las"), "la": ("el", "la", "los", "las"),
    "los": ("el", "la", "los", "las"), "las": ("el", "la", "los", "las"),
    "un": ("un", "una", "unos", "unas"), "una": ("un", "una", "unos", "unas"),
    "unos": ("un", "una", "unos", "unas"), "unas": ("un", "una", "unos", "unas"),
    "del": ("del", "de la", "de los", "de las"), "al": ("al", "a la", "a los", "a las"),
}


def _con_mayuscula(modelo: str, palabra: str) -> str:
    return palabra[:1].upper() + palabra[1:] if modelo[:1].isupper() else palabra


def ajustar(texto: str, terminos: list[str], destino: str) -> str:
    """Corrige el artículo que precede a cada término insertado (español e inglés)."""
    for t in sorted(set(terminos), key=len, reverse=True):
        if not t.strip():
            continue
        cuerpo = re.escape(t.strip())
        if destino == "es":
            g, pl = _genero_numero_es(t)
            k = (2 if pl else 0) + (1 if g == "f" else 0)
            pat = re.compile(r"(?<!\w)(el|la|los|las|un|una|unos|unas|del|al)\s+(" + cuerpo + r")(?!\w)",
                             re.IGNORECASE)
            texto = pat.sub(lambda m: _con_mayuscula(m.group(1), _ART_ES[m.group(1).lower()][k]) + " " + m.group(2),
                            texto)
        elif destino == "en":
            vocal = t.strip()[:1].lower() in "aeio" or (t.strip()[:1].lower() == "u"
                                                       and not t.strip().lower().startswith(("uni", "use", "usu")))
            pat = re.compile(r"(?<!\w)(a|an)\s+(" + cuerpo + r")(?!\w)", re.IGNORECASE)
            texto = pat.sub(lambda m: _con_mayuscula(m.group(1), "an" if vocal else "a") + " " + m.group(2), texto)
    if destino == "es":
        texto = re.sub(r"(?<!\w)de el(?!\w)", "del", texto)
        texto = re.sub(r"(?<!\w)a el(?!\w)", "al", texto)
    return texto
