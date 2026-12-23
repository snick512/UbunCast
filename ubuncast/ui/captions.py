"""Live captions are visual sources; this page provides their transcript history."""

import json

from ..config import CAPTION_MODELS, has_audio
from ..media.caption_render import draw_caption
from ..qt import Qt, QtGui, QtWidgets as W, Slot
from .accessibility import identify, Message


class CaptionPreview(W.QWidget):
    def __init__(self, form):
        super().__init__()
        self.form = form
        self.setMinimumHeight(160)
        self.setMaximumHeight(250)
        identify(self, "Caption appearance preview", "Sample text shows the saved vertical position, alignment, font and background on a 16:9 canvas.")

    @Slot()
    def refresh(self):
        self.update()

    def paintEvent(self, event):
        image = QtGui.QImage(1280, 720, QtGui.QImage.Format.Format_RGB888)
        image.fill(QtGui.QColor("#252232"))
        painter = QtGui.QPainter(image)
        draw_caption(painter, "Your live captions appear here.", self.form.read()["settings"], 1280, 720)
        painter.end()
        painter = QtGui.QPainter(self)
        size = image.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        painter.drawImage((self.width() - size.width()) // 2, 0, image.scaled(size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        painter.end()


def caption_source_settings(f, tabs, recognition_form, audio_sources, server=False, model_override=False):
    inputs = [("Microphones on Main", "microphones"), ("Main / program mix", "program"), ("Radio mix", "radio")]
    inputs += [(source["name"], "source:" + source["id"]) for source in audio_sources if has_audio(source)]
    selected = f.value("settings.caption.input")
    if selected not in {value for _, value in inputs}:
        inputs.append(("Unavailable source (choose another input)", selected))
    f.add(recognition_form, "settings.caption.input", "Listen to", "combo", choices=inputs,
          hint="Uses audio already captured and processed by the studio. Muted sources are excluded. Microphones on Main skips music and pads. A specific input follows that source only in the active scene.")
    f.add(recognition_form, "settings.caption.model", "Whisper model", "combo", choices=list(CAPTION_MODELS),
          hint="base.en is the default for English speech on CPU. tiny.en uses less memory and is faster. Models without .en support multiple languages. Larger models need more memory and time.")
    f.add(recognition_form, "settings.caption.language", "Spoken language",
          hint="Use en, fr, es, ja, another Whisper language code, or auto. Choose a multilingual model for languages other than English. A fixed language is usually more reliable for short phrases.")
    f.add(recognition_form, "settings.caption.translate", "Translate speech to English", "bool",
          hint="Requires a multilingual model. Off produces subtitles in the spoken language; on asks Whisper for English text.")
    f.add(recognition_form, "settings.caption.device", "Recognition device", "combo", choices=[("CPU · INT8", "cpu"), ("NVIDIA GPU · CUDA / FP16", "cuda")],
          hint="CPU is the default. CUDA requires compatible NVIDIA drivers, CUDA and cuDNN for the installed CTranslate2 version; an unavailable GPU reports a source error.")
    f.add(recognition_form, "settings.caption.allow_download", "Download model if missing", "bool",
          hint="Showing this source may download model weights into the private UbunCast profile. Audio stays on this computer. Turn off to require cached weights or a local model folder.")
    f.add(recognition_form, "settings.caption.model_path", "Local Whisper model folder", "directory",
          hint="Optional converted faster-whisper / CTranslate2 model directory. Blank uses the selected Whisper model. This is not a PyTorch .pt file.")
    form = f.page(tabs, "Caption appearance", "Choose one of nine placements. Captions follow this source's layer order and are burned into video streams, recordings and replay. Hiding the source stops recognition. Audio-only outputs have no picture; transcripts can be exported separately.")
    preview = CaptionPreview(f)
    form.addRow(preview)
    f.add(form, "settings.caption.position", "Vertical position", "combo", choices=[("Top", "top"), ("Center", "center"), ("Bottom", "bottom")])
    f.add(form, "settings.caption.alignment", "Horizontal alignment", "combo", choices=[("Left", "left"), ("Centered", "center"), ("Right", "right")])
    f.add(form, "settings.font_family", "Caption font", "font")
    f.add(form, "settings.font_size", "Caption size", "float", 6, 400, suffix=" px at 720p",
          hint="Scales with canvas height, so the same size keeps its proportions at 720p and 1080p.")
    for field, label in (("bold", "Bold captions"), ("italic", "Italic captions")):
        f.add(form, "settings.caption." + field, label, "bool")
    f.add(form, "settings.color", "Caption color", "color")
    f.add(form, "settings.caption.background", "Caption background", "color")
    f.add(form, "settings.caption.background_opacity", "Background opacity", "float", 0, 1,
          hint="0 is transparent; 1 is solid. A dark background helps white text stay legible on changing video.")
    f.add(form, "settings.opacity", "Source opacity", "float", 0, 1)
    f.add(form, "settings.caption.margin_percent", "Safe margin", "float", 0, 20, suffix=" %")
    f.add(form, "settings.caption.max_chars", "Characters per line", "int", 16, 100)
    f.add(form, "settings.caption.max_lines", "Maximum lines", "int", 1, 3)
    f.add(form, "settings.caption.hold_seconds", "Maximum display time", "float", 1, 20, suffix=" s")
    for path, (widget, kind) in f.fields.items():
        if path.startswith("settings."):
            signal = (widget.toggled if kind == "bool" else widget.currentIndexChanged if kind in {"combo", "font"}
                      else widget.valueChanged if kind in {"float", "int"} else widget.textChanged)
            signal.connect(preview.refresh)
    form = f.page(tabs, "Caption timing", "Whisper processes short speech windows, so captions arrive after the spoken audio. Shorter windows reduce waiting but may reduce recognition quality. Slow recognition drops bounded audio windows and reports the lost duration; it does not block the broadcast.")
    f.add(form, "settings.caption.chunk_seconds", "Maximum speech window", "float", 2, 10, suffix=" s")
    f.add(form, "settings.caption.silence_ms", "Finish phrase after silence", "int", 300, 2000, suffix=" ms")
    f.add(form, "settings.caption.threshold_db", "Speech gate", "float", -70, -10, suffix=" dBFS",
          hint="Only audio above this level starts a phrase. Raise it to reject more background sound; lower it for quiet speech. Whisper also checks for speech before decoding.")
    f.add(form, "settings.caption.cpu_threads", "Recognition CPU threads", "int", 1, 16)
    if server:
        for key in ("model", "model_path", "device", "allow_download", "cpu_threads"):
            f.fields["settings.caption." + key][0].setEnabled(False)
    elif model_override:
        for key in ("model", "model_path"):
            f.fields["settings.caption." + key][0].setEnabled(False)


class CaptionsPage(W.QWidget):
    def __init__(self, controller, edit_source):
        super().__init__()
        self.controller, self.edit_source = controller, edit_source
        self.signature = None
        self.revision = -1
        layout = W.QVBoxLayout(self)
        hint = W.QLabel("Add a Live captions (Whisper) source to your scene. Show it to recognize speech; hide it to stop. Edit the source for placement and font controls.")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        row = W.QHBoxLayout()
        self.sources = W.QComboBox()
        identify(self.sources, "Live caption source")
        row.addWidget(self.sources, 1)
        self.edit = W.QPushButton("Edit source")
        self.edit.clicked.connect(lambda: self.edit_source(self.sources.currentData()))
        row.addWidget(self.edit)
        self.toggle = W.QPushButton("Show captions")
        self.toggle.clicked.connect(self.toggle_source)
        row.addWidget(self.toggle)
        layout.addLayout(row)
        self.status = Message("Caption recognition status")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.live = W.QLabel()
        self.live.setTextFormat(Qt.TextFormat.PlainText)
        self.live.setWordWrap(True)
        self.live.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse | Qt.TextInteractionFlag.TextSelectableByKeyboard)
        identify(self.live, "Current recognized caption")
        layout.addWidget(self.live)
        self.search = W.QLineEdit()
        self.search.setPlaceholderText("Search saved transcripts…")
        identify(self.search, "Search saved caption transcripts")
        self.search.textChanged.connect(self.load_history)
        layout.addWidget(self.search)
        self.sessions = W.QComboBox()
        identify(self.sessions, "Saved caption session")
        self.sessions.currentIndexChanged.connect(self.load_cues)
        layout.addWidget(self.sessions)
        self.transcript = W.QPlainTextEdit()
        self.transcript.setReadOnly(True)
        self.transcript.setMaximumBlockCount(600)
        identify(self.transcript, "Saved caption transcript", "Latest 300 matching captions. Export saves the full matching session, including text outside the search filter.")
        layout.addWidget(self.transcript, 1)
        row = W.QHBoxLayout()
        offset_label = W.QLabel("Export start")
        self.offset = W.QDoubleSpinBox()
        self.offset.setRange(0, 604800)
        self.offset.setDecimals(2)
        self.offset.setSuffix(" s")
        identify(self.offset, "Subtitle export start", "Seconds after this source started. Subtracts this time from exported subtitle timestamps, for a recording started later.")
        offset_label.setBuddy(self.offset)
        row.addWidget(offset_label)
        row.addWidget(self.offset)
        row.addStretch()
        self.export_button = W.QPushButton("Export SRT / WebVTT")
        self.export_button.clicked.connect(self.export)
        row.addWidget(self.export_button)
        layout.addLayout(row)

    def toggle_source(self):
        identifier = self.sources.currentData()
        if identifier:
            source = self.controller.store.source(identifier)
            self.controller.perform("source.visible", {"id": identifier, "value": not source["visible"]})

    def update_state(self, state):
        sources = [source for source in state["sources"] if source["kind"] == "captions"]
        signature = json.dumps([(source["id"], source["name"]) for source in sources])
        if signature != self.signature:
            selected = self.sources.currentData()
            self.sources.clear()
            for source in sources:
                self.sources.addItem(source["name"], source["id"])
            self.sources.setCurrentIndex(max(0, self.sources.findData(selected)))
            self.signature = signature
        selected = self.sources.currentData()
        source = next((source for source in sources if source["id"] == selected), None)
        runtime = state["captions"].get(selected, {})
        self.edit.setEnabled(bool(source))
        self.toggle.setEnabled(bool(source) and state["modules"]["captions"])
        self.toggle.setText("Hide captions" if source and source["visible"] else "Show captions")
        message = runtime.get("error") or {"loading": "Preparing Whisper recognition… Check Settings → Whisper for the selected setup.",
                                          "active": "Listening to studio audio", "stopping": "Finishing transcript…"}.get(runtime.get("state"), "Add or show a Live captions source to begin.")
        if runtime.get("dropped_seconds", 0):
            message += f" · Dropped {runtime['dropped_seconds']:.1f} s; try a smaller model."
        if runtime.get("lag_seconds", 0) >= 1:
            message += f" · Recognition backlog {runtime['lag_seconds']:.1f} s."
        self.status.show_message(message, error=bool(runtime.get("error")))
        self.live.setText(runtime.get("text", ""))
        if self.revision != self.controller.caption_revision:
            self.revision = self.controller.caption_revision
            self.load_history()

    def load_history(self):
        selected = self.sessions.currentData()
        self.sessions.blockSignals(True)
        self.sessions.clear()
        for session in self.controller.caption_history.sessions(self.search.text()):
            self.sessions.addItem(session["started_at"] + " · " + session["source_name"], session["id"])
        self.sessions.setCurrentIndex(max(0, self.sessions.findData(selected)))
        self.sessions.blockSignals(False)
        self.load_cues()

    def load_cues(self):
        identifier = self.sessions.currentData()
        self.export_button.setEnabled(bool(identifier))
        text = ""
        if identifier:
            history = self.controller.caption_history
            session = history.session(identifier)
            text = "\n".join(f"[{max(0, cue['start_seconds'] - session['origin']):.1f}s] {cue['text']}" for cue in history.cues(identifier, self.search.text()))
        if text != self.transcript.toPlainText():
            self.transcript.setPlainText(text)

    def export(self):
        identifier = self.sessions.currentData()
        if not identifier:
            return
        path, _ = W.QFileDialog.getSaveFileName(self, "Export caption subtitles", "Captions.srt", "SubRip (*.srt);;WebVTT (*.vtt)", options=W.QFileDialog.Option.DontUseNativeDialog)
        if path:
            try:
                count = self.controller.caption_history.export(identifier, path, offset=self.offset.value())
                self.controller.count("caption_export")
                self.status.show_message(f"Exported {count} captions to {path}.")
            except Exception as exc:
                self.status.show_message(str(exc), error=True)
