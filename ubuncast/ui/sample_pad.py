"""Stable native sample buttons below the scene's Sources list."""

from pathlib import Path

from ..config import SAMPLE_PAD_COUNT
from ..qt import Qt, QtCore, QtWidgets as W
from .accessibility import identify
from .help_text import FIELD_HELP


class SamplePadPanel(W.QWidget):
    def __init__(self, command, configure, parent=None, *, kind="sample_pad"):
        super().__init__(parent)
        self.command, self.configure = command, configure
        self.kind, self.pad_name = kind, "Video Pad" if kind == "video_pad" else "Audio Pad"
        self.sources, self.shortcuts, self.runtime = {}, {}, {}
        self.columns = 0
        identify(self, self.pad_name + " controls", "Play, pause, resume, and stop individual slots in the displayed bank.")
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(0, 6, 0, 0)
        header = W.QHBoxLayout()
        self.title = W.QLabel(self.pad_name.upper())
        self.title.setObjectName("eyebrow")
        header.addWidget(self.title)
        self.selector = W.QComboBox()
        self.selector.setSizeAdjustPolicy(W.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.selector.setMinimumContentsLength(6)
        identify(self.selector, "Displayed " + self.pad_name + " bank", "Buttons and this pad type's shortcuts control this bank in the active scene.")
        self.selector.currentIndexChanged.connect(lambda *_: self.render())
        header.addWidget(self.selector, 1)
        layout.addLayout(header)
        self.local_output = W.QCheckBox("Play on system output")
        identify(self.local_output, self.pad_name + " play on system output", FIELD_HELP["settings.local_output"])
        self.local_output.setToolTip(FIELD_HELP["settings.local_output"])
        self.local_output.toggled.connect(self.toggle_local_output)
        layout.addWidget(self.local_output)
        self.scroll = W.QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = W.QWidget()
        self.grid = W.QGridLayout(content)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(6)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.buttons, self.stop_buttons, self.loop_buttons, self.cells = [], [], [], []
        for number in range(1, SAMPLE_PAD_COUNT + 1):
            cell = W.QWidget()
            button = W.QPushButton(str(number), cell)
            button.setObjectName("samplePad")
            button.setCheckable(True)
            button.setAutoRepeat(False)
            button.clicked.connect(lambda checked=False, slot=number: self.trigger(slot))
            self.buttons.append(button)
            stop = W.QToolButton(cell)
            stop.setObjectName("padStop")
            stop.setText("■")
            stop.setAutoRepeat(False)
            stop.clicked.connect(lambda checked=False, slot=number: self.stop_pad(slot))
            self.stop_buttons.append(stop)
            loop = W.QToolButton(cell)
            loop.setObjectName("padStop")
            loop.setText("↻")
            loop.setCheckable(True)
            loop.setAutoRepeat(False)
            loop.toggled.connect(lambda enabled, slot=number: self.toggle_loop(slot, enabled))
            self.loop_buttons.append(loop)
            self.cells.append(cell)
        self.scroll.setWidget(content)
        self.scroll.viewport().installEventFilter(self)
        layout.addWidget(self.scroll, 1)
        row = W.QHBoxLayout()
        self.edit = W.QPushButton("Edit clips" if kind == "video_pad" else "Edit sounds")
        identify(self.edit, "Edit displayed " + self.pad_name, "Opens the media assignments, routes and source settings.")
        self.edit.clicked.connect(lambda: self.configure(self.selector.currentData()))
        self.stop = W.QPushButton("Stop all")
        identify(self.stop, "Stop all in displayed " + self.pad_name + " bank", "Stops and rewinds this bank, clearing its video layer when present. Other sources continue.")
        self.stop.clicked.connect(self.stop_all)
        row.addWidget(self.edit)
        row.addWidget(self.stop)
        layout.addLayout(row)
        self.hint = W.QLabel("")
        self.hint.setObjectName("muted")
        self.hint.setWordWrap(True)
        self.hint.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.hint)
        self.hint.hide()
        self.setSizePolicy(W.QSizePolicy.Policy.Expanding, W.QSizePolicy.Policy.Maximum)
        self.hide()
        self.arrange()

    def eventFilter(self, watched, event):
        if watched is self.scroll.viewport() and event.type() == QtCore.QEvent.Type.Resize:
            QtCore.QTimer.singleShot(0, self.arrange)
        return super().eventFilter(watched, event)

    def arrange(self):
        width = max(130, self.scroll.viewport().width())
        minimum = max(64, self.fontMetrics().height() * 3 + 8)
        columns = max(2, min(5, (width + 6) // (minimum + 6)))
        if columns != self.columns:
            while self.grid.count():
                self.grid.takeAt(0)
            for index, cell in enumerate(self.cells):
                self.grid.addWidget(cell, index // columns, index % columns)
            self.columns = columns
        side = max(minimum, min(112, (width - 6 * (columns - 1)) // columns))
        for cell, button, stop, loop in zip(self.cells, self.buttons, self.stop_buttons, self.loop_buttons):
            cell.setFixedSize(side, side)
            button.setFixedSize(side, side)
            stop.setGeometry(side - 26, side - 24, 24, 22)
            loop.setGeometry(2, side - 24, 24, 22)
        rows = (SAMPLE_PAD_COUNT + columns - 1) // columns
        self.scroll.setFixedHeight(rows * side + (rows - 1) * 6 + 2)
        self.render()

    def update_sources(self, definitions):
        selected = self.selector.currentData()
        self.sources = {source["id"]: source for source in definitions if source["kind"] == self.kind}
        self.selector.blockSignals(True)
        self.selector.clear()
        for identifier, source in self.sources.items():
            self.selector.addItem(source["name"], identifier)
        self.selector.setCurrentIndex(max(0, self.selector.findData(selected)))
        self.selector.blockSignals(False)
        self.setVisible(bool(self.sources))
        self.render()

    def select_source(self, identifier):
        index = self.selector.findData(identifier)
        if index >= 0:
            self.selector.setCurrentIndex(index)

    def set_shortcuts(self, shortcuts):
        self.shortcuts = shortcuts
        self.arrange()

    def update_runtime(self, runtime):
        self.runtime = runtime
        self.render()

    def render(self):
        identifier = self.selector.currentData()
        source = self.sources.get(identifier)
        self.local_output.blockSignals(True)
        self.local_output.setChecked(bool(source and source["settings"].get("local_output", False)))
        self.local_output.setEnabled(bool(source))
        self.local_output.blockSignals(False)
        statuses = {slot["number"]: slot for slot in self.runtime.get(identifier, [])}
        loaded = 0
        for number, button in enumerate(self.buttons, 1):
            pad = source["settings"]["pads"][str(number)] if source else {"path": "", "label": ""}
            name = pad["label"] or (Path(pad["path"]).stem if pad["path"] else "Empty")
            status = statuses.get(number, {"state": "preparing" if pad["path"] else "empty", "error": ""})
            phase = status["state"]
            shortcut = self.shortcuts.get(str(number), "")
            text = self.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, max(24, button.width() - 12))
            action = "Pause" if phase in {"starting", "playing"} else "Resume" if phase == "paused" else "Play"
            icon = "Ⅱ" if action == "Pause" else "▶"
            button.setText(f"{number}  {icon}\n{text.replace('&', '&&')}")
            button.setChecked(phase in {"starting", "playing"})
            button.setEnabled(bool(pad["path"]) and number in statuses)
            detail = f"Pad {number}: {name}. {phase.capitalize()}. "
            detail += (f"Shortcut: {shortcut}. " if shortcut else "")
            detail += status["error"] or "Click to play, pause, or resume. Use the small Stop button to rewind and clear this slot."
            identify(button, f"{action} {self.pad_name} {number}: {name}, {phase}", detail)
            button.setToolTip(detail)
            stop = self.stop_buttons[number - 1]
            identify(stop, f"Stop {self.pad_name} {number}: {name}", "Stop and rewind this slot. Video Pad also clears its picture from the stream.")
            stop.setToolTip(f"Stop and rewind pad {number}" + ("; clear video" if self.kind == "video_pad" else ""))
            stop.setEnabled(bool(pad["path"]) and number in statuses)
            loop = self.loop_buttons[number - 1]
            loop.blockSignals(True)
            loop.setChecked(pad.get("loop", False))
            loop.blockSignals(False)
            loop.setEnabled(bool(pad["path"]))
            identify(loop, f"Loop {self.pad_name} {number}: {name}", "Checked means repeat until stopped. Turning it off lets the current pass finish. This setting is saved for this slot.")
            loop.setToolTip(loop.accessibleDescription())
            loaded += bool(pad["path"])
        self.edit.setEnabled(bool(source))
        self.stop.setEnabled(bool(source))
        self.hint.setText(("Muted in mixer. " if source and source["muted"] else "") +
                          f"{loaded}/10 loaded · Click to play / pause. ■ stops and rewinds.")
        self.hint.setToolTip("Optional shortcuts: Studio settings → Shortcuts → " + self.pad_name)

    def trigger(self, number):
        source = self.sources.get(self.selector.currentData())
        if source and source["settings"]["pads"][str(number)]["path"]:
            self.command("sample.trigger", {"id": source["id"], "number": number})

    def toggle_local_output(self, enabled):
        identifier = self.selector.currentData()
        if identifier:
            self.command("source.local_output", {"id": identifier, "value": enabled})

    def toggle_loop(self, number, enabled):
        identifier = self.selector.currentData()
        if identifier:
            self.command("sample.loop", {"id": identifier, "number": number, "value": enabled})

    def stop_all(self):
        identifier = self.selector.currentData()
        if identifier:
            self.command("sample.stop_all", {"id": identifier})

    def stop_pad(self, number):
        identifier = self.selector.currentData()
        if identifier:
            self.command("sample.stop", {"id": identifier, "number": number})
