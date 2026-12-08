"""Native pad selection, seeking and timing below the program preview."""

import math
from pathlib import Path
import time

from ..config import PAD_KINDS
from ..qt import Qt, QtCore, QtWidgets as W
from .accessibility import identify


def clock(seconds):
    if seconds is None:
        return "—"
    ticks = max(0, round(seconds * 10))
    whole, tenth = divmod(ticks, 10)
    text = f"{whole // 3600}:{whole // 60 % 60:02}:{whole % 60:02}" if whole >= 3600 else f"{whole // 60}:{whole % 60:02}"
    return text + f".{tenth}"


class SeekSlider(W.QSlider):
    """Click anywhere to seek, or drag; keep native slider keyboard semantics."""

    def __init__(self, parent=None):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.setTracking(False)

    def _at(self, x):
        option = W.QStyleOptionSlider()
        self.initStyleOption(option)
        style = self.style()
        groove = style.subControlRect(W.QStyle.ComplexControl.CC_Slider, option, W.QStyle.SubControl.SC_SliderGroove, self)
        handle = style.subControlRect(W.QStyle.ComplexControl.CC_Slider, option, W.QStyle.SubControl.SC_SliderHandle, self)
        return W.QStyle.sliderValueFromPosition(self.minimum(), self.maximum(),
                                               round(x - groove.x() - handle.width() / 2),
                                               max(1, groove.width() - handle.width()), option.upsideDown)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            self.setSliderDown(True)
            self.setSliderPosition(self._at(event.position().x()))
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.isSliderDown():
            self.setSliderPosition(self._at(event.position().x()))
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.isSliderDown():
            self.setSliderPosition(self._at(event.position().x()))
            self.setSliderDown(False)
            event.accept()
        else:
            super().mouseReleaseEvent(event)


class PadTransport(W.QWidget):
    def __init__(self, command, parent=None):
        super().__init__(parent)
        self.command = command
        self.entries, self.runtime = {}, {}
        self.signature, self.last_action = None, 0.0
        self.drag_target, self.drag_duration = None, None
        self.scale = 1000
        self.rendered_context = None
        self.last_readout = self.last_slider = 0.0
        identify(self, "Audio and Video Pad playback", "Choose a pad sound or clip, then play, pause, or seek. These controls affect the live broadcast and recording as well as local playback.")
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(6)
        self.selector = W.QComboBox()
        self.selector.setSizeAdjustPolicy(W.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.selector.setMinimumContentsLength(8)
        identify(self.selector, "Pad sound or clip to control", "Select one assigned slot from any Audio Pad or Video Pad bank in the current scene. Choosing a slot does not start it. A newly triggered pad selects itself here.")
        self.selector.setToolTip(self.selector.accessibleDescription())
        self.selector.currentIndexChanged.connect(self._selected)
        layout.addWidget(self.selector)
        controls = W.QHBoxLayout()
        self.play_pause = W.QPushButton("Play")
        self.play_pause.setMinimumWidth(78)
        self.play_pause.setAutoRepeat(False)
        self.play_pause.clicked.connect(self.toggle)
        controls.addWidget(self.play_pause)
        self.loop = W.QCheckBox("Loop")
        identify(self.loop, "Loop selected pad", "Repeat this sound or video until stopped. Turning Loop off lets the current pass finish. Pause and seeking remain available.")
        self.loop.setToolTip(self.loop.accessibleDescription())
        self.loop.toggled.connect(self.toggle_loop)
        controls.addWidget(self.loop)
        self.slider = SeekSlider()
        self.slider.setMinimumWidth(60)
        self.slider.sliderPressed.connect(self._pressed)
        self.slider.sliderMoved.connect(lambda *_: self.render())
        self.slider.sliderReleased.connect(self._released)
        self.slider.actionTriggered.connect(self._keyboard)
        controls.addWidget(self.slider, 1)
        layout.addLayout(controls)
        self.readout = W.QLabel("")
        self.readout.setTextFormat(Qt.TextFormat.PlainText)
        self.readout.setObjectName("muted")
        self.readout.setWordWrap(True)
        self.readout.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.readout.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByKeyboard | Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.readout)
        self.keyboard_timer = QtCore.QTimer(self)
        self.keyboard_timer.setSingleShot(True)
        self.keyboard_timer.timeout.connect(self._commit_keyboard)
        self.hide()
        self.render()

    def update_sources(self, sources):
        selected = self.selector.currentData()
        entries = {}
        banks = [source for source in sources if source["kind"] in PAD_KINDS]
        for source in banks:
            for number, pad in source["settings"]["pads"].items():
                if not pad["path"]:
                    continue
                name = pad["label"] or Path(pad["path"]).stem
                kind = "Video" if source["kind"] == "video_pad" else "Audio"
                entries[f"{source['id']}/{number}"] = {"id": source["id"], "number": int(number), "path": pad["path"], "loop": pad.get("loop", False),
                                                       "label": f"{kind} · {source['name']} · {number}: {name}"}
        signature = [(key, value["label"], value["path"]) for key, value in entries.items()]
        self.entries = entries
        if signature != self.signature:
            self.signature = signature
            self._cancel_edit()
            self.selector.blockSignals(True)
            self.selector.clear()
            for key, entry in entries.items():
                self.selector.addItem(entry["label"], key)
            self.selector.setCurrentIndex(max(0, self.selector.findData(selected)))
            self.selector.blockSignals(False)
        self.setVisible(bool(banks))
        self.render()

    def update_runtime(self, runtime):
        self.runtime = runtime
        touched, key = max(((slot.get("touched", 0), f"{identifier}/{slot['number']}")
                            for identifier, slots in runtime.items() for slot in slots), default=(0, ""))
        if touched > self.last_action:
            self.last_action = touched
            if self.drag_target is None and not self.keyboard_timer.isActive() and key in self.entries:
                self.selector.setCurrentIndex(self.selector.findData(key))
        self.render()

    def select_source(self, identifier):
        entry = self.entries.get(self.selector.currentData())
        if entry and entry["id"] == identifier:
            return
        candidates = [key for key, entry in self.entries.items() if entry["id"] == identifier]
        if candidates:
            key = max(candidates, key=lambda key: self.status(key).get("touched", 0))
            self.selector.setCurrentIndex(self.selector.findData(key))

    def status(self, key=None):
        entry = self.entries.get(key or self.selector.currentData())
        return next((slot for slot in self.runtime.get(entry["id"], []) if slot["number"] == entry["number"]), {}) if entry else {}

    def _cancel_edit(self):
        self.drag_target, self.drag_duration = None, None
        self.keyboard_timer.stop()
        blocked = self.slider.blockSignals(True)
        self.slider.setSliderDown(False)
        self.slider.blockSignals(blocked)

    def _selected(self, *_):
        self._cancel_edit()
        self.render()

    def render(self):
        entry = self.entries.get(self.selector.currentData())
        status = self.status()
        duration = status.get("duration")
        phase = status.get("state", "preparing")
        action = "Pause" if phase in {"starting", "playing"} else "Resume" if phase == "paused" else "Play"
        self.play_pause.setText(action)
        self.play_pause.setEnabled(bool(entry and status))
        name = entry["label"] if entry else "No assigned pad"
        self.loop.blockSignals(True)
        self.loop.setChecked(bool(entry and entry["loop"]))
        self.loop.setEnabled(bool(entry))
        self.loop.blockSignals(False)
        identify(self.loop, "Loop " + name, self.loop.accessibleDescription())
        identify(self.play_pause, f"{action} {name}", "Play or pause the selected pad without changing other Audio Pad sounds. Video Pad keeps one clip per bank.")
        seekable = bool(status.get("seekable") and duration is not None and duration > 0)
        editing = self.drag_target is not None or self.keyboard_timer.isActive()
        context = (self.selector.currentData(), phase, duration, status.get("touched", 0))
        changed = context != self.rendered_context
        now = time.monotonic()
        if not editing:
            # Millisecond precision normally; retain Qt's integer limits for very long files.
            self.scale = 1000 if duration is None or duration < 2_147_000 else 1
            self.slider.blockSignals(True)
            self.slider.setRange(0, min(2_147_483_647, round((duration or 0) * self.scale)))
            self.slider.setSingleStep(self.scale)
            self.slider.setPageStep(self.scale * 10)
            if changed or not self.slider.hasFocus() or now - self.last_slider >= 1:
                self.slider.setValue(min(self.slider.maximum(), round(status.get("position", 0) * self.scale)))
                self.last_slider = now
            self.slider.blockSignals(False)
        self.slider.setEnabled(seekable)
        position = self.slider.sliderPosition() / self.scale if editing else status.get("position", 0)
        remaining = max(0, duration - position) if duration is not None else None
        detail = "Click or drag to seek; release applies the position. Left / Right seek one second, Page Up / Down ten seconds, and Home / End the beginning / end. Paused clips stay paused. Seeking changes the live output."
        detail += " Native slider values are in " + ("milliseconds." if self.scale == 1000 else "seconds.")
        identify(self.slider, "Seek " + name, detail)
        self.slider.setToolTip(detail + (" Duration is loading or unavailable." if not seekable else f" Position {position:.2f} of {duration:.2f} seconds."))
        text = f"{clock(position)} / {clock(duration)}  ·  Remaining {clock(remaining)}"
        if self.readout.text() != text and (editing or changed or now - self.last_readout >= 1):
            self.readout.setText(text)
            identify(self.readout, f"Playback time: {clock(position)} elapsed, {clock(duration)} duration, {clock(remaining)} remaining.", "Timing for the selected pad. Read-only; use the seek slider to change position.")
            self.last_readout = now
        self.rendered_context = context
        self.selector.setEnabled(bool(self.entries))
        self.selector.setToolTip(name + ". " + self.selector.accessibleDescription())

    def toggle(self):
        entry = self.entries.get(self.selector.currentData())
        if entry:
            self.command("sample.trigger", {"id": entry["id"], "number": entry["number"]})

    def toggle_loop(self, enabled):
        entry = self.entries.get(self.selector.currentData())
        if entry:
            self.command("sample.loop", {"id": entry["id"], "number": entry["number"], "value": enabled})

    def _pressed(self):
        self.keyboard_timer.stop()
        self.drag_target = self.selector.currentData()
        self.drag_duration = self.status().get("duration")

    def _released(self):
        key, duration = self.drag_target, self.drag_duration
        position = self.slider.sliderPosition() / self.scale
        self.drag_target, self.drag_duration = None, None
        if key is not None and key == self.selector.currentData() and duration is not None:
            self._seek(key, min(position, duration))

    def _keyboard(self, action):
        # A mouse release also emits SliderMove after sliderReleased. Only
        # keyboard / wheel step actions belong to the deferred keyboard path.
        actions = W.QAbstractSlider.SliderAction
        steps = {value.value for value in (actions.SliderSingleStepAdd, actions.SliderSingleStepSub,
                                           actions.SliderPageStepAdd, actions.SliderPageStepSub,
                                           actions.SliderToMinimum, actions.SliderToMaximum)}
        if action in steps and not self.slider.isSliderDown():
            self.keyboard_timer.start(0)

    def _commit_keyboard(self):
        if self.status().get("seekable"):
            self._seek(self.selector.currentData(), self.slider.value() / self.scale)

    def _seek(self, key, seconds):
        entry = self.entries.get(key)
        if entry and math.isfinite(seconds):
            self.command("sample.seek", {"id": entry["id"], "number": entry["number"], "seconds": seconds})
