"""Icecast now-playing settings beside the studio mixer and recordings."""

import json

from ..qt import Qt, QtWidgets as W
from .accessibility import identify, Message
from .forms import Form


class MetadataPage(W.QWidget):
    def __init__(self, command, settings, parent=None):
        super().__init__(parent)
        identify(self, "Icecast metadata controls", "Configure and publish the current song title for Icecast listeners.")
        self.command, self.signature = command, ""
        layout = W.QVBoxLayout(self)
        hint = W.QLabel("Set the song / title listeners see on Icecast. Publish a manual title, or follow Audio Pad, Video Pad, or both. Automatic titles use embedded artist / title tags, then the pad label or filename.")
        hint.setTextFormat(Qt.TextFormat.PlainText)
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        content = W.QWidget()
        column = W.QVBoxLayout(content)
        column.addWidget(hint)
        self.form = f = Form({"metadata": settings})
        form = W.QFormLayout()
        form.setFieldGrowthPolicy(W.QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        form.setRowWrapPolicy(W.QFormLayout.RowWrapPolicy.WrapLongRows)
        column.addLayout(form)
        self.enabled = f.add(form, "metadata.enabled", "Enable title / song updates", "bool",
                             hint="Update the selected active Icecast servers without restarting the stream. Uses each server's saved source account.")
        self.mode = f.add(form, "metadata.mode", "Title control", "combo",
                          choices=[("Manual", "manual"), ("Follow Audio Pad", "audio_pad"),
                                   ("Follow Video Pad", "video_pad"), ("Follow Audio and Video Pads", "pads"),
                                   ("Follow playlist player", "playlist"), ("Follow playlists and pads", "automatic")],
                          hint="Automatic modes follow the most recently started or resumed eligible pad or playlist track sent to radio. Paused, stopped, muted and silent clips are excluded. A repeating bed does not replace a newer foreground title.")
        self.mode.setSizeAdjustPolicy(W.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.mode.setMinimumContentsLength(8)
        self.manual = f.add(form, "metadata.manual_title", "Manual title / song",
                            hint="Enter exactly what listeners should see, such as Artist - Song. Publish manual title switches to Manual mode and enables updates. A blank title clears the current song.")
        self.manual.setMaxLength(512)
        self.idle = f.add(form, "metadata.idle_title", "Title when nothing is playing",
                          hint="Used by automatic modes when no eligible input is playing. Enter a show name, or leave blank to clear the previous song.")
        self.idle.setMaxLength(512)
        self.targets = {}
        for key, name in (("icecast", "Icecast 1"), ("icecast_2", "Icecast 2")):
            self.targets[key] = f.add(form, "metadata.destinations." + key, "Update " + name, "bool",
                                      hint="Send title changes to this server whenever its Icecast stream is active. Both servers have independent connection status and retries.")
        actions = W.QVBoxLayout()
        self.apply = W.QPushButton("Save & apply")
        identify(self.apply, "Save and apply metadata settings", "Save the selected mode, titles and target servers. Changes apply to a running stream.")
        self.apply.clicked.connect(lambda: self.command("metadata.configure", {"settings": self.form.read()["metadata"]}))
        actions.addWidget(self.apply)
        self.publish = W.QPushButton("Publish manual title")
        identify(self.publish, "Publish manual Icecast title", "Switch to Manual mode, enable updates and publish the manual title to active selected Icecast servers. It is also saved for the next connection.")
        self.publish.clicked.connect(self.publish_manual)
        self.manual.returnPressed.connect(self.publish_manual)
        actions.addWidget(self.publish)
        column.addLayout(actions)
        self.preview = W.QLineEdit()
        self.preview.setReadOnly(True)
        identify(self.preview, "Desired Icecast title", "The title selected by the saved settings. Server status below confirms whether it was accepted.")
        column.addWidget(self.preview)
        self.origin = Message("Metadata title source")
        self.origin.setObjectName("muted")
        column.addWidget(self.origin)
        self.server_status = {}
        for key in ("icecast", "icecast_2"):
            status = Message("Icecast title status")
            self.server_status[key] = status
            column.addWidget(status)
        note = W.QLabel("Live title updates are supported for MP3 and AAC mounts. Ogg/Opus needs in-stream metadata. Configure server addresses, mount and source credentials in Broadcast destinations.")
        note.setWordWrap(True)
        note.setObjectName("muted")
        column.addWidget(note)
        column.addStretch()
        scroll = W.QScrollArea()
        identify(scroll, "Icecast metadata settings", "Scrollable title settings and per-server confirmation status.")
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(content)
        layout.addWidget(scroll)
        self.mode.currentIndexChanged.connect(self.mode_changed)
        self.mode_changed()

    def mode_changed(self, *_):
        self.idle.setEnabled(self.mode.currentData() != "manual")

    def publish_manual(self):
        settings = self.form.read()["metadata"]
        settings.update(enabled=True, mode="manual")
        self.command("metadata.publish", {"title": settings["manual_title"], "settings": settings})

    def update_state(self, config, state):
        settings = config["metadata"]
        signature = json.dumps(settings, sort_keys=True)
        if signature != self.signature:
            self.signature = signature
            self.form.set_values({"metadata": settings})
            self.mode_changed()
        metadata = state["metadata"]
        if self.preview.text() != metadata["title"]:
            self.preview.setText(metadata["title"])
        self.origin.setText(("Enabled · " if metadata["enabled"] else "Disabled · ") + metadata["origin"])
        labels = {"disabled": "Updates disabled", "waiting": "Waiting for stream", "unsupported": "MP3 / AAC required",
                  "pending": "Waiting to send", "updating": "Sending title", "updated": "Title accepted", "retrying": "Retrying"}
        for destination in metadata["destinations"]:
            key, name = destination["id"], destination["name"]
            self.targets[key].setText(name)
            identify(self.targets[key], "Update title on " + name, self.targets[key].accessibleDescription())
            status = f"{name}: {labels.get(destination['state'], destination['state'])}"
            if destination["state"] == "updated":
                status += " · " + (destination["last_title"] or "Song title cleared")
            elif destination["error"]:
                status += " · " + destination["error"]
            self.server_status[key].setText(status)
