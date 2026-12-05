import copy

from ..config import AUDIO_KINDS, PRESETS, source_defaults, validate_source
from ..devices import audio_devices, camera_devices
from ..qt import QtWidgets as W
from .forms import CenteredDialog, Form


KINDS = [("USB / system microphone", "microphone"), ("Desktop audio", "desktop_audio"),
         ("Camera", "camera"), ("Screen / window share", "screen"),
         ("Video file", "video_file"), ("Audio file", "audio_file"), ("Image", "image"),
         ("Text", "text"), ("Color layer", "color"), ("Test pattern", "test_pattern"), ("Test tone", "tone")]


class SourceDialog(CenteredDialog):
    def __init__(self, scene_id, video, source=None, parent=None):
        super().__init__(parent)
        self.source, self.scene_id, self.video = source, scene_id, video
        self.result_source = None
        self.setWindowTitle("Edit source" if source else "Add a source")
        self.resize(790, 650)
        layout = W.QVBoxLayout(self)
        header = W.QFormLayout()
        self.name = W.QLineEdit(source["name"] if source else "Microphone")
        self.kind = W.QComboBox()
        for label, data in KINDS:
            self.kind.addItem(label, data)
        if source:
            self.kind.setCurrentIndex(self.kind.findData(source["kind"]))
            self.kind.setEnabled(False)
        header.addRow("Name", self.name)
        header.addRow("Source type", self.kind)
        layout.addLayout(header)
        self.tabs = W.QTabWidget()
        layout.addWidget(self.tabs)
        self.error = W.QLabel()
        self.error.setWordWrap(True)
        self.error.setStyleSheet("color: #ff596d")
        layout.addWidget(self.error)
        buttons = W.QDialogButtonBox(W.QDialogButtonBox.StandardButton.Save | W.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.build()
        self.kind.currentIndexChanged.connect(self.changed_kind)

    def changed_kind(self):
        self.name.setText(self.kind.currentText())
        self.build()

    def build(self):
        while self.tabs.count():
            widget = self.tabs.widget(0)
            self.tabs.removeTab(0)
            widget.deleteLater()
        kind = self.kind.currentData()
        settings = copy.deepcopy(self.source["settings"]) if self.source else source_defaults(kind)
        if not self.source:
            settings.update(width=self.video["width"], height=self.video["height"])
            if kind == "desktop_audio":
                settings["device"] = "@DEFAULT_MONITOR@"
        self.form = f = Form({"settings": settings})
        form = f.page(self.tabs, "Source", "Changes to capture or processing restart only this source. Live mute and faders are on the main dashboard.")
        if kind in {"microphone", "desktop_audio", "camera"}:
            picker = W.QComboBox()
            picker.addItem("Choose a detected device…", None)
            for device in (camera_devices() if kind == "camera" else audio_devices()):
                picker.addItem(device["label"], device)
            form.addRow("Detected devices", picker)
            edit = f.add(form, "settings.device", "Device")
            backend = None
            if kind != "camera":
                backend = f.add(form, "settings.backend", "Audio system", "combo", choices=[("PulseAudio / PipeWire", "pulse"), ("ALSA", "alsa")])
            def choose(index):
                device = picker.itemData(index)
                if device:
                    edit.setText(device["name"])
                    if backend:
                        backend.setCurrentIndex(backend.findData(device["backend"]))
            picker.currentIndexChanged.connect(choose)
        if kind in {"video_file", "audio_file", "image"}:
            f.add(form, "settings.path", "Media file", "file")
        if kind in {"video_file", "audio_file"}:
            f.add(form, "settings.loop", "Loop playback", "bool")
        if kind == "video_file":
            f.add(form, "settings.media_audio", "Include soundtrack", "bool")
        if kind == "screen":
            f.add(form, "settings.screen_backend", "Screen capture", "combo", choices=[("Desktop picker / PipeWire portal", "portal"), ("X11 region", "x11")])
            hint = W.QLabel("Desktop picker opens your system's screen / window selection. X11 region uses the coordinates below and requires an X11 session.")
            hint.setWordWrap(True)
            hint.setObjectName("muted")
            form.addRow(hint)
            f.add(form, "settings.display", "X11 display")
            for field, label in (("capture_x", "Region X"), ("capture_y", "Region Y")):
                f.add(form, "settings." + field, label, "int", 0, 7680)
        if kind in {"camera", "screen"}:
            f.add(form, "settings.capture_width", "Capture width", "int", 2, 7680, suffix=" px")
            f.add(form, "settings.capture_height", "Capture height", "int", 2, 7680, suffix=" px")
            f.add(form, "settings.capture_fps", "Camera frame rate", "int", 5, 60, suffix=" fps")
        if kind == "tone":
            f.add(form, "settings.frequency", "Tone frequency", "float", 20, 20000, suffix=" Hz")
        if kind == "text":
            f.add(form, "settings.text", "Text", "multiline")
            f.add(form, "settings.font_family", "Font", "font")
            f.add(form, "settings.font_size", "Text size", "float", 6, 400, suffix=" pt")
        if kind in {"text", "color"}:
            f.add(form, "settings.color", "Color", "color")
        if kind not in AUDIO_KINDS:
            form = f.page(self.tabs, "Position", "Coordinates use canvas pixels. Sources at the top of the list appear in front. Images and video preserve their aspect ratio inside these bounds.")
            for key, label, low, high in (("x", "X", -7680, 7680), ("y", "Y", -7680, 7680), ("width", "Width", 2, 7680), ("height", "Height", 2, 7680)):
                f.add(form, "settings." + key, label, "int", low, high, suffix=" px")
            f.add(form, "settings.opacity", "Opacity", "float", 0, 1)
        if kind in AUDIO_KINDS | {"video_file"}:
            form = f.page(self.tabs, "Audio routes", "Program feeds RTMP, recording and replay. Radio feeds Icecast independently. Monitoring plays through the system's default output when headphone monitoring is enabled.")
            for field, label in (("program", "Send to program"), ("radio", "Send to radio / Icecast"), ("monitor", "Send to headphone monitor")):
                f.add(form, "settings." + field, label, "bool")
            form = f.page(self.tabs, "Audio processing", "Radio voice is ready to use. Set physical microphone gain so normal speech stays clear, then adjust processing here. The mixer meter measures dBFS; clipping is near 0 dBFS.")
            preset = f.add(form, "settings.processing.preset", "Starting preset", "combo", choices=[*PRESETS, "Custom"])
            f.add(form, "settings.processing.enabled", "Enable radio processing", "bool")
            for field, label, low, high, suffix in (
                ("input_gain_db", "Input gain", -30, 30, " dB"), ("highpass_hz", "High-pass", 20, 500, " Hz"),
                ("lowpass_hz", "Low-pass", 3000, 22000, " Hz"), ("gate_db", "Gate threshold", -80, -10, " dBFS"),
                ("gate_ratio", "Gate ratio", 1, 10, ":1"), ("compressor_db", "Compressor threshold", -60, 0, " dBFS"),
                ("ratio", "Compressor ratio", 1, 20, ":1"), ("attack_ms", "Attack", .1, 100, " ms"),
                ("release_ms", "Release", 10, 2000, " ms"), ("makeup_db", "Makeup gain", 0, 24, " dB"),
                ("limiter_db", "Limiter ceiling", -12, 0, " dBFS")):
                f.add(form, "settings.processing." + field, label, "float", low, high, suffix=suffix)
            f.add(form, "settings.processing.denoise", "FFT noise reduction", "bool")
            def load_preset():
                name = preset.currentData()
                if name in PRESETS:
                    values = f.read()
                    values["settings"]["processing"] = copy.deepcopy(PRESETS[name])
                    f.set_values(values)
            preset.currentIndexChanged.connect(load_preset)

    def save(self):
        try:
            kind = self.kind.currentData()
            name = self.name.text().strip()
            if not name or len(name) > 200:
                raise ValueError("Enter a source name up to 200 characters.")
            settings = validate_source(kind, self.form.read()["settings"])
            if kind in {"video_file", "audio_file", "image"}:
                from pathlib import Path
                if not Path(settings["path"]).is_file():
                    raise ValueError("Choose an existing media file.")
            source = copy.deepcopy(self.source) if self.source else {"scene_id": self.scene_id, "gain_db": 0, "muted": False, "visible": True}
            source.update(name=name, kind=kind, settings=settings)
            self.result_source = source
            self.accept()
        except Exception as exc:
            self.error.setText(str(exc))
