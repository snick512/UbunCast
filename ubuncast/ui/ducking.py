"""Editable sidechain rules shared by Studio settings and the live mixer."""

import copy
import uuid

from ..config import DUCKING_RULE_DEFAULTS, PLAYLIST_SOURCE_ID, has_audio
from ..qt import Qt, QtCore, QtWidgets as W
from .accessibility import Message, identify
from .forms import CenteredDialog, Form


SCOPES = [("All routes / recording channels", "all"),
          ("Main · RTMP / recording 1 / replay / audio cable", "program"),
          ("Radio · both Icecast outputs", "radio"),
          ("Headphone monitor", "monitor"), ("Pad / playlist local playback", "local"),
          *((f"Recording track {n} only", f"track:{n}") for n in range(2, 7))]


class DuckingPanel(W.QWidget):
    def __init__(self, controller, parent=None):
        super().__init__(parent)
        self.controller = controller
        settings = controller.config.snapshot()["ducking"]
        self.rules = copy.deepcopy(settings["rules"])
        self.selected_rule, self.rule_form = -1, None
        sources = [source for source in controller.mix_sources() if has_audio(source)]
        self.inputs = [(source["name"], "source:" + source["id"]) for source in sources]
        if not any(value == "source:" + PLAYLIST_SOURCE_ID for _, value in self.inputs):
            self.inputs.append(("Playlist player (when active)", "source:" + PLAYLIST_SOURCE_ID))
        self.triggers = [("Any microphone · independent of channel routing", "microphones"), *self.inputs,
                         ("Main channel · excluding target inputs", "track:1"),
                         *((f"Recording track {n} · excluding target inputs", f"track:{n}") for n in range(2, 7))]
        self.targets = [("All Audio Pads", "audio_pads"), ("All Video Pad soundtracks", "video_pads"),
                        ("Playlist player", "playlist"), ("All other audio inputs", "others"), *self.inputs]
        layout = W.QVBoxLayout(self)
        text = W.QLabel("Make room for speech by lowering music, pads or another input. Choose the trigger, the input to lower, and all routes or one output / recording channel. Microphone triggers work even when the microphone is assigned to a different channel.")
        text.setWordWrap(True)
        layout.addWidget(text)
        self.enabled = W.QCheckBox("Enable automatic ducking")
        self.enabled.setChecked(settings["enabled"])
        identify(self.enabled, "Enable automatic ducking", "Apply saved ducking rules on the live mixer. Turning this off restores volumes smoothly. Apply to save.")
        layout.addWidget(self.enabled)
        body = W.QHBoxLayout()
        left = W.QVBoxLayout()
        self.list = W.QListWidget()
        self.list.setMinimumWidth(170)
        self.list.setMaximumWidth(270)
        self.list.setWordWrap(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        identify(self.list, "Ducking rules", "Select a rule to edit its trigger, target, level and timing. Rules combine using the deepest reduction, without adding reductions together.")
        left.addWidget(self.list)
        row = W.QHBoxLayout()
        self.add_button = W.QPushButton("Add rule")
        identify(self.add_button, "Add ducking rule", "Add a microphone-to-Audio-Pad rule, then customize it. Up to 32 rules.")
        self.add_button.clicked.connect(self.add_rule)
        row.addWidget(self.add_button)
        self.remove_button = W.QPushButton("Remove")
        identify(self.remove_button, "Remove ducking rule", "Remove the selected rule. Apply to save; any active reduction fades out.")
        self.remove_button.clicked.connect(self.remove_rule)
        row.addWidget(self.remove_button)
        left.addLayout(row)
        body.addLayout(left)
        self.scroll = W.QScrollArea()
        self.scroll.setWidgetResizable(True)
        body.addWidget(self.scroll, 1)
        layout.addLayout(body, 1)
        self.live = W.QLabel()
        self.live.setTextFormat(Qt.TextFormat.PlainText)
        self.live.setWordWrap(True)
        identify(self.live, "Live ducking gain reduction", "Shows the applied settings, trigger level and gain reduction for the selected saved rule.")
        layout.addWidget(self.live)
        hint = W.QLabel("Radio starting point: −18 dB reduction, 15 ms attack, 300 ms hold and 700 ms recovery. Adjust the threshold above room noise and below normal speech. A muted trigger never starts ducking. Apply works while broadcasting; fader positions stay as set.")
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        layout.addWidget(hint)
        for rule in self.rules:
            self.list.addItem(self.title(rule))
        self.list.currentRowChanged.connect(self.select_rule)
        if self.rules:
            self.list.setCurrentRow(0)
        else:
            self.select_rule(-1)
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.poll()

    def showEvent(self, event):
        super().showEvent(event)
        self.timer.start(200)

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def title(self, rule):
        trigger = dict((value, label) for label, value in self.triggers).get(rule["trigger"], "Unavailable input")
        target = dict((value, label) for label, value in self.targets).get(rule["target"], "Unavailable input")
        scope = {"all": "All routes", "program": "Main", "radio": "Radio", "monitor": "Headphones", "local": "Local playback"}.get(
            rule["scope"], rule["scope"].replace("track:", "Track "))
        return ("" if rule["enabled"] else "[Off] ") + f"{trigger.split(' · ')[0]}\n→ {target}\n{scope} · {rule['reduction_db']:g} dB"

    def store_current(self):
        if self.rule_form is not None and 0 <= self.selected_rule < len(self.rules):
            rule = self.rule_form.read()
            self.rules[self.selected_rule] = rule
            self.list.item(self.selected_rule).setText(self.title(rule))

    @staticmethod
    def choices(options, saved):
        if not any(value == saved for _, value in options):
            return [*options, ("Unavailable input · " + saved, saved)]
        return options

    def select_rule(self, index):
        self.store_current()
        self.selected_rule = index
        previous = self.scroll.takeWidget()
        if previous:
            previous.deleteLater()
        self.rule_form = None
        self.add_button.setEnabled(len(self.rules) < 32)
        self.remove_button.setEnabled(index >= 0)
        container = W.QWidget()
        outer = W.QVBoxLayout(container)
        if index >= 0:
            rule = self.rules[index]
            f = self.rule_form = Form(rule)
            form = W.QFormLayout()
            form.setFieldGrowthPolicy(W.QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
            form.setRowWrapPolicy(W.QFormLayout.RowWrapPolicy.WrapLongRows)
            outer.addLayout(form)
            f.add(form, "enabled", "Use this rule", "bool")
            f.add(form, "trigger", "Trigger input / channel", "combo", choices=self.choices(self.triggers, rule["trigger"]),
                  hint="Listens after the source's processing, fader and mute, before ducking. Any microphone ignores its channel assignments. A channel trigger sums its assigned inputs, excluding inputs this rule lowers.")
            f.add(form, "target", "Input to lower", "combo", choices=self.choices(self.targets, rule["target"]),
                  hint="Lower every Audio Pad or Video Pad bank, the Playlist player, a specific input, or all other inputs. For a channel trigger, all other inputs means inputs outside that channel. Trigger inputs never lower themselves. Missing or inactive inputs are silent until available in the current scene.")
            f.add(form, "scope", "Lower on", "combo", choices=SCOPES,
                  hint="All routes lowers the chosen input everywhere it is assigned. A specific route affects only that mix. Main includes recording track 1, RTMP, replay and the audio cable. Local pad playback and headphone monitoring are separate routes.")
            for key, label, low, high, suffix, hint in (
                ("reduction_db", "Ducked level change", -60, 0, " dB", "Reduction from the input's normal fader level. −18 dB plays 18 dB lower while speech is detected; 0 dB leaves its level unchanged."),
                ("threshold_db", "Speech threshold", -80, 0, " dBFS", "Speech above this RMS level starts ducking. Set it above idle microphone noise but below your quietest speech. The live trigger meter uses the same detector."),
                ("attack_ms", "Attack", 1, 500, " ms", "Time to reach the selected reduction. A short, smooth attack clears space for the beginning of speech."),
                ("hold_ms", "Hold between words", 0, 5000, " ms", "Keeps music lowered through short pauses so it does not pump between words."),
                ("release_ms", "Volume recovery", 20, 5000, " ms", "Smoothly restores the normal level after the hold. Longer recovery gives a relaxed radio-style return."),
                ("hysteresis_db", "Speech release margin", 0, 18, " dB", "Once speech starts, the trigger may drop this far below the threshold before starting the hold. Prevents rapid switching near the threshold.")):
                f.add(form, key, label, "float", low, high, suffix=suffix, hint=hint)
            reset = W.QPushButton("Restore radio timing")
            identify(reset, "Restore radio ducking timing", "Restore the default reduction, speech threshold, hysteresis, attack, hold and recovery. Input and channel selections stay as set. Apply to save.")
            reset.clicked.connect(self.reset_timing)
            outer.addWidget(reset)
        else:
            outer.addWidget(W.QLabel("Add a rule to choose what should lower when you speak."))
        outer.addStretch()
        self.scroll.setWidget(container)

    def add_rule(self):
        if len(self.rules) >= 32:
            return
        self.store_current()
        rule = {**DUCKING_RULE_DEFAULTS, "id": uuid.uuid4().hex}
        self.rules.append(rule)
        self.list.addItem(self.title(rule))
        self.list.setCurrentRow(len(self.rules) - 1)

    def remove_rule(self):
        index = self.list.currentRow()
        if index < 0:
            return
        self.selected_rule, self.rule_form = -1, None
        self.list.blockSignals(True)
        self.rules.pop(index)
        self.list.takeItem(index)
        self.list.setCurrentRow(min(index, len(self.rules) - 1))
        self.list.blockSignals(False)
        self.select_rule(self.list.currentRow())

    def reset_timing(self):
        if self.selected_rule < 0:
            return
        self.store_current()
        for key in ("reduction_db", "threshold_db", "hysteresis_db", "attack_ms", "hold_ms", "release_ms"):
            self.rules[self.selected_rule][key] = DUCKING_RULE_DEFAULTS[key]
        self.rule_form = None
        self.select_rule(self.selected_rule)

    def read(self):
        self.store_current()
        return {"enabled": self.enabled.isChecked(), "rules": copy.deepcopy(self.rules)}

    def poll(self):
        state = self.controller.status().get("ducking", {})
        rule = self.rules[self.selected_rule] if self.selected_rule >= 0 else None
        values = [value for value in state.get("rules", []) if rule and value["id"] == rule["id"]]
        if not state.get("enabled"):
            text = "Live saved settings: ducking bypassed. Apply to use your changes."
        elif not values:
            text = "Live saved settings: this rule is off or has not been applied."
        else:
            value = min(values, key=lambda item: item["reduction_db"])
            text = (f"Live saved settings: trigger {value['trigger_db']:.1f} dBFS · "
                    f"reduction {value['reduction_db']:.1f} dB · {value['target_count']} target inputs")
        self.live.setText(text)


class DuckingDialog(CenteredDialog):
    def __init__(self, controller, parent=None):
        super().__init__(parent)
        self.controller = controller
        self.setWindowTitle("UbunCast · Radio ducking")
        self.resize(960, 740)
        layout = W.QVBoxLayout(self)
        self.panel = DuckingPanel(controller, self)
        layout.addWidget(self.panel, 1)
        self.error = Message("Ducking settings error")
        self.error.setWordWrap(True)
        layout.addWidget(self.error)
        buttons = W.QDialogButtonBox(W.QDialogButtonBox.StandardButton.Ok | W.QDialogButtonBox.StandardButton.Apply | W.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(lambda: self.save(True))
        buttons.rejected.connect(self.reject)
        buttons.button(W.QDialogButtonBox.StandardButton.Apply).clicked.connect(lambda: self.save(False))
        layout.addWidget(buttons)

    def save(self, close):
        try:
            values = self.controller.config.snapshot()
            values["ducking"] = self.panel.read()
            self.controller.apply_settings(values)
            self.error.clear()
            self.panel.poll()
            if close:
                self.accept()
        except Exception as exc:
            self.error.show_message(str(exc), error=True, focus=True)
