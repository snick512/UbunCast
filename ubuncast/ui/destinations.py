"""Independent network output selections and controls in their own dashboard tab."""

from ..config import NETWORK_OUTPUTS
from ..qt import Qt, QtWidgets as W
from .accessibility import identify, label_tabs


class DestinationsPage(W.QWidget):
    def __init__(self, command, configure, parent=None):
        super().__init__(parent)
        self.command, self.configure = command, configure
        self.controls, self.states = {}, {}
        layout = W.QVBoxLayout(self)
        hint = W.QLabel("Select servers for the main Start buttons, or start and stop any server independently. RTMP uses the program mix; Icecast uses the radio mix.")
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        layout.addWidget(hint)
        self.tabs = W.QTabWidget()
        label_tabs(self.tabs, "Broadcast destination types")
        layout.addWidget(self.tabs)
        for kind in ("rtmp", "icecast"):
            container = W.QWidget()
            column = W.QVBoxLayout(container)
            for key in (key for key, value in NETWORK_OUTPUTS.items() if value == kind):
                group = W.QGroupBox(key.replace("_", " ").title())
                rows = W.QVBoxLayout(group)
                selected = W.QCheckBox()
                selected.toggled.connect(lambda checked, identifier=key: self.command("destination.select", {"id": identifier, "value": checked}))
                rows.addWidget(selected)
                status = W.QLabel("Not running")
                status.setTextFormat(Qt.TextFormat.PlainText)
                status.setWordWrap(True)
                rows.addWidget(status)
                buttons = W.QHBoxLayout()
                toggle = W.QPushButton("Start")
                toggle.clicked.connect(lambda checked=False, identifier=key: self.toggle(identifier))
                configure_button = W.QPushButton("Configure…")
                configure_button.clicked.connect(lambda checked=False, identifier=key: self.configure(identifier))
                buttons.addWidget(toggle)
                buttons.addWidget(configure_button)
                rows.addLayout(buttons)
                column.addWidget(group)
                self.controls[key] = group, selected, status, toggle, configure_button
            column.addStretch()
            scroll = W.QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(container)
            self.tabs.addTab(scroll, "RTMP servers" if kind == "rtmp" else "Icecast servers")

    def toggle(self, identifier):
        state = self.states.get(identifier, {})
        verb = "stop" if state.get("state") in {"starting", "active"} else "start"
        self.command(NETWORK_OUTPUTS[identifier] + "." + verb, {"destination": identifier})

    def update_state(self, state):
        for destination in state["destinations"]:
            key, name, phase = destination["id"], destination["name"], destination["state"]
            self.states[key] = destination
            group, selected, status, toggle, configure_button = self.controls[key]
            slot = "RTMP" if destination["kind"] == "rtmp" else "Icecast"
            slot += " 2" if key.endswith("_2") else " 1"
            context = name if name == slot else f"{name} ({slot})"
            group.setTitle(context)
            selected.setText("Use " + name)
            identify(selected, "Use " + context, "Include this server when starting the selected servers. Changing this selection does not start or stop an existing connection.")
            selected.blockSignals(True)
            selected.setChecked(destination["selected"])
            selected.blockSignals(False)
            selected.setEnabled(state["modules"][destination["kind"]])
            text = "Needs setup" if not destination["configured"] else "Connecting…" if phase == "starting" else phase.capitalize()
            if phase == "active":
                text += f" · {int(destination['elapsed'])} seconds"
                buffered = destination.get("buffered_seconds", 0)
                if buffered >= .5:
                    text += f" · Buffered {buffered:.1f} s"
            if phase == "failed" and destination["error"]:
                text += " · " + destination["error"]
            if status.text() != text:
                status.setText(text)
            identify(status, context + ": " + text, destination["error"] or "Current connection state. Use Configure to edit this server.")
            status.setToolTip(destination["error"])
            active = phase in {"starting", "active"}
            toggle.setText("Stop" if active else "Finishing…" if phase == "stopping" else "Start")
            identify(toggle, ("Stop " if active else "Finishing " if phase == "stopping" else "Start ") + context,
                     destination["error"] or "This controls only this destination.")
            toggle.setEnabled(state["modules"][destination["kind"]] and phase != "stopping" and (active or destination["configured"]))
            identify(configure_button, "Configure " + context)
