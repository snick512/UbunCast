from ..qt import Qt, QtCore, QtGui, QtWidgets as W, Signal
import time

from .accessibility import identify
from .theme import palette
from ..config import AUDIO_KINDS, ANCHORED_KINDS


class Meter(W.QLineEdit):
    def __init__(self, parent=None, large=False):
        super().__init__(parent)
        self.peak, self.rms, self.hold = -90.0, -90.0, -90.0
        self.large = large
        self.last_readout = 0.0
        self.setReadOnly(True)
        self.setFrame(False)
        self.setObjectName("audioMeter")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        identify(self, "Audio level", "Read-only peak and RMS levels in decibels full scale. Updated at most once per second; 0 dBFS is digital clipping.")
        self.setMinimumHeight(33 if large else 9)
        self.setToolTip("Sample peak / RMS in dBFS. Leave headroom below 0 dBFS.")
        self._readout()

    def sizeHint(self):
        return QtCore.QSize(120, 33 if self.large else 9)

    def minimumSizeHint(self):
        return self.sizeHint()

    def _readout(self):
        def value(db):
            return "below -89 dBFS (silence)" if db <= -89 else f"{db:.1f} dBFS"
        text = f"Peak {value(self.peak)}; RMS {value(self.rms)}"
        if self.peak >= -.1:
            text += "; near digital clipping"
        if self.text() != text:
            self.setText(text)
        self.last_readout = time.monotonic()

    def focusInEvent(self, event):
        self._readout()
        super().focusInEvent(event)

    def set_level(self, peak, rms=None):
        self.peak, self.rms = peak, peak if rms is None else rms
        self.hold = max(peak, self.hold - 1.2)
        if time.monotonic() - self.last_readout >= 1:
            self._readout()
        self.update()

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        width, height = self.width(), 10 if self.large else max(5, self.height() - 2)
        rect = QtCore.QRectF(0, 1, width, height)
        painter.fillRect(rect, QtGui.QColor("#242330"))
        gradient = QtGui.QLinearGradient(0, 0, width, 0)
        gradient.setColorAt(0, QtGui.QColor("#65f59b"))
        gradient.setColorAt(.75, QtGui.QColor("#e3e668"))
        gradient.setColorAt(1, QtGui.QColor("#ff596d"))
        fraction = lambda db: max(0.0, min(1.0, (db + 60) / 60))
        painter.fillRect(QtCore.QRectF(0, 1, width * fraction(self.peak), height), gradient)
        painter.fillRect(QtCore.QRectF(width * fraction(self.hold), 0, 2, height + 2), QtGui.QColor("#f5f5fa"))
        if self.large:
            font = painter.font()
            font.setPointSizeF(7)
            painter.setFont(font)
            painter.setPen(self.palette().color(QtGui.QPalette.ColorRole.Text))
            for db in (-60, -36, -24, -12, 0):
                x = int(width * fraction(db))
                painter.drawText(max(0, min(width - 25, x - 9)), 28, str(db))
        if self.hasFocus():
            painter.setPen(QtGui.QPen(self.palette().color(QtGui.QPalette.ColorRole.Text), 2))
            painter.drawRect(self.rect().adjusted(1, 1, -1, -1))
        painter.end()


class Preview(W.QWidget):
    moved = Signal(str, int, int)

    def __init__(self, engine, parent=None):
        super().__init__(parent)
        self.engine, self.selected, self.sources = engine, None, []
        self.target = QtCore.QRectF()
        self.drag_start = None
        self.original = None
        self.setMinimumSize(240, 150)
        self.setSizePolicy(W.QSizePolicy.Policy.Expanding, W.QSizePolicy.Policy.Expanding)
        self.setToolTip("Select a visual source, then drag it in the preview to position it. Double-click the source to edit its size and properties.")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.describe()

    def describe(self):
        source = next((s for s in self.sources if s["id"] == self.selected), None)
        detail = "No visual source selected."
        instructions = "Select a visual source in Sources. Arrow keys move it one canvas pixel; Shift plus an arrow moves it ten. Source settings also provide numeric Position controls."
        if source and source["kind"] in ANCHORED_KINDS:
            c = source["settings"]["caption" if source["kind"] == "captions" else "now_playing"]
            detail = f"Selected {source['name']}, {c['position']}, aligned {c['alignment']}. Edit this source to change placement and font."
            instructions = "Open this source's editor to choose screen position, alignment, font and colors. This overlay uses anchored positions."
        elif source and source["kind"] not in AUDIO_KINDS:
            s = source["settings"]
            detail = f"Selected {source['name']}, X {s['x']}, Y {s['y']}, width {s['width']}, height {s['height']} pixels."
        identify(self, "Program preview. " + detail, instructions)
        self.setToolTip(instructions)

    def keyPressEvent(self, event):
        source = next((s for s in self.sources if s["id"] == self.selected), None)
        directions = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
        if source and source["kind"] not in AUDIO_KINDS | ANCHORED_KINDS and event.key() in directions:
            dx, dy = directions[event.key()]
            step = 10 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1
            self.moved.emit(source["id"], source["settings"]["x"] + dx * step, source["settings"]["y"] + dy * step)
            event.accept()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.fillRect(self.rect(), QtGui.QColor("#050508"))
        with self.engine.lock:
            image = self.engine.preview
        if image and not image.isNull():
            size = image.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
            self.target = QtCore.QRectF((self.width() - size.width()) / 2, (self.height() - size.height()) / 2, size.width(), size.height())
            painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawImage(self.target, image)
            source = next((s for s in self.sources if s["id"] == self.selected), None)
            if source and source["visible"] and source["kind"] not in AUDIO_KINDS | ANCHORED_KINDS:
                s = source["settings"]
                scale = self.target.width() / image.width()
                rect = QtCore.QRectF(self.target.x() + s["x"] * scale, self.target.y() + s["y"] * scale, s["width"] * scale, s["height"] * scale)
                painter.setPen(QtGui.QPen(QtGui.QColor(palette(self.engine.config["appearance"])["accent"]), 1.5))
                painter.drawRect(rect)
        else:
            painter.setPen(QtGui.QColor("#9693ac"))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Your program preview")
        if self.hasFocus():
            # A two-tone ring remains visible over both light and dark preview frames.
            painter.setPen(QtGui.QPen(QtGui.QColor("#000000"), 4))
            painter.drawRect(self.rect().adjusted(3, 3, -3, -3))
            painter.setPen(QtGui.QPen(QtGui.QColor("#ffffff"), 2))
            painter.drawRect(self.rect().adjusted(3, 3, -3, -3))
        painter.end()

    def mousePressEvent(self, event):
        source = next((s for s in self.sources if s["id"] == self.selected), None)
        if source and source["kind"] not in AUDIO_KINDS | ANCHORED_KINDS and self.target.width():
            self.drag_start = event.position()
            self.original = source["settings"]["x"], source["settings"]["y"]

    def mouseReleaseEvent(self, event):
        if self.drag_start is None:
            return
        scale = self.engine.config["video"]["width"] / self.target.width()
        delta = event.position() - self.drag_start
        self.moved.emit(self.selected, int(self.original[0] + delta.x() * scale), int(self.original[1] + delta.y() * scale))
        self.drag_start = None


class MixerStrip(W.QWidget):
    mute_changed = Signal(str, bool)
    gain_changed = Signal(str, float)
    mixing_requested = Signal(str)

    def __init__(self, source, parent=None):
        super().__init__(parent)
        self.identifier = source["id"]
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(0, 10, 0, 10)
        row = W.QHBoxLayout()
        self.name = W.QLabel(source["name"])
        self.name.setTextFormat(Qt.TextFormat.PlainText)
        self.name.setWordWrap(True)
        row.addWidget(self.name, 1)
        self.mixing = W.QPushButton("Mixing")
        self.mixing.clicked.connect(lambda: self.mixing_requested.emit(self.identifier))
        row.addWidget(self.mixing)
        self.mute = W.QPushButton("Mute")
        self.mute.setCheckable(True)
        self.mute.setMaximumWidth(85)
        self.mute.toggled.connect(lambda muted: self.mute_changed.emit(self.identifier, muted))
        row.addWidget(self.mute)
        layout.addLayout(row)
        self.meter = Meter()
        layout.addWidget(self.meter)
        row = W.QHBoxLayout()
        self.slider = W.QSlider(Qt.Orientation.Horizontal)
        # Native sliders expose integer values. Keep those values in real dB,
        # with a native decimal editor alongside for precise 0.1 dB adjustment.
        self.slider.setRange(-60, 18)
        self.slider.setPageStep(3)
        self.slider.setValue(round(source["gain_db"]))
        self.gain = W.QDoubleSpinBox()
        self.gain.setRange(-60, 18)
        self.gain.setDecimals(1)
        self.gain.setSingleStep(.1)
        self.gain.setSuffix(" dB")
        self.gain.setKeyboardTracking(False)
        self.gain.setMinimumWidth(100)
        self.slider.valueChanged.connect(self._slider_gain)
        self.gain.valueChanged.connect(self._precise_gain)
        self.slider.sliderReleased.connect(lambda: self.gain_changed.emit(self.identifier, float(self.slider.value())))
        self.slider.actionTriggered.connect(self._keyboard_gain)
        row.addWidget(self.slider, 1)
        row.addWidget(self.gain)
        layout.addLayout(row)
        self.update_source(source)

    def _keyboard_gain(self, action):
        if not self.slider.isSliderDown():
            QtCore.QTimer.singleShot(0, lambda: self.gain_changed.emit(self.identifier, float(self.slider.value())))

    def _slider_gain(self, value):
        self.gain.blockSignals(True)
        self.gain.setValue(value)
        self.gain.blockSignals(False)

    def _precise_gain(self, value):
        self.slider.blockSignals(True)
        self.slider.setValue(round(value))
        self.slider.blockSignals(False)
        self.gain_changed.emit(self.identifier, value)

    def update_source(self, source):
        self.name.setText(source["name"])
        name = source["name"]
        identify(self, name + " audio controls")
        identify(self.mute, "Mute " + name, "Checked means this source is muted on all its audio routes.")
        identify(self.mixing, "Mixing selections for " + name, "Assign this input to Main and any combination of the five additional stereo recording tracks.")
        identify(self.slider, name + " gain fader", "Gain in decibels. Arrow keys change one dB; the adjacent gain editor allows 0.1 dB steps.")
        identify(self.gain, name + " gain in decibels", "Precise source gain. Arrow keys adjust by 0.1 dB. Enter applies a typed value.")
        identify(self.meter, name + " audio level", self.meter.accessibleDescription())
        self.mute.blockSignals(True)
        self.mute.setChecked(source["muted"])
        self.mute.setText("Mute")
        self.mute.blockSignals(False)
        focused = W.QApplication.focusWidget()
        editing_gain = focused is not None and (focused is self.gain or self.gain.isAncestorOf(focused))
        if not self.slider.isSliderDown() and not editing_gain:
            self.slider.blockSignals(True)
            self.gain.blockSignals(True)
            self.slider.setValue(round(source["gain_db"]))
            self.gain.setValue(source["gain_db"])
            self.slider.blockSignals(False)
            self.gain.blockSignals(False)
