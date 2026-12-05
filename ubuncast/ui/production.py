"""A dashboard workflow for the script's offline production finish."""

import copy
from pathlib import Path
import queue
import threading

from ..config import RADIO_READY, has_audio, validate
from ..media.engine import unique_file
from ..media.production import master_file, suggested_suffix, ProductionCancelled
from ..qt import QtCore, QtWidgets as W
from ..storage import now
from .forms import CenteredDialog, Form
from .help_text import FIELD_HELP
from .accessibility import label_tabs, Message


class ProductionDialog(CenteredDialog):
    def __init__(self, controller, input_path="", parent=None):
        super().__init__(parent)
        self.controller = controller
        self.future = None
        self.cancel = threading.Event()
        self.messages = queue.SimpleQueue()
        self.setWindowTitle("Radio Ready Production")
        self.resize(760, 650)
        layout = W.QVBoxLayout(self)
        tabs = W.QTabWidget()
        label_tabs(tabs, "Production settings sections")
        layout.addWidget(tabs)
        values = controller.config.snapshot()
        values["job"] = {"input": input_path, "directory": values["recording"]["directory"]}
        self.form = f = Form(values)
        form = f.page(tabs, "Production copy", "Finish a completed file while keeping the original and copying its video. Leave Apply voice processing off for recordings that already contain the live voice chain. Hover a setting or select ? to learn what it does.")
        f.add(form, "job.input", "Input file", "file")
        f.add(form, "job.directory", "Save copy in", "directory")
        self.voices = W.QComboBox()
        self.voices.addItem("Radio Ready Production preset", copy.deepcopy(RADIO_READY))
        for source in controller.store.sources(controller.scene_id):
            if has_audio(source):
                self.voices.addItem(source["name"] + " · current source settings", source["settings"]["processing"])
        f.add_row(form, "Voice settings", self.voices, FIELD_HELP["production.voice_settings"])
        f.add(form, "production.apply_voice_chain", "Apply voice processing", "bool", hint="Enable for raw speech files. Uses the preset or source selected above, including its individual effect toggles.")
        f.add(form, "production.normalize", "Two-pass loudness normalization", "bool")
        f.add(form, "production.target_lufs", "Integrated loudness", "float", -70, -5, suffix=" LUFS")
        f.add(form, "production.true_peak_db", "Maximum true peak", "float", -9, 0, suffix=" dBTP")
        f.add(form, "production.loudness_range_lu", "Loudness range target", "float", 1, 50, suffix=" LU")
        f.add(form, "production.audio_kbps", "AAC / MP3 bitrate", "int", 32, 320, suffix=" kbps")
        self.status = Message("Production export status", "−16 LUFS · −1.5 dBTP · 11 LU · 192 kbps by default. FLAC and WAV copies remain lossless.")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        buttons = W.QHBoxLayout()
        self.start_button = W.QPushButton("Create production copy")
        self.start_button.setObjectName("primary")
        self.start_button.clicked.connect(self.start)
        buttons.addWidget(self.start_button)
        self.close_button = W.QPushButton("Close")
        self.close_button.clicked.connect(self.reject)
        buttons.addWidget(self.close_button)
        layout.addLayout(buttons)
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.poll)

    def start(self):
        if self.future is not None:
            return
        try:
            values = self.form.read()
            config = validate(values)
            source = Path(values["job"]["input"]).expanduser().resolve()
            if not source.is_file():
                raise ValueError("Choose an existing, completed input file.")
            if self.controller.engine.is_busy():
                raise ValueError("Stop outputs and finish replay exports before mastering a file so the live program keeps its CPU budget.")
            self.controller.apply_settings(config)
            target = unique_file(values["job"]["directory"], source.stem + "-RadioReady", suggested_suffix(source).lstrip("."))
            self.cancel.clear()
            self.future = self.controller.engine.jobs.submit(master_file, source, target, config,
                                                            self.voices.currentData(), self.cancel, self.messages.put)
            self.start_button.setEnabled(False)
            self.voices.setEnabled(False)
            self.close_button.setText("Cancel export")
            self.timer.start(100)
        except Exception as exc:
            self.status.show_message(str(exc), error=True, focus=True)

    def poll(self):
        while not self.messages.empty():
            self.status.show_message(self.messages.get())
        if self.future is None or not self.future.done():
            return
        try:
            result = self.future.result()
            self.controller.store.add_recording(result["path"], "production", now())
            self.controller.store.event("production_export", "Created " + Path(result["path"]).name)
            if self.controller.config.values["modules"]["stats"]:
                self.controller.store.count("production_export")
            self.status.show_message("Saved: " + result["path"] + ("\n" + result["warning"] if result["warning"] else ""), focus=True)
        except ProductionCancelled as exc:
            self.status.show_message(str(exc), focus=True)
        except Exception as exc:
            self.status.show_message(str(exc), error=True, focus=True)
        self.future = None
        self.timer.stop()
        self.start_button.setEnabled(True)
        self.voices.setEnabled(True)
        self.close_button.setText("Close")

    def reject(self):
        if self.future is not None:
            self.cancel.set()
            self.status.show_message("Cancelling export…")
        else:
            super().reject()

    def closeEvent(self, event):
        if self.future is not None:
            self.reject()
            event.ignore()
        else:
            super().closeEvent(event)
