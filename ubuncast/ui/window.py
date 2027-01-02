from __future__ import annotations

import copy
import json
from pathlib import Path
import queue
import time

from ..config import AUDIO_KINDS, has_audio
from .. import __version__
from ..qt import Qt, QtCore, QtGui, QtWidgets as W
from ..screen_capture import ScreenCaptures
from ..security import redact
from .forms import center
from .settings import SettingsDialog
from .source_dialog import SourceDialog
from .theme import apply_theme
from .widgets import Meter, MixerStrip, Preview
from .accessibility import identify, label_tabs, announce, sync_tree, Message
from .destinations import DestinationsPage
from .sample_pad import SamplePadPanel
from .mixing import MixingDialog
from .pad_transport import PadTransport
from .metadata import MetadataPage
from .playlists import PlaylistWorkspace
from .audio_cable import AudioCablePanel


def label(text, name=None):
    widget = W.QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    if name:
        widget.setObjectName(name)
    return widget


def button(text, callback, name=None, *, accessible_name=None, description=""):
    widget = W.QPushButton(text)
    identify(widget, accessible_name or text, description)
    widget.clicked.connect(callback)
    if name:
        widget.setObjectName(name)
    return widget


def panel():
    widget = W.QWidget()
    widget.setObjectName("panel")
    layout = W.QVBoxLayout(widget)
    layout.setContentsMargins(16, 16, 16, 16)
    return widget, layout


def elapsed(seconds):
    seconds = int(seconds)
    return f"{seconds//3600:02}:{seconds//60%60:02}:{seconds%60:02}"


class Window(W.QMainWindow):
    def __init__(self, controller):
        super().__init__()
        self.controller, self.engine = controller, controller.engine
        self.setWindowTitle(f"UbunCast {__version__} · Broadcast studio")
        self.setWindowIcon(QtGui.QIcon(str(Path(__file__).parents[1] / "assets" / "ubuncast.svg")))
        self.resize(1420, 900)
        self.setMinimumSize(900, 600)
        self.strips, self.output_cards, self.shortcuts = {}, {}, []
        self.last_source_signature = self.last_scene_signature = ""
        self.last_details = 0
        self.seen_errors = set()
        self.last_output_phases = {}
        self.last_destination_phases = {}
        self.closing = False
        self.captures = ScreenCaptures(self.engine, self)
        self.build()
        self.apply_appearance()
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(100)
        self.tick()

    def build(self):
        root = W.QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        layout = W.QVBoxLayout(root)
        layout.setContentsMargins(22, 18, 22, 10)
        layout.setSpacing(16)
        header = W.QHBoxLayout()
        self.workspace = W.QTabBar()
        identify(self.workspace, "Studio workspace", "Choose Studio for live production or Playlists for music and rotation breaks. Playback and broadcasts continue when switching. Alt+1 selects Studio; Alt+2 selects Playlists.")
        self.workspace.setExpanding(False)
        self.workspace.addTab("Studio")
        self.workspace.addTab("Playlists")
        header.addWidget(self.workspace)
        header.addWidget(identify(label("◉  UbunCast", "brand"), "UbunCast"))
        header.addSpacing(16)
        header.addStretch()
        self.badge = label("STANDBY", "liveBadge")
        header.addWidget(self.badge)
        header.addSpacing(8)
        self.theme_toggle = button("◐", self.toggle_theme, "quiet", accessible_name="Light mode", description="Checked means light mode is enabled. Activate to switch the studio appearance.")
        self.theme_toggle.setCheckable(True)
        header.addWidget(self.theme_toggle)
        header.addWidget(button("Studio settings", self.settings))
        layout.addLayout(header)
        self.splitter = W.QSplitter(Qt.Orientation.Horizontal)
        self.workspaces = W.QStackedWidget()
        self.workspaces.addWidget(self.splitter)
        layout.addWidget(self.workspaces, 1)
        self.build_sources()
        self.build_center()
        self.build_outputs()
        self.splitter.setSizes([250, 830, 285])
        self.playlist_page = PlaylistWorkspace(self.controller, self.command, self)
        self.workspaces.addWidget(self.playlist_page)
        self.workspace.currentChanged.connect(self.select_workspace)
        self.workspace.setCurrentIndex(1 if self.controller.config.values["studio"]["workspace"] == "playlists" else 0)
        self.workspace_shortcuts = []
        for index in range(2):
            shortcut = QtGui.QShortcut(QtGui.QKeySequence(f"Alt+{index + 1}"), self)
            shortcut.activated.connect(lambda i=index: self.workspace.setCurrentIndex(i) if self.workspace.isTabVisible(i) else None)
            self.workspace_shortcuts.append(shortcut)
        self.notice = Message("Studio notice", "Add a microphone or camera to begin. Your first scene is ready.")
        self.notice.setObjectName("muted")
        self.notice.setWordWrap(True)
        layout.addWidget(self.notice)
        self.status = label("", "muted")
        self.statusBar().addWidget(self.status, 1)
        self.remote = label("Mobile console off", "muted")
        self.remote.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse | Qt.TextInteractionFlag.TextSelectableByKeyboard)
        self.statusBar().addPermanentWidget(self.remote)

    def select_workspace(self, index):
        self.workspaces.setCurrentIndex(index)
        values = self.controller.config.snapshot()
        values["studio"]["workspace"] = "playlists" if index == 1 else "studio"
        self.controller.config.save(values)

    def build_sources(self):
        widget, layout = panel()
        widget.setMinimumWidth(210)
        layout.addWidget(label("SCENES", "eyebrow"))
        self.scenes = W.QComboBox()
        identify(self.scenes, "Active scene", "Choose which scene is sent to the program. Use the adjacent buttons to add, rename or delete scenes.")
        self.scenes.currentIndexChanged.connect(self.select_scene)
        layout.addWidget(self.scenes)
        row = W.QHBoxLayout()
        row.addWidget(button("+ Scene", self.add_scene, accessible_name="Add scene"))
        row.addWidget(button("Rename", self.rename_scene, "quiet", accessible_name="Rename active scene"))
        row.addWidget(button("−", self.delete_scene, "quiet", accessible_name="Delete active scene"))
        layout.addLayout(row)
        layout.addSpacing(22)
        self.sources_splitter = W.QSplitter(Qt.Orientation.Vertical)
        identify(self.sources_splitter, "Sources and pads split", "Resize the Sources list and the Audio Pad / Video Pad controls below it by dragging the divider.")
        layout.addWidget(self.sources_splitter, 1)
        sources_area = W.QWidget()
        layout = W.QVBoxLayout(sources_area)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(label("SOURCES", "eyebrow"))
        self.source_list = W.QTreeWidget()
        identify(self.source_list, "Sources in active scene", "Select with Up and Down. Enter edits the selected source. Space toggles a visual source's visibility. Use Move source up or down to change layer order.")
        self.source_list.setHeaderHidden(True)
        self.source_list.setColumnCount(1)
        self.source_list.setRootIsDecorated(False)
        self.source_list.setIndentation(0)
        self.source_list.itemSelectionChanged.connect(self.selected_source)
        self.source_list.itemActivated.connect(lambda *_: self.edit_source())
        self.source_list.itemChanged.connect(self.visibility_changed)
        layout.addWidget(self.source_list, 1)
        self.empty_sources = label("Build your scene.\nAdd a microphone, camera,\nscreen, media, or text.", "muted")
        self.empty_sources.setWordWrap(True)
        layout.addWidget(self.empty_sources)
        row = W.QHBoxLayout()
        row.addWidget(button("+ Add source", self.add_source, "primary", accessible_name="Add source"), 1)
        row.addWidget(button("−", self.delete_source, accessible_name="Delete selected source"))
        layout.addLayout(row)
        row = W.QHBoxLayout()
        row.addWidget(button("Edit", self.edit_source, accessible_name="Edit selected source"), 1)
        row.addWidget(button("↑", lambda: self.reorder(-1), accessible_name="Move selected source up", description="Moves this layer toward the front of the picture."))
        row.addWidget(button("↓", lambda: self.reorder(1), accessible_name="Move selected source down", description="Moves this layer toward the back of the picture."))
        layout.addLayout(row)
        layout.addWidget(label("Top sources appear in front.", "muted"))
        self.sources_splitter.addWidget(sources_area)
        self.pad_stack = W.QScrollArea()
        self.pad_stack.setWidgetResizable(True)
        self.pad_stack.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        banks = W.QWidget()
        banks_layout = W.QVBoxLayout(banks)
        banks_layout.setContentsMargins(0, 0, 0, 0)
        banks_layout.setSpacing(10)
        self.video_pad = SamplePadPanel(self.command, self.edit_pad, kind="video_pad")
        self.sample_pad = SamplePadPanel(self.command, self.edit_pad)
        banks_layout.addWidget(self.video_pad)
        banks_layout.addWidget(self.sample_pad)
        banks_layout.addStretch()
        self.pad_stack.setWidget(banks)
        self.pad_stack.hide()
        self.sources_splitter.addWidget(self.pad_stack)
        self.splitter.addWidget(widget)

    def build_center(self):
        self.center_splitter = W.QSplitter(Qt.Orientation.Vertical)
        preview_panel, layout = panel()
        self.preview_panel = preview_panel
        row = W.QHBoxLayout()
        row.addWidget(label("PROGRAM", "eyebrow"))
        row.addStretch()
        self.canvas_label = label("", "muted")
        row.addWidget(self.canvas_label)
        layout.addLayout(row)
        self.preview = Preview(self.engine)
        self.preview.moved.connect(self.move_source)
        layout.addWidget(self.preview, 1)
        self.pad_transport = PadTransport(self.command)
        layout.addWidget(self.pad_transport)
        self.center_splitter.addWidget(preview_panel)
        bottom, bottom_layout = panel()
        # These pages already scroll; let them yield height to the transport
        # instead of forcing the two splitter children to overlap at large fonts.
        bottom.setSizePolicy(W.QSizePolicy.Policy.Expanding, W.QSizePolicy.Policy.Ignored)
        bottom.setMinimumHeight(120)
        self.tabs = W.QTabWidget()
        label_tabs(self.tabs, "Studio sections")
        bottom_layout.addWidget(self.tabs)
        self.mixer_page = W.QWidget()
        self.mixer_layout = W.QVBoxLayout(self.mixer_page)
        self.mixer_layout.setContentsMargins(2, 4, 2, 4)
        self.mixer_empty = label("Audio sources appear here with live meters and faders.", "muted")
        self.mixer_layout.addWidget(self.mixer_empty)
        self.mixer_layout.addStretch()
        mixer_scroll = W.QScrollArea()
        mixer_scroll.setWidgetResizable(True)
        mixer_scroll.setWidget(self.mixer_page)
        self.tabs.addTab(mixer_scroll, "Audio mixer")
        self.build_recordings()
        from .captions import CaptionsPage
        self.captions_page = CaptionsPage(self.controller, self.edit_pad)
        self.metadata_page = MetadataPage(self.command, self.controller.config.values["metadata"])
        self.tabs.addTab(self.metadata_page, "Metadata")
        self.tabs.addTab(self.captions_page, "Captions")
        self.activity = W.QTreeWidget()
        identify(self.activity, "Studio activity", "Recent notices and errors. Select a row to read its time and full detail.")
        self.activity.setHeaderLabels(["Time", "Activity"])
        self.activity.setRootIsDecorated(False)
        self.activity.header().setSectionResizeMode(1, W.QHeaderView.ResizeMode.Stretch)
        self.tabs.addTab(self.activity, "Activity")
        self.stats_table = W.QTreeWidget()
        identify(self.stats_table, "Local usage statistics")
        self.stats_table.setHeaderLabels(["Local usage", "Count"])
        self.stats_table.setRootIsDecorated(False)
        self.stats_table.header().setSectionResizeMode(0, W.QHeaderView.ResizeMode.Stretch)
        self.tabs.addTab(self.stats_table, "Statistics")
        self.destinations = DestinationsPage(self.command, self.settings)
        self.tabs.addTab(self.destinations, "Broadcast destinations")
        label_tabs(self.tabs, "Studio sections")
        self.center_splitter.addWidget(bottom)
        self.center_splitter.setSizes([430, 310])
        self.splitter.addWidget(self.center_splitter)

    def build_recordings(self):
        widget = W.QWidget()
        self.recordings_page = widget
        layout = W.QVBoxLayout(widget)
        row = W.QHBoxLayout()
        self.recording_search = W.QLineEdit()
        identify(self.recording_search, "Search recordings", "Filters the recordings list by filename.")
        self.recording_search.setPlaceholderText("Search recordings…")
        self.recording_search.textChanged.connect(self.load_recordings)
        row.addWidget(self.recording_search, 1)
        row.addWidget(button("Radio Ready Production", self.production))
        row.addWidget(button("Open folder", self.open_recordings))
        layout.addLayout(row)
        self.recordings = W.QTreeWidget()
        identify(self.recordings, "Saved recordings", "Select with Up and Down. Enter opens a recording. Radio Ready Production creates a new finished copy of the selected recording.")
        self.recordings.setHeaderLabels(["Recording", "Type", "Size", "Saved"])
        self.recordings.setRootIsDecorated(False)
        self.recordings.setAlternatingRowColors(True)
        self.recordings.header().setSectionResizeMode(0, W.QHeaderView.ResizeMode.Stretch)
        self.recordings.itemActivated.connect(lambda item, _: QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(item.data(0, Qt.ItemDataRole.UserRole))))
        layout.addWidget(self.recordings)
        self.tabs.addTab(widget, "Recordings")

    def build_outputs(self):
        widget, outer = panel()
        widget.setMinimumWidth(240)
        widget.setMaximumWidth(345)
        outer.addWidget(label("OUTPUTS", "eyebrow"))
        content = W.QWidget()
        content.setObjectName("outputContent")
        layout = W.QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        scroll = W.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)
        definitions = [("rtmp", "RTMP streams", "Start selected RTMP"), ("icecast", "Icecast streams", "Start selected Icecast"),
                       ("record", "Local recording", "Start recording"), ("remote_record", "Mobile recording", "Record mobile broadcast"), ("replay", "Replay buffer", "Start buffer")]
        for key, title, initial in definitions:
            group = W.QWidget()
            identify(group, title + " output")
            inner = W.QVBoxLayout(group)
            inner.setContentsMargins(0, 5, 0, 5)
            inner.setSpacing(6)
            heading = W.QHBoxLayout()
            heading.addWidget(label(title), 1)
            state = label("Ready", "muted")
            state.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            heading.addWidget(state)
            inner.addLayout(heading)
            toggle = button(initial, lambda checked=False, kind=key: self.toggle_output(kind), "primary" if key == "rtmp" else None)
            inner.addWidget(toggle)
            layout.addWidget(group)
            self.output_cards[key] = group, state, toggle, initial
        self.replay_size = label("0.0 s  ·  0.0 MB", "muted")
        layout.addWidget(self.replay_size)
        self.save_replay = button("Save replay  ·  F9", lambda: self.command("replay.save"))
        layout.addWidget(self.save_replay)
        layout.addStretch()
        layout = outer
        row = W.QHBoxLayout()
        row.addWidget(label("PROGRAM LEVEL", "eyebrow"), 1)
        self.master_db = label("−∞ dBFS", "muted")
        row.addWidget(self.master_db)
        layout.addLayout(row)
        self.left_meter, self.right_meter = Meter(large=True), Meter(large=True)
        identify(self.left_meter, "Program left channel audio level", self.left_meter.accessibleDescription())
        identify(self.right_meter, "Program right channel audio level", self.right_meter.accessibleDescription())
        layout.addWidget(self.left_meter)
        layout.addWidget(self.right_meter)
        self.mixing_button = button("Mixing…", self.mixing, accessible_name="Mixing selections", description="Choose Main and recording tracks 2–6 for each input, view all six meters, and configure six-track recording.")
        layout.addWidget(self.mixing_button)
        layout.addWidget(button("Ducking…", self.ducking, accessible_name="Radio ducking settings", description="Lower Audio Pads, playlists or selected inputs when a microphone or channel is active. Choose all routes or one channel and adjust reduction in dB and smooth radio timing."))
        self.audio_cable = AudioCablePanel(self.command)
        layout.addWidget(self.audio_cable)
        self.monitor = W.QCheckBox("Headphone monitor")
        self.monitor.setToolTip("Use headphones. Plays the monitor bus through your default system output.")
        self.monitor.toggled.connect(self.toggle_monitor)
        layout.addWidget(self.monitor)
        layout.addWidget(button("Mute all audio", lambda: self.command("master.mute", {"value": True}), "quiet"))
        self.splitter.addWidget(widget)

    def command(self, action, args=None):
        try:
            self.controller.perform(action, args)
        except Exception as exc:
            self.show_notice(redact(exc, self.controller.config.values), error=True)

    def toggle_output(self, kind):
        state = self.controller.status()["outputs"][kind]["state"]
        self.command(f"{kind}.{'stop' if state in {'active', 'starting'} else 'start'}")

    def toggle_monitor(self, enabled):
        values = self.controller.config.snapshot()
        values["audio"]["monitor"] = enabled
        try:
            self.controller.apply_settings(values)
        except Exception as exc:
            self.show_notice(str(exc), True)

    def settings(self, section=None):
        dialog = SettingsDialog(self.controller, self)
        if isinstance(section, str):
            dialog.select_destination(section)
        dialog.applied.connect(self.apply_appearance)
        dialog.exec()

    def mixing(self, source_id=None):
        MixingDialog(self.controller, source_id if isinstance(source_id, str) else None, self).exec()

    def ducking(self):
        from .ducking import DuckingDialog
        DuckingDialog(self.controller, self).exec()

    def production(self):
        from .production import ProductionDialog
        item = self.recordings.currentItem()
        path = item.data(0, Qt.ItemDataRole.UserRole) if item else ""
        ProductionDialog(self.controller, path, self).exec()
        self.load_recordings()

    def apply_appearance(self):
        config = self.controller.config.values
        apply_theme(W.QApplication.instance(), config["appearance"])
        self.theme_toggle.setChecked(config["appearance"]["mode"] == "light")
        self.preview.setVisible(config["appearance"]["show_preview"])
        self.canvas_label.setText(f"{config['video']['width']} × {config['video']['height']}  ·  {config['video']['fps']} fps")
        self.monitor.blockSignals(True)
        self.monitor.setChecked(config["audio"]["monitor"])
        self.monitor.blockSignals(False)
        for shortcut in self.shortcuts:
            shortcut.setEnabled(False)
            shortcut.deleteLater()
        self.shortcuts.clear()
        for key, sequence in config["shortcuts"].items():
            if not sequence:
                continue
            shortcut = QtGui.QShortcut(QtGui.QKeySequence(sequence), self)
            if key in {"record", "rtmp", "icecast", "replay"}:
                shortcut.activated.connect(lambda kind=key: self.toggle_output(kind))
            elif key == "save_replay":
                shortcut.activated.connect(lambda: self.command("replay.save"))
            else:
                shortcut.activated.connect(lambda: self.command("master.mute", {"value": True}))
            self.shortcuts.append(shortcut)
        for section, pads in (("sample_pad_shortcuts", self.sample_pad), ("video_pad_shortcuts", self.video_pad)):
            for key, sequence in config[section].items():
                if not sequence:
                    continue
                shortcut = QtGui.QShortcut(QtGui.QKeySequence(sequence), self)
                shortcut.setAutoRepeat(False)
                if key == "stop_all":
                    shortcut.activated.connect(pads.stop_all)
                else:
                    shortcut.activated.connect(lambda number=int(key), panel=pads: panel.trigger(number))
                self.shortcuts.append(shortcut)
            pads.set_shortcuts(config[section])
        self.save_replay.setText("Save replay" + ("  ·  " + config["shortcuts"]["save_replay"] if config["shortcuts"]["save_replay"] else ""))
        self.tabs.setTabVisible(self.tabs.indexOf(self.stats_table), config["modules"]["stats"])
        if not config["modules"]["playlists"] and self.workspace.currentIndex() == 1:
            self.workspace.setCurrentIndex(0)
        self.workspace.setTabVisible(1, config["modules"]["playlists"])
        self.fit_preview()

    def fit_preview(self):
        # Leave space for readable controls at 900×600 and larger font sizes.
        self.preview.setMinimumHeight(60 if not self.pad_transport.isHidden() else 150)
        layout = self.preview_panel.layout()
        layout.invalidate()
        layout.activate()
        minimum = layout.minimumSize().height()
        self.preview_panel.setMinimumHeight(minimum)
        sizes = self.center_splitter.sizes()
        if len(sizes) == 2 and sizes[0] < minimum:
            self.center_splitter.setSizes([minimum, max(120, sum(sizes) - minimum)])

    def toggle_theme(self):
        values = self.controller.config.snapshot()
        values["appearance"]["mode"] = "light" if values["appearance"]["mode"] == "dark" else "dark"
        try:
            self.controller.apply_settings(values)
            self.apply_appearance()
        except Exception as exc:
            self.show_notice(str(exc), True)

    def ask_name(self, title, text=""):
        dialog = W.QInputDialog(self)
        dialog.setWindowTitle(title)
        dialog.setLabelText("Scene name")
        dialog.setTextValue(text)
        QtCore.QTimer.singleShot(0, lambda: center(dialog))
        return dialog.textValue().strip() if dialog.exec() else None

    def add_scene(self):
        name = self.ask_name("Add scene")
        if name:
            try:
                identifier = self.controller.store.add_scene(name)
                self.command("scene.select", {"id": identifier})
            except Exception as exc:
                self.show_notice(str(exc), True)

    def rename_scene(self):
        name = self.ask_name("Rename scene", self.scenes.currentText())
        if name:
            self.controller.store.rename_scene(self.controller.scene_id, name)

    def delete_scene(self):
        try:
            scenes = self.controller.store.scenes()
            if len(scenes) <= 1:
                raise ValueError("Keep at least one scene.")
            if self.controller.store.sources(self.controller.scene_id):
                result = W.QMessageBox.question(self, "Remove scene", "Remove this scene and its sources?")
                if result != W.QMessageBox.StandardButton.Yes:
                    return
            self.controller.store.delete_scene(self.controller.scene_id)
            self.command("scene.select", {"id": self.controller.store.scenes()[0]["id"]})
        except Exception as exc:
            self.show_notice(str(exc), True)

    def select_scene(self):
        identifier = self.scenes.currentData()
        if identifier and identifier != self.controller.scene_id:
            self.command("scene.select", {"id": identifier})

    def current_source_id(self):
        item = self.source_list.currentItem()
        return item.data(0, Qt.ItemDataRole.UserRole) if item else None

    def selected_source(self):
        self.sample_pad.select_source(self.current_source_id())
        self.video_pad.select_source(self.current_source_id())
        self.pad_transport.select_source(self.current_source_id())
        for pads in (self.video_pad, self.sample_pad):
            if self.current_source_id() in pads.sources:
                self.pad_stack.ensureWidgetVisible(pads)
        self.preview.selected = self.current_source_id()
        self.preview.describe()
        self.preview.update()

    def add_source(self):
        dialog = SourceDialog(self.controller.scene_id, self.controller.config.values["video"], parent=self,
                              audio_sources=self.controller.mix_sources(), playlist_status=lambda: self.controller.engine.playlist.status(),
                              whisper=self.controller.config.values["whisper"])
        if dialog.exec():
            try:
                if dialog.result_source["kind"] in {"video_pad", "captions", "now_playing"}:
                    sources = self.controller.store.sources(self.controller.scene_id)
                    dialog.result_source["sort_order"] = min((source["sort_order"] for source in sources), default=0) - 1
                self.controller.store.save_source(dialog.result_source)
                self.controller.refresh_sources()
                self.show_notice("Source added. Double-click it to adjust capture, layout, routing or processing.")
            except Exception as exc:
                self.show_notice(str(exc), True)

    def edit_source(self):
        identifier = self.current_source_id()
        if not identifier:
            return
        dialog = SourceDialog(self.controller.scene_id, self.controller.config.values["video"], self.controller.store.source(identifier), self,
                              audio_sources=self.controller.mix_sources(), playlist_status=lambda: self.controller.engine.playlist.status(),
                              whisper=self.controller.config.values["whisper"])
        if dialog.exec():
            try:
                self.controller.store.save_source(dialog.result_source)
                self.controller.refresh_sources()
            except Exception as exc:
                self.show_notice(str(exc), True)

    def edit_pad(self, identifier):
        if identifier:
            for index in range(self.source_list.topLevelItemCount()):
                item = self.source_list.topLevelItem(index)
                if item.data(0, Qt.ItemDataRole.UserRole) == identifier:
                    self.source_list.setCurrentItem(item)
                    self.edit_source()
                    return

    def delete_source(self):
        identifier = self.current_source_id()
        if identifier:
            self.controller.store.delete_source(identifier)
            self.controller.refresh_sources()

    def reorder(self, direction):
        sources = self.controller.store.sources(self.controller.scene_id)
        index = next((i for i, s in enumerate(sources) if s["id"] == self.current_source_id()), -1)
        if index < 0 or not 0 <= index + direction < len(sources):
            return
        sources[index], sources[index + direction] = sources[index + direction], sources[index]
        for index, source in enumerate(sources):
            source["sort_order"] = index
            self.controller.store.save_source(source)
        self.controller.refresh_sources()

    def visibility_changed(self, item, column):
        self.command("source.visible", {"id": item.data(0, Qt.ItemDataRole.UserRole), "value": item.checkState(0) == Qt.CheckState.Checked})

    def move_source(self, identifier, x, y):
        try:
            source = self.controller.store.source(identifier)
            source["settings"].update(x=max(-7680, min(7680, x)), y=max(-7680, min(7680, y)))
            self.controller.store.save_source(source)
            self.engine.update_mix(source)
            for visible in self.preview.sources:
                if visible["id"] == identifier:
                    visible["settings"].update(x=source["settings"]["x"], y=source["settings"]["y"])
            self.preview.describe()
            self.preview.update()
        except Exception as exc:
            self.show_notice(str(exc), True)

    def update_sources(self, definitions):
        audio_sources = [s for s in self.controller.mix_sources() if has_audio(s)]
        signature = json.dumps([definitions, audio_sources], sort_keys=True)
        if signature == self.last_source_signature:
            return
        self.last_source_signature = signature
        selected = self.current_source_id()
        self.source_list.blockSignals(True)
        pad_labels = {"sample_pad": "Audio Pad", "video_pad": "Video Pad"}
        rows = [(s["id"], [s["name"] + "\n" + pad_labels.get(s["kind"], s["kind"].replace("_", " "))]) for s in definitions]
        items = sync_tree(self.source_list, rows)
        for source in definitions:
            item = items[source["id"]]
            if source["kind"] not in AUDIO_KINDS:
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(0, Qt.CheckState.Checked if source["visible"] else Qt.CheckState.Unchecked)
            else:
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)
        self.source_list.blockSignals(False)
        self.empty_sources.setVisible(not definitions)
        was_hidden = self.pad_stack.isHidden()
        self.sample_pad.update_sources(definitions)
        self.video_pad.update_sources(definitions)
        self.pad_transport.update_sources(definitions)
        self.fit_preview()
        self.pad_stack.setVisible(bool(self.sample_pad.sources or self.video_pad.sources))
        if was_hidden and not self.pad_stack.isHidden():
            sizes = self.splitter.sizes()
            if self.width() >= 1100 and sizes[0] < 400:
                self.splitter.setSizes([400, max(300, self.width() - 400 - sizes[2] - 70), sizes[2]])
            self.sources_splitter.setSizes([220, 440])
        self.preview.sources = definitions
        self.preview.selected = self.current_source_id()
        self.preview.describe()
        ids = {s["id"] for s in audio_sources}
        for identifier in set(self.strips) - ids:
            self.strips.pop(identifier).deleteLater()
        for source in audio_sources:
            if source["id"] not in self.strips:
                strip = MixerStrip(source)
                strip.mute_changed.connect(lambda identifier, muted: self.command("source.mute", {"id": identifier, "value": muted}))
                strip.gain_changed.connect(lambda identifier, gain: self.command("source.gain", {"id": identifier, "value": gain}))
                strip.mixing_requested.connect(self.mixing)
                self.strips[source["id"]] = strip
                self.mixer_layout.insertWidget(self.mixer_layout.count() - 1, strip)
            self.strips[source["id"]].update_source(source)
        self.mixer_empty.setVisible(not audio_sources)

    def open_recordings(self):
        path = Path(self.controller.config.values["recording"]["directory"])
        path.mkdir(parents=True, exist_ok=True)
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(path)))

    def load_recordings(self):
        records = self.controller.store.recordings(self.recording_search.text())
        items = sync_tree(self.recordings, [(record["path"], [Path(record["path"]).name, record["kind"], f"{record['bytes']/1024/1024:.1f} MB", record["started_at"][:19].replace("T", " ") + " UTC"]) for record in records])
        for record in records:
            item = items[record["path"]]
            item.setToolTip(0, record["path"])

    def show_notice(self, text, error=False):
        self.notice.show_message(text, error=error)
        if self.notice.property("error") != error:
            self.notice.setProperty("error", error)
            self.notice.style().unpolish(self.notice)
            self.notice.style().polish(self.notice)

    def tick(self):
        if self.closing:
            return
        try:
            self.controller.tick()
            self.captures.sync()
            state = self.controller.status()
            self.audio_cable.update_state(state["audio_cable"])
            cable_phase = state["audio_cable"]["state"]
            if cable_phase != getattr(self, "last_cable_phase", "off") and cable_phase == "failed":
                detail = redact(state["audio_cable"]["error"], self.controller.config.values)
                self.controller.store.event("audio_cable_error", detail)
                self.show_notice("Audio cable: " + detail, error=True)
            self.last_cable_phase = cable_phase
            self.destinations.update_state(state)
            for destination in state["destinations"]:
                key, phase = destination["id"], destination["state"]
                if key in self.last_destination_phases and self.last_destination_phases[key] != phase:
                    self.show_notice(destination["name"] + ": " + phase + "." + (" " + destination["error"] if phase == "failed" else ""), error=phase == "failed")
                self.last_destination_phases[key] = phase
            scene_signature = json.dumps(state["scenes"])
            if self.last_scene_signature != scene_signature or self.scenes.currentData() != state["scene_id"]:
                self.last_scene_signature = scene_signature
                self.scenes.blockSignals(True)
                self.scenes.clear()
                for scene in state["scenes"]:
                    self.scenes.addItem(scene["name"], scene["id"])
                self.scenes.setCurrentIndex(self.scenes.findData(state["scene_id"]))
                self.scenes.blockSignals(False)
            with self.engine.lock:
                definitions = copy.deepcopy(self.engine.sources)
            self.update_sources(definitions)
            self.sample_pad.update_runtime(state["sample_pads"])
            self.video_pad.update_runtime(state["sample_pads"])
            self.pad_transport.update_runtime(state["sample_pads"])
            self.metadata_page.update_state(self.controller.config.values, state)
            self.captions_page.update_state(state)
            self.playlist_page.update_state(state)
            self.preview.update()
            live = []
            for key, (group, status, toggle, initial) in self.output_cards.items():
                group.setVisible(state["modules"][key])
                output = state["outputs"][key]
                phase = output["state"]
                active = phase in {"active", "starting"}
                title = group.accessibleName().removesuffix(" output")
                status.setText(elapsed(output["elapsed"]) if phase == "active" else {"starting": "Connecting…", "stopping": "Finalizing…", "failed": "Failed", "stopped": "Ready"}.get(phase, phase))
                if key == "remote_record" and phase == "stopped":
                    status.setText("Armed" if output.get("armed") else "Mobile ready" if output.get("ready") else "Waiting for mobile")
                if key == "record" and output.get("audio_tracks", 1) == 6 and phase == "active":
                    status.setText("6 tracks · " + elapsed(output["elapsed"]))
                if key in {"rtmp", "icecast"} and phase == "active":
                    status.setText(f"{output['active_count']} active · " + elapsed(output["elapsed"]))
                identify(status, f"{title} status: {phase}", output["error"] or "Current state of this output.")
                status.setToolTip(output["error"])
                toggle.setText("Stop" if active else "Finishing…" if phase == "stopping" else initial)
                identify(toggle, f"Stop {title.lower()}" if active else f"Finishing {title.lower()}" if phase == "stopping" else initial)
                toggle.setEnabled(phase != "stopping")
                toggle.setProperty("active", active)
                if key in self.last_output_phases and self.last_output_phases[key] != phase:
                    self.show_notice(f"{title}: {phase}." + (" " + output["error"] if phase == "failed" else ""), error=phase == "failed")
                self.last_output_phases[key] = phase
                if key in {"rtmp", "icecast"} and phase == "active":
                    live.append(key)
            self.badge.setText("ON AIR" if live else "RECORDING" if any(state["outputs"][key]["state"] == "active" for key in ("record", "remote_record")) else "STANDBY")
            identify(self.badge, "Broadcast status: " + self.badge.text().capitalize())
            self.save_replay.setEnabled(state["modules"]["replay"] and state["replay"]["segments"] > 0 and not state["exporting"] and state["outputs"]["replay"]["state"] in {"active", "starting"})
            self.replay_size.setText("Saving replay…" if state["exporting"] else f"{state['replay']['seconds']:.1f} s  ·  {state['replay']['megabytes']:.1f} MB")
            self.master_db.setText("−∞ dBFS" if state["master"]["peak"] <= -89 else f"{state['master']['peak']:.1f} dBFS")
            self.left_meter.set_level(state["master"]["left"], state["master"]["rms"])
            self.right_meter.set_level(state["master"]["right"], state["master"]["rms"])
            for source in state["sources"]:
                if source["id"] in self.strips:
                    strip = self.strips[source["id"]]
                    strip.update_source(source)
                    strip.meter.set_level(-90 if source["muted"] else source["levels"]["peak"], -90 if source["muted"] else source["levels"]["rms"])
            self.status.setText(f"48 kHz stereo  ·  Late frames {state['late_frames']}  ·  Audio gaps {state['underruns']}")
            urls = self.controller.console.urls() if self.controller.console else []
            self.remote.setText("Mobile: " + (urls[-1] if urls else "off"))
            self.remote.setToolTip("\n".join(urls))
            while not self.controller.notices.empty():
                kind, message = self.controller.notices.get_nowait()
                self.show_notice(message, kind == "error")
            if time.monotonic() - self.last_details > 2:
                self.last_details = time.monotonic()
                self.load_details()
        except Exception as exc:
            self.show_notice(redact(exc, self.controller.config.values), True)

    def load_details(self):
        events = self.controller.store.events()
        items = sync_tree(self.activity, [(event["id"], [event["at"][11:19] + " UTC", event["detail"]]) for event in events])
        for event in events:
            item = items[event["id"]]
            item.setToolTip(1, event["detail"])
        if self.tabs.currentWidget() is self.recordings_page:
            self.load_recordings()
        if self.tabs.currentWidget() is self.stats_table:
            pad_metrics = {"sample_pad_trigger": "Audio Pad actions", "video_pad_trigger": "Video Pad actions",
                           "sample_pad_seek": "Audio Pad seeks", "video_pad_seek": "Video Pad seeks",
                           "sample_pad_loop": "Audio Pad loop changes", "video_pad_loop": "Video Pad loop changes"}
            sync_tree(self.stats_table, [(stat["metric"], [pad_metrics.get(stat["metric"], stat["metric"].replace("_", " ").capitalize()), str(stat["total"])]) for stat in self.controller.store.stats()])
        for identifier, state in self.engine.source_status().items():
            warning = state.get("warning", "")
            if warning and (identifier, warning) not in self.seen_errors:
                if len(self.seen_errors) >= 256:
                    self.seen_errors.pop()
                self.seen_errors.add((identifier, warning))
                self.controller.store.event("audio_processing", warning)
                self.show_notice(warning)
            if state["error"]:
                error = redact(state["error"], self.controller.config.values)
                if (identifier, error) not in self.seen_errors:
                    if len(self.seen_errors) >= 256:
                        self.seen_errors.pop()
                    self.seen_errors.add((identifier, error))
                    self.controller.store.event("source_error", error)
                    self.show_notice("A source needs attention. See Activity or edit its capture settings.", True)
            items = self.source_list.findItems("*", Qt.MatchFlag.MatchWildcard)
            for item in items:
                if item.data(0, Qt.ItemDataRole.UserRole) == identifier:
                    item.setToolTip(0, "\n".join(value for value in (state["state"], state.get("processing"), warning, redact(state["error"], self.controller.config.values)) if value))
        if self.engine.monitor_error:
            self.show_notice("System audio output: " + self.engine.monitor_error, True)

    def closeEvent(self, event):
        if self.engine.is_busy():
            result = W.QMessageBox.question(self, "Close studio", "Stop all outputs, finish recording, and close the studio?")
            if result != W.QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        self.closing = True
        self.timer.stop()
        self.captures.stop()
        self.hide()
        # Application cleanup runs once in app.main's finally block.
        event.accept()
