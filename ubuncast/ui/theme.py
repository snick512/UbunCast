from ..config import ACCENTS, LIGHT_ACCENTS
from ..qt import QtGui


def palette(appearance):
    light = appearance["mode"] == "light"
    bg = appearance["background_color"] or ("#f3f4f9" if light else "#000000")
    channels = lambda color: tuple(int(color[i:i+2], 16) for i in (1, 3, 5))
    if appearance["background_color"]:
        r, g, b = channels(bg)
        light = .2126 * r + .7152 * g + .0722 * b > 150
    text = appearance["text_color"] or ("#191923" if light else "#f1eff8")
    def mix(amount):
        return "#" + "".join(f"{round(a*(1-amount)+b*amount):02x}" for a, b in zip(channels(bg), channels(text)))
    custom = bool(appearance["background_color"] or appearance["text_color"])
    return {"bg": bg, "text": text,
            "surface": appearance["surface_color"] or (mix(.05) if custom else "#ffffff" if light else "#14141d"),
            "muted": appearance["muted_text_color"] or (mix(.62) if custom else "#68687c" if light else "#9693ac"),
            "accent": appearance["accent_color"] or (LIGHT_ACCENTS if light else ACCENTS)[appearance["accent"]],
            "border": mix(.17) if custom else "#dcdde8" if light else "#282735",
            "button_text": "#ffffff" if light else "#101018"}


def apply_theme(app, appearance):
    p = palette(appearance)
    qt_palette = QtGui.QPalette()
    for role, color in (("Window", "bg"), ("WindowText", "text"), ("Base", "surface"),
                        ("AlternateBase", "bg"), ("Text", "text"), ("Button", "surface"),
                        ("ButtonText", "text"), ("Highlight", "accent"), ("HighlightedText", "button_text"),
                        ("ToolTipBase", "surface"), ("ToolTipText", "text"), ("PlaceholderText", "muted")):
        qt_palette.setColor(getattr(QtGui.QPalette.ColorRole, role), QtGui.QColor(p[color]))
    app.setPalette(qt_palette)
    font = QtGui.QFont(appearance["font_family"] or "Sans Serif")
    font.setPointSizeF(appearance["font_size"])
    app.setFont(font)
    pad = 6 if appearance["compact"] else 9
    scale = appearance["font_size"] / 10.5
    app.setStyleSheet(f"""
        QWidget {{ color: {p['text']}; }}
        QMainWindow, QDialog, QWidget#root {{ background: {p['bg']}; }}
        QWidget#panel, QGroupBox {{ background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 12px; }}
        QWidget#outputContent {{ background: {p['surface']}; }}
        QGroupBox {{ margin-top: 15px; padding: 15px 10px 10px; }}
        QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 5px; color: {p['muted']}; }}
        QLabel#muted {{ color: {p['muted']}; }}
        QLabel#fieldHelpText {{ color: {p['muted']}; font-size: {12*scale:g}px; }}
        QToolButton#fieldHelpButton {{ background: transparent; color: {p['muted']}; border: 1px solid transparent; border-radius: 11px; padding: 0; }}
        QToolButton#fieldHelpButton:hover, QToolButton#fieldHelpButton:checked {{ color: {p['accent']}; border-color: {p['border']}; }}
        QToolButton#fieldHelpButton:focus {{ color: {p['accent']}; border-color: {p['accent']}; }}
        QLabel#eyebrow {{ color: {p['accent']}; font-size: {10*scale:g}px; font-weight: 700; letter-spacing: 2px; }}
        QLabel#title {{ font-size: {23*scale:g}px; font-weight: 700; }}
        QLabel#brand {{ font-size: {22*scale:g}px; font-weight: 700; }}
        QLabel#liveBadge {{ color: {p['accent']}; border: 1px solid {p['accent']}; border-radius: 10px; padding: 4px 10px; }}
        QPushButton, QToolButton {{ background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 7px; padding: {pad}px 12px; }}
        QPushButton:hover, QToolButton:hover {{ border-color: {p['accent']}; }}
        QPushButton:focus, QToolButton:focus {{ border: 2px solid {p['accent']}; }}
        QPushButton:checked {{ border-color: {p['accent']}; color: {p['accent']}; }}
        QPushButton:disabled {{ color: {p['muted']}; border-color: {p['border']}; }}
        QPushButton#primary {{ background: {p['accent']}; color: {p['button_text']}; font-weight: 700; border: none; }}
        QPushButton#quiet {{ border: none; color: {p['muted']}; background: transparent; }}
        QPushButton#samplePad {{ padding: 3px 3px 19px 3px; border-radius: 7px; }}
        QPushButton#samplePad:checked {{ background: {p['accent']}; color: {p['button_text']}; font-weight: 700; }}
        QToolButton#padStop {{ padding: 0; border-radius: 3px; color: {p['text']}; background: {p['surface']}; }}
        QToolButton#padStop:checked {{ color: {p['button_text']}; background: {p['accent']}; border-color: {p['accent']}; }}
        QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QFontComboBox, QPlainTextEdit {{ background: {p['bg']}; border: 1px solid {p['border']}; border-radius: 6px; padding: 7px; selection-background-color: {p['accent']}; selection-color: #11111a; }}
        QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{ border-color: {p['accent']}; }}
        QSpinBox:focus, QDoubleSpinBox:focus {{ border-color: {p['accent']}; }}
        QComboBox::drop-down {{ border: none; width: 22px; }}
        QComboBox QAbstractItemView {{ background: {p['surface']}; selection-background-color: {p['accent']}; selection-color: #101018; }}
        QListWidget, QTreeWidget, QTableWidget {{ background: {p['surface']}; border: none; outline: none; alternate-background-color: {p['bg']}; }}
        QTreeWidget:focus, QTableWidget:focus {{ border: 1px solid {p['accent']}; }}
        QListWidget::item {{ padding: 11px 9px; border-radius: 6px; }}
        QListWidget::item:selected, QTreeWidget::item:selected, QTableWidget::item:selected {{ background: {p['border']}; color: {p['accent']}; }}
        QHeaderView::section {{ background: {p['surface']}; color: {p['muted']}; border: none; border-bottom: 1px solid {p['border']}; padding: 8px; }}
        QTabWidget::pane {{ border: none; }}
        QTabBar::tab {{ color: {p['muted']}; padding: 10px 16px; border-bottom: 2px solid transparent; }}
        QTabBar::tab:selected {{ color: {p['accent']}; border-bottom-color: {p['accent']}; }}
        QScrollArea {{ border: none; background: transparent; }}
        QScrollBar:vertical {{ width: 8px; background: transparent; }}
        QScrollBar::handle:vertical {{ background: {p['border']}; border-radius: 4px; min-height: 25px; }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
        QSplitter::handle {{ background: {p['bg']}; width: 8px; height: 8px; }}
        QCheckBox {{ spacing: 9px; border: 1px solid transparent; border-radius: 4px; }}
        QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {p['muted']}; border-radius: 4px; background: {p['bg']}; }}
        QCheckBox::indicator:checked {{ background: {p['accent']}; border-color: {p['accent']}; }}
        QCheckBox:focus {{ border-color: {p['accent']}; }}
        QSlider:focus {{ border: 1px solid {p['accent']}; border-radius: 5px; }}
        QSlider::groove:horizontal {{ height: 4px; background: {p['border']}; border-radius: 2px; }}
        QSlider::sub-page:horizontal {{ background: {p['accent']}; border-radius: 2px; }}
        QSlider::handle:horizontal {{ width: 12px; margin: -4px 0; background: {p['text']}; border-radius: 6px; }}
        QStatusBar {{ color: {p['muted']}; background: {p['bg']}; }}
        QToolTip {{ background: {p['surface']}; color: {p['text']}; border: 1px solid {p['border']}; padding: 6px; }}
    """)
    return p
