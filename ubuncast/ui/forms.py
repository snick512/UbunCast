import copy

from ..qt import Qt, QtCore, QtGui, QtWidgets as W
from .help_text import FIELD_HELP
from .accessibility import identify


def center(dialog):
    screen = dialog.parentWidget().screen() if dialog.parentWidget() else W.QApplication.primaryScreen()
    if not screen:
        return
    available = screen.availableGeometry()
    dialog.resize(min(dialog.width(), available.width() - 30), min(dialog.height(), available.height() - 50))
    frame = dialog.frameGeometry()
    frame.moveCenter(available.center())
    dialog.move(frame.topLeft())


class CenteredDialog(W.QDialog):
    def showEvent(self, event):
        super().showEvent(event)
        center(self)


def file_picker(parent, directory=False, current="", title=None, name_filter=""):
    dialog = W.QFileDialog(parent, title or ("Choose folder" if directory else "Choose media"), current)
    dialog.setOption(W.QFileDialog.Option.DontUseNativeDialog)
    if directory:
        dialog.setFileMode(W.QFileDialog.FileMode.Directory)
        dialog.setOption(W.QFileDialog.Option.ShowDirsOnly)
    else:
        dialog.setFileMode(W.QFileDialog.FileMode.ExistingFile)
        if name_filter:
            dialog.setNameFilter(name_filter)
    dialog.resize(760, 480)
    QtCore.QTimer.singleShot(0, lambda: center(dialog))
    return dialog.selectedFiles()[0] if dialog.exec() else None


class Form:
    def __init__(self, values):
        self.values = copy.deepcopy(values)
        self.fields = {}
        self.display_values = {}

    def page(self, tabs, title, description="", *, inline_help=False):
        container = W.QWidget()
        outer = W.QVBoxLayout(container)
        outer.setContentsMargins(20, 18, 20, 18)
        if description:
            label = W.QLabel(description)
            label.setObjectName("muted")
            label.setWordWrap(True)
            outer.addWidget(label)
        form = W.QFormLayout()
        form.setProperty("inlineHelp", inline_help)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        form.setRowWrapPolicy(W.QFormLayout.RowWrapPolicy.WrapLongRows)
        form.setFieldGrowthPolicy(W.QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        form.setVerticalSpacing(13)
        outer.addLayout(form)
        outer.addStretch()
        scroll = W.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(container)
        tabs.addTab(scroll, title)
        return form

    def add_row(self, form, label, widget, hint=""):
        """Keep explanations readable inline, discoverable on hover and keyboard-accessible."""
        target = widget.focusProxy() or widget
        identify(target, label, hint)
        title = W.QLabel(label)
        title.setBuddy(target)
        if not hint:
            form.addRow(title, widget)
            return
        widget.setToolTip(hint)
        widget.setAccessibleDescription(hint)
        title.setToolTip(hint)
        heading = W.QWidget()
        row = W.QHBoxLayout(heading)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        row.addWidget(title)
        toggle = W.QToolButton()
        toggle.setText("?")
        toggle.setObjectName("fieldHelpButton")
        help_size = max(28, toggle.fontMetrics().height() + 10)
        toggle.setFixedSize(help_size, help_size)
        toggle.setCheckable(True)
        toggle.setChecked(bool(form.property("inlineHelp")))
        toggle.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        toggle.setToolTip(hint)
        toggle.setAccessibleName("Explain " + label)
        toggle.setAccessibleDescription("Show or hide this setting's explanation. Checked means the explanation is visible.")
        row.addWidget(toggle)
        row.addStretch()
        field = W.QWidget()
        policy = W.QSizePolicy(W.QSizePolicy.Policy.Expanding, W.QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        field.setSizePolicy(policy)
        column = W.QVBoxLayout(field)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(4)
        # Numeric controls and switches keep their compact size; text fields
        # and pickers use the available width above their wrapped explanation.
        if isinstance(widget, (W.QAbstractSpinBox, W.QCheckBox)):
            column.addWidget(widget, 0, Qt.AlignmentFlag.AlignLeft)
        else:
            column.addWidget(widget)
        explanation = W.QLabel(hint)
        explanation.setObjectName("fieldHelpText")
        explanation.setTextFormat(Qt.TextFormat.PlainText)
        explanation.setWordWrap(True)
        explanation.setAccessibleName(f"Help for {label}. {hint}")
        explanation.setVisible(toggle.isChecked())
        toggle.toggled.connect(explanation.setVisible)
        column.addWidget(explanation)
        form.addRow(heading, field)
        W.QWidget.setTabOrder(target, toggle)

    def value(self, path):
        value = self.values
        for key in path.split("."):
            value = value[key]
        return value

    def add(self, form, path, label, kind="text", minimum=0, maximum=100, choices=None, suffix="", hint="", name_filter=""):
        value = self.value(path)
        wrapper = None
        if kind == "bool":
            widget = W.QCheckBox()
            widget.setChecked(value)
        elif kind in {"combo", "editable_combo"}:
            widget = W.QComboBox()
            widget.setEditable(kind == "editable_combo")
            for entry in choices:
                text, data = entry if isinstance(entry, tuple) else (str(entry), entry)
                widget.addItem(text, data)
            if kind == "editable_combo":
                widget.setCurrentText(value)
            else:
                widget.setCurrentIndex(max(0, widget.findData(value)))
        elif kind == "font":
            widget = W.QFontComboBox()
            if value:
                widget.setCurrentFont(QtGui.QFont(value))
        elif kind in {"int", "float"}:
            widget = W.QSpinBox() if kind == "int" else W.QDoubleSpinBox()
            widget.setRange(minimum, maximum)
            widget.setValue(value)
            widget.setSuffix(suffix)
            if kind == "float":
                widget.setDecimals(2 if maximum <= 1 or minimum < .1 else 1)
                widget.setSingleStep(0.05 if maximum <= 1 else 0.5)
        elif kind == "multiline":
            widget = W.QPlainTextEdit(value)
            widget.setMinimumHeight(100)
        else:
            widget = W.QLineEdit(str(value))
            if kind == "password":
                widget.setEchoMode(W.QLineEdit.EchoMode.Password)
            if kind in {"file", "directory", "color"}:
                wrapper = W.QWidget()
                layout = W.QHBoxLayout(wrapper)
                layout.setContentsMargins(0, 0, 0, 0)
                layout.addWidget(widget)
                wrapper.setFocusProxy(widget)
                button = W.QPushButton("Choose…")
                identify(button, "Choose " + label, "Opens a picker for " + label + ".")
                button.setToolTip("Choose " + label)
                button.setMaximumWidth(100)
                def choose(checked=False, edit=widget, field_kind=kind):
                    if field_kind == "color":
                        dialog = W.QColorDialog(QtGui.QColor(edit.text() or "#ff4da6"), wrapper)
                        dialog.setWindowTitle("Choose " + label)
                        dialog.setOption(W.QColorDialog.ColorDialogOption.DontUseNativeDialog)
                        QtCore.QTimer.singleShot(0, lambda: center(dialog))
                        if dialog.exec():
                            edit.setText(dialog.selectedColor().name())
                    else:
                        selected = file_picker(wrapper, field_kind == "directory", edit.text(), "Choose " + label, name_filter)
                        if selected:
                            edit.setText(selected)
                button.clicked.connect(choose)
                layout.addWidget(button)
        help_text = hint or FIELD_HELP.get(path, "")
        if help_text:
            widget.setToolTip(help_text)
            widget.setAccessibleDescription(help_text)
        self.add_row(form, label, wrapper or widget, help_text)
        self.fields[path] = (widget, kind)
        if kind == "float":
            self.display_values[path] = widget.value()
        return widget

    def read(self):
        result = copy.deepcopy(self.values)
        for path, (widget, kind) in self.fields.items():
            parts = path.split(".")
            target = result
            for part in parts[:-1]:
                target = target[part]
            if kind == "bool":
                value = widget.isChecked()
            elif kind == "combo":
                value = widget.currentData()
            elif kind == "editable_combo":
                value = widget.currentText().strip()
            elif kind == "font":
                value = widget.currentFont().family()
            elif kind in {"int", "float"}:
                value = widget.value()
                if kind == "float" and value == self.display_values.get(path):
                    # An untouched rounded display must not rewrite precise DSP
                    # values and restart playback when another setting changes.
                    value = target[parts[-1]]
            elif kind == "multiline":
                value = widget.toPlainText()
            else:
                value = widget.text()
            target[parts[-1]] = value
        return result

    def set_values(self, values):
        self.values = copy.deepcopy(values)
        for path, (widget, kind) in self.fields.items():
            value = self.value(path)
            blocked = widget.blockSignals(True)
            if kind == "bool":
                widget.setChecked(value)
            elif kind == "combo":
                widget.setCurrentIndex(widget.findData(value))
            elif kind == "editable_combo":
                widget.setCurrentText(value)
            elif kind in {"int", "float"}:
                widget.setValue(value)
                if kind == "float":
                    self.display_values[path] = widget.value()
            elif kind == "font":
                widget.setCurrentFont(QtGui.QFont(value))
            elif kind == "multiline":
                widget.setPlainText(value)
            else:
                widget.setText(str(value))
            widget.blockSignals(blocked)
