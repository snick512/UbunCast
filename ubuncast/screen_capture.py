"""Qt's desktop picker integrates with the Wayland ScreenCast portal."""

from .qt import QtCore, QtGui, QtMultimedia


class ScreenCaptures(QtCore.QObject):
    def __init__(self, engine, parent=None):
        super().__init__(parent)
        self.engine, self.captures = engine, {}

    def sync(self):
        with self.engine.lock:
            wanted = {s["id"] for s in self.engine.sources if s["kind"] == "screen" and s["settings"]["screen_backend"] == "portal"}
        for identifier in set(self.captures) - wanted:
            capture, session, sink = self.captures.pop(identifier)
            capture.stop()
            session.deleteLater()
            capture.deleteLater()
            sink.deleteLater()
        for identifier in wanted - set(self.captures):
            if QtMultimedia is None or not hasattr(QtMultimedia, "QScreenCapture"):
                with self.engine.lock:
                    self.engine.source_errors[identifier] = "Install PySide6 with Qt Multimedia to use the desktop picker; X11 region capture is also available."
                continue
            capture = QtMultimedia.QScreenCapture(self)
            session = QtMultimedia.QMediaCaptureSession(self)
            sink = QtMultimedia.QVideoSink(self)
            session.setScreenCapture(capture)
            session.setVideoSink(sink)
            if not QtGui.QGuiApplication.platformName().startswith("wayland"):
                capture.setScreen(QtGui.QGuiApplication.primaryScreen())
            def frame_changed(frame, source_id=identifier):
                image = frame.toImage()
                if not image.isNull():
                    self.engine.set_portal_frame(source_id, image)
            def failed(error, description, source_id=identifier):
                if description:
                    with self.engine.lock:
                        self.engine.source_errors[source_id] = description
            sink.videoFrameChanged.connect(frame_changed)
            capture.errorOccurred.connect(failed)
            self.captures[identifier] = capture, session, sink
            capture.start()

    def stop(self):
        for capture, _, _ in self.captures.values():
            capture.stop()
        self.captures.clear()
