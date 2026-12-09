"""Ventana «Modelos»: ver, descargar (bajo control del usuario), convertir, verificar y borrar."""
from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import QItemSelectionModel, QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QFileDialog, QHBoxLayout, QHeaderView,
                               QLabel, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QTableWidget,
                               QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from .. import modelos, red
from ..idiomas import IDIOMAS, nombre
from ..modelos import Manifiesto, ModeloASR, ModeloMT, tam_legible
from ..sistema import memoria_gb, recomendar_modelo_asr
from .estilo import ajustar_columnas


class _Señales(QObject):
    progreso = Signal(str, int, int)
    linea = Signal(str)
    terminado = Signal(bool, str)


class DialogoModelos(QDialog):
    def __init__(self, man: Manifiesto, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Modelos locales")
        self.resize(1150, 720)
        self.man = man
        self._hilo: threading.Thread | None = None
        self._cancelar = False
        self.cambiado = False
        self.s = _Señales()
        self.s.progreso.connect(self._on_progreso)
        self.s.linea.connect(self._on_linea)
        self.s.terminado.connect(self._on_terminado)

        lay = QVBoxLayout(self)
        self.lbl_red = QLabel()
        self.lbl_red.setWordWrap(True)
        lay.addWidget(self.lbl_red)

        tabs = QTabWidget()
        lay.addWidget(tabs, 1)

        # ---------------------------------------------------------------- ASR
        w = QWidget()
        v = QVBoxLayout(w)
        total, disp = memoria_gb()
        rec = recomendar_modelo_asr()
        v.addWidget(QLabel(
            f"Tu equipo: {total:.1f} GB de RAM ({disp:.1f} GB libres ahora). Recomendado: "
            f"<b>{man.asr_por_id(rec).nombre if man.asr_por_id(rec) else rec}</b>. "
            "Todos funcionan en CPU (int8); no hace falta tarjeta gráfica."))
        self.t_asr = QTableWidget(0, 8)
        self.t_asr.setHorizontalHeaderLabels(["Modelo", "Estado", "Descarga", "RAM aprox.", "Velocidad",
                                              "Calidad", "Licencia", "Notas"])
        self._config_tabla(self.t_asr, 7)
        v.addWidget(self.t_asr, 1)
        tabs.addTab(w, "Reconocimiento de voz (Whisper)")

        # ---------------------------------------------------------------- MT
        w = QWidget()
        v = QVBoxLayout(w)
        h = QHBoxLayout()
        h.addWidget(QLabel("¿Qué necesito para traducir de"))
        self.c_or = QComboBox()
        self.c_de = QComboBox()
        for c, n in IDIOMAS.items():
            self.c_or.addItem(n, c)
            self.c_de.addItem(n, c)
        self.c_de.setCurrentIndex(1)
        h.addWidget(self.c_or)
        h.addWidget(QLabel("a"))
        h.addWidget(self.c_de)
        h.addWidget(QLabel("?"))
        self.lbl_ruta = QLabel()
        self.lbl_ruta.setWordWrap(True)
        h.addWidget(self.lbl_ruta, 1)
        self.b_ruta = QPushButton("Seleccionar esos modelos")
        h.addWidget(self.b_ruta)
        v.addLayout(h)
        self.c_or.currentIndexChanged.connect(self._actualizar_ruta)
        self.c_de.currentIndexChanged.connect(self._actualizar_ruta)
        self.b_ruta.clicked.connect(self._seleccionar_ruta)
        v.addWidget(QLabel(
            "Modelos OPUS-MT (Universidad de Helsinki). Se descargan en formato original y se convierten "
            "en tu equipo a CTranslate2 int8 (≈80 MB cada uno, ≈0,3 GB de RAM). Si no hay modelo directo, "
            "se traduce pasando por inglés."))
        self.t_mt = QTableWidget(0, 5)
        self.t_mt.setHorizontalHeaderLabels(["Modelo", "Idiomas", "Estado", "Descarga", "Licencia"])
        self._config_tabla(self.t_mt, 1)
        v.addWidget(self.t_mt, 1)
        tabs.addTab(w, "Traducción (OPUS-MT)")
        self.tabs = tabs

        # ---------------------------------------------------------------- acciones
        h = QHBoxLayout()
        self.b_desc = QPushButton("Descargar e instalar…")
        self.b_conv = QPushButton("Convertir (sin red)")
        self.b_verif = QPushButton("Verificar hashes")
        self.b_manual = QPushButton("Instalar desde carpeta…")
        self.b_borrar = QPushButton("Borrar")
        self.b_cancel = QPushButton("Cancelar descarga")
        self.b_cancel.setEnabled(False)
        for b in (self.b_desc, self.b_conv, self.b_verif, self.b_manual, self.b_borrar, self.b_cancel):
            h.addWidget(b)
        h.addStretch(1)
        b_cerrar = QPushButton("Cerrar")
        h.addWidget(b_cerrar)
        lay.addLayout(h)
        self.prog = QProgressBar()
        self.prog.setVisible(False)
        lay.addWidget(self.prog)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(130)
        lay.addWidget(self.log)

        self.b_desc.clicked.connect(self._descargar)
        self.b_conv.clicked.connect(self._convertir)
        self.b_verif.clicked.connect(self._verificar)
        self.b_manual.clicked.connect(self._manual)
        self.b_borrar.clicked.connect(self._borrar)
        self.b_cancel.clicked.connect(self._cancelar_descarga)
        b_cerrar.clicked.connect(self.accept)
        self.refrescar()

    # ------------------------------------------------------------------ tablas
    @staticmethod
    def _config_tabla(t: QTableWidget, estirar: int) -> None:
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.setSelectionMode(QAbstractItemView.ExtendedSelection)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.verticalHeader().setVisible(False)
        t.setWordWrap(False)
        hd = t.horizontalHeader()
        hd.setSectionResizeMode(QHeaderView.Interactive)
        hd.setStretchLastSection(True)

    def refrescar(self) -> None:
        sin = red.sin_conexion()
        self.lbl_red.setText(
            "<b>Modo sin conexión ACTIVADO</b>: no se puede descargar. Para descargar modelos, desactívalo "
            "en la ventana principal (interruptor «Modo sin conexión»)." if sin else
            "<b>Red permitida solo para descargas que tú confirmes.</b> Cada descarga muestra antes qué "
            "archivos, desde dónde y cuánto ocupan. Cuando termines, vuelve a activar el modo sin conexión.")
        self.lbl_red.setObjectName("aviso" if not sin else "estado_ok")
        self.lbl_red.style().unpolish(self.lbl_red)
        self.lbl_red.style().polish(self.lbl_red)
        rec = recomendar_modelo_asr()
        self.t_asr.setRowCount(len(self.man.asr))
        for i, m in enumerate(self.man.asr):
            est = "✅ Instalado" if m.instalado() else "No instalado"
            vals = [m.nombre + ("  ★ recomendado" if m.id == rec else ""), est, tam_legible(m.tam_total),
                    f"{m.ram_gb:.1f} GB", "●" * m.velocidad + "○" * (5 - m.velocidad),
                    "●" * m.calidad + "○" * (5 - m.calidad), m.licencia, m.nota]
            for j, x in enumerate(vals):
                it = QTableWidgetItem(x)
                it.setData(Qt.UserRole, m.id)
                self.t_asr.setItem(i, j, it)
        self.t_mt.setRowCount(len(self.man.traduccion))
        for i, m in enumerate(self.man.traduccion):
            if m.instalado():
                est = "✅ Instalado"
            elif m.descargado():
                est = "Descargado, falta convertir"
            else:
                est = "No instalado"
            vals = [m.id, m.descripcion_pares(), est, tam_legible(m.tam_total), m.licencia]
            for j, x in enumerate(vals):
                it = QTableWidgetItem(x)
                it.setData(Qt.UserRole, m.id)
                self.t_mt.setItem(i, j, it)
        for t in (self.t_asr, self.t_mt):
            for i in range(t.rowCount()):
                for j in range(t.columnCount()):
                    it = t.item(i, j)
                    if it is not None:
                        it.setToolTip(it.text())
        QTimer.singleShot(0, self._ajustar_tablas)
        self._actualizar_ruta()
        ocupado = self._hilo is not None and self._hilo.is_alive()
        for b in (self.b_desc, self.b_conv, self.b_verif, self.b_manual, self.b_borrar):
            b.setEnabled(not ocupado)
        self.b_desc.setEnabled(not ocupado and not sin)

    def _ajustar_tablas(self) -> None:
        tam = getattr(getattr(self.parent(), "cfg", None), "tam_letra", 15)
        for t in (self.t_asr, self.t_mt):
            ajustar_columnas(t, tam)
            t.resizeRowsToContents()

    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        QTimer.singleShot(0, self._ajustar_tablas)

    def _actualizar_ruta(self) -> None:
        o, d = self.c_or.currentData(), self.c_de.currentData()
        if o == d:
            self.lbl_ruta.setText("Mismo idioma: no hace falta traducir.")
            return
        r = self.man.ruta(o, d)
        if not r:
            self.lbl_ruta.setText(f"<b>{nombre(o)} → {nombre(d)} no está disponible sin conexión</b> "
                                  "(no hay modelo local con licencia comprobada).")
            return
        partes = [f"{m.id} ({'✅' if m.instalado() else 'falta'})" for m, _ in r]
        via = " (pasando por inglés)" if len(r) == 2 else ""
        self.lbl_ruta.setText(" + ".join(partes) + via)

    def _seleccionar_ruta(self) -> None:
        r = self.man.ruta(self.c_or.currentData(), self.c_de.currentData()) or []
        ids = {m.id for m, _ in r}
        sm = self.t_mt.selectionModel()
        sm.clearSelection()
        for i in range(self.t_mt.rowCount()):
            if self.t_mt.item(i, 0).data(Qt.UserRole) in ids:
                sm.select(self.t_mt.model().index(i, 0),
                          QItemSelectionModel.Select | QItemSelectionModel.Rows)

    def _seleccion(self) -> list:
        if self.tabs.currentIndex() == 0:
            t, f = self.t_asr, self.man.asr_por_id
        else:
            t, f = self.t_mt, self.man.mt_por_id
        ids = []
        for idx in t.selectionModel().selectedRows():
            mid = t.item(idx.row(), 0).data(Qt.UserRole)
            if mid not in ids:
                ids.append(mid)
        return [f(i) for i in ids if f(i)]

    # ------------------------------------------------------------------ acciones
    def _descargar(self) -> None:
        sel = self._seleccion()
        if not sel:
            QMessageBox.information(self, "Modelos", "Selecciona uno o varios modelos en la tabla.")
            return
        try:
            red.exigir_red()
        except red.RedBloqueada as e:
            QMessageBox.warning(self, "Modo sin conexión", str(e))
            return
        pendientes = [m for m in sel if not (m.instalado() or (isinstance(m, ModeloMT) and m.descargado()))]
        if not pendientes:
            QMessageBox.information(self, "Modelos", "Los modelos seleccionados ya están descargados.")
            return
        if any(isinstance(m, ModeloMT) for m in pendientes) and not modelos.conversor_disponible():
            QMessageBox.warning(self, "Falta el conversor",
                                "Los modelos de traducción se convierten en tu equipo después de descargarlos.\n"
                                "Primero ejecuta «instalar_conversor.bat» (una sola vez, necesita Internet).\n\n"
                                "Puedes descargar ahora y convertir más tarde.")
        texto = []
        total = 0
        for m in pendientes:
            texto.append(f"■ {getattr(m, 'nombre', m.id)} — licencia {m.licencia} — {m.licencia_fuente}")
            texto.append(f"   Revisión fijada: {m.revision}")
            for a in m.archivos:
                texto.append(f"   • {a.path}  ({tam_legible(a.size)})\n     {modelos.url_archivo(m, a)}")
            total += m.tam_total
            texto.append("")
        caja = QMessageBox(self)
        caja.setWindowTitle("Confirmar descarga")
        caja.setIcon(QMessageBox.Question)
        caja.setText(f"Se descargarán {len(pendientes)} modelo(s), {tam_legible(total)} en total, desde "
                     "huggingface.co. Se comprobará el hash de cada archivo.\n\n"
                     "No se envía audio ni texto: solo se piden estos archivos.")
        caja.setDetailedText("\n".join(texto))
        caja.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        caja.button(QMessageBox.Yes).setText("Descargar")
        caja.button(QMessageBox.No).setText("Cancelar")
        caja.setDefaultButton(QMessageBox.No)
        # muestra la lista de archivos desplegada
        for b in caja.buttons():
            if caja.buttonRole(b) == QMessageBox.ActionRole:
                b.click()
        if caja.exec() != QMessageBox.Yes:
            return
        self._iniciar_tarea(self._tarea_descarga, pendientes, total)

    def _tarea_descarga(self, lista: list, total: int) -> None:
        base = 0
        for m in lista:
            carpeta = m.carpeta if isinstance(m, ModeloASR) else m.carpeta_original
            self.s.linea.emit(f"Descargando {getattr(m, 'nombre', m.id)} → {carpeta}")
            modelos.descargar(m, carpeta,
                              lambda f, h, t, b=base: self.s.progreso.emit(f, b + h, total),
                              lambda: self._cancelar)
            base += m.tam_total
            self.s.linea.emit("  ✔ Descargado y verificado (hash correcto).")
            if isinstance(m, ModeloMT) and modelos.conversor_disponible():
                self._convertir_uno(m)

    def _convertir_uno(self, m: ModeloMT) -> None:
        self.s.linea.emit(f"Convirtiendo {m.id} a CTranslate2 (local, sin red)…")
        modelos.convertir(m, lambda l: self.s.linea.emit("  " + l) if l.strip() and "it/s" not in l else None)
        modelos.borrar_originales(m)
        self.s.linea.emit("  ✔ Convertido. Pesos originales eliminados para ahorrar espacio.")

    def _convertir(self) -> None:
        sel = [m for m in self._seleccion() if isinstance(m, ModeloMT)]
        if not sel:
            QMessageBox.information(self, "Convertir", "Selecciona modelos de traducción descargados.")
            return
        if not modelos.conversor_disponible():
            QMessageBox.warning(self, "Falta el conversor", "Ejecuta «instalar_conversor.bat» una vez (con Internet).")
            return
        sel = [m for m in sel if m.descargado()]
        if not sel:
            QMessageBox.information(self, "Convertir", "Ninguno de los seleccionados está descargado y sin convertir.")
            return
        self._iniciar_tarea(lambda: [self._convertir_uno(m) for m in sel])

    def _verificar(self) -> None:
        sel = self._seleccion()
        if not sel:
            QMessageBox.information(self, "Verificar", "Selecciona modelos instalados.")
            return

        def tarea():
            for m in sel:
                if isinstance(m, ModeloASR):
                    malos = modelos.verificar_carpeta(m, m.carpeta)
                    self.s.linea.emit(f"{m.nombre}: " + ("✔ todos los hashes coinciden" if not malos
                                                         else "✘ fallan: " + ", ".join(malos)))
                else:
                    if m.descargado():
                        malos = modelos.verificar_carpeta(m, m.carpeta_original)
                        self.s.linea.emit(f"{m.id} (original): " + ("✔ hashes correctos" if not malos
                                                                    else "✘ fallan: " + ", ".join(malos)))
                    elif m.instalado():
                        self.s.linea.emit(f"{m.id}: convertido a partir de archivos verificados el "
                                          f"(ver {m.carpeta_ct2 / modelos.MARCA}); los originales se borraron.")
                    else:
                        self.s.linea.emit(f"{m.id}: no instalado.")
        self._iniciar_tarea(tarea)

    def _manual(self) -> None:
        sel = self._seleccion()
        if len(sel) != 1:
            QMessageBox.information(self, "Instalación manual", "Selecciona un único modelo.")
            return
        m = sel[0]
        carpeta = QFileDialog.getExistingDirectory(self, f"Carpeta con los archivos de {m.id}")
        if not carpeta:
            return
        malos = modelos.instalar_desde_carpeta(m, Path(carpeta))
        if malos:
            QMessageBox.warning(self, "Instalación manual", "Faltan archivos o no coincide el hash:\n" + "\n".join(malos))
        else:
            self.log.appendPlainText(f"{m.id}: instalado manualmente y verificado.")
            if isinstance(m, ModeloMT) and modelos.conversor_disponible():
                self._iniciar_tarea(lambda: self._convertir_uno(m))
        self.cambiado = True
        self.refrescar()

    def _borrar(self) -> None:
        sel = self._seleccion()
        if not sel:
            return
        if QMessageBox.question(self, "Borrar modelos", "¿Borrar del disco: " + ", ".join(m.id for m in sel) + "?\n"
                                "Tendrías que volver a descargarlos.") != QMessageBox.Yes:
            return
        for m in sel:
            modelos.borrar(m)
        self.cambiado = True
        self.refrescar()

    def _cancelar_descarga(self) -> None:
        self._cancelar = True

    # ------------------------------------------------------------------ tareas en segundo plano
    def _iniciar_tarea(self, func, *args) -> None:
        self._cancelar = False
        self.prog.setVisible(True)
        self.prog.setRange(0, 0)
        self.b_cancel.setEnabled(True)

        def run():
            try:
                func(*args)
                self.s.terminado.emit(True, "Terminado.")
            except modelos.Cancelado:
                self.s.terminado.emit(False, "Descarga cancelada.")
            except red.RedBloqueada as e:
                self.s.terminado.emit(False, str(e))
            except OSError as e:
                self.s.terminado.emit(False, f"Error de red o disco: {e}")
            except Exception as e:  # noqa: BLE001
                self.s.terminado.emit(False, f"Error: {e}")

        self._hilo = threading.Thread(target=run, daemon=True)
        self._hilo.start()
        self.refrescar()

    def _on_progreso(self, archivo: str, hecho: int, total: int) -> None:
        self.prog.setRange(0, 1000)
        self.prog.setValue(int(hecho * 1000 / max(total, 1)))
        self.prog.setFormat(f"{archivo}: {tam_legible(hecho)} de {tam_legible(total)}")

    def _on_linea(self, txt: str) -> None:
        self.log.appendPlainText(txt)

    def _on_terminado(self, ok: bool, msg: str) -> None:
        self.prog.setVisible(False)
        self.b_cancel.setEnabled(False)
        self.log.appendPlainText(("✔ " if ok else "✘ ") + msg)
        self.cambiado = True
        self._hilo = None
        self.refrescar()

    def reject(self) -> None:
        self.accept()

    def accept(self) -> None:
        if self._hilo is not None and self._hilo.is_alive():
            QMessageBox.information(self, "Modelos", "Espera a que termine la tarea en curso o cancélala.")
            return
        super().accept()
