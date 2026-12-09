"""Diálogos: glosario, ajustes y corrección de segmentos."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
                               QHBoxLayout, QHeaderView, QInputDialog, QLabel, QListWidget, QListWidgetItem,
                               QMessageBox, QPlainTextEdit, QPushButton, QSpinBox, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

from .. import vocabularios
from ..configuracion import Configuracion
from ..glosario import Entrada, Glosario
from ..idiomas import IDIOMAS
from ..sistema import hilos_recomendados, nucleos


class DialogoVocabulario(QDialog):
    """Elegir un vocabulario por asignatura y el idioma en que se habla la clase."""

    def __init__(self, idioma: str | None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Añadir vocabulario de asignatura")
        self.resize(520, 440)
        lay = QVBoxLayout(self)
        info = QLabel(
            "Elige la asignatura de la clase. Sus términos orientan el reconocimiento de voz y fijan su "
            "traducción (español ↔ inglés). Añade solo la asignatura que corresponda: una lista grande o de "
            "otro tema hace que Whisper confunda palabras parecidas.")
        info.setWordWrap(True)
        lay.addWidget(info)
        self.lista = QListWidget()
        for v in vocabularios.listar():
            it = QListWidgetItem(f"{v.nombre}  ({len(v.terminos)} términos)")
            it.setData(Qt.UserRole, v)
            self.lista.addItem(it)
        self.lista.setCurrentRow(0)
        lay.addWidget(self.lista, 1)
        f = QFormLayout()
        self.idioma = QComboBox()
        for c in vocabularios.IDIOMAS_VOCABULARIO:
            self.idioma.addItem(IDIOMAS[c], c)
        self.idioma.setCurrentIndex(max(0, self.idioma.findData(idioma or "es")))
        f.addRow("La clase se habla en:", self.idioma)
        lay.addLayout(f)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Añadir")
        bb.button(QDialogButtonBox.Cancel).setText("Cancelar")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        self.lista.itemDoubleClicked.connect(lambda _it: self.accept())
        lay.addWidget(bb)

    def entradas(self) -> list[Entrada]:
        it = self.lista.currentItem()
        return vocabularios.entradas(it.data(Qt.UserRole), self.idioma.currentData()) if it else []


class DialogoGlosario(QDialog):
    COL_TERM, COL_TR, COL_DEST, COL_IDIOMA, COL_VOCAB = range(5)

    def __init__(self, glosario: Glosario, parent=None, idioma: str | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Glosario local")
        self.resize(1000, 560)
        self.g = glosario
        self.idioma = idioma
        self._nombres = {v.id: v.nombre for v in vocabularios.listar()}
        lay = QVBoxLayout(self)
        info = QLabel(
            "Añade nombres propios y vocabulario técnico. Se usan para orientar el reconocimiento de voz y "
            "para forzar cómo aparecen en la traducción. Deja «Traducción» vacía para conservar el término "
            "tal cual. A Whisper le llegan unos 400 caracteres de términos del idioma hablado (primero los "
            "escritos a mano). Se guarda solo en este equipo (datos/glosario.json).")
        info.setWordWrap(True)
        lay.addWidget(info)
        self.t = QTableWidget(0, 5)
        self.t.setHorizontalHeaderLabels(["Término (idioma original)", "Traducción forzada", "Solo para destino",
                                          "Idioma del término", "Vocabulario"])
        hh = self.t.horizontalHeader()
        hh.setSectionResizeMode(self.COL_TERM, QHeaderView.Stretch)
        hh.setSectionResizeMode(self.COL_TR, QHeaderView.Stretch)
        for c in (self.COL_DEST, self.COL_IDIOMA, self.COL_VOCAB):
            hh.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        lay.addWidget(self.t, 1)
        for e in glosario.entradas:
            self._fila(e)
        h = QHBoxLayout()
        b_add = QPushButton("Añadir fila")
        b_del = QPushButton("Quitar seleccionadas")
        b_voc = QPushButton("📚 Añadir vocabulario de asignatura…")
        b_qvoc = QPushButton("Quitar un vocabulario…")
        for b in (b_add, b_del, b_voc, b_qvoc):
            h.addWidget(b)
        h.addStretch(1)
        lay.addLayout(h)
        self.lbl_estado = QLabel()
        lay.addWidget(self.lbl_estado)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Save).setText("Guardar")
        bb.button(QDialogButtonBox.Cancel).setText("Cancelar")
        lay.addWidget(bb)
        b_add.clicked.connect(lambda: self._fila(Entrada(""), editar=True))
        b_del.clicked.connect(self._quitar)
        b_voc.clicked.connect(self._anadir_vocabulario)
        b_qvoc.clicked.connect(self._quitar_vocabulario)
        bb.accepted.connect(self._guardar)
        bb.rejected.connect(self.reject)
        self._resumen()

    @staticmethod
    def _combo_idiomas(primero: str, valor: str) -> QComboBox:
        c = QComboBox()
        c.addItem(primero, "")
        for cod, n in IDIOMAS.items():
            c.addItem(n, cod)
        c.setCurrentIndex(max(0, c.findData(valor)))
        return c

    def _fila(self, e: Entrada, editar: bool = False) -> None:
        i = self.t.rowCount()
        self.t.insertRow(i)
        self.t.setItem(i, self.COL_TERM, QTableWidgetItem(e.termino))
        self.t.setItem(i, self.COL_TR, QTableWidgetItem(e.traduccion))
        self.t.setCellWidget(i, self.COL_DEST, self._combo_idiomas("Todos", e.idioma_destino))
        self.t.setCellWidget(i, self.COL_IDIOMA, self._combo_idiomas("Cualquiera", e.idioma))
        it = QTableWidgetItem(self._nombres.get(e.vocabulario, e.vocabulario) if e.vocabulario else "— (a mano)")
        it.setData(Qt.UserRole, e.vocabulario)
        it.setFlags(it.flags() & ~Qt.ItemIsEditable)
        self.t.setItem(i, self.COL_VOCAB, it)
        if editar:
            self.t.editItem(self.t.item(i, self.COL_TERM))

    def _entrada(self, i: int) -> Entrada:
        txt = lambda c: (self.t.item(i, c).text() if self.t.item(i, c) else "").strip()  # noqa: E731
        return Entrada(txt(self.COL_TERM), txt(self.COL_TR), self.t.cellWidget(i, self.COL_DEST).currentData(),
                       self.t.cellWidget(i, self.COL_IDIOMA).currentData(),
                       self.t.item(i, self.COL_VOCAB).data(Qt.UserRole) or "")

    def _quitar(self) -> None:
        for r in sorted({i.row() for i in self.t.selectedIndexes()}, reverse=True):
            self.t.removeRow(r)
        self._resumen()

    def _quitar_filas(self, vid: str, idioma: str) -> None:
        for r in reversed(range(self.t.rowCount())):
            e = self._entrada(r)
            if e.vocabulario == vid and e.idioma == idioma:
                self.t.removeRow(r)

    def _anadir_vocabulario(self) -> None:
        d = DialogoVocabulario(self.idioma, self)
        if not d.exec():
            return
        nuevas = d.entradas()
        if not nuevas:
            return
        self._quitar_filas(nuevas[0].vocabulario, nuevas[0].idioma)      # se reemplaza si ya estaba
        ya = {(e.termino.lower(), e.idioma_destino) for e in map(self._entrada, range(self.t.rowCount()))}
        n = 0
        for e in nuevas:
            if (e.termino.lower(), e.idioma_destino) not in ya:            # no pisa términos escritos a mano
                self._fila(e)
                n += 1
        self._resumen(f"Añadidos {n} términos de «{self._nombres.get(nuevas[0].vocabulario)}». Pulsa Guardar.")

    def _quitar_vocabulario(self) -> None:
        cargados = sorted({(e.vocabulario, e.idioma) for e in map(self._entrada, range(self.t.rowCount()))
                           if e.vocabulario})
        if not cargados:
            QMessageBox.information(self, "Vocabularios", "No hay ningún vocabulario de asignatura añadido.")
            return
        opciones = [f"{self._nombres.get(v, v)} ({IDIOMAS.get(i, i)})" for v, i in cargados]
        elegido, ok = QInputDialog.getItem(self, "Quitar vocabulario", "Vocabulario:", opciones, 0, False)
        if ok:
            self._quitar_filas(*cargados[opciones.index(elegido)])
            self._resumen(f"Quitado «{elegido}». Pulsa Guardar.")

    def _resumen(self, extra: str = "") -> None:
        cuenta: dict[tuple[str, str], int] = {}
        for e in map(self._entrada, range(self.t.rowCount())):
            if e.vocabulario:
                cuenta[(e.vocabulario, e.idioma)] = cuenta.get((e.vocabulario, e.idioma), 0) + 1
        vocs = ", ".join(f"{self._nombres.get(v, v)} ({IDIOMAS.get(i, i)}, {n})" for (v, i), n in sorted(cuenta.items()))
        self.lbl_estado.setText((extra + "  ·  " if extra else "") +
                                (f"Vocabularios añadidos: {vocs}" if vocs else "Sin vocabularios de asignatura."))

    def _guardar(self) -> None:
        entradas = [e for e in map(self._entrada, range(self.t.rowCount())) if e.termino]
        self.g.reemplazar(entradas)
        self.g.guardar()
        self.accept()


class DialogoAjustes(QDialog):
    def __init__(self, cfg: Configuracion, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Ajustes de velocidad y calidad")
        self.cfg = cfg
        lay = QVBoxLayout(self)
        f = QFormLayout()
        self.hilos = QSpinBox()
        self.hilos.setRange(0, max(1, nucleos()))
        self.hilos.setSpecialValueText(f"Automático ({hilos_recomendados()})")
        self.hilos.setValue(cfg.hilos_cpu)
        f.addRow("Hilos de CPU para Whisper:", self.hilos)
        self.haz = QSpinBox()
        self.haz.setRange(1, 5)
        self.haz.setValue(cfg.haz_busqueda)
        f.addRow("Búsqueda (beam): 1 = rápido, 5 = más preciso:", self.haz)
        self.sil = QSpinBox()
        self.sil.setRange(300, 2000)
        self.sil.setSingleStep(100)
        self.sil.setSuffix(" ms")
        self.sil.setValue(cfg.silencio_fin_ms)
        f.addRow("Pausa que cierra una frase:", self.sil)
        self.maxf = QDoubleSpinBox()
        self.maxf.setRange(5, 30)
        self.maxf.setSuffix(" s")
        self.maxf.setValue(cfg.max_frase_s)
        f.addRow("Longitud máxima de un bloque:", self.maxf)
        self.vad = QDoubleSpinBox()
        self.vad.setRange(0.2, 0.9)
        self.vad.setSingleStep(0.05)
        self.vad.setValue(cfg.umbral_vad)
        f.addRow("Sensibilidad VAD (más bajo = capta más voz y más ruido):", self.vad)
        self.prov = QCheckBox("Mostrar texto provisional mientras se habla (usa más CPU)")
        self.prov.setChecked(cfg.mostrar_provisional)
        f.addRow(self.prov)
        self.letra = QSpinBox()
        self.letra.setRange(11, 30)
        self.letra.setValue(cfg.tam_letra)
        f.addRow("Tamaño de letra:", self.letra)
        lay.addLayout(f)
        nota = QLabel("Si el texto llega con mucho retraso: usa un modelo más pequeño, beam 1, o desactiva el "
                      "texto provisional. Para más precisión: modelo mayor y beam 2–5.")
        nota.setWordWrap(True)
        lay.addWidget(nota)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Aplicar")
        bb.button(QDialogButtonBox.Cancel).setText("Cancelar")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _ok(self) -> None:
        c = self.cfg
        c.hilos_cpu = self.hilos.value()
        c.haz_busqueda = self.haz.value()
        c.silencio_fin_ms = self.sil.value()
        c.max_frase_s = self.maxf.value()
        c.umbral_vad = self.vad.value()
        c.mostrar_provisional = self.prov.isChecked()
        c.tam_letra = self.letra.value()
        c.guardar()
        self.accept()


class DialogoCorregir(QDialog):
    """Permite corregir el original y volver a traducirlo, o retocar la traducción."""

    def __init__(self, original: str, traduccion: str, retraducir, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Corregir segmento")
        self.resize(760, 420)
        self._retraducir = retraducir
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Original (corrige lo que se haya oído mal):"))
        self.e_or = QPlainTextEdit(original)
        lay.addWidget(self.e_or)
        h = QHBoxLayout()
        lay.addWidget(QLabel("Traducción:"))
        self.e_tr = QPlainTextEdit(traduccion)
        lay.addWidget(self.e_tr)
        self.b_tr = QPushButton("Volver a traducir el original corregido")
        h.addWidget(self.b_tr)
        h.addStretch(1)
        lay.addLayout(h)
        self.lbl = QLabel("")
        lay.addWidget(self.lbl)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Save).setText("Guardar")
        bb.button(QDialogButtonBox.Cancel).setText("Cancelar")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.b_tr.clicked.connect(self._tr)

    def _tr(self) -> None:
        try:
            self.e_tr.setPlainText(self._retraducir(self.e_or.toPlainText().strip()))
            self.lbl.setText("Traducido localmente.")
        except Exception as e:  # noqa: BLE001
            self.lbl.setText(f"No se pudo traducir: {e}")

    def valores(self) -> tuple[str, str]:
        return self.e_or.toPlainText().strip(), self.e_tr.toPlainText().strip()
