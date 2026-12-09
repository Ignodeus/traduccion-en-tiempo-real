"""Estilo visual: letra grande, botones grandes y buen contraste."""
from PySide6.QtGui import QFont


def fuente(tam: int) -> QFont:
    f = QFont("Segoe UI")
    f.setPixelSize(tam)
    return f


def ajustar_columnas(tabla, tam: int, extra: int = 56, maximo: int = 520) -> None:
    """Ancho de columnas calculado con la fuente real (ResizeToContents no tiene en cuenta la hoja de estilo)."""
    from PySide6.QtGui import QFontMetrics
    fm = QFontMetrics(fuente(tam))
    fh = QFontMetrics(fuente(tam + 2))
    for c in range(tabla.columnCount()):
        h = tabla.horizontalHeaderItem(c)
        ancho = fh.horizontalAdvance(h.text() if h else "") + 30
        for r in range(tabla.rowCount()):
            it = tabla.item(r, c)
            if it is not None:
                ancho = max(ancho, fm.horizontalAdvance(it.text()) + extra)
        tabla.setColumnWidth(c, min(ancho, maximo))

def hoja_estilo(tam: int) -> str:
    return f"""
    QWidget {{ font-size: {tam}px; font-family: "Segoe UI"; }}
    QMainWindow, QDialog {{ background: #f6f7f9; }}
    QGroupBox {{ font-weight: bold; border: 1px solid #c9ced6; border-radius: 8px;
                 margin-top: 14px; padding: 8px; background: white; }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; }}
    QPushButton {{ padding: 8px 14px; border-radius: 8px; border: 1px solid #b8bfca;
                   background: #ffffff; }}
    QPushButton:hover {{ background: #eef2f7; }}
    QPushButton:disabled {{ color: #9aa1ab; background: #f0f1f3; }}
    QPushButton[grande="true"] {{ font-size: {tam + 5}px; font-weight: bold; padding: 12px 24px; min-width: 150px; }}
    QPushButton#iniciar {{ background: #1f8a3b; color: white; border-color: #176d2e; }}
    QPushButton#iniciar:hover {{ background: #1a7a33; }}
    QPushButton#pausar {{ background: #e0a100; color: #1d1d1d; border-color: #b88400; }}
    QPushButton#detener {{ background: #c62828; color: white; border-color: #9e1f1f; }}
    QPushButton#iniciar:disabled, QPushButton#pausar:disabled, QPushButton#detener:disabled {{
        background: #d9dce1; color: #8a9099; border-color: #c9ced6; }}
    QLabel#privacidad {{ background: #e3f4e8; color: #11592a; border: 2px solid #1f8a3b;
                         border-radius: 8px; padding: 8px 12px; font-weight: bold; font-size: {tam + 1}px; }}
    QLabel#aviso {{ color: #8a5a00; }}
    QLabel#error {{ color: #b00020; font-weight: bold; }}
    QLabel#estado_ok {{ color: #11592a; font-weight: bold; }}
    QLabel#estado_off {{ color: #5f6670; }}
    QTableWidget {{ background: white; gridline-color: #e3e6ea; font-size: {tam + 3}px;
                    selection-background-color: #d6e6ff; selection-color: black; }}
    QHeaderView::section {{ background: #e9edf2; padding: 6px; font-weight: bold; border: none;
                            border-right: 1px solid #c9ced6; font-size: {tam + 1}px; }}
    QProgressBar {{ border: 1px solid #c9ced6; border-radius: 4px; text-align: center; height: 14px; }}
    QProgressBar::chunk {{ background: #2e7dd7; }}
    """
