"""Six stereo recording mixes with live source assignments and meters."""

from ..config import RECORDING_TRACKS, PLAYLIST_SOURCE_ID, has_audio, source_tracks
from ..qt import Qt, QtCore, QtWidgets as W
from .accessibility import Message, identify
from .forms import CenteredDialog
from .widgets import Meter


class MixingDialog(CenteredDialog):
    def __init__(self, controller, source_id=None, parent=None):
        super().__init__(parent)
        self.controller, self.scene_id = controller, controller.scene_id
        self.setWindowTitle("UbunCast · Mixing selections")
        self.resize(1000, 650)
        self.assignments, self.meters = {}, {}
        layout = W.QVBoxLayout(self)
        description = W.QLabel("Choose any combination for each input. Main is stereo track 1 and feeds the live program, RTMP and replay. Tracks 2–6 are independent stereo recording mixes. Source gain and mute affect every assigned track; radio and headphone routes remain independent.")
        description.setWordWrap(True)
        layout.addWidget(description)
        levels = W.QHBoxLayout()
        for number, name in RECORDING_TRACKS.items():
            column = W.QVBoxLayout()
            column.addWidget(W.QLabel(f"{name} · {number}" if number == 1 else name))
            meter = Meter(large=True)
            identify(meter, name + " stereo recording mix level", meter.accessibleDescription())
            column.addWidget(meter)
            levels.addLayout(column, 1)
            self.meters[number] = meter
        layout.addLayout(levels)
        sources = [source for source in controller.mix_sources() if has_audio(source)]
        self.table = W.QTableWidget(len(sources), 7)
        identify(self.table, "Input recording track assignments", "Each row is an audio input. Check Main or any tracks 2 through 6. Multiple checks combine this input with other inputs on those tracks.")
        self.table.setHorizontalHeaderLabels(["Input", "Main · 1", "Track 2", "Track 3", "Track 4", "Track 5", "Track 6"])
        self.table.verticalHeader().hide()
        self.table.setSelectionMode(W.QAbstractItemView.SelectionMode.NoSelection)
        self.table.setEditTriggers(W.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(0, W.QHeaderView.ResizeMode.Interactive)
        self.table.setColumnWidth(0, 210)
        for number in RECORDING_TRACKS:
            self.table.horizontalHeader().setSectionResizeMode(number, W.QHeaderView.ResizeMode.Stretch)
        for row, source in enumerate(sources):
            self.table.setItem(row, 0, W.QTableWidgetItem(source["name"]))
            self.table.setRowHeight(row, 40)
            chosen = source_tracks(source)
            controls = self.assignments[source["id"]] = {}
            for number, name in RECORDING_TRACKS.items():
                control = W.QCheckBox()
                control.setChecked(number in chosen)
                hint = ("Include this input in the live Main program, RTMP and replay, and recording track 1."
                        if number == 1 else "Include this input in this separate stereo recording mix. Enable six-track recording to save it.")
                identify(control, source["name"] + " to " + name, hint)
                control.setToolTip(hint)
                control.toggled.connect(self.update_hint)
                holder = W.QWidget()
                holder.setFocusProxy(control)
                line = W.QHBoxLayout(holder)
                line.setContentsMargins(0, 0, 0, 0)
                line.addWidget(control, 0, Qt.AlignmentFlag.AlignCenter)
                self.table.setCellWidget(row, number, holder)
                controls[number] = control
        layout.addWidget(self.table, 1)
        self.empty = W.QLabel("Add an audio input to this scene to assign its tracks.")
        self.empty.setVisible(not sources)
        layout.addWidget(self.empty)
        row = W.QHBoxLayout()
        reset = W.QPushButton("Reset inputs to Main")
        identify(reset, "Reset inputs to Main", "Select Main only for every input in this scene. Apply to save. Radio and monitor settings are unchanged.")
        reset.clicked.connect(self.reset_main)
        row.addWidget(reset)
        ducking = W.QPushButton("Ducking…")
        identify(ducking, "Radio ducking settings", "Choose a microphone or channel to lower pads or other inputs on all routes or a specific channel. Ducking changes apply independently of this dialog's track assignments.")
        ducking.clicked.connect(self.open_ducking)
        row.addWidget(ducking)
        row.addStretch()
        self.multitrack = W.QCheckBox("Record six stereo tracks")
        self.multitrack.setChecked(controller.config.values["recording"]["multitrack"])
        identify(self.multitrack, "Record six stereo tracks", "Save Main and tracks 2–6 as separate streams. Video uses MKV / MP4 with AAC; audio-only uses MKA with FLAC. Stop outputs before changing this recording mode. Input assignments can change live.")
        self.multitrack.setToolTip(self.multitrack.accessibleDescription())
        self.multitrack.toggled.connect(self.update_hint)
        row.addWidget(self.multitrack)
        layout.addLayout(row)
        self.hint = W.QLabel("")
        self.hint.setWordWrap(True)
        self.hint.setObjectName("muted")
        layout.addWidget(self.hint)
        self.error = Message("Mixing selections error")
        self.error.setWordWrap(True)
        layout.addWidget(self.error)
        buttons = W.QDialogButtonBox(W.QDialogButtonBox.StandardButton.Ok | W.QDialogButtonBox.StandardButton.Apply | W.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(lambda: self.save(True))
        buttons.rejected.connect(self.reject)
        buttons.button(W.QDialogButtonBox.StandardButton.Apply).clicked.connect(lambda: self.save(False))
        layout.addWidget(buttons)
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(200)
        self.poll()
        self.update_hint()
        if source_id in self.assignments:
            QtCore.QTimer.singleShot(0, lambda: self.assignments[source_id][1].setFocus())

    def update_hint(self, *_):
        if self.multitrack.isChecked():
            text = "Six-track recording: video saves six AAC tracks in MKV / MP4; audio-only saves six lossless FLAC tracks in MKA. Main is the default playback track."
        elif any(control.isChecked() for controls in self.assignments.values() for number, control in controls.items() if number != 1):
            text = "Tracks 2–6 are assigned, but Main-only recording will not save them. Enable six-track recording for the next file. Stop outputs to change recording mode."
        else:
            text = "Main-only recording is selected. Enable six-track recording to save all six mixes. Input assignments can change during recording; the file mode stays fixed until the next recording."
        self.hint.setText(text)

    def reset_main(self):
        for controls in self.assignments.values():
            for number, control in controls.items():
                control.setChecked(number == 1)

    def open_ducking(self):
        from .ducking import DuckingDialog
        DuckingDialog(self.controller, self).exec()

    def poll(self):
        for level in self.controller.status().get("recording_tracks", []):
            self.meters[level["number"]].set_level(level["peak"], level["rms"])
        self.multitrack.setEnabled(not self.controller.engine.is_busy())

    def save(self, close):
        try:
            if self.scene_id != self.controller.scene_id:
                raise ValueError("The active scene changed. Reopen Mixing for its inputs.")
            changes = []
            for identifier, controls in self.assignments.items():
                source = self.controller.mix_source(identifier)
                if (identifier != PLAYLIST_SOURCE_ID and source["scene_id"] != self.scene_id) or not has_audio(source):
                    raise ValueError("The inputs changed. Reopen Mixing to refresh them.")
                tracks = [number for number, control in controls.items() if control.isChecked()]
                if tracks != source_tracks(source):
                    changes.append((identifier, tracks))
            values = self.controller.config.snapshot()
            if values["recording"]["multitrack"] != self.multitrack.isChecked():
                values["recording"]["multitrack"] = self.multitrack.isChecked()
                self.controller.apply_settings(values)
            for identifier, tracks in changes:
                self.controller.perform("source.tracks", {"id": identifier, "tracks": tracks})
            self.error.clear()
            self.update_hint()
            if close:
                self.accept()
        except Exception as exc:
            self.error.show_message(str(exc), error=True, focus=True)
