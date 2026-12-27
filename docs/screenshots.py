"""Genera las imágenes del README con redes inventadas (no lee el wifi real).

    QT_QPA_PLATFORM=offscreen python3 docs/screenshots.py
"""
import os
import sys
import tempfile
import time
from pathlib import Path

DOCS = Path(__file__).resolve().parent
sys.path.insert(0, str(DOCS.parent))
os.environ["XDG_CONFIG_HOME"] = os.environ["XDG_STATE_HOME"] = tempfile.mkdtemp()

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

from betterwifi import config, icons, rating, ui  # noqa: E402
from betterwifi.system import Base  # noqa: E402

NETWORKS = {"Casa 5G": (78, "5 GHz · canal 44", 182, 74, 6),
            "Casa Repetidor": (66, "5 GHz · canal 48", 41, 22, 19),
            "Casa 2.4G": (91, "2.4 GHz · canal 6", 9, 6, 41)}


class Demo(Base):
    def active(self): return "Casa 5G"
    def saved(self): return {n: n for n in NETWORKS}
    def is_open(self, name): return name not in NETWORKS
    def signals(self, rescan=True): return {n: v[0] for n, v in NETWORKS.items()}
    def scan(self, rescan=True): return [(v[0], n, "WPA2") for n, v in NETWORKS.items()]
    def details(self): return {n: v[1] for n, v in NETWORKS.items()}
    def country(self): return "AR"
    def vpn_status(self): return "no-instalada"
    def firewall_on(self): return True


cfg = dict(config.DEFAULTS, redes=[{"nombre": n, "senal_minima": 55} for n in NETWORKS])
config.save(cfg)
state = config.load_state()
state["medidas"] = {n: {"bajada": v[2], "subida": v[3], "latencia": v[4], "hora": time.time()}
                    for n, v in NETWORKS.items()}
state["reunion"] = {"red": "Casa 5G", "hora": time.time(), "nivel": rating.BIEN,
                    "titulo": "Lista para la reunión, con video en HD", "texto": ""}
config.save_state(state)

ui.System = Demo
app = QtWidgets.QApplication([])
window = ui.Window()
window.resize(1100, 660)
window.show()


def pump():
    for _ in range(8):
        app.processEvents()
        QtCore.QThread.msleep(30)


def shoot(_):
    window.done.disconnect(shoot)
    pump()
    window.grab().save(str(DOCS / "principal.png"))
    window.pages.setCurrentIndex(1)
    window.tabs.setCurrentIndex(1)
    window.resize(1100, 560)
    pump()
    window.grab().save(str(DOCS / "detalles.png"))
    app.quit()


window.done.connect(shoot)
QtCore.QTimer.singleShot(30_000, app.quit)
app.exec()

banner = QtGui.QImage(1600, 480, QtGui.QImage.Format.Format_ARGB32)
banner.fill(QtGui.QColor("#0a0a0a"))
painter = QtGui.QPainter(banner)
painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
logo = icons.logo(128).toImage()
logo.setDevicePixelRatio(1)
painter.drawImage(QtCore.QRect(736, 56, 128, 128), logo)


def text(y, value, size, color, weight):
    font = QtGui.QFont("Adwaita Sans")
    font.setPixelSize(size)
    font.setWeight(weight)
    painter.setFont(font)
    painter.setPen(QtGui.QColor(color))
    painter.drawText(QtCore.QRect(0, y, 1600, size * 2), QtCore.Qt.AlignmentFlag.AlignHCenter,
                     value)


text(200, "betterwifi", 96, "#ffffff", QtGui.QFont.Weight.ExtraBold)
text(340, "Tu mejor red, sin pensarlo.", 40, "#a3a3a3", QtGui.QFont.Weight.Normal)
painter.end()
banner.save(str(DOCS / "portada.png"))
