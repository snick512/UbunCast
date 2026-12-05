from ..config import ACCENTS
from ..qt import QtGui, QtWidgets as W, Signal
from ..security import hash_password, redact
from .forms import CenteredDialog, Form
from .help_text import FIELD_HELP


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
        self.tabs.setUsesScrollButtons(True)
        layout.addWidget(self.tabs)
        self.form = Form(controller.config.snapshot())
        self.build()
        self.error = W.QLabel()
        self.error.setWordWrap(True)
        self.error.setStyleSheet("color: #ff596d")
        layout.addWidget(self.error)
        buttons = W.QDialogButtonBox(W.QDialogButtonBox.StandardButton.Ok | W.QDialogButtonBox.StandardButton.Apply | W.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(lambda: self.save(True))
        buttons.rejected.connect(self.reject)
        buttons.button(W.QDialogButtonBox.StandardButton.Apply).clicked.connect(lambda: self.save(False))
        layout.addWidget(buttons)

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

        form = f.page(tabs, "RTMP", "Enter the server and private stream key supplied by Twitch, YouTube, or another RTMP service. Start this output independently from radio and recording.")
        f.add(form, "rtmp.url", "Server URL")
        f.add(form, "rtmp.key", "Stream key", "password")
        f.add(form, "rtmp.audio_only", "Send audio only", "bool", hint="Use a destination that accepts audio-only FLV. Some video platforms require a video track.")

        form = f.page(tabs, "Icecast", "A separate radio output with its own source routing. Use a source password, not your server's administrator login.")
        f.add(form, "icecast.host", "Hostname / IPv4 address")
        f.add(form, "icecast.port", "Port", "int", 1, 65535)
        f.add(form, "icecast.mount", "Mount point")
        f.add(form, "icecast.username", "Source username")
        f.add(form, "icecast.password", "Source password", "password")
        f.add(form, "icecast.tls", "Use TLS", "bool")
        f.add(form, "icecast.codec", "Audio format", "combo", choices=[("MP3", "mp3"), ("Opus / Ogg", "opus"), ("AAC / ADTS", "aac")])
        f.add(form, "icecast.bitrate_kbps", "Radio bitrate", "int", 32, 320, suffix=" kbps")
        for field, label in (("name", "Station name"), ("description", "Description"), ("genre", "Genre"), ("website", "Website")):
            f.add(form, "icecast." + field, label)
        f.add(form, "icecast.public", "Public station listing", "bool")

        form = f.page(tabs, "Recording & replay", "Record and keep a rolling replay independently. Replay uses completed segments; its disk use can exceed the limit by one segment while that segment is being written. Saved replays stay in your recordings folder.")
        f.add(form, "recording.directory", "Recordings folder", "directory")
        f.add(form, "recording.audio_only", "Record audio only", "bool")
        f.add(form, "recording.format", "Video container", "combo", choices=[("Matroska / MKV", "mkv"), ("MP4", "mp4")])
        f.add(form, "recording.audio_format", "Audio recording format", "combo", choices=[("FLAC", "flac"), ("WAV 24-bit", "wav"), ("MP3", "mp3")])
        f.add(form, "replay.audio_only", "Audio-only replay", "bool")
        f.add(form, "replay.mode", "Replay limit", "combo", choices=[("Time and size", "both"), ("Time", "seconds"), ("Size", "megabytes")])
        f.add(form, "replay.seconds", "Replay duration", "int", 5, 7200, suffix=" s")
        f.add(form, "replay.megabytes", "Replay disk limit", "int", 8, 8192, suffix=" MB")
        f.add(form, "replay.segment_seconds", "Replay segment duration", "int", 1, 4, suffix=" s")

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
        for field, label in (("rtmp", "Video / RTMP streaming"), ("icecast", "Icecast radio output"), ("record", "Local recording"), ("replay", "Replay buffer"), ("console", "Mobile console"), ("stats", "Usage statistics")):
            f.add(form, "modules." + field, label, "bool")

        form = f.page(tabs, "Database", "SQLite is ready out of the box. Changing to MySQL / MariaDB imports both studio and usage databases into empty ubuncast tables in the database you supply. Returning to SQLite copies current data back and backs up previous SQLite files. Stop all outputs before migrating.")
        f.add(form, "database.backend", "Database engine", "combo", choices=[("SQLite (default)", "sqlite"), ("MySQL / MariaDB", "mysql")])
        f.add(form, "database.host", "MySQL host")
        f.add(form, "database.port", "MySQL port", "int", 1, 65535)
        f.add(form, "database.name", "Database name")
        f.add(form, "database.username", "Username")
        f.add(form, "database.password", "Password", "password")

        form = f.page(tabs, "Shortcuts", "Shortcuts work while the studio window is focused.")
        for key, label in (("record", "Toggle recording"), ("rtmp", "Toggle RTMP"), ("icecast", "Toggle Icecast"), ("replay", "Toggle replay buffer"), ("save_replay", "Save replay"), ("mute_all", "Mute all audio")):
            f.add(form, "shortcuts." + key, label)

    def read(self):
        values = self.form.read()
        if self.remove_password.isChecked():
            values["console"]["password_hash"] = ""
        if self.password.text():
            values["console"]["password_hash"] = hash_password(self.password.text())
        used = set()
        for text in values["shortcuts"].values():
            if not text:
                continue
            sequence = QtGui.QKeySequence(text)
            if sequence.isEmpty() or sequence.toString() in used:
                raise ValueError("Choose valid, different keyboard shortcuts, or leave a shortcut blank.")
            used.add(sequence.toString())
        return values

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
            self.error.setText(redact(exc, self.controller.config.values))
