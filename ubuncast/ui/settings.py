from ..config import ACCENTS, NETWORK_OUTPUTS, SAMPLE_PAD_COUNT, CAPTION_MODELS
from ..qt import Qt, QtCore, QtGui, QtWidgets as W, Signal
from ..security import hash_password, redact
from .forms import CenteredDialog, Form
from .help_text import FIELD_HELP
from .accessibility import label_tabs, Message
from .playlists import playlist_settings
from .ducking import DuckingPanel


class SettingsDialog(CenteredDialog):
    applied = Signal()

    def __init__(self, controller, parent=None):
        super().__init__(parent)
        self.controller = controller
        self.setWindowTitle("UbunCast · Studio settings")
        self.resize(900, 690)
        layout = W.QVBoxLayout(self)
        help_hint = W.QLabel("Hover a setting for help, or select ? to keep its explanation open.")
        help_hint.setObjectName("muted")
        help_hint.setWordWrap(True)
        layout.addWidget(help_hint)
        self.tabs = W.QTabWidget()
        label_tabs(self.tabs, "Studio settings sections")
        self.tabs.setUsesScrollButtons(True)
        layout.addWidget(self.tabs)
        self.form = Form(controller.config.snapshot())
        self.destination_tabs = {}
        self.build()
        self.error = Message("Studio settings error")
        self.error.setWordWrap(True)
        self.error.setObjectName("errorMessage")
        layout.addWidget(self.error)
        buttons = W.QDialogButtonBox(W.QDialogButtonBox.StandardButton.Ok | W.QDialogButtonBox.StandardButton.Apply | W.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(lambda: self.save(True))
        buttons.rejected.connect(self.reject)
        buttons.button(W.QDialogButtonBox.StandardButton.Apply).clicked.connect(lambda: self.save(False))
        layout.addWidget(buttons)

    def showEvent(self, event):
        super().showEvent(event)
        self.audio_cable_timer.start(400)

    def hideEvent(self, event):
        self.audio_cable_timer.stop()
        super().hideEvent(event)

    def build(self):
        f, tabs = self.form, self.tabs
        form = f.page(tabs, "Appearance", "Make the studio your own. Blank custom colors follow the selected mode and accent.")
        f.add(form, "appearance.mode", "Color mode", "combo", choices=[("Dark", "dark"), ("Light", "light")])
        f.add(form, "appearance.accent", "Neon accent", "combo", choices=list(ACCENTS))
        f.add(form, "appearance.font_family", "Font", "font")
        f.add(form, "appearance.font_size", "Font size", "float", 7, 28, suffix=" pt")
        for field, label in (("background_color", "Background"), ("surface_color", "Panels"), ("text_color", "Text"), ("muted_text_color", "Secondary text"), ("accent_color", "Custom accent")):
            f.add(form, f"appearance.{field}", label, "color")
        f.add(form, "appearance.compact", "Compact controls", "bool")
        f.add(form, "appearance.show_preview", "Show program preview", "bool")

        form = f.page(tabs, "Video & audio", "Canvas and encoder settings apply to video outputs. The audio mixer runs at 48 kHz stereo. Source processing is configured in each source's editor.")
        f.add(form, "video.width", "Canvas width", "int", 320, 3840, suffix=" px")
        f.add(form, "video.height", "Canvas height", "int", 180, 2160, suffix=" px")
        f.add(form, "video.fps", "Frame rate", "int", 5, 60, suffix=" fps")
        f.add(form, "video.background", "Canvas background", "color")
        f.add(form, "encoder.preset", "Encoder speed", "combo", choices=["ultrafast", "superfast", "veryfast", "faster", "fast", "medium"])
        f.add(form, "encoder.video_kbps", "Stream video bitrate", "int", 150, 50000, suffix=" kbps")
        f.add(form, "encoder.audio_kbps", "Program audio bitrate", "int", 32, 320, suffix=" kbps")
        f.add(form, "encoder.crf", "Recording / replay CRF", "int", 10, 35, hint="Lower values increase quality and file size.")
        f.add(form, "encoder.keyframe_seconds", "Stream keyframe interval", "int", 1, 4, suffix=" s")
        f.add(form, "audio.master_gain_db", "Master gain", "float", -60, 18, suffix=" dB")
        f.add(form, "audio.limiter_db", "Master safety ceiling", "float", -12, 0, suffix=" dBFS")
        f.add(form, "audio.monitor", "Headphone monitoring", "bool", hint="Use headphones to avoid microphone feedback.")
        f.add(form, "audio.monitor_gain_db", "Headphone gain", "float", -60, 6, suffix=" dB")
        for binary in ("ffmpeg", "ffprobe", "ffplay"):
            f.add(form, f"encoder.{binary}", f"{binary} executable", "text")

        self.ducking = DuckingPanel(self.controller, self)
        tabs.addTab(self.ducking, "Ducking")

        form = f.page(tabs, "Audio cable", "Use UbunCast as a microphone input in other applications where possible. Bring your finished Main mix into everyday calls and conversations. Enable the cable, apply these settings, then choose UbunCast as the other application's input device. The cable works while the studio is open, including when streams and recordings are stopped.")
        f.add(form, "audio_cable.enabled", "Enable UbunCast microphone", "bool")
        device = W.QLabel("UbunCast")
        form.addRow("Input device", device)
        self.audio_cable_status = W.QLabel()
        self.audio_cable_status.setTextFormat(Qt.TextFormat.PlainText)
        self.audio_cable_status.setWordWrap(True)
        form.addRow("Current status", self.audio_cable_status)
        note = W.QLabel("Main routing, source faders, mute, master gain and the safety ceiling apply. Headphone monitoring has its own switch. On Linux, PipeWire / PulseAudio and pulseaudio-utils are required. If the cable disconnects, Apply retries the connection. Keep the call application's sound out of Main to avoid sending it back into the call.")
        note.setWordWrap(True)
        note.setObjectName("muted")
        form.addRow(note)
        from .audio_cable import cable_status_text
        def update_cable_status():
            text = cable_status_text(self.controller.engine.audio_cable.status())
            self.audio_cable_status.setText(text)
            self.audio_cable_status.setAccessibleName("Audio cable status: " + text)
        self.audio_cable_timer = QtCore.QTimer(self)
        self.audio_cable_timer.timeout.connect(update_cable_status)
        self.finished.connect(self.audio_cable_timer.stop)
        update_cable_status()

        for kind in ("rtmp", "icecast"):
            server_tabs = W.QTabWidget()
            label_tabs(server_tabs, "RTMP servers" if kind == "rtmp" else "Icecast servers")
            tabs.addTab(server_tabs, "RTMP" if kind == "rtmp" else "Icecast")
            for index, key in enumerate(key for key, value in NETWORK_OUTPUTS.items() if value == kind):
                form = f.page(server_tabs, f"Server {index + 1}", "Configure this server independently. Select which servers to use in the dashboard's Broadcast destinations tab. RTMP receives the program mix; Icecast receives the radio mix.")
                self.destination_tabs[key] = (server_tabs, index)
                f.add(form, key + ".label", "Destination name")
                if kind == "rtmp":
                    f.add(form, key + ".url", "Server URL")
                    f.add(form, key + ".key", "Stream key", "password")
                    f.add(form, key + ".audio_only", "Send audio only", "bool")
                else:
                    f.add(form, key + ".host", "Hostname / IPv4 address")
                    f.add(form, key + ".port", "Port", "int", 1, 65535)
                    f.add(form, key + ".mount", "Mount point")
                    f.add(form, key + ".username", "Source username")
                    f.add(form, key + ".password", "Source password", "password")
                    f.add(form, key + ".tls", "Use TLS", "bool")
                    f.add(form, key + ".codec", "Audio format", "combo", choices=[("MP3", "mp3"), ("Opus / Ogg", "opus"), ("AAC / ADTS", "aac")])
                    f.add(form, key + ".bitrate_kbps", "Radio bitrate", "int", 32, 320, suffix=" kbps")
                    for field, caption in (("name", "Station name"), ("description", "Description"), ("genre", "Genre"), ("website", "Website")):
                        f.add(form, key + "." + field, caption)
                    f.add(form, key + ".public", "Public station listing", "bool")
                f.add(form, key + ".connect_timeout", "Connection timeout", "int", 2, 120, suffix=" s")
                f.add(form, key + ".buffer_seconds", "Stream buffer", "float", .5, 10, suffix=" s")

        form = f.page(tabs, "Playlists", "Music playback and secondary rotation are also available in the Playlists workspace. Breaks occur between songs, using music playback time only.")
        playlist_settings(f, form, self.controller)

        form = f.page(tabs, "Whisper", "Choose speech recognition for live caption sources and mobile recording captions. Local Whisper runs on this computer. Server mode sends speech to the API URL below and needs no local Whisper installation. The Relay has its own matching dashboard settings.")
        backend = f.add(form, "whisper.backend", "Whisper setup", "combo", choices=[("Local Whisper (default)", "local"), ("Existing Whisper API server", "server")],
                        hint="Local uses faster-whisper and each source's model / CPU / CUDA settings. Server uses an OpenAI-compatible audio API and the model below.")
        local_model = f.add(form, "whisper.local_model", "Local model", "combo", choices=[("Use each source / recording model", ""), *CAPTION_MODELS], hint="Choose a model for all desktop captions, or keep each source / mobile recording model and custom folder. tiny is lighter; larger models need more memory and time. Models without .en support multiple languages.")
        f.add(form, "whisper.api_url", "Server API URL", hint="For example http://127.0.0.1:8000/v1 or http://192.168.1.20:8000/v1. An origin or full audio/transcriptions URL also works. Use HTTP only on a trusted local network; use HTTPS elsewhere.")
        f.add(form, "whisper.api_key", "Server API key", "password", hint="Sent as a Bearer token only to this server. Leave blank if your local server does not require authentication. Clear the field to remove a saved key.")
        f.add(form, "whisper.api_model", "Server model name", "editable_combo", choices=["whisper-1", "Systran/faster-whisper-base.en", "Systran/faster-whisper-small", "Systran/faster-whisper-large-v3"], hint="Choose a suggested model or type the exact model ID installed on your server. Suggestions do not install models. Local model selections are ignored in server mode.")
        f.add(form, "whisper.api_timeout", "Server request timeout", "int", 2, 120, suffix=" s", hint="Maximum network wait per speech window. A timeout appears in caption status. Slow recognition can drop speech windows while the broadcast continues.")
        def whisper_controls(*_):
            local_model.setEnabled(backend.currentData() == "local")
            for key in ("api_url", "api_key", "api_model", "api_timeout"):
                f.fields["whisper." + key][0].setEnabled(backend.currentData() == "server")
        backend.currentIndexChanged.connect(whisper_controls)
        whisper_controls()

        form = f.page(tabs, "Recording & replay", "Record and keep a rolling replay independently. Replay uses completed segments; its disk use can exceed the limit by one segment while that segment is being written. Saved replays stay in your recordings folder.")
        f.add(form, "recording.directory", "Recordings folder", "directory")
        f.add(form, "recording.audio_only", "Record audio only", "bool")
        self.multitrack = f.add(form, "recording.multitrack", "Record six stereo tracks", "bool",
                               hint="Save Main plus five independent stereo mixes. Video uses six AAC streams in MKV / MP4; audio-only uses lossless FLAC streams in MKA. Assign inputs with Mixing near the VU meters. Off keeps Main-only recording and its existing audio formats.")
        f.add(form, "recording.format", "Video container", "combo", choices=[("Matroska / MKV", "mkv"), ("MP4", "mp4")])
        self.single_audio_format = f.add(form, "recording.audio_format", "Main-only audio format", "combo", choices=[("FLAC", "flac"), ("WAV 24-bit", "wav"), ("MP3", "mp3")])
        self.multitrack.toggled.connect(lambda checked: self.single_audio_format.setEnabled(not checked))
        self.single_audio_format.setEnabled(not self.multitrack.isChecked())
        f.add(form, "replay.audio_only", "Audio-only replay", "bool")
        f.add(form, "replay.mode", "Replay limit", "combo", choices=[("Time and size", "both"), ("Time", "seconds"), ("Size", "megabytes")])
        f.add(form, "replay.seconds", "Replay duration", "int", 5, 7200, suffix=" s")
        f.add(form, "replay.megabytes", "Replay disk limit", "int", 8, 8192, suffix=" MB")
        f.add(form, "replay.segment_seconds", "Replay segment duration", "int", 1, 4, suffix=" s")

        form = f.page(tabs, "Mobile recording", "Capture only the mobile broadcast through the Relay. Studio and Relay server recording remain independent. Enable both outputs for dual recording. Captions use the setup in Whisper settings; the model, device and download options here apply to local Whisper.")
        for key, label, kind, hint in (
            ("enabled", "Enable mobile recording", "bool", "Pairs this desktop with one Relay using the dedicated recording capability."),
            ("relay_url", "Relay HTTPS URL", "text", "Enter the Relay origin, not the public player or RTMP URL."),
            ("key", "Desktop recording key", "password", "Generate this in Relay → Mobile input → Desktop mobile recordings."),
            ("directory", "Mobile recordings folder", "directory", "Leave blank to use the main recording folder. Each reconnection creates a new folder."),
            ("auto_start", "Automatically record mobile broadcasts", "bool", "Only a ready mobile source triggers recording; desktop broadcasts never do."),
            ("allow_mobile_control", "Allow phone to start / stop desktop capture", "bool", "The signed-in mobile broadcaster can override automatic recording for its own session."),
            ("caption_download", "Allow Whisper model download", "bool", "Off uses cached models only. Install the captions extra first.")):
            f.add(form, "remote_recording." + key, label, kind, hint=hint)
        f.add(form, "remote_recording.format", "Mobile recording container", "combo", choices=[("Matroska / MKV", "mkv"), ("MP4", "mp4")])
        f.add(form, "remote_recording.segment_minutes", "Recording step length", "int", 1, 120, suffix=" min")
        f.add(form, "remote_recording.min_free_mb", "Minimum free disk space", "int", 128, 1048576, suffix=" MB")
        f.add(form, "remote_recording.captions", "Live caption output", "combo", choices=[("Off", "off"), ("Selectable track", "track"), ("Burn into video", "burn"), ("SRT file", "sidecar")], hint="Transcribes mobile audio live; subtitles are embedded when each recording attempt finishes. Raw recording is retained on caption failure.")
        f.add(form, "remote_recording.caption_model", "Whisper model", "combo", choices=list(CAPTION_MODELS))
        f.add(form, "remote_recording.caption_language", "Speech language", "text", hint="ISO code such as en, or auto with a multilingual model.")
        f.add(form, "remote_recording.caption_device", "Caption processor", "combo", choices=[("CPU", "cpu"), ("CUDA", "cuda")])
        f.add(form, "remote_recording.caption_position", "Burned caption position", "combo", choices=[("Bottom", "bottom"), ("Center", "center"), ("Top", "top")])
        f.add(form, "remote_recording.caption_size", "Burned caption size", "int", 12, 72)

        form = f.page(tabs, "Mobile console", "Use one port for all controls. Choose LAN access to connect from a phone on the same network; a password is required. Keep HTTP access on a trusted network or behind your own HTTPS proxy.")
        f.add(form, "console.enabled", "Enable web console", "bool")
        f.add(form, "console.host", "Access", "combo", choices=[("This computer", "127.0.0.1"), ("Mobile / LAN", "0.0.0.0")])
        f.add(form, "console.port", "Console port", "int", 1024, 65535)
        f.add(form, "console.session_hours", "Session lifetime", "int", 1, 72, suffix=" hours")
        self.password = W.QLineEdit()
        self.password.setEchoMode(W.QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText("Leave blank to keep the current password")
        f.add_row(form, "Set / change password", self.password, FIELD_HELP["console.new_password"])
        self.remove_password = W.QCheckBox("Remove password (local access only)")
        f.add_row(form, "Password removal", self.remove_password, FIELD_HELP["console.remove_password"])
        self.password_status = W.QLabel("Password is set" if f.values["console"]["password_hash"] else "No password set")
        self.password_status.setObjectName("muted")
        form.addRow("Protection", self.password_status)

        form = f.page(tabs, "Modules", "Enable only the features you use. Usage statistics count local launches, console visits, and control actions; no IP addresses or audience tracking are stored.")
        for field, label in (("rtmp", "Video / RTMP streaming"), ("icecast", "Icecast radio output"), ("record", "Local recording"), ("replay", "Replay buffer"), ("console", "Mobile console"), ("captions", "Live caption sources"), ("stats", "Usage statistics")):
            f.add(form, "modules." + field, label, "bool")

        form = f.page(tabs, "Database", "SQLite is ready out of the box. Changing to MySQL / MariaDB imports studio, usage and caption databases into empty application tables in the database you supply. Returning to SQLite copies current data back and backs up previous SQLite files. Stop outputs and hide caption sources before migrating.")
        f.add(form, "database.backend", "Database engine", "combo", choices=[("SQLite (default)", "sqlite"), ("MySQL / MariaDB", "mysql")])
        f.add(form, "database.host", "MySQL host")
        f.add(form, "database.port", "MySQL port", "int", 1, 65535)
        f.add(form, "database.name", "Database name")
        f.add(form, "database.username", "Username")
        f.add(form, "database.password", "Password", "password")

        self.shortcut_tabs = W.QTabWidget()
        label_tabs(self.shortcut_tabs, "Keyboard shortcut sections")
        tabs.addTab(self.shortcut_tabs, "Shortcuts")
        form = f.page(self.shortcut_tabs, "Studio controls", "Shortcuts work while the studio window is focused. Leave a field blank to disable that shortcut.")
        for key, label in (("record", "Toggle recording"), ("rtmp", "Toggle RTMP"), ("icecast", "Toggle Icecast"), ("replay", "Toggle replay buffer"), ("save_replay", "Save replay"), ("mute_all", "Mute all audio")):
            f.add(form, "shortcuts." + key, label)
        for title, section in (("Audio Pad", "sample_pad_shortcuts"), ("Video Pad", "video_pad_shortcuts")):
            form = f.page(self.shortcut_tabs, title, "Optional shortcuts play / pause the displayed bank of this type in the active scene. Select its source or choose a bank below Sources. Leave blank to disable; for example, use Ctrl+1 for Audio Pad 1 and Alt+1 for Video Pad 1.")
            for number in range(1, SAMPLE_PAD_COUNT + 1):
                f.add(form, f"{section}.{number}", f"Play / pause pad {number}",
                      hint="Play this slot once, pause it, or resume from its saved position. Holding the key does not repeat. Video banks play one clip at a time; audio slots can overlap. Blank disables the shortcut.")
            f.add(form, section + ".stop_all", "Stop all pads in this bank",
                  hint="Stops and rewinds this displayed bank. Video Pad also clears its picture. Other banks and sources continue. Blank disables the shortcut.")

    def read(self):
        values = self.form.read()
        values["ducking"] = self.ducking.read()
        for key in NETWORK_OUTPUTS:
            values[key]["selected"] = self.controller.config.values[key]["selected"]
        if self.remove_password.isChecked():
            values["console"]["password_hash"] = ""
        if self.password.text():
            values["console"]["password_hash"] = hash_password(self.password.text())
        used = []
        for text in [*values["shortcuts"].values(), *values["sample_pad_shortcuts"].values(), *values["video_pad_shortcuts"].values()]:
            if not text:
                continue
            sequence = QtGui.QKeySequence(text)
            if sequence.isEmpty() or not sequence.toString() or any(
                    sequence.matches(other) != QtGui.QKeySequence.SequenceMatch.NoMatch or
                    other.matches(sequence) != QtGui.QKeySequence.SequenceMatch.NoMatch for other in used):
                raise ValueError("Choose valid shortcuts that do not duplicate or prefix another studio, Audio Pad or Video Pad shortcut, or leave the field blank.")
            used.append(sequence)
        return values

    def select_destination(self, identifier):
        server_tabs, index = self.destination_tabs[identifier]
        self.tabs.setCurrentWidget(server_tabs)
        server_tabs.setCurrentIndex(index)

    def save(self, close):
        try:
            self.controller.apply_settings(self.read())
            self.form.values = self.controller.config.snapshot()
            self.password.clear()
            self.remove_password.setChecked(False)
            self.password_status.setText("Password is set" if self.form.values["console"]["password_hash"] else "No password set")
            self.error.clear()
            self.applied.emit()
            if close:
                self.accept()
        except Exception as exc:
            self.error.show_message(redact(exc, self.controller.config.values), error=True, focus=True)
