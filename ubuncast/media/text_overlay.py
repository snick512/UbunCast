"""Anchored plain-text overlays in canvas pixels, independent of desktop DPI."""

from ..qt import Qt, QtCore, QtGui


def overlay_layout(text, settings, width, height, *, style_key):
    c = settings[style_key]
    font = QtGui.QFont(settings["font_family"])
    font.setPixelSize(max(6, round(settings["font_size"] * height / 720)))
    font.setBold(c["bold"])
    font.setItalic(c["italic"])
    metrics = QtGui.QFontMetricsF(font)
    margin = min(width, height) * c["margin_percent"] / 100
    padding = max(3, font.pixelSize() * .25)
    available = max(1, width - 2 * (margin + padding))
    lines, current = [], ""
    fits = lambda line: len(line) <= c["max_chars"] and metrics.horizontalAdvance(line) <= available
    for word in text.split():
        if current and not fits(current + " " + word):
            lines.append(current)
            current = ""
        if current:
            current += " "
        # Long words and unspaced languages still wrap inside the canvas.
        for char in word:
            if current and not fits(current + char):
                lines.append(current.rstrip())
                current = ""
            current += char
    if current:
        lines.append(current.rstrip())
    if len(lines) > c["max_lines"]:
        lines = lines[:c["max_lines"]]
        lines[-1] = metrics.elidedText(lines[-1] + "…", Qt.TextElideMode.ElideRight, available)
    box_width = min(width - 2 * margin, max((metrics.horizontalAdvance(line) for line in lines), default=0) + 2 * padding)
    box_height = min(height - 2 * margin, len(lines) * metrics.lineSpacing() + 2 * padding)
    x = {"left": margin, "center": (width - box_width) / 2, "right": width - margin - box_width}[c["alignment"]]
    y = {"top": margin, "center": (height - box_height) / 2, "bottom": height - margin - box_height}[c["position"]]
    return QtCore.QRectF(x, y, box_width, box_height), font, lines, padding


def draw_overlay(painter, text, settings, width, height, *, style_key):
    if not text:
        return
    rect, font, lines, padding = overlay_layout(text, settings, width, height, style_key=style_key)
    painter.save()
    painter.setRenderHint(QtGui.QPainter.RenderHint.TextAntialiasing)
    painter.setOpacity(settings["opacity"])
    painter.setClipRect(rect)
    background = QtGui.QColor(settings[style_key]["background"])
    background.setAlphaF(settings[style_key]["background_opacity"])
    painter.fillRect(rect, background)
    painter.setFont(font)
    painter.setPen(QtGui.QColor(settings["color"]))
    alignment = {"left": Qt.AlignmentFlag.AlignLeft, "center": Qt.AlignmentFlag.AlignHCenter,
                 "right": Qt.AlignmentFlag.AlignRight}[settings[style_key]["alignment"]]
    metrics = QtGui.QFontMetricsF(font)
    for index, line in enumerate(lines):
        row = QtCore.QRectF(rect.x() + padding, rect.y() + padding + index * metrics.lineSpacing(),
                           rect.width() - 2 * padding, metrics.lineSpacing())
        painter.drawText(row, int(alignment | Qt.AlignmentFlag.AlignVCenter), line)
    painter.restore()
