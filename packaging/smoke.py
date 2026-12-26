"""Abre la ventana en la máquina de compilación y falla si algo revienta."""
import sys

from PySide6 import QtCore, QtWidgets

from betterwifi import ui

app = QtWidgets.QApplication([])
window = ui.Window()
window.show()
result = []


def done(data):
    if not result:
        result.append(data.get("error"))
        QtCore.QTimer.singleShot(500, app.quit)


window.done.connect(done)
QtCore.QTimer.singleShot(90_000, app.quit)
app.exec()
print("resultado:", result)
sys.exit(0 if result == [None] else 1)
