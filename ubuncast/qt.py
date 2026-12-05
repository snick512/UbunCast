"""Keep the media core independent of the selected Qt 6 Python binding."""

try:
    from PySide6 import QtCore, QtGui, QtWidgets
    Signal = QtCore.Signal
    Slot = QtCore.Slot
    BINDING = "PySide6"
except ImportError:
    # Useful on distributions which already package PyQt6. PySide6 is the
    # supported installation dependency; PyQt6 has its own license terms.
    from PyQt6 import QtCore, QtGui, QtWidgets
    Signal = QtCore.pyqtSignal
    Slot = QtCore.pyqtSlot
    BINDING = "PyQt6"

Qt = QtCore.Qt

try:
    if BINDING == "PySide6":
        from PySide6 import QtMultimedia
    else:
        from PyQt6 import QtMultimedia
except ImportError:
    QtMultimedia = None
