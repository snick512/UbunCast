"""Main-mix virtual microphone controls, separate from streaming outputs."""

from ..qt import Qt, QtWidgets as W
from .accessibility import identify


def cable_status_text(state):
    text = {"off": "Off", "starting": "Preparing UbunCast microphone…", "active": "UbunCast · Main mix",
            "stopping": "Removing microphone…", "failed": "Audio cable needs attention"}.get(state["state"], state["state"])
    if state["error"]:
        text += ": " + state["error"]
    if state["dropped_blocks"]:
        text += f" · {state['dropped_blocks']} delayed audio blocks dropped"
    return text


class AudioCablePanel(W.QWidget):
    def __init__(self, command, parent=None):
        super().__init__(parent)
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 4)
        layout.setSpacing(6)
        self.enable = W.QCheckBox("UbunCast microphone")
        identify(self.enable, "Enable UbunCast audio cable",
                 "Makes the Main mix available as a microphone named UbunCast in applications that accept system microphone inputs. "
                 "Includes Main routing, faders, mute and master level. Headphone monitoring is independent.")
        self.enable.toggled.connect(lambda enabled: command("audio_cable.enable", {"value": enabled}))
        layout.addWidget(self.enable)
        self.status = W.QLabel("Off")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        self.status.setObjectName("muted")
        layout.addWidget(self.status)
        self.retry = W.QPushButton("Reconnect audio cable")
        identify(self.retry, "Reconnect UbunCast audio cable", "Try creating the UbunCast microphone again after an audio server or connection error.")
        self.retry.clicked.connect(lambda: command("audio_cable.enable", {"value": True}))
        self.retry.hide()
        layout.addWidget(self.retry)

    def update_state(self, state):
        self.enable.blockSignals(True)
        self.enable.setChecked(state["enabled"])
        self.enable.blockSignals(False)
        text = cable_status_text(state)
        if self.status.text() != text:
            self.status.setText(text)
        identify(self.status, "Audio cable status: " + text)
        self.status.setToolTip(text)
        self.retry.setVisible(state["enabled"] and state["state"] == "failed")
