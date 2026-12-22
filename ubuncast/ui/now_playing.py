"""Playlist-title source controls with one-click placement and a live preview."""

from ..media.now_playing import now_playing_text
from ..media.text_overlay import draw_overlay
from ..qt import Qt, QtCore, QtGui, QtWidgets as W, Slot
from .accessibility import identify


class PlacementPicker(W.QWidget):
    def __init__(self, vertical, horizontal):
        super().__init__()
        self.vertical, self.horizontal = vertical, horizontal
        self.group = W.QButtonGroup(self)
        self.group.setExclusive(True)
        layout = W.QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        for row, position in enumerate(("top", "center", "bottom")):
            for column, alignment in enumerate(("left", "center", "right")):
                text = "Center" if position == alignment == "center" else (position + " " + alignment).capitalize()
                button = W.QPushButton(text)
                button.setCheckable(True)
                identify(button, "Place now playing at " + text.lower(), "Moves the overlay to this screen position and aligns its text. The safe margin keeps it away from the edges.")
                button.setToolTip(button.accessibleDescription())
                self.group.addButton(button, row * 3 + column)
                layout.addWidget(button, row, column)
        self.group.idClicked.connect(self.choose)
        self.vertical.currentIndexChanged.connect(self.sync)
        self.horizontal.currentIndexChanged.connect(self.sync)
        self.sync()

    @Slot(int)
    def choose(self, index):
        self.vertical.setCurrentIndex(self.vertical.findData(("top", "center", "bottom")[index // 3]))
        self.horizontal.setCurrentIndex(self.horizontal.findData(("left", "center", "right")[index % 3]))

    @Slot()
    def sync(self):
        row = ("top", "center", "bottom").index(self.vertical.currentData())
        column = ("left", "center", "right").index(self.horizontal.currentData())
        self.group.button(row * 3 + column).setChecked(True)


class NowPlayingPreview(W.QWidget):
    def __init__(self, form, playlist_status):
        super().__init__()
        self.form, self.playlist_status = form, playlist_status
        self.setMinimumHeight(150)
        self.setMaximumHeight(200)
        identify(self, "Now playing layout preview", "Updates with playlist playback and appearance edits. Uses an example song when playback is stopped and no idle message is configured.")
        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(500)
        self.timer.timeout.connect(self.refresh)

    @Slot()
    def refresh(self):
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        self.timer.start()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event):
        settings = self.form.read()["settings"]
        status = self.playlist_status() if self.playlist_status else None
        if (not status or status.get("state") in {"stopped", "finished", "failed"}) and not settings["now_playing"]["idle_text"].strip():
            status = {"state": "playing", "current": {"title": "Midnight Broadcast", "artist": "Ty Clifford", "role": "primary"}}
        image = QtGui.QImage(1280, 720, QtGui.QImage.Format.Format_RGB888)
        image.fill(QtGui.QColor("#252232"))
        painter = QtGui.QPainter(image)
        draw_overlay(painter, now_playing_text(status, settings), settings, 1280, 720, style_key="now_playing")
        painter.end()
        painter = QtGui.QPainter(self)
        size = image.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        painter.drawImage((self.width() - size.width()) // 2, 0,
                          image.scaled(size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        painter.end()


def now_playing_source_settings(f, tabs, source_form, playlist_status):
    f.add(source_form, "settings.now_playing.prefix", "Label before the song",
          hint="For example, Now playing:. Leave blank for just the artist and title. This label is automatically followed by a space.")
    f.add(source_form, "settings.now_playing.show_artist", "Include artist", "bool",
          hint="Show Artist — Title when an artist tag is available. Without an artist, show just the title. No filename paths are displayed.")
    f.add(source_form, "settings.now_playing.show_when_paused", "Keep title while paused", "bool",
          hint="Retain the current song while the player is paused. Off shows the idle message, or clears the overlay if the message is blank.")
    f.add(source_form, "settings.now_playing.show_secondary", "Include rotation tracks", "bool",
          hint="Follow secondary playlist commercials and station IDs as well as music. Turn off to show the idle message during a rotation break.")
    f.add(source_form, "settings.now_playing.idle_text", "When nothing is playing",
          hint="Optional idle message. Blank clears the overlay when playback is stopped, finished, loading or unavailable. The title updates automatically when the next track actually starts.")

    form = f.page(tabs, "Position", "Click a screen position below, or use the alignment selectors. The preview follows your changes. When playback is stopped, an example song shows the layout unless you have an idle message.")
    vertical = f.add(form, "settings.now_playing.position", "Vertical position", "combo",
                     choices=[("Top", "top"), ("Center", "center"), ("Bottom", "bottom")],
                     hint="Anchor the overlay to the top, vertical center or bottom of the picture.")
    horizontal = f.add(form, "settings.now_playing.alignment", "Horizontal alignment", "combo",
                       choices=[("Left", "left"), ("Centered", "center"), ("Right", "right")],
                       hint="Place the overlay and align its text at the left, horizontal center or right of the picture.")
    form.addRow("Quick placement", PlacementPicker(vertical, horizontal))
    f.add(form, "settings.now_playing.margin_percent", "Safe margin", "float", 0, 20, suffix=" %",
          hint="Inset the overlay from the screen edge as a percentage of the shorter canvas dimension. The position stays consistent when changing resolution.")
    placement_preview = NowPlayingPreview(f, playlist_status)
    form.addRow(placement_preview)

    form = f.page(tabs, "Font & background", "Choose how the song title looks on the program picture. Changes apply to this source and stay independent of the studio's dark or light mode. Very long text is shortened to the selected line limit.")
    appearance_preview = NowPlayingPreview(f, playlist_status)
    form.addRow(appearance_preview)
    f.add(form, "settings.font_family", "Song title font", "font",
          hint="Font family for this overlay. Changing the studio interface font does not change the song-title font.")
    f.add(form, "settings.font_size", "Song title size", "float", 6, 400, suffix=" px at 720p",
          hint="Scales with canvas height. For example, 32 pixels at 720p becomes 48 pixels at 1080p.")
    for key, title in (("bold", "Bold text"), ("italic", "Italic text")):
        f.add(form, "settings.now_playing." + key, title, "bool", hint="Use this font style for the artist and song title.")
    f.add(form, "settings.color", "Text color", "color", hint="Overlay text color, independent of the studio accent color.")
    f.add(form, "settings.now_playing.background", "Background color", "color",
          hint="Color behind the song title. Use Background opacity to make the box transparent.")
    f.add(form, "settings.now_playing.background_opacity", "Background opacity", "float", 0, 1,
          hint="0 removes the background box; 1 is solid. A dark translucent box keeps text readable over changing video.")
    f.add(form, "settings.opacity", "Source opacity", "float", 0, 1,
          hint="Transparency of the entire overlay, including both text and background.")
    f.add(form, "settings.now_playing.max_chars", "Characters per line", "int", 16, 100,
          hint="Wrap the label, artist and title into short lines. Text also wraps to the available screen width.")
    f.add(form, "settings.now_playing.max_lines", "Maximum lines", "int", 1, 3,
          hint="Maximum visible lines. Longer text is shortened with an ellipsis to keep the overlay within its screen area.")
    for widget, kind in f.fields.values():
        signal = (widget.toggled if kind == "bool" else widget.currentIndexChanged if kind in {"combo", "font"}
                  else widget.valueChanged if kind in {"float", "int"} else widget.textChanged)
        signal.connect(placement_preview.refresh)
        signal.connect(appearance_preview.refresh)
