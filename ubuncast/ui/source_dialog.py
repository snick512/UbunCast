import copy

from ..config import AUDIO_KINDS, ANCHORED_KINDS, PAD_KINDS, PRESETS, SAMPLE_PAD_COUNT, VIDEO_PAD_FORMATS, source_defaults, validate_source, validate_local_caption, local_caption_settings
from ..devices import audio_devices, camera_devices
from ..qt import QtWidgets as W
from ..media.starter_sounds import add_starter_sounds, pad_media_path
from .forms import CenteredDialog, Form
from .accessibility import identify, label_tabs, Message
from .captions import caption_source_settings
from .now_playing import now_playing_source_settings


KINDS = [("USB / system microphone", "microphone"), ("Desktop audio", "desktop_audio"),
         ("Camera", "camera"), ("Screen / window share", "screen"),
         ("Video file", "video_file"), ("Audio file", "audio_file"), ("Audio Pad", "sample_pad"), ("Video Pad", "video_pad"), ("Image", "image"),
         ("Text", "text"), ("Now playing (Playlist)", "now_playing"), ("Live captions (Whisper)", "captions"), ("Color layer", "color"), ("Test pattern", "test_pattern"), ("Test tone", "tone")]


class SourceDialog(CenteredDialog):
    def __init__(self, scene_id, video, source=None, parent=None, audio_sources=None, playlist_status=None, whisper=None):
        super().__init__(parent)
        self.source, self.scene_id, self.video = source, scene_id, video
        self.audio_sources = audio_sources or []
        self.playlist_status = playlist_status
        self.whisper_server = bool(whisper and whisper["backend"] == "server")
        self.whisper = whisper or {}
        self.result_source = None
        self.setWindowTitle("Edit source" if source else "Add a source")
        self.resize(790, 650)
        layout = W.QVBoxLayout(self)
        header = W.QFormLayout()
        self.name = W.QLineEdit(source["name"] if source else "Microphone")
        identify(self.name, "Source name")
        self.kind = W.QComboBox()
        identify(self.kind, "Source type")
        for label, data in KINDS:
            self.kind.addItem(label, data)
        if source:
            self.kind.setCurrentIndex(self.kind.findData(source["kind"]))
            self.kind.setEnabled(False)
        header.addRow("Name", self.name)
        header.addRow("Source type", self.kind)
        layout.addLayout(header)
        help_hint = W.QLabel("Hover a setting for help, or select ? to show its explanation.")
        help_hint.setObjectName("muted")
        help_hint.setWordWrap(True)
        layout.addWidget(help_hint)
        self.name.setToolTip("The label shown in the source list and mixer. It does not rename the media file.")
        self.kind.setToolTip("Chooses what this source captures or displays. An existing source keeps its type.")
        self.tabs = W.QTabWidget()
        label_tabs(self.tabs, "Source settings sections")
        layout.addWidget(self.tabs)
        self.error = Message("Source settings error")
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
            # Retire pages independently of the tab stack's backing store.
            # A later nested picker may process their deferred deletion after
            # this dialog has already closed.
            widget.hide()
            widget.setParent(None)
            widget.deleteLater()
        kind = self.kind.currentData()
        settings = validate_source(kind, self.source["settings"]) if self.source else source_defaults(kind)
        if not self.source:
            settings.update(width=self.video["width"], height=self.video["height"])
            if kind in PAD_KINDS:
                settings["local_output"] = True
            if kind == "sample_pad":
                add_starter_sounds(settings["pads"])
            if kind == "desktop_audio":
                settings["device"] = "@DEFAULT_MONITOR@"
        self.form = f = Form({"settings": settings})
        description = ("Assign up to 10 videos. Click to play, pause, or resume. A clip plays once unless Loop is enabled. Starting a different clip replaces this bank's picture and soundtrack. A tile's Stop button rewinds it and clears its video layer. Seek and read clip timing below the program preview."
                       if kind == "video_pad" else "Assign up to 10 WAV, FLAC or MP3 sounds. Click to play, pause, or resume. A sound plays once unless Loop is enabled; different sounds can overlap. A tile's Stop button rewinds it. Seek and read sound timing below the program preview."
                       if kind == "sample_pad" else "Changes to capture or processing restart only this source. Live mute and faders are on the main dashboard.")
        if kind == "captions":
            description = "Choose local Whisper or an existing API server in Settings → Whisper. Install local recognition with ./install.sh --captions. Showing this source starts recognition; hiding it stops and finishes its transcript. Speech windows introduce a short delay. Appearance edits keep recognition running."
        if kind == "now_playing":
            description = "Automatically show the song currently playing in Playlists. The title follows playback, Next / Previous, shuffle and rotation breaks. Choose a screen position and adjust the font on the other tabs."
        form = f.page(self.tabs, "Clips" if kind == "video_pad" else "Sounds" if kind == "sample_pad" else "Source", description)
        if kind == "captions":
            caption_source_settings(f, self.tabs, form, self.audio_sources, self.whisper_server, bool(self.whisper.get("local_model")))
        if kind == "now_playing":
            now_playing_source_settings(f, self.tabs, form, self.playlist_status)
        if kind in PAD_KINDS:
            f.add(form, "settings.local_output", "Play on system output", "bool")
            if kind == "sample_pad":
                self.load_starters = W.QPushButton("Add starter sounds to empty slots")
                identify(self.load_starters, "Add futuristic starter sounds", "Adds the 60-second intro, 8-second segue, 16-second outro and 30-second quiz-thinking bed to empty, unlabelled slots. Existing sounds and labels are kept.")
                self.load_starters.setToolTip(self.load_starters.accessibleDescription())
                self.load_starters.clicked.connect(self.load_starter_sounds)
                form.addRow(self.load_starters)
                self.starter_status = Message("Starter sounds")
                self.starter_status.setObjectName("muted")
                self.starter_status.hide()
                form.addRow(self.starter_status)
            formats = " ".join("*" + suffix for suffix in sorted(VIDEO_PAD_FORMATS))
            for number in range(1, SAMPLE_PAD_COUNT + 1):
                f.add(form, f"settings.pads.{number}.label", f"Pad {number} label",
                      hint="Optional button name. Leave blank to use the media filename. This does not rename the file.")
                f.add(form, f"settings.pads.{number}.path", f"Pad {number} video" if kind == "video_pad" else f"Pad {number} sound", "file",
                      name_filter=f"Videos ({formats} {formats.upper()})" if kind == "video_pad" else "Audio samples (*.wav *.flac *.mp3 *.WAV *.FLAC *.MP3)",
                      hint="Choose a supported local media file. Clear this field to empty the slot. Files stay in their original location; keep them available while using the pad. A builtin: reference uses a sound included with UbunCast.")
                f.add(form, f"settings.pads.{number}.loop", f"Loop pad {number}", "bool",
                      hint="Repeat this slot until stopped. Useful for background beds during talk. Turning it off lets the current pass finish; it does not start an idle slot.")
        if kind in {"microphone", "desktop_audio", "camera"}:
            picker = W.QComboBox()
            identify(picker, "Detected capture devices")
            picker.setToolTip("Select a detected input to fill in the device name and audio system below.")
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
        if kind in {"video_file", "video_pad"}:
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
        if kind not in AUDIO_KINDS | ANCHORED_KINDS:
            form = f.page(self.tabs, "Position", "Coordinates use canvas pixels. Sources at the top of the list appear in front. Images and video preserve their aspect ratio inside these bounds.")
            for key, label, low, high in (("x", "X", -7680, 7680), ("y", "Y", -7680, 7680), ("width", "Width", 2, 7680), ("height", "Height", 2, 7680)):
                f.add(form, "settings." + key, label, "int", low, high, suffix=" px")
            f.add(form, "settings.opacity", "Opacity", "float", 0, 1)
        if kind in AUDIO_KINDS | {"video_file", "video_pad"}:
            form = f.page(self.tabs, "Audio routes", "Main is track 1 and feeds RTMP, Main recording and replay. Tracks 2–6 are separate stereo recording mixes; enable six-track recording to save them. Radio and headphone monitoring keep their independent routes. Choose any combination.")
            for field, label in (("program", "Send to Main / program"), ("radio", "Send to radio / Icecast"), ("monitor", "Send to headphone monitor")):
                f.add(form, "settings." + field, label, "bool")
            for number in range(2, 7):
                f.add(form, f"settings.recording_tracks.{number}", f"Record on Track {number}", "bool",
                      hint="Add this source to this independent stereo recording mix. It can also feed Main or any other recording track. Six-track recording must be enabled to save these mixes; source gain and mute apply to every assigned track.")
            form = f.page(self.tabs, "Audio processing", "Radio Ready Production isolates speech before shaping its tone and level. It feeds streams, recordings, replay and headphones from one shared source. Set physical microphone gain to avoid clipping.")
            preset = f.add(form, "settings.processing.preset", "Starting preset", "combo", choices=[*PRESETS, "Custom"])
            f.add(form, "settings.processing.enabled", "Enable radio processing", "bool")
            f.add(form, "settings.processing.mono", "Mono voice (lower CPU)", "bool", hint="Downmix this source before processing, then send the same voice to both output channels. Leave off for stereo music.")
            f.add(form, "settings.processing.highpass_enabled", "Remove low rumble", "bool")
            f.add(form, "settings.processing.lowpass_enabled", "Remove high hiss", "bool")
            f.add(form, "settings.processing.gate_enabled", "Enable gentle noise gate", "bool")
            f.add(form, "settings.processing.compressor_enabled", "Enable compressor", "bool")
            for field, label, low, high, suffix in (
                ("input_gain_db", "Input gain", -30, 30, " dB"), ("highpass_hz", "High-pass", 20, 500, " Hz"),
                ("lowpass_hz", "Low-pass", 3000, 22000, " Hz"), ("gate_db", "Gate threshold", -80, -10, " dBFS"),
                ("gate_ratio", "Gate ratio", 1, 10, ":1"), ("compressor_db", "Compressor threshold", -60, 0, " dBFS"),
                ("ratio", "Compressor ratio", 1, 20, ":1"), ("attack_ms", "Attack", .1, 100, " ms"),
                ("release_ms", "Release", 10, 2000, " ms"), ("makeup_db", "Makeup gain", 0, 24, " dB"),
                ("knee", "Compressor knee", 1, 8, ""),
                ("gate_attack_ms", "Gate attack", .1, 100, " ms"),
                ("gate_release_ms", "Gate release", 10, 2000, " ms"),
                ("gate_range_db", "Gate minimum gain", -80, 0, " dB")):
                f.add(form, "settings.processing." + field, label, "float", low, high, suffix=suffix)

            form = f.page(self.tabs, "Voice isolation", "Reduce background sound while keeping speech natural. Balanced is a good starting point. Settings that do not apply to your selected mode are dimmed; all processing stays on this computer.", inline_help=True)
            f.add(form, "settings.processing.denoise", "Suppress background noise", "bool")
            f.add(form, "settings.processing.noise_mode", "Processing power", "combo", choices=[("Economy · FFT noise reduction", "economy"), ("Balanced · RNNoise voice isolation", "balanced"), ("Increased · RNNoise + residual FFT", "increased")])
            f.add(form, "settings.processing.noise_mix", "Neural suppression strength", "float", 0, 1, hint="1 = fully isolated; lower values blend original sound back in. Does not apply to Economy.")
            f.add(form, "settings.processing.noise_model", "Custom RNNoise model", "file", hint="Blank uses the bundled voice model. Custom files must use FFmpeg's .rnnn format; modern RNNoise binary weights are incompatible.")
            f.add(form, "settings.processing.noise_reduction_db", "FFT noise reduction", "float", .01, 40, suffix=" dB")
            f.add(form, "settings.processing.noise_floor_db", "Initial FFT noise floor", "float", -80, -20, suffix=" dBFS")
            f.add(form, "settings.processing.noise_tracking", "Track changing noise floor", "bool")
            f.add(form, "settings.processing.noise_smoothing", "FFT smoothing", "int", 0, 50)

            form = f.page(self.tabs, "Production tone", "Shape clarity, warmth and level after voice isolation. Presence brings consonants forward; Body shapes fullness. Make small changes while listening, and select ? to hide or show each explanation.", inline_help=True)
            f.add(form, "settings.processing.eq_enabled", "Enable voice EQ", "bool")
            for field, label, low, high, suffix in (
                ("presence_hz", "Presence frequency", 500, 10000, " Hz"),
                ("presence_db", "Presence gain", -12, 12, " dB"),
                ("body_hz", "Body frequency", 40, 1000, " Hz"),
                ("body_db", "Body gain", -12, 12, " dB"), ("eq_q", "EQ width (Q)", .1, 10, "")):
                f.add(form, "settings.processing." + field, label, "float", low, high, suffix=suffix)
            f.add(form, "settings.processing.compressor2_enabled", "Enable second compressor", "bool")
            for field, label, low, high, suffix in (
                ("compressor2_db", "Second threshold", -60, 0, " dBFS"), ("ratio2", "Second ratio", 1, 20, ":1"),
                ("attack2_ms", "Second attack", .1, 100, " ms"), ("release2_ms", "Second release", 10, 2000, " ms"),
                ("knee2", "Second knee", 1, 8, ""), ("makeup2_db", "Second makeup gain", 0, 24, " dB")):
                f.add(form, "settings.processing." + field, label, "float", low, high, suffix=suffix)
            f.add(form, "settings.processing.limiter_enabled", "Enable source limiter", "bool")
            f.add(form, "settings.processing.oversample_limiter", "Oversampled peak limiting", "bool", hint="4× oversampling at 192 kHz uses more CPU. The master bus retains its independent sample-peak ceiling.")
            for field, label, low, high, suffix in (
                ("limiter_db", "Limiter ceiling", -12, 0, " dBFS"),
                ("limiter_attack_ms", "Limiter look-ahead", .1, 80, " ms"),
                ("limiter_release_ms", "Limiter release", 1, 2000, " ms")):
                f.add(form, "settings.processing." + field, label, "float", low, high, suffix=suffix)
            def load_preset():
                name = preset.currentData()
                if name in PRESETS:
                    values = f.read()
                    values["settings"]["processing"] = copy.deepcopy(PRESETS[name])
                    f.set_values(values)
                    self.processing_controls()
            preset.currentIndexChanged.connect(load_preset)
            for key in ("enabled", "denoise", "noise_mode", "highpass_enabled", "lowpass_enabled", "gate_enabled", "compressor_enabled", "eq_enabled", "compressor2_enabled", "limiter_enabled"):
                widget, field_kind = f.fields["settings.processing." + key]
                (widget.currentIndexChanged if field_kind == "combo" else widget.toggled).connect(self.processing_controls)
            self.processing_controls()

    def load_starter_sounds(self):
        values = self.form.read()
        count = add_starter_sounds(values["settings"]["pads"])
        self.form.set_values(values)
        self.starter_status.show()
        self.starter_status.show_message(f"Added {count} starter sounds to empty slots." if count else "Starter sounds are already assigned, or no empty, unlabelled slots are available.")

    def processing_controls(self, *_):
        p = self.form.read()["settings"]["processing"]
        groups = {"highpass_enabled": ("highpass_hz",), "lowpass_enabled": ("lowpass_hz",),
                  "gate_enabled": ("gate_db", "gate_ratio", "gate_attack_ms", "gate_release_ms", "gate_range_db"),
                  "compressor_enabled": ("compressor_db", "ratio", "attack_ms", "release_ms", "makeup_db", "knee"),
                  "eq_enabled": ("presence_hz", "presence_db", "body_hz", "body_db", "eq_q"),
                  "compressor2_enabled": ("compressor2_db", "ratio2", "attack2_ms", "release2_ms", "makeup2_db", "knee2"),
                  "limiter_enabled": ("limiter_db", "limiter_attack_ms", "limiter_release_ms", "oversample_limiter"),
                  "denoise": ("noise_mode", "noise_mix", "noise_model", "noise_reduction_db", "noise_floor_db", "noise_tracking", "noise_smoothing")}
        for path, (widget, _) in self.form.fields.items():
            key = path.removeprefix("settings.processing.")
            if key == path or key in {"enabled", "preset"}:
                continue
            enabled = p["enabled"] and all(p[toggle] for toggle, fields in groups.items() if key in fields)
            if key in {"noise_mix", "noise_model"}:
                enabled = enabled and p["noise_mode"] != "economy"
            if key in {"noise_reduction_db", "noise_floor_db", "noise_tracking", "noise_smoothing"}:
                enabled = enabled and p["noise_mode"] != "balanced"
            widget.setEnabled(enabled)

    def save(self):
        try:
            kind = self.kind.currentData()
            name = self.name.text().strip()
            if not name or len(name) > 200:
                raise ValueError("Enter a source name up to 200 characters.")
            settings = validate_source(kind, self.form.read()["settings"])
            if kind == "captions" and not self.whisper_server:
                validate_local_caption(local_caption_settings(settings["caption"], self.whisper))
            if kind in {"video_file", "audio_file", "image"}:
                from pathlib import Path
                if not Path(settings["path"]).is_file():
                    raise ValueError("Choose an existing media file.")
            if kind in PAD_KINDS:
                for number, pad in settings["pads"].items():
                    if pad["path"] and not pad_media_path(pad["path"]).is_file():
                        raise ValueError(f"Pad {number}: choose an existing media file, or clear the slot.")
            source = copy.deepcopy(self.source) if self.source else {"scene_id": self.scene_id, "gain_db": 0, "muted": False, "visible": True}
            source.update(name=name, kind=kind, settings=settings)
            self.result_source = source
            self.accept()
        except Exception as exc:
            self.error.show_message(str(exc), error=True, focus=True)
