"""Ventana e ícono en la barra (PySide6)."""
import sys
import threading
import time
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets as W
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from . import (autostart, benchmark, cli, config, engine, icons, meeting, nearby, public, rating,
               stability, system)
from .system import System

LABELS = {"normal": ("auto", "Automático"), "reunion": ("video", "Reunión"),
          "gaming": ("game", "Juegos"), "descarga": ("download", "Descargar")}
IDLE_EVERY = 60  # segundos entre actualizaciones cuando la ventana no está en uso
USES = {"Videollamadas": "video", "Películas": "movie", "Juegos": "game", "Descargas": "download"}
TRAY = {"#0a7d3f": "#3ddc84", "#b45309": "#f5a524", "#d1242f": "#ff5c66"}  # sobre barra oscura
GREEN, YELLOW, RED, GREY = "#0a7d3f", "#b45309", "#d1242f", "#8f8f8f"
INK, MUTED, LINE = "#0a0a0a", "#666666", "#eaeaea"
LEVELS = {rating.BIEN: (GREEN, "↑", "Muy bien", "#e8f7ee"),
          rating.JUSTO: (YELLOW, "→", "Justo", "#fdf2e3"),
          rating.MAL: (RED, "↓", "Mal", "#fdecee"),
          rating.SIN_DATO: (GREY, "–", "Sin medir", "#f2f2f2")}
HEADLINES = {rating.BIEN: "Tu conexión está muy bien", rating.JUSTO: "Tu conexión está regular",
             rating.MAL: "Tu conexión está floja", rating.SIN_DATO: "Todavía no conozco esta red"}
STYLE = """
QWidget { background:#ffffff; color:#0a0a0a; font-size:15px;
    font-family:"Geist","Inter","Adwaita Sans","Liberation Sans"; }
QLabel { background:transparent; }
QFrame#card { background:#ffffff; border:1px solid #eaeaea; border-radius:16px; }
QFrame#card QWidget { background:transparent; }
QFrame#line { background:#eaeaea; border:none; max-height:1px; min-height:1px; }
QPushButton, QToolButton { background:#ffffff; border:1px solid #eaeaea; border-radius:10px;
    padding:11px 18px; font-weight:500; }
QPushButton:hover, QToolButton:hover { border-color:#0a0a0a; }
QToolButton:checked { background:#0a0a0a; border-color:#0a0a0a; color:#ffffff; }
QFrame#card QPushButton#primary, QPushButton#primary { background:#0a0a0a; color:#ffffff;
    border:1px solid #0a0a0a; }
QFrame#card QPushButton#small { padding:6px 12px; font-size:13px; }
QPushButton#link { background:transparent; border:none; color:#666666; padding:6px 0; }
QPushButton#link:hover { color:#0a0a0a; }
QTabWidget::pane { border:none; border-top:1px solid #eaeaea; }
QTabBar::tab { background:transparent; border:none; border-bottom:2px solid transparent;
    color:#666666; padding:10px 4px; margin-right:24px; font-weight:500; }
QTabBar::tab:selected { color:#0a0a0a; border-bottom:2px solid #0a0a0a; }
QComboBox { border:1px solid #eaeaea; border-radius:8px; padding:6px 12px; }
QListWidget { background:transparent; border:none; outline:none; }
QListWidget::item { border:1px solid #eaeaea; border-radius:10px; padding:10px; margin:3px 0; color:#0a0a0a; }
QListWidget::item:selected { background:#fafafa; border-color:#0a0a0a; }
QCheckBox { spacing:10px; }
QCheckBox::indicator, QListWidget::indicator { width:16px; height:16px; border:1px solid #cccccc;
    border-radius:5px; background:#ffffff; }
QCheckBox::indicator:checked, QListWidget::indicator:checked { background:#0a0a0a;
    border-color:#0a0a0a; image:url(@CHECK@); }
QScrollArea { border:none; }
QScrollBar:vertical { width:8px; background:transparent; }
QScrollBar::handle:vertical { background:#d4d4d4; border-radius:4px; min-height:40px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
"""


def icon(color):
    """Ícono de la barra: las ondas de wifi en el color del estado."""
    return QtGui.QIcon(icons.tray(color, 32))


def label(text="", size=15, color=INK, weight=400, wrap=True):
    widget = W.QLabel(text)
    widget.setTextFormat(QtCore.Qt.TextFormat.PlainText)
    widget.setWordWrap(wrap)
    widget.setStyleSheet(f"font-size:{size}px;color:{color};font-weight:{weight}")
    return widget


def chip(text, color=INK, background="#f2f2f2"):
    widget = label(text, 12, color, 600, wrap=False)
    widget.setStyleSheet(widget.styleSheet()
                         + f";background:{background};border-radius:9px;padding:3px 9px")
    widget.setSizePolicy(W.QSizePolicy.Policy.Maximum, W.QSizePolicy.Policy.Fixed)
    return widget


def picture(name, size, color=INK):
    widget = W.QLabel()
    widget.setPixmap(icons.pixmap(name, color, size))
    widget.setFixedSize(size, size)
    return widget


def card(padding=22):
    frame = W.QFrame()
    frame.setObjectName("card")
    box = W.QVBoxLayout(frame)
    box.setContentsMargins(padding, padding, padding, padding)
    return frame, box


def divider():
    line = W.QFrame()
    line.setObjectName("line")
    return line


def row(*widgets, spacing=10):
    """Fila; None es espacio flexible."""
    layout = W.QHBoxLayout()
    layout.setSpacing(spacing)
    for widget in widgets:
        if widget is None:
            layout.addStretch()
        else:
            layout.addWidget(widget)
    return layout


def clear(layout):
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().hide()
            item.widget().deleteLater()
        elif item.layout():
            clear(item.layout())


def strength(signal):
    return "Señal débil" if signal < 40 else "Señal media" if signal < 60 else "Señal buena"


class Chart(W.QWidget):
    """Señal de la red actual a lo largo del tiempo."""

    def __init__(self):
        super().__init__()
        self.samples, self.limit = [], 40
        self.setMinimumHeight(130)

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        width, height = self.width() - 44, self.height() - 12
        y = lambda value: 6 + height * (1 - value / 100)
        for value in (0, 50, 100):
            p.setPen(QtGui.QColor(LINE))
            p.drawLine(0, int(y(value)), width, int(y(value)))
            p.setPen(QtGui.QColor(GREY))
            p.drawText(width + 8, int(y(value)) + 5, f"{value}")
        pen = QtGui.QPen(QtGui.QColor(YELLOW), 1, QtCore.Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.drawLine(0, int(y(self.limit)), width, int(y(self.limit)))
        if not self.samples:
            return
        step = width / 59
        points = [QtCore.QPointF(width - step * (len(self.samples) - 1 - i), y(v))
                  for i, v in enumerate(self.samples)]
        p.setPen(QtGui.QPen(QtGui.QColor(INK), 2))
        p.drawPolyline(points)
        p.setBrush(QtGui.QColor(INK))
        p.drawEllipse(points[-1], 3.5, 3.5)


class Window(W.QWidget):
    done = QtCore.Signal(object)
    notice = QtCore.Signal(str, str)

    def __init__(self):
        super().__init__()
        self.system, self.busy, self.data, self.best = System(), False, {}, None
        self.scanned, self.sampled, self.signal = 0, 0, stability.Signal()
        self.refreshed = 0
        self.cards, self.layouts, self.listed = [], [], None
        self.was_compact = False
        self.seen = {}
        self.setWindowTitle("better-wifi")
        self.setWindowIcon(QtGui.QIcon(icons.logo(64)))
        self.setStyleSheet(STYLE.replace(
            "@CHECK@", (Path(__file__).parent / "assets" / "check.svg").as_posix()))
        self.resize(1100, 760)
        root = W.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        self.pages = W.QStackedWidget()
        root.addWidget(self.pages)
        self.build_simple()
        self.build_advanced()
        self.build_nearby()

        self.tray = W.QSystemTrayIcon(icon(GREY), self)
        menu = W.QMenu()
        menu.addAction("Abrir", self.show_front)
        for key, (_, text) in LABELS.items():
            menu.addAction(text, lambda k=key: self.choose_mode(k))
        menu.addSeparator()
        menu.addAction("Salir", W.QApplication.quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda r: r == W.QSystemTrayIcon.ActivationReason.Trigger and self.show_front())
        self.tray.show()

        self.done.connect(self.render)
        if sys.platform != "linux":
            # sin systemd: la app avisa y aplica las reglas ella misma
            self.notice.connect(lambda title, body: self.tray.showMessage(title, body))
            self.system.notify = self.notice.emit
            rules = QtCore.QTimer(self)
            rules.timeout.connect(lambda: self.work(self.tick))
            rules.start(300_000)
        threading.Thread(target=self.watch_calls, daemon=True).start()
        timer = QtCore.QTimer(self)
        timer.timeout.connect(self.refresh_if_due)
        timer.start(5_000)
        self.refresh()

    # --- construcción ---
    def page(self):
        scroll = W.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = W.QWidget()
        layout = W.QVBoxLayout(inner)
        layout.setSpacing(14)
        self.layouts.append(layout)
        scroll.setWidget(inner)
        self.pages.addWidget(scroll)
        return layout

    def button(self, text, slot, style=None):
        b = W.QPushButton(text)
        b.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        if style:
            b.setObjectName(style)
        b.clicked.connect(slot)
        return b

    def tile(self, name, text, slot):
        b = W.QToolButton()
        b.setText("  " + text)
        b.setIcon(QtGui.QIcon(icons.pixmap(name, INK, 32)))
        b.setIconSize(QtCore.QSize(26, 26))
        b.setMinimumHeight(58)
        b.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        b.setSizePolicy(W.QSizePolicy.Policy.Expanding, W.QSizePolicy.Policy.Fixed)
        b.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(slot)
        return b

    def back(self):
        return row(self.button("← Volver", lambda: self.pages.setCurrentIndex(0), "link"), None)

    def build_simple(self):
        page = self.page()
        self.gaps = []
        mark = W.QLabel()
        mark.setPixmap(icons.logo(34))
        name = W.QLabel(f'<span style="font-weight:800">better</span>'
                        f'<span style="font-weight:400;color:{GREY}">wifi</span>')
        name.setStyleSheet("font-size:21px;letter-spacing:-0.5px")
        page.addLayout(row(mark, name, None, self.button(
            "Detalles avanzados →", lambda: self.pages.setCurrentIndex(1), "link")))
        page.addStretch(1)
        self.gap(page, 36)

        self.top = W.QBoxLayout(W.QBoxLayout.Direction.TopToBottom)
        self.top.setSpacing(28)
        page.addLayout(self.top)
        status = W.QVBoxLayout()
        status.setSpacing(10)
        self.dot = W.QLabel()
        self.dot.setFixedSize(10, 10)
        self.subtitle = label("", 15, MUTED)
        status.addStretch()
        line = W.QHBoxLayout()
        line.setSpacing(10)
        line.addWidget(self.dot)
        line.addWidget(self.subtitle, 1)
        status.addLayout(line)
        self.title = label("Revisando tu conexión…", 40, weight=800)
        self.advice = label("", 17, MUTED)
        self.switch_button = self.button("Cambiar de red", self.use_best, "primary")
        status.addWidget(self.title)
        status.addWidget(self.advice)
        self.level_line = label("", 14, GREY)
        status.addWidget(self.level_line)
        self.meeting_line = label("", 14, GREY)
        status.addWidget(self.meeting_line)
        status.addLayout(row(self.switch_button, None))
        status.addStretch()
        self.top.addLayout(status, 3)
        self.others_card, self.others = card(18)
        self.others.setSpacing(10)
        self.top.addWidget(self.others_card, 2)

        self.banner, box = card()
        self.banner.setStyleSheet("QFrame#card{background:#fff5f5;border:1px solid #f3c2c5}")
        box.addWidget(label("Estás en una red pública", 18, RED, 700))
        self.why = label("", 14, MUTED)
        box.addWidget(self.why)
        self.vpn = self.button("Proteger toda mi conexión", self.toggle_vpn, "primary")
        self.trust = self.button("Es una red segura", lambda: self.mark(True))
        box.addLayout(row(self.vpn, self.trust, None))
        self.banner.hide()
        page.addWidget(self.banner)
        self.gap(page, 22)

        self.uses = W.QGridLayout()
        self.uses.setSpacing(12)
        page.addLayout(self.uses)
        self.checked_at = label("", 12, GREY)
        page.addWidget(self.checked_at)
        self.gap(page, 22)
        self.question = label("¿Qué vas a hacer?", 18, weight=700)
        page.addWidget(self.question)
        self.mode_grid = W.QGridLayout()
        self.mode_grid.setSpacing(8)
        self.modes = {}
        for key, (art, text) in LABELS.items():
            b = self.tile(art, text, lambda _=False, k=key: self.choose_mode(k))
            b.setCheckable(True)
            b.toggled.connect(lambda on, b=b, n=art: b.setIcon(
                QtGui.QIcon(icons.pixmap(n, "#ffffff" if on else INK, 32))))
            self.modes[key] = b
        page.addLayout(self.mode_grid)
        self.gap(page, 10)
        self.tiles = [self.tile("search", "Redes cercanas", self.show_nearby),
                      self.tile("refresh", "Revisar mis redes", self.measure)]
        page.addLayout(row(*self.tiles, spacing=8))
        page.addStretch(1)

    def gap(self, layout, size):
        spacer = W.QWidget()
        spacer.setFixedHeight(size)
        self.gaps.append((spacer, size))
        layout.addWidget(spacer)

    def build_advanced(self):
        outer = W.QWidget()
        page = W.QVBoxLayout(outer)
        page.setSpacing(10)
        self.layouts.append(page)
        self.pages.addWidget(outer)
        page.addLayout(self.back())
        page.addWidget(label("Detalles", 30, weight=800))
        self.tabs = W.QTabWidget()
        self.tabs.tabBar().setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        page.addWidget(self.tabs, 1)

        def tab(title):
            scroll = W.QScrollArea()  # solo se usa si la ventana es muy chica
            scroll.setWidgetResizable(True)
            scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            inner = W.QWidget()
            layout = W.QVBoxLayout(inner)
            layout.setContentsMargins(0, 16, 0, 0)
            layout.setSpacing(14)
            scroll.setWidget(inner)
            self.tabs.addTab(scroll, title)
            return layout

        summary = tab("Resumen")
        frame, self.pick = card(24)
        self.pick.setSpacing(12)
        summary.addWidget(frame)
        frame, box = card(24)
        self.country = W.QComboBox()
        for code, (name, _) in sorted(benchmark.COUNTRIES.items(), key=lambda c: c[1][0]):
            self.country.addItem(name, code)
        self.country.activated.connect(self.choose_country)
        box.addLayout(row(label("Comparado con lo típico en tu país", 16, weight=700, wrap=False), None,
                          self.country))
        self.benchmark = W.QVBoxLayout()
        self.benchmark.setSpacing(8)
        box.addLayout(self.benchmark)
        summary.addWidget(frame)
        summary.addStretch()

        networks = tab("Mis redes")
        frame, self.table = card(8)
        self.table.setSpacing(0)
        networks.addWidget(frame)
        networks.addStretch()

        stable = tab("Señal")
        frame, box = card()
        self.stability_text = label("", 14, MUTED)
        self.chart = Chart()
        self.chart.setMinimumHeight(240)
        box.addWidget(self.stability_text)
        box.addWidget(self.chart)
        stable.addWidget(frame)
        stable.addStretch()

        settings = tab("Ajustes")
        frame, box = card()
        self.auto = W.QCheckBox("Cambiar de red automáticamente")
        self.auto.clicked.connect(self.save_networks)
        box.addWidget(self.auto)
        if autostart.supported():
            login = W.QCheckBox("Abrir al iniciar sesión")
            login.setChecked(autostart.enabled())
            login.clicked.connect(autostart.set_enabled)
            box.addWidget(login)
        box.addWidget(divider())
        box.addWidget(label("Redes que puede usar. Arrastra para ordenar: arriba, la preferida.",
                            13, MUTED))
        self.list = W.QListWidget()
        self.list.setDragDropMode(W.QAbstractItemView.DragDropMode.InternalMove)
        self.list.model().rowsMoved.connect(lambda *_: self.save_networks())
        self.list.itemChanged.connect(lambda *_: self.save_networks())
        box.addWidget(self.list)
        self.untrust = self.button("Tratar la red actual como pública", lambda: self.mark(False))
        box.addLayout(row(self.untrust, None))
        settings.addWidget(frame)
        settings.addStretch()

        activity = tab("Actividad")
        frame, self.history = card()
        activity.addWidget(frame)
        self.how = label(
            "Cómo se elige la red recomendada: velocidad de bajada (hasta 100 Mbit/s), más la "
            "mitad de la de subida (hasta 50), menos la mitad de la demora en ms, entre las que "
            "se ven ahora con señal suficiente. El cambio automático sigue el orden de tus redes "
            "y no deja una claramente más rápida solo porque otra tiene más señal.", 13, GREY)
        activity.addWidget(self.how)
        activity.addStretch()

    def choose_country(self, _):
        code = self.country.currentData()

        def action(cfg, state):
            cfg["pais"] = code
            config.save(cfg)

        self.work(action)

    def fill_benchmark(self):
        data = self.data
        code, name = data["country"], data["name"]
        down = data["state"]["medidas"].get(name, {}).get("bajada")
        self.country.setCurrentIndex(self.country.findData(code))
        clear(self.benchmark)
        result = benchmark.verdict(down, code)
        if not result:
            self.benchmark.addWidget(label(
                "Elige un país." if code not in benchmark.COUNTRIES
                else "Falta revisar la red actual.", 14, MUTED))
            return
        text, level = result
        typical = benchmark.COUNTRIES[code][1]
        self.benchmark.addWidget(label(text, 22, LEVELS[level][0], 700))
        for title, value, color in (("Tu red", down, INK), ("Típico", typical, "#bdbdbd")):
            bar = W.QProgressBar()
            bar.setRange(0, 1000)
            bar.setValue(int(1000 * value / max(down, typical)))
            bar.setTextVisible(False)
            bar.setFixedHeight(10)
            bar.setStyleSheet("QProgressBar{background:#f2f2f2;border:none;border-radius:5px}"
                              f"QProgressBar::chunk{{background:{color};border-radius:5px}}")
            caption = label(title, 13, MUTED, wrap=False)
            caption.setFixedWidth(60)
            number = label(f"{value:.0f} Mbit/s", 13, weight=600, wrap=False)
            number.setFixedWidth(90)
            line = row(caption, spacing=12)
            line.addWidget(bar, 1)
            line.addWidget(number)
            self.benchmark.addLayout(line)
        self.benchmark.addWidget(label(
            f"Mediana de bajada en internet fijo: {benchmark.SOURCE}. Tu cifra es una prueba "
            "corta por wifi, así que es orientativa.", 12, GREY))

    def build_nearby(self):
        page = self.page()
        page.addLayout(self.back())
        page.addWidget(label("Redes cercanas", 34, weight=800))
        self.nearby_hint = label("", 15, MUTED)
        page.addWidget(self.nearby_hint)
        self.nearby = W.QVBoxLayout()
        self.nearby.setSpacing(8)
        page.addLayout(self.nearby)
        page.addStretch()

    # --- ventana ---
    def resizeEvent(self, event):
        if self.data and self.compact() != self.was_compact:
            self.was_compact = self.compact()
            self.fill_uses()
            self.fill_others()
        if self.data and event.size().height() != event.oldSize().height():
            # las listas muestran solo lo que entra en el alto actual
            self.fill_nearby(self.data["found"], self.data["name"])
            self.fill_advanced()
        self.arrange()
        super().resizeEvent(event)

    def arrange(self):
        self.top.setDirection(W.QBoxLayout.Direction.LeftToRight if self.width() >= 880
                              else W.QBoxLayout.Direction.TopToBottom)
        per_row = 4 if self.width() >= 720 else 2
        for group, grid in ((list(self.modes.values()), self.mode_grid), (self.cards, self.uses)):
            for index, widget in enumerate(group):
                grid.addWidget(widget, index // per_row, index % per_row)
        compact = self.compact()
        for spacer, size in self.gaps:
            spacer.setFixedHeight(size // 2 if compact and self.height() >= 700 else
                                  size // 4 if compact else size)
        for button in [*self.modes.values(), *self.tiles]:
            button.setMinimumHeight(46 if compact else 58)
        size = 40 if not compact or self.width() >= 1100 else 30
        self.title.setStyleSheet(f"font-size:{size}px;font-weight:800")
        self.layouts[0].setSpacing(8 if compact else 14)
        margin = max(24 if compact else 28, (self.width() - 1040) // 2)
        for layout in self.layouts:
            layout.setContentsMargins(margin, 14 if compact else 24, margin, 14 if compact else 32)

    def show_front(self):
        self.show()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        if W.QSystemTrayIcon.isSystemTrayAvailable():
            event.ignore()
            self.hide()

    def show_nearby(self):
        self.pages.setCurrentIndex(2)
        self.scanned = 0  # fuerza un escaneo nuevo
        self.refresh()

    # --- trabajo en segundo plano ---
    def work(self, action=None, message=None):
        if self.busy:
            return False
        self.busy = True
        self.refreshed = time.time()
        if message:
            self.title.setText(message)
            self.advice.setText("Un momento, por favor")
        # escanear puede dar un pico de demora: al arrancar o al pedirlo, y si no como mucho una
        # vez por minuto, con la ventana en uso y fuera de una reunión
        rescan = not self.scanned or (self.isActiveWindow() and time.time() - self.scanned > 60
                                      and self.data.get("mode") != "reunion")
        if rescan:
            self.scanned = time.time()

        def job():
            try:
                with config.locked():
                    first = not config.config_path().exists()
                    cfg, state = config.load(), config.load_state()
                    if first:  # primera vez: proponer las redes ya guardadas
                        cli.setup(cfg, self.system, state)
                        config.save(cfg)
                    if action:
                        action(cfg, state)
                    why = public.check(cfg, state, self.system)
                    config.save_state(state)
                    name = self.system.active()
                    saved = self.system.saved()
                    signals = self.system.signals(rescan=rescan)
                    result = dict(
                        cfg=cfg, state=state, name=name, why=why, signals=signals, ssids=saved,
                        signal=signals.get(saved.get(name, name), 0),
                        secured=[n for n in saved if not self.system.is_open(n)],
                        found=nearby.networks(self.system.scan(rescan=False), set(saved.values())),
                        details=self.system.details(),
                        country=cfg["pais"] or self.system.country(),
                        mode=engine.current_mode(cfg, state, self.system),
                        vpn=self.system.vpn_status())
            except Exception as error:  # se muestra en la ventana
                result = {"error": str(error)}
            self.done.emit(result)

        threading.Thread(target=job, daemon=True).start()
        return True

    def refresh(self):
        self.work()

    def refresh_if_due(self):
        """Cada actualización lanza varios comandos: seguido solo si la ventana está en uso."""
        if self.isActiveWindow() or time.time() - self.refreshed >= IDLE_EVERY:
            self.refresh()

    def changeEvent(self, event):
        super().changeEvent(event)
        if (event.type() == QtCore.QEvent.Type.ActivationChange and self.isActiveWindow()
                and time.time() - self.refreshed > 5):
            self.refresh()  # al volver a la ventana, datos al día

    def tick(self, cfg, state):
        cli.notify_new_place(state, self.system)
        engine.tick(cfg, state, self.system)

    # --- mostrar ---
    def render(self, data):
        self.busy = False
        if "error" in data:
            self.title.setText("Algo salió mal")
            self.advice.setText(data["error"])
            return
        now = time.time()
        self.seen.update({ssid: (value, now) for ssid, value in data["signals"].items()})
        data["signals"] = {ssid: value for ssid, (value, when) in self.seen.items()
                           if now - when < 120}
        self.data = data
        cfg, state, name, why = data["cfg"], data["state"], data["name"], data["why"]
        medidas, m = state["medidas"], state["medidas"].get(name, {})
        signal = self.signal.add(name, data["signal"]) if name else 0

        level = rating.overall(m, 100) if name else rating.MAL
        headline = HEADLINES[level] if name else "No hay wifi"
        if name and self.signal.weak and level == rating.BIEN:
            level, headline = rating.JUSTO, "Va bien, pero la señal es débil"
        color = RED if why else LEVELS[level][0]
        self.title.setText(headline)
        self.subtitle.setText(f"{name}  ·  {strength(signal)}" if name else "Conéctate a una red")
        self.dot.setStyleSheet(f"background:{color};border-radius:5px")
        self.tray.setIcon(icon(TRAY.get(color, color)))
        self.tray.setToolTip(headline)

        self.best = rating.recommend(cfg["redes"], medidas, data["signals"], data["ssids"], name)
        if not self.best:
            self.advice.setText("Pulsa «Revisar mis redes» para que pueda recomendarte una.")
        elif self.best == name:
            self.advice.setText("Estás en la mejor red disponible.")
        else:
            self.advice.setText(f"Te conviene cambiar a {self.best}.")
        self.switch_button.setVisible(bool(self.best) and self.best != name)
        country = benchmark.verdict(m.get("bajada"), data["country"])
        self.level_line.setVisible(bool(country))
        if country:
            self.level_line.setText(country[0] + ".")

        checked = state.get("reunion") or {}
        fresh = bool(name) and checked.get("red") == name and now - checked.get("hora", 0) < 3600
        self.meeting_line.setVisible(fresh)
        if fresh:
            self.meeting_line.setText(f"Reunión ({self.clock(checked['hora'])}): "
                                      f"{checked['titulo']}. {checked['texto']}".strip())
            self.meeting_line.setStyleSheet(f"font-size:14px;color:{LEVELS[checked['nivel']][0]}")

        self.banner.setVisible(bool(why) or data["vpn"] == "conectada")
        self.why.setText(f"Motivo: {why}. Evita entrar al banco o escribir claves aquí."
                         if why else "La VPN está activa.")
        self.vpn.setText("Desactivar la VPN" if data["vpn"] == "conectada"
                         else "Proteger toda mi conexión")
        self.trust.setVisible(bool(why))
        self.untrust.setVisible(bool(name) and not why)

        self.fill_others()
        self.fill_uses()
        self.checked_at.setText(f"Según la última revisión, a las {self.clock(m['hora'])}"
                                if m.get("hora") else "")
        for key, b in self.modes.items():
            b.setChecked(key == data["mode"])
        self.auto.setChecked(cfg["auto"])
        self.fill_nearby(data["found"], name)
        if not name and nearby.is_new_place(data["found"]):
            self.title.setText("Estás en un lugar nuevo")
            self.advice.setText("Toca «Redes cercanas» para conectarte.")
        self.fill_list(cfg, data["secured"])
        self.fill_advanced()
        self.fill_benchmark()
        self.arrange()

    def compact(self):
        return self.height() < 1080

    def fill_uses(self):
        data = self.data
        m = data["state"]["medidas"].get(data["name"], {})
        compact = self.compact()
        clear(self.uses)
        self.cards = []
        for _, text, value in rating.activities(m):
            tone, arrow, word, _bg = LEVELS[value]
            frame, box = card(12 if compact else 20)
            box.setSpacing(2 if compact else 4)
            words = W.QVBoxLayout()
            words.setSpacing(0)
            words.addWidget(label(text, 13 if compact else 14, MUTED, wrap=False))
            words.addWidget(label(f"{arrow} {word}", 16 if compact else 20, tone, 700, wrap=False))
            if compact:
                line = row(picture(USES[text], 28), spacing=10)
                line.addLayout(words, 1)
                box.addLayout(line)
            else:
                box.addWidget(picture(USES[text], 40))
                box.addSpacing(14)
                box.addLayout(words)
            self.cards.append(frame)

    def fill_others(self):
        """Las otras redes conocidas que se ven ahora, y cómo sería pasarse."""
        data = self.data
        name, medidas = data["name"], data["state"]["medidas"]
        clear(self.others)
        self.others.addWidget(label("Otras redes a tu alcance", 14, MUTED, 600))
        visible = []
        for red in data["cfg"]["redes"]:
            other = red["nombre"]
            signal = data["signals"].get(data["ssids"].get(other, other), 0)
            if other != name and signal:
                visible.append((other, signal))
        if not visible:
            self.others.addWidget(label("No veo otras redes tuyas desde aquí.", 14))
            self.others.addWidget(label("«Redes cercanas» muestra todo lo que hay alrededor.",
                                        13, GREY))
        compact = self.compact()
        self.others.setSpacing(4 if compact else 10)
        for other, signal in visible[:3 if compact else 4]:
            text, level = rating.compare(medidas.get(other), medidas.get(name))
            self.others.addWidget(divider())
            line = W.QHBoxLayout()
            line.setSpacing(12)
            verdict = label(text, 13, LEVELS[level][0], wrap=not compact)
            if compact:
                line.addWidget(label(other, 13, weight=600, wrap=False), 1)
                line.addWidget(verdict)
            else:
                column = W.QVBoxLayout()
                column.setSpacing(2)
                column.addWidget(label(other, 14, weight=600))
                column.addWidget(verdict)
                line.addLayout(column, 1)
            line.addWidget(self.button("Usar", lambda _=False, n=other: self.use(n), "small"))
            self.others.addLayout(line)

    def clock(self, when):
        return time.strftime("%H:%M" if time.time() - when < 86400 else "%d/%m %H:%M",
                             time.localtime(when))

    def band(self, name):
        ssid = self.data["ssids"].get(name, name)
        return self.data["details"].get(ssid, "No se ve ahora")

    def stat(self, title, value, unit, hint):
        box = W.QVBoxLayout()
        box.setSpacing(2)
        box.addWidget(label(title, 13, MUTED))
        number = "–" if value is None else f"{value:.0f}"
        box.addLayout(row(label(number, 34, weight=800, wrap=False),
                          label(unit, 13, MUTED, wrap=False), None, spacing=5))
        box.addWidget(label(hint, 12, GREY))
        return box

    def fill_advanced(self):
        data = self.data
        cfg, name, medidas = data["cfg"], data["name"], data["state"]["medidas"]
        clear(self.pick)
        if self.best:
            m = medidas[self.best]
            self.pick.addLayout(row(chip("Recomendada", GREEN, "#e8f7ee"),
                                    *([chip("Conectada")] if self.best == name else []), None))
            self.pick.addWidget(label(self.best, 24, weight=700))
            self.pick.addWidget(label(" ".join(rating.explain(self.best, name, medidas)), 14, MUTED))
            stats = W.QHBoxLayout()
            stats.addLayout(self.stat("Bajada", m.get("bajada"), "Mbit/s", "Ver y descargar"), 1)
            stats.addLayout(self.stat("Subida", m.get("subida"), "Mbit/s", "Tu cámara y envíos"), 1)
            stats.addLayout(self.stat("Demora", m.get("latencia"), "ms", "Menos es mejor"), 1)
            self.pick.addLayout(stats)
        else:
            self.pick.addWidget(label("Todavía no hay una red medida con señal suficiente.", 15, MUTED))

        low, high = self.signal.spread
        self.chart.samples, self.chart.limit = list(self.signal.samples), self.signal.weak_below
        self.chart.update()
        self.stability_text.setText(
            (f"{name}: entre {low} y {high} % desde que abriste la app. "
             + ("Varía bastante; paredes, puertas o moverte suelen influir."
                if high - low >= 15 else "Los pequeños saltos son normales."))
            + " La línea punteada marca cuándo se considera débil.") if name else "Sin conexión."

        clear(self.table)
        top = max([m.get("bajada") or 0 for m in medidas.values()] + [1])
        for index, red in enumerate(cfg["redes"]):
            n = red["nombre"]
            m = medidas.get(n, {})
            signal = data["signals"].get(data["ssids"].get(n, n), 0)
            if index:
                self.table.addWidget(divider())
            box = W.QVBoxLayout()
            pad = 10 if self.compact() else 16
            box.setContentsMargins(16, pad, 16, pad)
            box.setSpacing(8)
            tags = ([chip("Conectada", "#ffffff", INK)] if n == name else []) + (
                [chip("Recomendada", GREEN, "#e8f7ee")] if n == self.best else [])
            box.addLayout(row(label(n, 16, weight=700, wrap=False), *tags, None,
                              label(self.band(n), 12, GREY, wrap=False)))
            bar = W.QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(max(1, int(100 * (m.get("bajada") or 0) / top)))
            bar.setTextVisible(False)
            bar.setFixedHeight(4)
            bar.setStyleSheet("QProgressBar{background:#f2f2f2;border:none;border-radius:2px}"
                              f"QProgressBar::chunk{{background:{INK};border-radius:2px}}")
            box.addWidget(bar)
            result = benchmark.verdict(m.get("bajada"), data["country"])
            if result:
                box.addWidget(label(result[0], 13, LEVELS[result[1]][0], 600))
            value = lambda v, unit: "–" if v is None else f"{v:.0f} {unit}"
            columns = W.QHBoxLayout()
            for title, text in (("Bajada", value(m.get("bajada"), "Mbit/s")),
                                ("Subida", value(m.get("subida"), "Mbit/s")),
                                ("Demora", value(m.get("latencia"), "ms")),
                                ("Señal", f"{signal} %" if signal else "–"),
                                ("Medida", self.clock(m["hora"]) if m.get("hora") else "nunca")):
                column = W.QVBoxLayout()
                column.setSpacing(0)
                column.addWidget(label(title, 12, GREY, wrap=False))
                column.addWidget(label(text, 14, weight=600, wrap=False))
                columns.addLayout(column, 1)
            box.addLayout(columns)
            self.table.addLayout(box)

        clear(self.history)
        entries = data["state"]["historial"][-max(3, min(12, (self.height() - 340) // 42)):]
        for index, entry in enumerate(reversed(entries)):
            if index:
                self.history.addWidget(divider())
            line = W.QHBoxLayout()
            when = label(self.clock(entry["hora"]), 13, GREY, wrap=False)
            when.setFixedWidth(90)
            line.addWidget(when)
            line.addWidget(label(entry["texto"], 14), 1)
            self.history.addLayout(line)
        if not entries:
            self.history.addWidget(label("Todavía no hay movimientos.", 14, MUTED))

    def fill_nearby(self, found, current):
        clear(self.nearby)
        self.nearby_hint.setText(
            "No conozco ninguna red de aquí. Primero van las abiertas y después las de más señal."
            if nearby.is_new_place(found) else "Toca una red para conectarte.")
        for net in found[:max(3, (self.height() - 260) // 90)]:
            kind = {"abierta": "Abierta, sin clave", "clave": "Pide clave",
                    "empresa": "Red de empresa: conéctala desde el sistema"}[net["tipo"]]
            if net["guardada"]:
                kind = "Ya la conoces"
            b = self.button(f"  {net['ssid'].replace('&', '&&')}\n  {kind} · "
                            f"{strength(net['senal']).lower()}", lambda _=False, n=net: self.join(n))
            b.setStyleSheet("text-align:left")
            b.setIcon(QtGui.QIcon(icons.pixmap(
                "open" if net["tipo"] == "abierta" else "lock", INK, 32)))
            b.setIconSize(QtCore.QSize(30, 30))
            b.setEnabled(net["tipo"] != "empresa" and net["ssid"] != current)
            self.nearby.addWidget(b)

    def fill_list(self, cfg, secured):
        chosen = [r["nombre"] for r in cfg["redes"]]
        names = chosen + sorted(set(secured) - set(chosen))
        if (names, chosen) == self.listed:
            return  # no reconstruir mientras se arrastra
        self.listed = (names, chosen)
        self.list.blockSignals(True)
        self.list.clear()
        for name in names:
            item = W.QListWidgetItem(name)
            item.setData(QtCore.Qt.ItemDataRole.UserRole, name)
            item.setFlags(item.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(QtCore.Qt.CheckState.Checked if name in chosen
                               else QtCore.Qt.CheckState.Unchecked)
            self.list.addItem(item)
        self.list.blockSignals(False)
        self.list.setFixedHeight(min(len(names), 8) * 50 + 8)

    # --- acciones ---
    def use_best(self):
        if self.best:
            self.use(self.best)

    def use(self, target):
        current = self.data.get("name")

        def action(cfg, state):
            if self.system.connect(target):
                # respetar la elección durante una hora
                state["fijada"] = {"nombre": target, "hasta": time.time() + 3600}
                config.record(state, f"Elegiste {target} en lugar de {current}")
            else:
                config.record(state, f"No se pudo conectar a {target}")
                self.system.connect(current)

        self.work(action, "Cambiando de red…")

    def join(self, net):
        ssid, password = net["ssid"], None
        saved = [n for n, s in self.data.get("ssids", {}).items() if s == ssid]
        if not saved and net["tipo"] == "clave":
            password, ok = W.QInputDialog.getText(
                self, "Conectar", f"Clave de {ssid}:", W.QLineEdit.EchoMode.Password)
            if not ok or not password:
                return
        elif not saved:
            box = W.QMessageBox(self)
            box.setTextFormat(QtCore.Qt.TextFormat.PlainText)
            box.setWindowTitle("Red abierta")
            box.setText(f"{ssid} no tiene clave. Cualquiera puede crear una red así. "
                        "Úsala solo si confías en el lugar.")
            box.setStandardButtons(W.QMessageBox.StandardButton.Yes
                                   | W.QMessageBox.StandardButton.Cancel)
            box.button(W.QMessageBox.StandardButton.Yes).setText("Conectarme")
            if box.exec() != W.QMessageBox.StandardButton.Yes:
                return

        def action(cfg, state):
            ok = self.system.connect(saved[0]) if saved else self.system.join(ssid, password)
            config.record(state, f"Conectado a {ssid}" if ok else f"No se pudo conectar a {ssid}")
            if not ok:
                self.system.notify("No se pudo conectar", "Revisa la clave e inténtalo de nuevo.")

        if not self.work(action, "Conectando…"):
            self.nearby_hint.setText("Estoy terminando otra tarea; toca de nuevo en un momento.")
            return
        self.pages.setCurrentIndex(0)

    def save_networks(self, *_):
        items = [self.list.item(i) for i in range(self.list.count())]
        names = [i.data(QtCore.Qt.ItemDataRole.UserRole) for i in items
                 if i.checkState() == QtCore.Qt.CheckState.Checked]
        auto = self.auto.isChecked()

        def action(cfg, state):
            old = {r["nombre"]: r for r in cfg["redes"]}
            cfg["redes"] = [old.get(n, {"nombre": n, "senal_minima": 55}) for n in names]
            cfg["auto"] = auto
            config.save(cfg)

        if not self.work(action):
            QtCore.QTimer.singleShot(500, self.save_networks)

    def choose_mode(self, mode):
        if mode == "reunion":
            return self.prepare_meeting()
        self.work(lambda c, s: engine.set_mode(c, s, self.system, mode), "Cambiando de modo…")

    def prepare_meeting(self):
        def action(cfg, state):
            engine.set_mode(cfg, state, self.system, "reunion")
            result = state["reunion"] = meeting.check(cfg, state, self.system)
            self.system.notify(result["titulo"], result["texto"])

        self.work(action, "Probando la red para tu reunión…")

    def watch_calls(self):
        """Hilo aparte: el temporizador de 5 minutos es lento para una llamada."""
        watch = meeting.Watch(self.system)
        while True:
            try:
                found = watch.step()
                if found:
                    with config.locked():
                        cfg, state = config.load(), config.load_state()
                        meeting.warn(cfg, state, self.system, watch.name, *found)
                        config.save_state(state)
            except Exception as error:  # un fallo puntual no debe apagar el control
                print("control de reunión:", error, file=sys.stderr)
            time.sleep(meeting.EVERY)

    def measure(self):
        self.work(lambda c, s: engine.measure_all(c, s, self.system), "Revisando tus redes…")

    def mark(self, trusted):
        name = self.data.get("name")
        if not name:
            return
        if trusted:
            self.work(lambda c, s: public.trust(s, self.system, name))
        else:
            self.work(lambda c, s: public.mark_public(s, name))

    def toggle_vpn(self):
        status = self.data.get("vpn")
        if status == "no-instalada":
            W.QMessageBox.information(
                self, "VPN", "Falta instalar Cloudflare WARP (paquete cloudflare-warp-bin).\n"
                "Esta versión todavía no lo instala sola.")
            return
        register = False
        if status == "sin-registro":
            answer = W.QMessageBox.question(
                self, "Cloudflare WARP", "Tu tráfico pasará por Cloudflare. Al continuar aceptas "
                "sus términos: https://www.cloudflare.com/application/terms/\n¿Continuar?")
            if answer != W.QMessageBox.StandardButton.Yes:
                return
            register = True

        def action(cfg, state):
            if register and not self.system.vpn_register():
                raise RuntimeError("no se pudo registrar WARP")
            if not self.system.vpn_set(status != "conectada"):
                raise RuntimeError("no se pudo cambiar la VPN")

        self.work(action, "Conectando la VPN…")


def main():
    app = W.QApplication(sys.argv[:1])
    app.setApplicationName("better-wifi")
    app.setQuitOnLastWindowClosed(False)
    # una sola app abierta: un segundo arranque solo muestra la que ya está
    channel = system.instance_name()
    socket = QLocalSocket()
    socket.connectToServer(channel)
    if socket.waitForConnected(500):
        return 0
    QLocalServer.removeServer(channel)
    server = QLocalServer(app)
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    server.listen(channel)
    window = Window()
    server.newConnection.connect(
        lambda: (server.nextPendingConnection().close(), window.show_front()))
    if "--oculta" not in sys.argv or not W.QSystemTrayIcon.isSystemTrayAvailable():
        window.show()
    return app.exec()
