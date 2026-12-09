"""Ventana principal y coordinación de captura, reconocimiento y traducción."""
from __future__ import annotations

import queue
import threading
import time

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QBrush, QColor, QFont
from PySide6.QtWidgets import (QSizePolicy, QAbstractItemView, QApplication, QCheckBox, QComboBox, QFileDialog, QGridLayout,
                               QGroupBox, QHBoxLayout, QHeaderView, QLabel, QMainWindow, QMenu, QMessageBox,
                               QProgressBar, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from .. import exportar, modelos, paths, red
from ..audio import Captura, Dispositivo, listar_dispositivos
from ..configuracion import Configuracion
from ..exportar import hms
from ..glosario import Glosario
from ..idiomas import AUTO, IDIOMAS, nombre
from ..reconocedor import ErrorModelo, MotorASR, Resultado, Segmentador
from ..sistema import hilos_recomendados, info_gpu, memoria_gb, nombre_gpu, recomendar_modelo_asr
from ..transcripcion import Segmento, Sesion
from ..traductor import SinModelo, Traductor
from .dialogo_modelos import DialogoModelos
from .dialogos import DialogoAjustes, DialogoCorregir, DialogoGlosario
from .estilo import fuente, hoja_estilo

ICONO = {"mic": "🎤", "sistema": "🔊"}
COL_HORA, COL_OR, COL_TR = 0, 1, 2


class Puente(QObject):
    """Señales para pasar eventos de los hilos de trabajo a la interfaz."""
    resultado = Signal(object)
    error_asr = Signal(str)
    estado_fuente = Signal(str, str, str)
    traducido = Signal(int)
    modelo_cargado = Signal(bool, str)


class VentanaPrincipal(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Traducción en tiempo real — local")
        self.resize(1280, 860)
        paths.asegurar_carpetas()
        self.cfg = Configuracion.cargar()
        red.establecer_sin_conexion(self.cfg.sin_conexion)
        self.man = modelos.cargar_manifiesto()
        self.glosario = Glosario()
        self.glosario.cargar()
        self.sesion = Sesion()
        self.traductor = Traductor(self.man, self.glosario, hilos=2)
        self.puente = Puente()
        self.puente.resultado.connect(self._on_resultado)
        self.puente.error_asr.connect(self._on_error_asr)
        self.puente.estado_fuente.connect(self._on_estado_fuente)
        self.puente.traducido.connect(self._on_traducido)
        self.puente.modelo_cargado.connect(self._on_modelo_cargado)

        self.motor = MotorASR(self.puente.resultado.emit, self.puente.error_asr.emit,
                            lambda: self.glosario.texto_contexto(self._origen()))
        self.motor.start()
        self._cola_tr: queue.Queue[int | None] = queue.Queue()
        threading.Thread(target=self._bucle_traduccion, daemon=True, name="traduccion").start()

        self.capturas: dict[str, Captura] = {}
        self.segmentadores: dict[str, Segmentador] = {}
        self.estado = "detenido"             # detenido | capturando | pausado
        self.t0 = time.monotonic()
        self._sesion_iniciada = False
        self._prov_filas: dict[str, int] = {}  # fuente -> fila provisional
        self._cargando = False
        self._mics: list[Dispositivo] = []
        self._sals: list[Dispositivo] = []
        self._latencias: list[float] = []
        self._gpu_txt = ""

        self._construir()
        self._aplicar_estilo()
        self._actualizar_dispositivos()
        self._rellenar_modelos_asr()
        self.tabla.setColumnHidden(COL_TR, not self.cfg.traducir)
        self.cmb_de.setEnabled(self.cfg.traducir)
        self.motor.idioma = self._origen()
        self._actualizar_info_traduccion()
        self._actualizar_botones()
        QTimer.singleShot(200, self._cargar_modelo_asr)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tic)
        self._timer.start(150)

    # ================================================================== construcción de la interfaz
    def _construir(self) -> None:
        cen = QWidget()
        self.setCentralWidget(cen)
        lay = QVBoxLayout(cen)
        lay.setSpacing(8)

        # --- aviso de privacidad + modo sin conexión
        h = QHBoxLayout()
        self.lbl_priv = QLabel("🔒 Procesamiento local: no se envía audio ni texto a Internet")
        self.lbl_priv.setObjectName("privacidad")
        h.addWidget(self.lbl_priv, 1)
        self.chk_offline = QCheckBox("Modo sin conexión")
        self.chk_offline.setChecked(red.sin_conexion())
        self.chk_offline.setToolTip("Bloquea cualquier conexión de red de la aplicación. "
                                    "Desactívalo solo para descargar modelos.")
        self.chk_offline.toggled.connect(self._cambiar_offline)
        h.addWidget(self.chk_offline)
        lay.addLayout(h)

        # --- fuentes de audio
        g = QGroupBox("1. Fuentes de audio")
        gl = QGridLayout(g)
        self.chk_mic = QCheckBox("🎤 Micrófono")
        self.chk_mic.setChecked(self.cfg.usar_microfono)
        self.cmb_mic = QComboBox()
        self.lbl_est_mic = QLabel("Detenido")
        self.lbl_est_mic.setObjectName("estado_off")
        self.niv_mic = QProgressBar()
        self.niv_mic.setRange(0, 100)
        self.niv_mic.setTextVisible(True)
        self.niv_mic.setFormat("—")
        self.niv_mic.setMinimumWidth(230)
        self.niv_mic.setToolTip("Nivel de entrada (dBFS). Voz normal: entre −35 y −10 dBFS. "
                                "Por encima de −1 dBFS hay saturación.")
        self.chk_sis = QCheckBox("🔊 Audio del sistema (Loopback)")
        self.chk_sis.setChecked(self.cfg.usar_sistema)
        self.cmb_sis = QComboBox()
        self.lbl_est_sis = QLabel("Detenido")
        self.lbl_est_sis.setObjectName("estado_off")
        self.niv_sis = QProgressBar()
        self.niv_sis.setRange(0, 100)
        self.niv_sis.setTextVisible(True)
        self.niv_sis.setFormat("—")
        self.niv_sis.setMinimumWidth(230)
        self.niv_sis.setToolTip("Nivel de entrada (dBFS). Voz normal: entre −35 y −10 dBFS. "
                                "Por encima de −1 dBFS hay saturación.")
        gl.addWidget(self.chk_mic, 0, 0)
        gl.addWidget(self.cmb_mic, 0, 1)
        gl.addWidget(self.niv_mic, 0, 2)
        gl.addWidget(self.lbl_est_mic, 0, 3)
        gl.addWidget(self.chk_sis, 1, 0)
        gl.addWidget(self.cmb_sis, 1, 1)
        gl.addWidget(self.niv_sis, 1, 2)
        gl.addWidget(self.lbl_est_sis, 1, 3)
        gl.setColumnStretch(1, 2)
        gl.setColumnStretch(3, 3)
        b_act = QPushButton("Actualizar dispositivos")
        b_act.clicked.connect(self._actualizar_dispositivos)
        gl.addWidget(b_act, 0, 4)
        self.b_probar = QPushButton("🎚 Probar entrada")
        self.b_probar.setToolTip("Abre las fuentes marcadas y muestra el nivel de señal SIN transcribir ni grabar.")
        self.b_probar.clicked.connect(self._probar_entrada)
        gl.addWidget(self.b_probar, 1, 4)
        nota = QLabel("¿La clase llega por Zoom, Teams, Discord o el navegador? Usa <b>Audio del sistema "
                      "(Loopback)</b>: capta lo que Windows reproduce por el dispositivo de salida elegido (no es una "
                      "integración con esos programas). Usa el <b>Micrófono</b> solo si la voz llega por el aire "
                      "(persona en la sala). El micrófono integrado del portátil suele cancelar el sonido de su "
                      "propio altavoz. El audio no se graba.")
        nota.setWordWrap(True)
        nota.setStyleSheet("font-weight: normal; color: #4a5260;")
        gl.addWidget(nota, 2, 0, 1, 5)
        self.lbl_aviso_mic = QLabel("")
        self.lbl_aviso_mic.setWordWrap(True)
        self.lbl_aviso_mic.setObjectName("aviso")
        gl.addWidget(self.lbl_aviso_mic, 3, 0, 1, 5)
        for w in (self.chk_mic, self.chk_sis):
            w.toggled.connect(self._guardar_fuentes)
        self.cmb_mic.currentIndexChanged.connect(self._guardar_fuentes)
        self.cmb_sis.currentIndexChanged.connect(self._guardar_fuentes)
        lay.addWidget(g)

        # --- idiomas y modelo
        g = QGroupBox("2. Idiomas y modelo")
        gl = QGridLayout(g)
        gl.addWidget(QLabel("Idioma que se habla:"), 0, 0)
        self.cmb_or = QComboBox()
        self.cmb_or.addItem("Automático (detecta en cada frase; menos fiable)", AUTO)
        for c, n in IDIOMAS.items():
            self.cmb_or.addItem(n, c)
        self.cmb_or.setCurrentIndex(max(0, self.cmb_or.findData(self.cfg.idioma_origen)))
        gl.addWidget(self.cmb_or, 0, 1)
        self.chk_tr = QCheckBox("Traducir a:")
        self.chk_tr.setChecked(self.cfg.traducir)
        self.chk_tr.setToolTip("Modo Traducción. Desactivado: solo se transcribe en el idioma original.")
        self.chk_tr.toggled.connect(self._cambiar_modo_traduccion)
        gl.addWidget(self.chk_tr, 0, 2)
        self.cmb_de = QComboBox()
        for c, n in IDIOMAS.items():
            self.cmb_de.addItem(n, c)
        self.cmb_de.setCurrentIndex(max(0, self.cmb_de.findData(self.cfg.idioma_destino)))
        gl.addWidget(self.cmb_de, 0, 3)
        self.lbl_tr = QLabel()
        self.lbl_tr.setWordWrap(True)
        self.lbl_tr.setStyleSheet("font-weight: normal;")
        gl.addWidget(self.lbl_tr, 0, 4)
        gl.addWidget(QLabel("Modelo de voz:"), 1, 0)
        self.cmb_asr = QComboBox()
        gl.addWidget(self.cmb_asr, 1, 1)
        b_mod = QPushButton("Modelos…")
        b_mod.clicked.connect(self._abrir_modelos)
        gl.addWidget(b_mod, 1, 2)
        self.lbl_motor = QLabel()
        self.lbl_motor.setWordWrap(True)
        self.lbl_motor.setStyleSheet("font-weight: normal;")
        gl.addWidget(self.lbl_motor, 1, 3, 1, 2)
        gl.setColumnStretch(4, 1)
        self.cmb_or.currentIndexChanged.connect(self._cambiar_idiomas)
        self.cmb_de.currentIndexChanged.connect(self._cambiar_idiomas)
        self.cmb_asr.activated.connect(self._cambiar_modelo_asr)
        lay.addWidget(g)

        # --- controles grandes
        h = QHBoxLayout()
        self.b_ini = QPushButton("▶  Iniciar")
        self.b_pau = QPushButton("⏸  Pausar")
        self.b_det = QPushButton("⏹  Detener")
        for b, n in ((self.b_ini, "iniciar"), (self.b_pau, "pausar"), (self.b_det, "detener")):
            b.setProperty("grande", True)
            b.setObjectName(n)
            b.setMinimumHeight(56)
            b.setMinimumWidth(170)
            h.addWidget(b)
        self.b_ini.clicked.connect(self.iniciar)
        self.b_pau.clicked.connect(self.pausar)
        self.b_det.clicked.connect(self.detener)
        h.addSpacing(20)
        self.lbl_estado = QLabel("Listo")
        # Los textos largos no ensanchan la ventana: los de estado de fuente se recortan en una línea
        # (texto completo en la ayuda emergente) y los demás se reparten en varias líneas.
        for lbl in (self.lbl_est_mic, self.lbl_est_sis):
            lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            lbl.setMinimumWidth(120)
        for lbl in (self.lbl_tr, self.lbl_motor, self.lbl_estado):
            lbl.setWordWrap(True)
            lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            lbl.setMinimumWidth(120)
        for cmb in self.findChildren(QComboBox):
            # las listas no se ensanchan hasta su opción más larga (el nombre completo se ve al desplegarla)
            cmb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            cmb.setMinimumContentsLength(34 if cmb in (self.cmb_mic, self.cmb_sis) else 24)
            cmb.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            cmb.view().setMinimumWidth(cmb.view().sizeHintForColumn(0) + 30)
        self.lbl_estado.setWordWrap(True)
        h.addWidget(self.lbl_estado, 1)
        lay.addLayout(h)
        self.lbl_comprobacion = QLabel()
        self.lbl_comprobacion.setWordWrap(True)
        self.lbl_comprobacion.setTextFormat(Qt.RichText)
        self.lbl_comprobacion.setStyleSheet("background: #eef3fb; border: 1px solid #b9cbe6; border-radius: 6px; "
                                            "padding: 6px 10px;")
        lay.addWidget(self.lbl_comprobacion)

        # --- paneles Original / Traducción
        self.tabla = QTableWidget(0, 3)
        self.tabla.setHorizontalHeaderLabels(["Hora", "Original", "Traducción"])
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.setWordWrap(True)
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tabla.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        hd = self.tabla.horizontalHeader()
        hd.setSectionResizeMode(COL_HORA, QHeaderView.Fixed)
        hd.setSectionResizeMode(COL_OR, QHeaderView.Stretch)
        hd.setSectionResizeMode(COL_TR, QHeaderView.Stretch)
        hd.sectionResized.connect(lambda *a: self._timer_filas.start(120))
        self._timer_filas = QTimer(self)
        self._timer_filas.setSingleShot(True)
        self._timer_filas.timeout.connect(self.tabla.resizeRowsToContents)
        self.tabla.cellDoubleClicked.connect(lambda r, c: self._corregir(r))
        lay.addWidget(self.tabla, 1)

        # --- acciones inferiores
        h = QHBoxLayout()
        b_corr = QPushButton("✏  Corregir segmento")
        b_corr.clicked.connect(lambda: self._corregir(self.tabla.currentRow()))
        b_retr = QPushButton("↻  Volver a traducir todo")
        b_retr.clicked.connect(self._retraducir_todo)
        b_glos = QPushButton("📖  Glosario")
        b_glos.clicked.connect(self._glosario)
        b_exp = QPushButton("💾  Exportar")
        m = QMenu(self)
        a = QAction("Texto (TXT): original y traducción", self)
        a.triggered.connect(lambda: self._exportar("txt"))
        m.addAction(a)
        a = QAction("Subtítulos SRT del original", self)
        a.triggered.connect(lambda: self._exportar("srt_or"))
        m.addAction(a)
        a = QAction("Subtítulos SRT de la traducción", self)
        a.triggered.connect(lambda: self._exportar("srt_tr"))
        m.addAction(a)
        b_exp.setMenu(m)
        b_limp = QPushButton("🗑  Limpiar")
        b_limp.clicked.connect(self._limpiar)
        b_aj = QPushButton("⚙  Ajustes")
        b_aj.clicked.connect(self._ajustes)
        for b in (b_corr, b_retr, b_glos, b_exp, b_limp, b_aj):
            h.addWidget(b)
        h.addStretch(1)
        lay.addLayout(h)
        self.statusBar().showMessage("Todo el procesamiento se hace en este equipo.")

    # ================================================================== dispositivos
    def _actualizar_dispositivos(self) -> None:
        if self.estado != "detenido":
            QMessageBox.information(self, "Dispositivos", "Detén la captura antes de cambiar de dispositivo.")
            return
        try:
            self._mics, self._sals = listar_dispositivos()
        except Exception as e:  # noqa: BLE001
            self._mics, self._sals = [], []
            QMessageBox.critical(self, "Audio", f"No se pudo acceder al sistema de audio de Windows:\n{e}")
        for cmb, lista, guardado in ((self.cmb_mic, self._mics, self.cfg.microfono_id),
                                     (self.cmb_sis, self._sals, self.cfg.salida_id)):
            cmb.blockSignals(True)
            cmb.clear()
            for d in lista:
                cmb.addItem(d.nombre + ("  (predeterminado)" if d.predeterminado else ""), d.id)
            idx = cmb.findData(guardado) if guardado else -1
            if idx < 0:
                idx = next((i for i, d in enumerate(lista) if d.predeterminado), 0)
            if lista:
                cmb.setCurrentIndex(idx)
            cmb.blockSignals(False)
        if not self._mics:
            self.lbl_est_mic.setText("⚠ No se ha encontrado ningún micrófono")
            self.lbl_est_mic.setObjectName("error")
        else:
            self.lbl_est_mic.setText("Detenido")
            self.lbl_est_mic.setObjectName("estado_off")
        if not self._sals:
            self.lbl_est_sis.setText("⚠ No se ha encontrado ningún dispositivo de salida")
            self.lbl_est_sis.setObjectName("error")
        else:
            self.lbl_est_sis.setText("Detenido")
            self.lbl_est_sis.setObjectName("estado_off")
        self._repolish(self.lbl_est_mic, self.lbl_est_sis)
        for cmb in (self.cmb_mic, self.cmb_sis):
            cmb.setToolTip(cmb.currentText())
        integrados = [d for d in self._mics if any(k in d.nombre.lower() for k in ("array", "integrad", "internal"))]
        if self._mics and len(integrados) == len(self._mics):
            self.lbl_aviso_mic.setText(
                f"ℹ Windows solo muestra {len(self._mics)} micrófono(s), y parece(n) integrado(s): "
                + ", ".join(d.nombre for d in self._mics) + ". Si tienes un micrófono externo, conéctalo, "
                "comprueba que aparece en Configuración › Sistema › Sonido › Entrada y pulsa «Actualizar dispositivos».")
        else:
            self.lbl_aviso_mic.setText("")
        self.statusBar().showMessage(f"Dispositivos: {len(self._mics)} micrófono(s), {len(self._sals)} salida(s).", 8000)

    def _guardar_fuentes(self) -> None:
        self.cfg.usar_microfono = self.chk_mic.isChecked()
        self.cfg.usar_sistema = self.chk_sis.isChecked()
        self.cfg.microfono_id = self.cmb_mic.currentData()
        self.cfg.salida_id = self.cmb_sis.currentData()
        self.cfg.guardar()
        self._actualizar_botones()

    # ================================================================== modelos
    def _rellenar_modelos_asr(self) -> None:
        inst = self.man.asr_instalados()
        rec = recomendar_modelo_asr(inst)
        elegido = self.cfg.modelo_asr if self.cfg.modelo_asr in inst else rec
        self.cmb_asr.blockSignals(True)
        self.cmb_asr.clear()
        for m in self.man.asr:
            txt = f"{m.nombre} (~{m.ram_gb:.1f} GB RAM)"
            if m.id == recomendar_modelo_asr():
                txt += " ★"
            if m.id not in inst:
                txt += " — no instalado"
            self.cmb_asr.addItem(txt, m.id)
            if m.id not in inst:
                it = self.cmb_asr.model().item(self.cmb_asr.count() - 1)
                it.setEnabled(False)
        i = self.cmb_asr.findData(elegido)
        self.cmb_asr.setCurrentIndex(i if i >= 0 else 0)
        self.cmb_asr.blockSignals(False)

    def _cambiar_modelo_asr(self) -> None:
        mid = self.cmb_asr.currentData()
        if mid == self.cfg.modelo_asr and self.motor.modelo is not None:
            return
        if self.estado != "detenido":
            QMessageBox.information(self, "Modelo", "Detén la captura para cambiar de modelo.")
            self._rellenar_modelos_asr()
            return
        self.cfg.modelo_asr = mid
        self.cfg.guardar()
        self._cargar_modelo_asr()

    def _cargar_modelo_asr(self) -> None:
        inst = self.man.asr_instalados()
        if not inst:
            self.motor.descargar_modelo()
            self.lbl_motor.setText("⚠ No hay ningún modelo de voz instalado. Pulsa «Modelos…» para descargar "
                                   f"uno (recomendado: {self.man.asr_por_id(recomendar_modelo_asr()).nombre}).")
            self._actualizar_botones()
            return
        mid = self.cmb_asr.currentData()
        if mid not in inst:
            mid = recomendar_modelo_asr(inst)
        m = self.man.asr_por_id(mid)
        _, disp = memoria_gb()
        if disp and disp < m.ram_gb:
            r = QMessageBox.warning(
                self, "Memoria", f"{m.nombre} necesita unos {m.ram_gb:.1f} GB de RAM y ahora hay {disp:.1f} GB "
                "libres. Puede ir muy lento o fallar. ¿Cargarlo de todos modos?",
                QMessageBox.Yes | QMessageBox.No)
            if r != QMessageBox.Yes:
                self.lbl_motor.setText("Modelo no cargado (memoria insuficiente). Elige uno más pequeño.")
                return
        self._cargando = True
        self.motor.descargar_modelo()
        self.lbl_motor.setText(f"⏳ Cargando {m.nombre}… (puede tardar unos segundos)")
        self._actualizar_botones()
        hilos = self.cfg.hilos_cpu or hilos_recomendados()

        def cargar():
            try:
                self.motor.cargar(str(m.carpeta), m.nombre, hilos)
                if not self._gpu_txt:
                    _, txt = info_gpu()
                    gpu = nombre_gpu()
                    self._gpu_txt = txt.replace("GPU NVIDIA detectada", f"GPU detectada: {gpu}") if gpu else txt
                self.puente.modelo_cargado.emit(True, m.id)
            except ErrorModelo as e:
                self.puente.modelo_cargado.emit(False, str(e))
            except Exception as e:  # noqa: BLE001
                self.puente.modelo_cargado.emit(False, f"No se pudo cargar el modelo: {e}")
        threading.Thread(target=cargar, daemon=True).start()

    def _on_modelo_cargado(self, ok: bool, info: str) -> None:
        self._cargando = False
        if ok:
            m = self.man.asr_por_id(info)
            self.lbl_motor.setText(f"✅ Activo: <b>{m.nombre}</b> · faster-whisper / CTranslate2 · CPU int8 · "
                                   f"{self.cfg.hilos_cpu or hilos_recomendados()} hilos · local")
            self.lbl_motor.setToolTip(self._gpu_txt)
            if self._gpu_txt:
                self.statusBar().showMessage(self._gpu_txt, 20000)
            self.cfg.modelo_asr = info
            self.cfg.guardar()
        else:
            self.lbl_motor.setText(f"⚠ {info}")
            QMessageBox.critical(self, "Modelo de voz", info)
        self._actualizar_botones()

    def _abrir_modelos(self) -> None:
        d = DialogoModelos(self.man, self)
        d.exec()
        if d.cambiado:
            self.traductor.descargar_de_memoria()
            antes = self.motor.modelo is not None
            self._rellenar_modelos_asr()
            if not antes or self.cfg.modelo_asr not in self.man.asr_instalados():
                if self.estado == "detenido":
                    self._cargar_modelo_asr()
            self._actualizar_info_traduccion()
            self._actualizar_botones()

    def _cambiar_offline(self, valor: bool) -> None:
        if not valor:
            r = QMessageBox.question(
                self, "Permitir red",
                "Al desactivar el modo sin conexión, la aplicación podrá conectarse a Internet SOLO para "
                "descargar los modelos que confirmes en la ventana «Modelos».\n\nLa transcripción y la "
                "traducción siguen siendo locales. ¿Continuar?")
            if r != QMessageBox.Yes:
                self.chk_offline.blockSignals(True)
                self.chk_offline.setChecked(True)
                self.chk_offline.blockSignals(False)
                return
        red.establecer_sin_conexion(valor)
        self.cfg.sin_conexion = valor
        self.cfg.guardar()
        self.statusBar().showMessage("Modo sin conexión activado: la red está bloqueada." if valor else
                                     "Red permitida solo para descargas de modelos que confirmes.")

    # ================================================================== idiomas
    # Copias en atributos simples: el hilo de traducción no debe leer widgets de Qt.
    def _origen(self) -> str | None:
        o = self.cfg.idioma_origen
        return None if o == AUTO else o

    def _destino(self) -> str:
        return self.cfg.idioma_destino

    def _cambiar_idiomas(self) -> None:
        self.cfg.idioma_origen = self.cmb_or.currentData()
        self.cfg.idioma_destino = self.cmb_de.currentData()
        self.cfg.guardar()
        self.motor.idioma = self._origen()
        self._actualizar_info_traduccion()

    def _cambiar_modo_traduccion(self, valor: bool) -> None:
        self.cfg.traducir = valor
        self.cfg.guardar()
        # cada modo tiene su idioma hablado (por defecto: español al transcribir, inglés al traducir)
        self.cmb_or.blockSignals(True)
        self.cmb_or.setCurrentIndex(max(0, self.cmb_or.findData(self.cfg.idioma_origen)))
        self.cmb_or.blockSignals(False)
        self.motor.idioma = self._origen()
        self.tabla.setColumnHidden(COL_TR, not valor)
        self.cmb_de.setEnabled(valor)
        if valor:
            # traduce lo ya transcrito que no se había traducido
            for s in self.sesion.copia():
                if s.estado_traduccion in ("desactivada", "pendiente"):
                    s.estado_traduccion = "pendiente"
                    self._cola_tr.put(s.id)
        self._actualizar_info_traduccion()
        QTimer.singleShot(50, self.tabla.resizeRowsToContents)

    def _actualizar_info_traduccion(self) -> None:
        d = self._destino()
        o = self._origen()
        if not self.cfg.traducir:
            txt = "Traducción desactivada: se muestra solo la transcripción en el idioma original."
        elif o:
            if o == d:
                txt = "No hace falta traducir: el idioma hablado y el de destino son el mismo."
            elif self.traductor.disponible(o, d):
                txt = (f"✅ Traducción local: OPUS-MT ({self.traductor.descripcion_ruta(o, d)}) · CTranslate2 · CPU")
            elif self.man.ruta(o, d):
                txt = f"⚠ Falta el modelo {nombre(o)} → {nombre(d)}. Instálalo en «Modelos…»."
            else:
                txt = f"⚠ {nombre(o)} → {nombre(d)} no está disponible sin conexión."
        else:
            disp = [nombre(c) for c in IDIOMAS if c != d and self.traductor.disponible(c, d)]
            txt = ("Origen automático. Traducción local a " + nombre(d) + " disponible desde: " +
                   (", ".join(disp) if disp else "ningún idioma (instala modelos en «Modelos…»)"))
        self.lbl_tr.setText(txt)

    # ================================================================== control de captura
    def _actualizar_botones(self) -> None:
        listo = self.motor.modelo is not None and not self._cargando
        fuentes = (self.chk_mic.isChecked() and bool(self._mics)) or (self.chk_sis.isChecked() and bool(self._sals))
        self.b_ini.setEnabled(self.estado in ("detenido", "probando") and listo and fuentes)
        self.b_probar.setEnabled(self.estado in ("detenido", "probando") and fuentes)
        self.b_probar.setText("⏹ Terminar prueba" if self.estado == "probando" else "🎚 Probar entrada")
        self.b_pau.setEnabled(self.estado in ("capturando", "pausado"))
        self.b_pau.setText("▶  Reanudar" if self.estado == "pausado" else "⏸  Pausar")
        self.b_det.setEnabled(self.estado in ("capturando", "pausado"))
        for w in (self.chk_mic, self.chk_sis, self.cmb_mic, self.cmb_sis, self.cmb_asr):
            w.setEnabled(self.estado == "detenido")
        if self.estado == "detenido":
            if not listo:
                self.lbl_estado.setText("Esperando al modelo de voz…" if self._cargando else
                                        "Instala o elige un modelo de voz para empezar.")
            elif not fuentes:
                self.lbl_estado.setText("Elige al menos una fuente de audio.")
            else:
                self.lbl_estado.setText("Listo. Pulsa Iniciar.")

    def _reloj(self) -> float:
        return time.monotonic() - self.t0

    def _fuentes_elegidas(self) -> list[tuple[str, str]] | None:
        fuentes = []
        if self.chk_mic.isChecked():
            if not self.cmb_mic.currentData():
                QMessageBox.warning(self, "Micrófono", "No hay micrófono disponible. Conecta uno y pulsa "
                                    "«Actualizar dispositivos».")
                return None
            fuentes.append(("mic", self.cmb_mic.currentData()))
        if self.chk_sis.isChecked():
            if not self.cmb_sis.currentData():
                QMessageBox.warning(self, "Audio del sistema", "No hay dispositivo de salida disponible.")
                return None
            fuentes.append(("sistema", self.cmb_sis.currentData()))
        return fuentes or None

    def _probar_entrada(self) -> None:
        """Abre las fuentes y muestra el nivel sin transcribir, traducir ni grabar."""
        if self.estado == "probando":
            self._cerrar_capturas()
            self.estado = "detenido"
            self._actualizar_botones()
            return
        fuentes = self._fuentes_elegidas()
        if not fuentes:
            return
        for f, dev in fuentes:
            cap = Captura(f, dev, lambda fuente, audio: None, self.puente.estado_fuente.emit)
            self.capturas[f] = cap
            self._poner_estado_fuente(f, "⏳ Abriendo dispositivo…", "estado_off")
            cap.start()
        self.estado = "probando"
        self.lbl_estado.setText("🎚 Prueba de entrada: habla o reproduce audio y mira el nivel. "
                                "No se transcribe ni se graba nada.")
        self._actualizar_botones()

    def _cerrar_capturas(self) -> None:
        for f, c in list(self.capturas.items()):
            c.detener()
            self._poner_estado_fuente(f, "Detenido", "estado_off")
        self.capturas.clear()

    def iniciar(self) -> None:
        if self.estado == "probando":
            self._cerrar_capturas()
            self.estado = "detenido"
        if self.motor.modelo is None:
            QMessageBox.warning(self, "Modelo", "No hay modelo de voz cargado. Abre «Modelos…».")
            return
        fuentes = self._fuentes_elegidas()
        if not fuentes:
            self._actualizar_botones()
            return
        if not self._sesion_iniciada:
            self.t0 = time.monotonic()
            self._sesion_iniciada = True
        self.motor.idioma = self._origen()
        self.motor.haz = self.cfg.haz_busqueda
        for f, dev in fuentes:
            seg = Segmentador(f, self._reloj, self.motor.encolar, umbral=self.cfg.umbral_vad,
                              silencio_fin_ms=self.cfg.silencio_fin_ms, max_frase_s=self.cfg.max_frase_s)
            seg.provisional = self.cfg.mostrar_provisional
            self.segmentadores[f] = seg
            cap = Captura(f, dev, self._al_audio, self.puente.estado_fuente.emit)
            self.capturas[f] = cap
            self._poner_estado_fuente(f, "⏳ Abriendo dispositivo…", "estado_off")
            cap.start()
        self.estado = "capturando"
        self.lbl_estado.setText("🔴 Escuchando…")
        self._actualizar_botones()

    def _al_audio(self, fuente: str, audio) -> None:
        # Se ejecuta en el hilo de captura: VAD y segmentación (ligero)
        seg = self.segmentadores.get(fuente)
        if seg is not None:
            try:
                seg.alimentar(audio)
            except Exception as e:  # noqa: BLE001
                self.puente.estado_fuente.emit(fuente, "error", f"Error al procesar el audio: {e}")

    def pausar(self) -> None:
        if self.estado == "capturando":
            # Primero se deja de entregar audio; después se cierra la frase que estaba en curso.
            self.estado = "pausado"
            for f, c in self.capturas.items():
                c.pausar(True)
            for f, c in self.capturas.items():
                seg = self.segmentadores.get(f)
                if seg:
                    seg.vaciar()
                self._poner_estado_fuente(f, "⏸ En pausa (no se procesa audio)", "estado_off")
            self._quitar_provisionales()
            self.lbl_estado.setText("⏸ En pausa. El audio no se procesa. «Reanudar» continúa la misma sesión.")
        elif self.estado == "pausado":
            for f, c in self.capturas.items():
                c.pausar(False)
                self._poner_estado_fuente(f, "🔴 Capturando: " + c.nombre_dispositivo, "estado_ok")
            self.estado = "capturando"
            self.lbl_estado.setText("🔴 Escuchando…")
        self._actualizar_botones()

    def detener(self) -> None:
        for f, c in list(self.capturas.items()):
            c.pausar(True)
            c.detener()
            seg = self.segmentadores.get(f)
            if seg:
                seg.vaciar()
            self._poner_estado_fuente(f, "Detenido", "estado_off")
        self.capturas.clear()
        self.segmentadores.clear()
        self.estado = "detenido"
        QTimer.singleShot(1500, self._vaciar_pendientes)
        self._actualizar_botones()

    def _vaciar_pendientes(self) -> None:
        if self.motor.pendientes() or self.motor.ocupado:
            QTimer.singleShot(500, self._vaciar_pendientes)
            return
        self.motor.vaciar_pendiente()
        self._quitar_provisionales()

    # ================================================================== estados de fuentes
    def _poner_estado_fuente(self, fuente: str, texto: str, obj: str) -> None:
        lbl = self.lbl_est_mic if fuente == "mic" else self.lbl_est_sis
        lbl.setText(texto)
        lbl.setToolTip(texto)
        lbl.setObjectName(obj)
        self._repolish(lbl)

    def _on_estado_fuente(self, fuente: str, estado: str, msg: str) -> None:
        if estado == "capturando":
            if self.estado == "probando":
                self._poner_estado_fuente(fuente, "🎚 Probando (sin transcribir): " + msg, "estado_ok")
            else:
                self._poner_estado_fuente(fuente, "🔴 Capturando: " + msg, "estado_ok")
        elif estado == "error":
            self._poner_estado_fuente(fuente, "⚠ " + msg, "error")
            self.capturas.pop(fuente, None)
            self.segmentadores.pop(fuente, None)
            if not self.capturas and self.estado != "detenido":
                self.segmentadores.clear()
                self.estado = "detenido"
                self.lbl_estado.setText("Captura detenida por un error.")
                self._actualizar_botones()
            QMessageBox.warning(self, "Audio", msg)
        elif estado == "aviso":
            self._poner_estado_fuente(fuente, "⚠ " + msg, "aviso")
        elif estado == "detenido" and fuente not in self.capturas:
            self._poner_estado_fuente(fuente, "Detenido", "estado_off")

    def _on_error_asr(self, msg: str) -> None:
        self.statusBar().showMessage("⚠ " + msg, 15000)
        if "memoria" in msg.lower():
            QMessageBox.warning(self, "Memoria", msg)

    # ================================================================== resultados
    def _on_resultado(self, r: Resultado) -> None:
        if not r.final:
            if not self.cfg.mostrar_provisional or self.estado != "capturando":
                return
            texto = " ".join(t for _, _, t in r.frases)
            self._poner_provisional(r.fuente, r.frases[0][0] if r.frases else 0, texto)
            return
        self._quitar_provisional(r.fuente)
        if r.duracion_audio:
            self._latencias = (self._latencias + [r.duracion_proceso / r.duracion_audio])[-10:]
        for ini, fin, txt in r.frases:
            seg = Segmento(ini, fin, r.fuente, txt, r.idioma)
            if not self.cfg.traducir:
                seg.estado_traduccion = "desactivada"
            idx = self.sesion.agregar(seg)
            self._insertar_fila(idx, seg)
            if self.cfg.traducir:
                self._cola_tr.put(seg.id)

    def _filas_finales(self) -> int:
        return len(self.sesion.segmentos)

    def _abajo(self) -> bool:
        sb = self.tabla.verticalScrollBar()
        return sb.value() >= sb.maximum() - 40

    def _insertar_fila(self, idx: int, seg: Segmento) -> None:
        abajo = self._abajo()
        # las filas provisionales quedan siempre al final
        self.tabla.insertRow(idx)
        self._prov_filas = {f: r + 1 for f, r in self._prov_filas.items()}
        self._pintar_fila(idx, seg)
        if abajo:
            self.tabla.scrollToBottom()

    def _pintar_fila(self, fila: int, seg: Segmento) -> None:
        it = QTableWidgetItem(f"{hms(seg.inicio)}\n{ICONO.get(seg.fuente, '')} {seg.idioma or ''}")
        it.setForeground(QBrush(QColor("#5f6670")))
        it.setData(Qt.UserRole, seg.id)
        self.tabla.setItem(fila, COL_HORA, it)
        ito = QTableWidgetItem(seg.original + ("  ✏" if seg.editado else ""))
        self.tabla.setItem(fila, COL_OR, ito)
        self.tabla.setItem(fila, COL_TR, self._item_traduccion(seg))
        self.tabla.resizeRowToContents(fila)

    def _item_traduccion(self, seg: Segmento) -> QTableWidgetItem:
        e = seg.estado_traduccion
        if e == "ok":
            it = QTableWidgetItem(seg.traduccion)
        elif e == "igual":
            it = QTableWidgetItem("No hace falta traducir (mismo idioma)")
            it.setForeground(QBrush(QColor("#8a9099")))
        elif e == "desactivada":
            it = QTableWidgetItem("")
        elif e == "pendiente":
            it = QTableWidgetItem("…")
            it.setForeground(QBrush(QColor("#8a9099")))
        elif e == "sin_modelo":
            it = QTableWidgetItem(f"⚠ Sin modelo local {seg.idioma}→{self._destino()}")
            it.setForeground(QBrush(QColor("#8a5a00")))
        else:
            it = QTableWidgetItem("⚠ " + seg.traduccion)
            it.setForeground(QBrush(QColor("#b00020")))
        return it

    def _poner_provisional(self, fuente: str, inicio: float, texto: str) -> None:
        abajo = self._abajo()
        fila = self._prov_filas.get(fuente)
        if fila is None:
            fila = self.tabla.rowCount()
            self.tabla.insertRow(fila)
            self._prov_filas[fuente] = fila
        it = QTableWidgetItem(f"{hms(inicio)}\n{ICONO.get(fuente, '')} …")
        it.setForeground(QBrush(QColor("#8a9099")))
        self.tabla.setItem(fila, COL_HORA, it)
        it = QTableWidgetItem(texto + " …")
        f = QFont(self.tabla.font())
        f.setItalic(True)
        it.setFont(f)
        it.setForeground(QBrush(QColor("#6b7380")))
        self.tabla.setItem(fila, COL_OR, it)
        it = QTableWidgetItem("(provisional: se traducirá al completar la frase)")
        it.setForeground(QBrush(QColor("#a0a6ae")))
        self.tabla.setItem(fila, COL_TR, it)
        self.tabla.resizeRowToContents(fila)
        if abajo:
            self.tabla.scrollToBottom()

    def _quitar_provisional(self, fuente: str) -> None:
        fila = self._prov_filas.pop(fuente, None)
        if fila is None:
            return
        self.tabla.removeRow(fila)
        self._prov_filas = {f: (r - 1 if r > fila else r) for f, r in self._prov_filas.items()}

    def _quitar_provisionales(self) -> None:
        for f in list(self._prov_filas):
            self._quitar_provisional(f)

    # ================================================================== traducción (hilo propio)
    def _bucle_traduccion(self) -> None:
        while True:
            sid = self._cola_tr.get()
            if sid is None:
                return
            seg = self.sesion.por_id(sid)
            if seg is None:
                continue
            if not self.cfg.traducir:
                seg.estado_traduccion = "desactivada"
                self.puente.traducido.emit(sid)
                continue
            destino = self._destino()
            origen = seg.idioma or self._origen() or destino
            try:
                if origen == destino:
                    seg.traduccion = ""          # no se duplica el texto original
                    seg.estado_traduccion = "igual"
                else:
                    seg.traduccion = self.traductor.traducir(seg.original, origen, destino)
                    seg.estado_traduccion = "ok"
            except SinModelo:
                seg.traduccion = ""
                seg.estado_traduccion = "sin_modelo"
            except Exception as e:  # noqa: BLE001
                seg.traduccion = f"Error de traducción: {e}"
                seg.estado_traduccion = "error"
            self.puente.traducido.emit(sid)

    def _on_traducido(self, sid: int) -> None:
        fila = self.sesion.indice(sid)
        seg = self.sesion.por_id(sid)
        if fila < 0 or seg is None:
            return
        abajo = self._abajo()
        self.tabla.setItem(fila, COL_TR, self._item_traduccion(seg))
        self.tabla.resizeRowToContents(fila)
        if abajo:
            self.tabla.scrollToBottom()

    def _retraducir_todo(self) -> None:
        if not self.cfg.traducir:
            QMessageBox.information(self, "Traducción", "Activa primero «Traducir a:» (modo Traducción).")
            return
        for s in self.sesion.copia():
            s.estado_traduccion = "pendiente"
            fila = self.sesion.indice(s.id)
            self.tabla.setItem(fila, COL_TR, self._item_traduccion(s))
            self._cola_tr.put(s.id)

    # ================================================================== corrección, glosario, exportar
    def _corregir(self, fila: int) -> None:
        segs = self.sesion.copia()
        if fila < 0 or fila >= len(segs):
            if fila >= len(segs):
                QMessageBox.information(self, "Corregir", "Ese texto es provisional; espera a que se complete.")
            else:
                QMessageBox.information(self, "Corregir", "Selecciona primero un segmento.")
            return
        seg = segs[fila]
        destino = self._destino()

        def retraducir(texto: str) -> str:
            origen = seg.idioma or self._origen() or destino
            return texto if origen == destino else self.traductor.traducir(texto, origen, destino)

        d = DialogoCorregir(seg.original, seg.traduccion, retraducir, self)
        if d.exec():
            nuevo_or, nueva_tr = d.valores()
            cambio_or = nuevo_or != seg.original
            seg.original = nuevo_or
            seg.editado = seg.editado or cambio_or or nueva_tr != seg.traduccion
            if cambio_or and nueva_tr == seg.traduccion:
                # el usuario corrigió el original pero no retradujo: se traduce si el modo está activo
                seg.estado_traduccion = "pendiente" if self.cfg.traducir else "desactivada"
                if self.cfg.traducir:
                    self._cola_tr.put(seg.id)
            elif not nueva_tr:
                seg.traduccion = ""
                seg.estado_traduccion = "desactivada" if not self.cfg.traducir else seg.estado_traduccion
            else:
                seg.traduccion = nueva_tr
                seg.estado_traduccion = "ok"
            self._pintar_fila(fila, seg)

    def _glosario(self) -> None:
        DialogoGlosario(self.glosario, self, idioma=self._origen()).exec()

    def _exportar(self, tipo: str) -> None:
        segs = self.sesion.copia()
        if not segs:
            QMessageBox.information(self, "Exportar", "Todavía no hay texto que exportar.")
            return
        paths.EXPORTACIONES.mkdir(exist_ok=True)
        base = time.strftime("clase_%Y-%m-%d_%H%M")
        if tipo == "txt":
            nombre_arch, filtro = base + ".txt", "Texto (*.txt)"
        elif tipo == "srt_or":
            nombre_arch, filtro = base + "_original.srt", "Subtítulos (*.srt)"
        else:
            nombre_arch, filtro = base + f"_{self._destino()}.srt", "Subtítulos (*.srt)"
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar", str(paths.EXPORTACIONES / nombre_arch), filtro)
        if not ruta:
            return
        if tipo == "txt":
            texto = exportar.a_txt(segs)
        elif tipo == "srt_or":
            texto = exportar.a_srt(segs, "original")
        else:
            texto = exportar.a_srt(segs, "traduccion")
        try:
            exportar.guardar(texto, ruta)
            self.statusBar().showMessage(f"Exportado: {ruta}", 10000)
        except OSError as e:
            QMessageBox.critical(self, "Exportar", f"No se pudo guardar el archivo:\n{e}")

    def _limpiar(self) -> None:
        if self.sesion.segmentos and QMessageBox.question(
                self, "Limpiar", "¿Borrar todo el texto de la sesión? (Exporta antes si lo quieres guardar)") \
                != QMessageBox.Yes:
            return
        self.sesion.vaciar()
        self.tabla.setRowCount(0)
        self._prov_filas.clear()
        self.motor.reiniciar_contexto()
        self._sesion_iniciada = self.estado != "detenido"
        if self._sesion_iniciada:
            self.t0 = time.monotonic()

    def _ajustes(self) -> None:
        hilos_antes = self.cfg.hilos_cpu
        if DialogoAjustes(self.cfg, self).exec():
            self._aplicar_estilo()
            self.motor.haz = self.cfg.haz_busqueda
            for s in self.segmentadores.values():
                s.umbral = self.cfg.umbral_vad
                s.silencio_fin = self.cfg.silencio_fin_ms / 1000
                s.max_frase = self.cfg.max_frase_s
                s.provisional = self.cfg.mostrar_provisional
            if self.cfg.hilos_cpu != hilos_antes and self.estado == "detenido" and self.motor.modelo is not None:
                self._cargar_modelo_asr()
            QTimer.singleShot(50, self.tabla.resizeRowsToContents)

    # ================================================================== temporizador de interfaz
    @staticmethod
    def _diagnostico_nivel(c: Captura) -> tuple[int, str, str]:
        """(valor 0-100 de la barra, texto, color) a partir del nivel medido en la captura."""
        db = c.nivel_db
        valor = int(max(0, min(100, (db + 60) * 100 / 60)))      # −60 dBFS → 0 %, 0 dBFS → 100 %
        if time.monotonic() < c.saturado_hasta:
            return valor, f"{db:.0f} dBFS · ¡SATURACIÓN! baja el volumen", "#c62828"
        if db < -60:
            return valor, f"{db:.0f} dBFS · sin señal", "#9aa1ab"
        if db < -45:
            return valor, f"{db:.0f} dBFS · muy baja", "#e0a100"
        if db < -35:
            return valor, f"{db:.0f} dBFS · baja", "#e0a100"
        return valor, f"{db:.0f} dBFS · correcta", "#1f8a3b"

    def _tic(self) -> None:
        for f, barra in (("mic", self.niv_mic), ("sistema", self.niv_sis)):
            c = self.capturas.get(f)
            if c is None or c.pausado:
                barra.setValue(0)
                barra.setFormat("en pausa" if c is not None else "—")
                continue
            v, txt, color = self._diagnostico_nivel(c)
            barra.setValue(v)
            barra.setFormat(txt)
            barra.setStyleSheet(f"QProgressBar::chunk {{ background: {color}; }}")
        self._actualizar_comprobacion()
        if self.estado == "capturando":
            pend = self.motor.pendientes()
            rtf = (sum(self._latencias) / len(self._latencias)) if self._latencias else 0
            txt = "🔴 Escuchando…"
            if pend >= 2:
                txt += f"  ·  {pend} frases en cola (el modelo no da abasto: prueba uno más pequeño)"
            if rtf:
                txt += f"  ·  velocidad {1 / rtf:.1f}× tiempo real" if rtf > 0 else ""
            self.lbl_estado.setText(txt)

    def _actualizar_comprobacion(self) -> None:
        """Resumen de lo que entra antes de transcribir: dispositivo, señal, idioma, modelo, traducción."""
        partes = []
        for f, chk, cmb in (("mic", self.chk_mic, self.cmb_mic), ("sistema", self.chk_sis, self.cmb_sis)):
            if not chk.isChecked():
                continue
            c = self.capturas.get(f)
            nombre_dev = (c.nombre_dispositivo if c and c.nombre_dispositivo else cmb.currentText()) or "ninguno"
            if c is None:
                señal = "señal: sin medir (pulsa «Probar entrada»)"
            elif c.pausado:
                señal = "en pausa"
            else:
                señal = "señal: " + self._diagnostico_nivel(c)[1] + (f" · {c.formato}" if c.formato else "")
            partes.append(f"{ICONO[f]} <b>{nombre_dev}</b> — {señal}")
        if not partes:
            partes.append("⚠ Ninguna fuente marcada")
        o = self._origen()
        idioma = (f"<b>{nombre(o)}</b> (fijo, sin detección)" if o else
                  "<b>Automático</b> (detecta en cada frase; puede confundir idiomas)")
        modelo = f"<b>{self.motor.nombre_modelo}</b> · CPU int8" if self.motor.modelo is not None else "sin cargar"
        tr = (f"a <b>{nombre(self._destino())}</b>" if self.cfg.traducir else "<b>desactivada</b>")
        self.lbl_comprobacion.setText(
            "<b>Comprobación de entrada:</b> " + " &nbsp;|&nbsp; ".join(partes) +
            f"<br>Idioma hablado: {idioma} &nbsp;|&nbsp; Modelo: {modelo} &nbsp;|&nbsp; Traducción: {tr}")

    def _aplicar_estilo(self) -> None:
        self.setStyleSheet(hoja_estilo(self.cfg.tam_letra))
        from PySide6.QtGui import QFontMetrics
        f = fuente(self.cfg.tam_letra + 3)
        self.tabla.setColumnWidth(COL_HORA, QFontMetrics(f).horizontalAdvance("00:00:00") + 36)
        self.tabla.resizeRowsToContents()

    @staticmethod
    def _repolish(*ws) -> None:
        for w in ws:
            w.style().unpolish(w)
            w.style().polish(w)

    def closeEvent(self, e) -> None:  # noqa: N802
        if self.sesion.segmentos and QMessageBox.question(
                self, "Salir", "¿Salir? El texto no exportado se perderá (no se guarda nada automáticamente).") \
                != QMessageBox.Yes:
            e.ignore()
            return
        for c in self.capturas.values():
            c.detener()
        self.motor.detener()
        self._cola_tr.put(None)
        self.cfg.guardar()
        e.accept()


def ejecutar() -> int:
    import sys
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("Traducción en tiempo real")
    w = VentanaPrincipal()
    w.show()
    return app.exec()
