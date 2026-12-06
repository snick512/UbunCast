"""Stable native sample buttons below the scene's Sources list."""

from pathlib import Path

from ..config import SAMPLE_PAD_COUNT
from ..qt import Qt, QtCore, QtWidgets as W
from .accessibility import identify


class SamplePadPanel(W.QWidget):
    def __init__(self, command, configure, parent=None):
        super().__init__(parent)
        self.command, self.configure = command, configure
        self.sources, self.shortcuts, self.runtime = {}, {}, {}
        self.columns = 0
        identify(self, "Sample pad controls", "Square sound buttons for the displayed bank, below the Sources list.")
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(0, 6, 0, 0)
        self.title = W.QLabel("SAMPLE PAD")
        self.title.setObjectName("eyebrow")
        layout.addWidget(self.title)
        self.selector = W.QComboBox()
        self.selector.setSizeAdjustPolicy(W.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.selector.setMinimumContentsLength(12)
        identify(self.selector, "Displayed sample pad bank", "Pad buttons and their keyboard shortcuts trigger this bank. Only banks in the active scene are listed.")
        self.selector.currentIndexChanged.connect(lambda *_: self.render())
        layout.addWidget(self.selector)
        self.scroll = W.QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = W.QWidget()
        self.grid = W.QGridLayout(content)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(6)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.buttons = []
        for number in range(1, SAMPLE_PAD_COUNT + 1):
            button = W.QPushButton(str(number))
            button.setObjectName("samplePad")
            button.setCheckable(True)
            button.setAutoRepeat(False)
            button.clicked.connect(lambda checked=False, slot=number: self.trigger(slot))
            self.buttons.append(button)
        self.scroll.setWidget(content)
        self.scroll.viewport().installEventFilter(self)
        layout.addWidget(self.scroll, 1)
        row = W.QHBoxLayout()
        self.edit = W.QPushButton("Edit sounds")
        identify(self.edit, "Edit displayed sample pad sounds", "Opens this source's ten sound slots, audio routes and processing settings.")
        self.edit.clicked.connect(lambda: self.configure(self.selector.currentData()))
        self.stop = W.QPushButton("Stop all")
        identify(self.stop, "Stop all sounds in displayed sample pad bank", "Stops this bank immediately in the mix. Other sources continue.")
        self.stop.clicked.connect(self.stop_all)
        row.addWidget(self.edit)
        row.addWidget(self.stop)
        layout.addLayout(row)
        self.hint = W.QLabel("")
        self.hint.setObjectName("muted")
        self.hint.setWordWrap(True)
        self.hint.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.hint)
        self.setMinimumHeight(200)
        self.hide()
        self.arrange()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        compact = self.height() < 260
        self.title.setVisible(not compact)
        self.hint.setVisible(not compact)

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
            for index, button in enumerate(self.buttons):
                self.grid.addWidget(button, index // columns, index % columns)
            self.columns = columns
        side = max(minimum, min(112, (width - 6 * (columns - 1)) // columns))
        for button in self.buttons:
            button.setFixedSize(side, side)
        self.render()

    def update_sources(self, definitions):
        selected = self.selector.currentData()
        self.sources = {source["id"]: source for source in definitions if source["kind"] == "sample_pad"}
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
        statuses = {slot["number"]: slot for slot in self.runtime.get(identifier, [])}
        loaded = 0
        for number, button in enumerate(self.buttons, 1):
            pad = source["settings"]["pads"][str(number)] if source else {"path": "", "label": ""}
            name = pad["label"] or (Path(pad["path"]).stem if pad["path"] else "Empty")
            status = statuses.get(number, {"state": "preparing" if pad["path"] else "empty", "error": ""})
            phase = status["state"]
            shortcut = self.shortcuts.get(str(number), "")
            text = self.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, max(24, button.width() - 12))
            button.setText(f"{number}\n{text}")
            button.setChecked(phase in {"starting", "playing"})
            button.setEnabled(bool(pad["path"]) and number in statuses)
            detail = f"Pad {number}: {name}. {phase.capitalize()}. "
            detail += (f"Shortcut: {shortcut}. " if shortcut else "")
            detail += status["error"] or "Click to play once or restart. Different pads can overlap."
            identify(button, f"Pad {number}: {name}, {phase}", detail)
            button.setToolTip(detail)
            loaded += bool(pad["path"])
        self.edit.setEnabled(bool(source))
        self.stop.setEnabled(bool(source))
        self.hint.setText(("Muted in mixer. " if source and source["muted"] else "") +
                          f"{loaded}/10 sounds · Click to play or restart. Shortcuts in Studio settings.")
        self.hint.setToolTip("Optional triggers: Studio settings → Shortcuts → Sample pad. Drag the divider above this panel to resize it.")

    def trigger(self, number):
        source = self.sources.get(self.selector.currentData())
        if source and source["settings"]["pads"][str(number)]["path"]:
            self.command("sample.trigger", {"id": source["id"], "number": number})

    def stop_all(self):
        identifier = self.selector.currentData()
        if identifier:
            self.command("sample.stop_all", {"id": identifier})
