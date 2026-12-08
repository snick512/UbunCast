"""Playlist workspace: searchable library, transport and independent rotation."""

from pathlib import Path
import time

from ..config import PLAYLIST_FORMATS, PLAYLIST_SOURCE_ID
from ..qt import Qt, QtCore, QtWidgets as W
from .accessibility import identify, sync_tree, Message
from .forms import Form, center
from .mixing import MixingDialog
from .pad_transport import SeekSlider, clock


def playlist_settings(form, layout, controller):
    choices = [("None", "")] + [(row["name"], row["id"]) for row in controller.library.lists()]
    form.add(layout, "playlists.primary", "Primary playlist", "combo", choices=choices,
             hint="Music or other soundtracks. Switching this playlist stops its player; changing workspaces or scenes keeps playback running.")
    form.add(layout, "playlists.repeat", "Repeat primary playlist", "bool",
             hint="Start a new cycle at the end of the primary playlist. Real Shuffle plays every available track once before repeating.")
    form.add(layout, "playlists.rotation", "Enable rotation breaks", "bool",
             hint="Insert tracks from the secondary playlist between primary tracks after the music interval has elapsed.")
    form.add(layout, "playlists.secondary", "Secondary playlist", "combo", choices=choices,
             hint="A different playlist, such as commercials or station IDs. Its own playback order and shuffle history continue across breaks.")
    for field, caption in (("interval_min", "Minimum music interval"), ("interval_max", "Maximum music interval")):
        form.add(layout, "playlists." + field, caption, "float", .1, 1440, suffix=" min",
                 hint="Choose a random interval in this range. Only music actually played counts; pauses and secondary tracks do not. The current song finishes before a break. Set both values equal for a fixed interval.")
    for field, caption in (("break_min", "Minimum tracks per break"), ("break_max", "Maximum tracks per break")):
        form.add(layout, "playlists." + field, caption, "int", 1, 100,
                 hint="Choose a random number of secondary tracks in this range. A break never repeats a track; short secondary playlists limit the count to their available tracks. Set both values equal for a fixed count.")
    for field, caption, hint in (
        ("local_output", "Play through regular output", "Hear the playlist on your normal speakers or headphones without enabling Monitor. This shares the studio audio device and does not duplicate monitored audio."),
        ("program", "Send to Main program", "Include playlists in RTMP, replay and Main recording. Use Mixing to assign additional recording tracks."),
        ("radio", "Send to Icecast radio", "Include playlists in the radio mix. Icecast Metadata can follow the currently playing track."),
        ("monitor", "Include in Monitor", "Hear playlists when studio headphone monitoring is enabled. Regular output takes priority so the track is heard once."),
        ("muted", "Mute playlist player", "Silence this input on every route while the playlist clock continues.")):
        form.add(layout, "playlists." + field, caption, "bool", hint=hint)
    form.add(layout, "playlists.gain_db", "Playlist gain", "float", -60, 18, suffix=" dB",
             hint="Level of the playlist input on all routes. Also available on its Audio mixer strip in Studio.")


class PlaylistWorkspace(W.QWidget):
    def __init__(self, controller, command, parent=None):
        super().__init__(parent)
        self.controller, self.command = controller, command
        self.revision, self.settings_signature = -1, None
        self.editing = False
        self.seek_target = None
        self.runtime = {}
        self.render_context, self.last_time_update, self.last_slider_update = None, 0.0, 0.0
        identify(self, "Playlist workspace", "Manage music playlists and secondary rotation breaks. Playback continues when returning to Studio.")
        root = W.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        self.now = W.QLabel("Playlist player · ready")
        self.now.setTextFormat(Qt.TextFormat.PlainText)
        self.now.setWordWrap(True)
        self.now.setObjectName("sectionTitle")
        root.addWidget(self.now)
        self.next = W.QLabel("Choose a primary playlist, then press Play.")
        self.next.setTextFormat(Qt.TextFormat.PlainText)
        self.next.setWordWrap(True)
        self.next.setObjectName("muted")
        root.addWidget(self.next)
        transport = W.QHBoxLayout()
        for text, verb, hint in (("Previous", "previous", "Return to the previous music track. Next follows the playback history before drawing another shuffle pick."),
                                 ("Play", "toggle", "Play or pause the global playlist input. Outputs and pad sounds keep their own state."),
                                 ("Stop", "stop", "Stop playlist audio and reset the music interval. The shuffle cycle is remembered."),
                                 ("Next", "next", "Skip this track. Time already played still counts toward a break.")):
            control = self._button(text, lambda checked=False, v=verb: self.command("playlist." + v), hint)
            if verb == "toggle":
                self.play_pause = control
            transport.addWidget(control)
        self.slider = SeekSlider()
        identify(self.slider, "Seek playlist track", "Click or drag to seek. Left and Right move one second; Page Up and Down ten seconds. Seeking does not count skipped music toward a rotation break.")
        self.slider.sliderPressed.connect(self._seek_pressed)
        self.slider.sliderReleased.connect(self._seek_released)
        self.slider.actionTriggered.connect(self._seek_keyboard)
        transport.addWidget(self.slider, 1)
        root.addLayout(transport)
        self.time = W.QLabel("0:00 / — · Remaining —")
        self.time.setObjectName("muted")
        self.time.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        root.addWidget(self.time)
        self.seek_timer = QtCore.QTimer(self)
        self.seek_timer.setSingleShot(True)
        self.seek_timer.timeout.connect(self._commit_seek)
        splitter = W.QSplitter(Qt.Orientation.Horizontal)
        identify(splitter, "Playlist library and rotation settings divider", "Resize the track library and settings panels.")
        root.addWidget(splitter, 1)
        editor = W.QWidget()
        editor.setObjectName("panel")
        column = W.QVBoxLayout(editor)
        library_row = W.QHBoxLayout()
        self.selector = W.QComboBox()
        identify(self.selector, "Playlist to edit", "Choosing a playlist here edits its contents. Use Primary playlist in rotation settings to choose what plays.")
        self.selector.setMinimumContentsLength(8)
        self.selector.setSizeAdjustPolicy(W.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.selector.currentIndexChanged.connect(self.select)
        library_row.addWidget(self.selector, 1)
        self.library_buttons = {}
        for caption, callback, hint in (("New", self.create, "Create an empty playlist."),
                                        ("Rename", self.rename, "Rename the selected playlist."),
                                        ("Delete", self.delete, "Remove this playlist and its references. Media files stay on disk.")):
            control = self._button(caption, callback, hint)
            self.library_buttons[caption] = control
            library_row.addWidget(control)
        column.addLayout(library_row)
        self.search = W.QLineEdit()
        self.search.setPlaceholderText("Search title, artist or filename…")
        identify(self.search, "Search playlist tracks", "Search the selected playlist by title, artist or filename. Clear the search to reorder tracks.")
        self.search.textChanged.connect(self.load_tracks)
        column.addWidget(self.search)
        self.tracks = W.QTreeWidget()
        self.tracks.setMinimumHeight(90)
        self.tracks.setHeaderLabels(["Track", "Artist", "Duration"])
        self.tracks.setRootIsDecorated(False)
        self.tracks.setSelectionMode(W.QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tracks.setColumnWidth(0, 240)
        self.tracks.setColumnWidth(1, 150)
        identify(self.tracks, "Playlist tracks", "Select tracks to remove or move. Double-click a track in the primary playlist to play it. Adding files does not start playback.")
        self.tracks.itemDoubleClicked.connect(self.play_selected)
        self.tracks.itemSelectionChanged.connect(self.update_actions)
        column.addWidget(self.tracks, 1)
        actions = W.QHBoxLayout()
        self.track_buttons = {}
        for caption, callback, hint in (("Add files", self.add_files, "Import one or more audio files or video soundtracks."),
                                        ("Add folder", self.add_folder, "Import supported media in a folder and its subfolders. Duplicate paths in this playlist are skipped."),
                                        ("Remove", self.remove, "Remove selected entries from this playlist. Files stay on disk."),
                                        ("↑", lambda: self.move(-1), "Move the selected track up in playback order."),
                                        ("↓", lambda: self.move(1), "Move the selected track down in playback order.")):
            control = self._button(caption, callback, hint)
            self.track_buttons[caption] = control
            actions.addWidget(control)
        column.addLayout(actions)
        order_row = W.QHBoxLayout()
        self.mode = W.QComboBox()
        self.mode.addItem("In order", "ordered")
        self.mode.addItem("Real Shuffle", "shuffle")
        identify(self.mode, "Playlist playback order", "In order follows the track list. Real Shuffle excludes every played track until the full cycle is exhausted, then prefers tracks outside the recent history.")
        self.mode.currentIndexChanged.connect(self.save_order)
        order_row.addWidget(self.mode, 1)
        memory_label = W.QLabel("Memory")
        self.memory = W.QSpinBox()
        self.memory.setRange(1, 10000)
        self.memory.setKeyboardTracking(False)
        self.memory.setSuffix(" tracks")
        identify(self.memory, "Real Shuffle recent memory", "Number of recent songs remembered across launches. Full-cycle exclusion remains in effect even when a playlist is larger than this memory.")
        memory_label.setBuddy(self.memory)
        self.memory.valueChanged.connect(self.save_order)
        order_row.addWidget(memory_label)
        order_row.addWidget(self.memory)
        order_row.addWidget(self._button("Clear history", self.clear_history, "Clear this playlist's shuffle history. The currently playing track remains excluded from the new cycle."))
        column.addLayout(order_row)
        self.summary = W.QLabel("")
        self.summary.setWordWrap(True)
        self.summary.setObjectName("muted")
        column.addWidget(self.summary)
        splitter.addWidget(editor)
        self.settings_box = W.QWidget()
        self.settings_box.setObjectName("panel")
        self.settings_layout = W.QVBoxLayout(self.settings_box)
        self.form_holder = W.QWidget()
        self.settings_layout.addWidget(self.form_holder)
        self.settings_layout.addStretch()
        self.settings_layout.addWidget(self._button("Apply rotation & routing", self.apply, "Save primary playback, secondary rotation and audio routing settings. Changes to the primary playlist stop playback."))
        self.settings_layout.addWidget(self._button("Mixing selections", self.mixing, "Assign the playlist input to Main and any of recording tracks 2 through 6."))
        scroll = W.QScrollArea()
        identify(scroll, "Playlist rotation and routing settings", "Scroll to configure music intervals, commercial counts, speaker output and broadcast routes.")
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(270)
        scroll.setWidget(self.settings_box)
        splitter.addWidget(scroll)
        splitter.setSizes([780, 360])
        self.import_status = W.QLabel("")
        self.import_status.setTextFormat(Qt.TextFormat.PlainText)
        self.import_status.setWordWrap(True)
        self.import_status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse | Qt.TextInteractionFlag.TextSelectableByKeyboard)
        import_row = W.QHBoxLayout()
        import_row.addWidget(self.import_status, 1)
        self.cancel_import = self._button("Cancel import", lambda: self.controller.engine.playlist_importer.cancelled.set(), "Cancel the current import after the file being checked. Entries already imported remain available.")
        import_row.addWidget(self.cancel_import)
        root.addLayout(import_row)
        self.error = Message("Playlist workspace notice")
        self.error.setWordWrap(True)
        root.addWidget(self.error)
        self.refresh_library()

    @staticmethod
    def _button(text, callback, hint):
        button = W.QPushButton(text)
        identify(button, hint.split(".")[0] if text in {"↑", "↓"} else text, hint)
        button.setToolTip(hint)
        button.clicked.connect(callback)
        return button

    def _run(self, callback):
        try:
            callback()
            self.error.clear()
            self.error.hide()
        except Exception as exc:
            self.error.show_message(str(exc), error=True)
            self.error.show()

    def refresh_library(self):
        selected = self.selector.currentData()
        self.editing = True
        self.selector.clear()
        rows = self.controller.library.lists()
        for row in rows:
            self.selector.addItem(row["name"], row["id"])
        self.selector.setCurrentIndex(max(0, self.selector.findData(selected)))
        self.editing = False
        self.revision = self.controller.playlist_revision
        self.select()
        # Refresh choices without discarding unsaved rotation edits on an import.
        if not hasattr(self, "form"):
            layout = W.QFormLayout(self.form_holder)
            layout.setRowWrapPolicy(W.QFormLayout.RowWrapPolicy.WrapLongRows)
            layout.setFieldGrowthPolicy(W.QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
            self.form = Form(self.controller.config.snapshot())
            playlist_settings(self.form, layout, self.controller)
        else:
            for field in ("primary", "secondary"):
                widget = self.form.fields["playlists." + field][0]
                value = widget.currentData()
                widget.blockSignals(True)
                widget.clear()
                widget.addItem("None", "")
                for row in rows:
                    widget.addItem(row["name"], row["id"])
                widget.setCurrentIndex(max(0, widget.findData(value)))
                widget.blockSignals(False)

    def select(self, *_):
        if self.editing:
            return
        identifier = self.selector.currentData()
        self.editing = True
        if identifier:
            row = self.controller.library.get(identifier)
            self.mode.setCurrentIndex(self.mode.findData(row["mode"]))
            self.memory.setValue(row["memory"])
        self.mode.setEnabled(bool(identifier))
        self.memory.setEnabled(bool(identifier))
        self.editing = False
        self.load_tracks()

    def load_tracks(self, *_):
        if self.editing:
            return
        identifier = self.selector.currentData()
        rows = self.controller.library.entries(identifier, self.search.text()) if identifier else []
        items = sync_tree(self.tracks, [(row["id"], [row["title"], row["artist"], clock(row["duration"])]) for row in rows])
        for row in rows:
            items[row["id"]].setToolTip(0, row["path"])
        self.summary.setText(f"{len(rows)} tracks · {clock(sum(row['duration'] for row in rows))} total" if identifier else "Add files or Add folder to create your first playlist, or choose New.")
        self.update_actions()

    def update_actions(self):
        if not hasattr(self, "track_buttons"):
            return
        selected = bool(self.selector.currentData())
        importing = self.controller.engine.playlist_importer.status()["active"]
        self.library_buttons["Rename"].setEnabled(selected)
        self.library_buttons["Delete"].setEnabled(selected and not importing)
        self.track_buttons["Add files"].setEnabled(not importing)
        self.track_buttons["Add folder"].setEnabled(not importing)
        items = self.tracks.selectedItems()
        self.track_buttons["Remove"].setEnabled(bool(items))
        for caption in ("↑", "↓"):
            self.track_buttons[caption].setEnabled(len(items) == 1 and not self.search.text())

    def changed(self):
        self.controller.playlists_changed()
        self.refresh_library()

    def create(self):
        name, ok = W.QInputDialog.getText(self, "New playlist", "Playlist name")
        if ok:
            def save():
                identifier = self.controller.library.save(name)
                self.changed()
                self.selector.setCurrentIndex(self.selector.findData(identifier))
                if not self.controller.config.values["playlists"]["primary"]:
                    self.command("playlist.configure", {"settings": {"primary": identifier}})
            self._run(save)

    def rename(self):
        identifier = self.selector.currentData()
        if not identifier:
            return
        name, ok = W.QInputDialog.getText(self, "Rename playlist", "Playlist name", text=self.selector.currentText())
        if ok:
            def save():
                row = self.controller.library.get(identifier)
                self.controller.library.save(name, identifier, row["mode"], row["memory"])
                self.changed()
            self._run(save)

    def delete(self):
        identifier = self.selector.currentData()
        if not identifier:
            return
        if self.controller.engine.playlist_importer.status()["active"]:
            self.error.show_message("Finish or cancel the import before deleting playlists.", error=True)
            return
        if W.QMessageBox.question(self, "Delete playlist", "Delete this playlist? Media files stay on disk.") != W.QMessageBox.StandardButton.Yes:
            return
        def delete():
            settings = dict(self.controller.config.values["playlists"])
            for field in ("primary", "secondary"):
                if settings[field] == identifier:
                    settings[field] = ""
                    settings["rotation"] = False
            self.controller.perform("playlist.configure", {"settings": settings})
            self.controller.library.delete(identifier)
            self.changed()
        self._run(delete)

    def add_files(self):
        target = self.selector.currentData()
        dialog = W.QFileDialog(self, "Add playlist tracks")
        dialog.setOption(W.QFileDialog.Option.DontUseNativeDialog)
        dialog.setFileMode(W.QFileDialog.FileMode.ExistingFiles)
        dialog.setNameFilter("Media (" + " ".join("*" + ext for ext in sorted(PLAYLIST_FORMATS)) + ");;All files (*)")
        dialog.resize(760, 480)
        QtCore.QTimer.singleShot(0, lambda: center(dialog))
        if dialog.exec():
            self._run(lambda: self.start_import(dialog.selectedFiles(), target))

    def add_folder(self):
        from .forms import file_picker
        target = self.selector.currentData()
        path = file_picker(self, directory=True, title="Add playlist folder")
        if path:
            self._run(lambda: self.start_import([path], target, folder=True))

    def start_import(self, paths, target, folder=False):
        if not paths:
            return
        if self.controller.engine.playlist_importer.status()["active"]:
            raise ValueError("Wait for the current import, or cancel it first.")
        if not target:
            # First use should work directly from either Add button. Cancelling
            # its picker does not create a playlist or change playback settings.
            from ..media.pad_timing import clean_tag
            name = clean_tag(Path(paths[0]).name)[:180] if folder else "Music"
            name = name or "Music"
            existing = {row["name"] for row in self.controller.library.lists()}
            base, suffix = name, 2
            while name in existing:
                name = f"{base} {suffix}"
                suffix += 1
            target = self.controller.library.save(name)
            self.changed()
            self.selector.setCurrentIndex(self.selector.findData(target))
        if not self.controller.config.values["playlists"]["primary"]:
            self.controller.perform("playlist.configure", {"settings": {"primary": target}})
        self.controller.engine.playlist_importer.submit(target, paths)
        if target == self.selector.currentData():
            self.search.clear()

    def remove(self):
        ids = [item.data(0, Qt.ItemDataRole.UserRole) for item in self.tracks.selectedItems()]
        if ids:
            self._run(lambda: (self.controller.library.remove(self.selector.currentData(), ids), self.changed()))

    def move(self, direction):
        item = self.tracks.currentItem()
        if item and not self.search.text():
            self._run(lambda: (self.controller.library.move(self.selector.currentData(), item.data(0, Qt.ItemDataRole.UserRole), direction), self.changed()))
        elif self.search.text():
            self.error.show_message("Clear the search before reordering tracks.")

    def save_order(self, *_):
        if self.editing or not self.selector.currentData():
            return
        def save():
            self.controller.library.save(self.selector.currentText(), self.selector.currentData(), self.mode.currentData(), self.memory.value())
            self.controller.playlists_changed()
        self._run(save)

    def clear_history(self):
        if self.selector.currentData():
            self.command("playlist.clear_history", {"id": self.selector.currentData()})

    def play_selected(self, item, *_):
        if self.selector.currentData() != self.controller.config.values["playlists"]["primary"]:
            self.error.show_message("Choose this playlist as Primary and apply its settings before playing a track.")
            return
        self.command("playlist.track", {"entry": item.data(0, Qt.ItemDataRole.UserRole)})

    def apply(self):
        def save():
            values = self.form.read()["playlists"]
            fields = {path.split(".")[1] for path in self.form.fields}
            self.controller.perform("playlist.configure", {"settings": {key: values[key] for key in fields}})
        self._run(save)

    def mixing(self):
        MixingDialog(self.controller, PLAYLIST_SOURCE_ID, self).exec()

    def _seek_pressed(self):
        self.seek_timer.stop()
        self.seek_target = (self.runtime.get("current") or {}).get("id")

    def _seek_released(self):
        self._commit_seek()

    def _seek_keyboard(self, action):
        if action != W.QAbstractSlider.SliderAction.SliderMove.value and not self.slider.isSliderDown():
            self._seek_pressed()
            self.seek_timer.start(0)

    def _commit_seek(self):
        target, self.seek_target = self.seek_target, None
        if target and target == (self.runtime.get("current") or {}).get("id"):
            self.command("playlist.seek", {"seconds": self.slider.sliderPosition() / 1000})

    def sync_settings(self, config):
        # Merge external faders/routes into the form without erasing unsaved
        # rotation edits. The Form baseline remains the last saved config.
        current = self.form.read()["playlists"]
        previous = self.form.values["playlists"]
        dirty = {key: current[key] for key in current if current[key] != previous[key]}
        self.form.set_values(config)
        for path, (widget, kind) in self.form.fields.items():
            key = path.split(".")[1]
            if key not in dirty:
                continue
            blocked = widget.blockSignals(True)
            if kind == "bool":
                widget.setChecked(dirty[key])
            elif kind == "combo":
                index = widget.findData(dirty[key])
                if index >= 0:
                    widget.setCurrentIndex(index)
            elif kind in {"int", "float"}:
                widget.setValue(dirty[key])
            widget.blockSignals(blocked)

    def update_state(self, state):
        if self.revision != self.controller.playlist_revision:
            self.refresh_library()
        config = self.controller.config.values
        settings = config["playlists"]
        signature = repr(settings)
        if signature != self.settings_signature:
            self.sync_settings(config)
            self.settings_signature = signature
        self.setEnabled(config["modules"]["playlists"])
        runtime = state["playlist"]
        self.runtime = runtime
        current, following = runtime["current"], runtime["next"]
        title = (f"{current['artist']} — " if current and current["artist"] else "") + (current["title"] if current else "Playlist player")
        self.now.setText(runtime["state"].capitalize() + " · " + title + (" · Rotation break" if current and current["role"] == "secondary" else ""))
        self.now.setMaximumHeight(self.now.fontMetrics().lineSpacing() * 2 + 8)
        self.now.setToolTip(self.now.text())
        self.play_pause.setText("Pause" if runtime["playing"] else "Play")
        identify(self.play_pause, "Pause playlist" if runtime["playing"] else "Play playlist", self.play_pause.accessibleDescription())
        next_text = ("Next: " + following["title"] if following else "Next: preparing" if runtime["playing"] else
                     "Press Play to start the primary playlist." if settings["primary"] else "Choose a primary playlist, then press Play.")
        if settings["rotation"]:
            next_text += f" · Music {clock(runtime['music_seconds'])} / {clock(runtime['break_after'])} before next break"
        if runtime["error"]:
            next_text += " · " + runtime["error"]
        self.next.setText(next_text)
        self.next.setMaximumHeight(self.next.fontMetrics().lineSpacing() * 3 + 8)
        self.next.setToolTip(next_text)
        duration = current["duration"] if current else 0
        position = runtime["position"]
        context = ((current or {}).get("id"), runtime["state"], duration)
        changed = context != self.render_context
        now = time.monotonic()
        if self.seek_target is None and not self.seek_timer.isActive():
            self.slider.blockSignals(True)
            self.slider.setRange(0, min(2147483647, round(duration * 1000)))
            self.slider.setSingleStep(1000)
            self.slider.setPageStep(10000)
            if changed or not self.slider.hasFocus() or now - self.last_slider_update >= 1:
                self.slider.setValue(round(position * 1000))
                self.last_slider_update = now
            self.slider.blockSignals(False)
        self.slider.setEnabled(bool(duration) and not runtime["loading"])
        text = f"{clock(position)} / {clock(duration or None)} · Remaining {clock(max(0, duration - position) if duration else None)}"
        if changed or now - self.last_time_update >= 1:
            self.time.setText(text)
            identify(self.time, "Playlist playback time: " + text, "Elapsed, duration and time remaining for the current track.")
            self.last_time_update = now
        self.render_context = context
        progress = self.controller.engine.playlist_importer.status()
        text = (f"{progress['playlist_name']} · {progress['name']} · {progress['added']} added · "
                f"{progress['skipped']} duplicates · {progress['failed']} unavailable" if progress["name"] else "")
        if progress["unsupported"]:
            text += f" · {progress['unsupported']} unsupported files skipped"
        if progress["error"]:
            text += "\n" + progress["error"]
        self.import_status.setText(text)
        self.import_status.setMaximumHeight(self.import_status.fontMetrics().lineSpacing() * 3 + 8)
        self.import_status.setToolTip("\n".join(progress["errors"]))
        self.import_status.setVisible(bool(progress["name"]))
        self.cancel_import.setVisible(progress["active"])
        self.error.setVisible(bool(self.error.text()))
        self.update_actions()
