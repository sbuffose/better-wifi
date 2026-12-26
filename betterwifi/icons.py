"""Íconos Phosphor (MIT, ver assets/LICENSE) y el logo."""
from pathlib import Path

from PySide6 import QtCore, QtGui
from PySide6.QtSvg import QSvgRenderer

NAMES = {"video": "video-camera", "movie": "film-slate", "game": "game-controller",
         "download": "download-simple", "auto": "lightning", "search": "magnifying-glass",
         "refresh": "arrows-clockwise", "wifi": "wifi-high", "lock": "lock-simple",
         "open": "lock-simple-open"}
LOGO = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
        '<rect width="32" height="32" rx="9" fill="#0a0a0a"/>'
        '<g fill="none" stroke="#fff" stroke-width="2.6" stroke-linecap="round">'
        '<path d="M7.500 13.500a12 12 0 0 1 17 0"/><path d="M11.500 18a6.500 6.500 0 0 1 9 0"/></g>'
        '<circle cx="16" cy="23" r="2.200" fill="#3ddc84"/></svg>')


def _render(svg, size):
    pix = QtGui.QPixmap(size * 2, size * 2)
    pix.fill(QtCore.Qt.GlobalColor.transparent)
    painter = QtGui.QPainter(pix)
    QSvgRenderer(QtCore.QByteArray(svg.encode())).render(painter)
    painter.end()
    pix.setDevicePixelRatio(2)  # nítido en pantallas de alta densidad
    return pix


def pixmap(name, color, size):
    path = Path(__file__).parent / "assets" / f"{NAMES[name]}-duotone.svg"
    return _render(path.read_text(encoding="utf-8").replace("currentColor", color), size)


def tray(color, size):
    """Trazos gruesos: se tiene que leer a 16 px."""
    return _render(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
        f'<g fill="none" stroke="{color}" stroke-width="3.2" stroke-linecap="round">'
        '<path d="M2.500 9a14 14 0 0 1 19 0"/><path d="M7 14a7.500 7.500 0 0 1 10 0"/></g>'
        f'<circle cx="12" cy="19" r="2.600" fill="{color}"/></svg>', size)


def logo(size):
    return _render(LOGO, size)
