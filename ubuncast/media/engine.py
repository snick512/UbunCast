"""Shared live program. The GUI and mobile console use the same output state."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import copy
import json
from pathlib import Path
import queue
import shutil
import subprocess
import threading
import time
import uuid

import numpy as np

from ..config import AUDIO_KINDS, PAD_KINDS, RECORDING_TRACKS, PLAYLIST_SOURCE_ID, has_audio, output_kind
from ..qt import Qt, QtCore, QtGui
from ..storage import now
from .dsp import amplitude, ceiling, levels
from .ducking import Ducking, ducked
from .captions import CaptionManager
from .caption_render import draw_caption
from .text_overlay import draw_overlay
from .now_playing import now_playing_text
from .isolation import isolation_plan
from .output import Output
from .audio_cable import AudioCable
from .recording import RecordingSessions
from .replay import ReplayRing
from .sample_pad import SamplePad
from .metadata import IcecastMetadata
from .playlist import playlist_source
from .sources import Decoder, audio_command, video_command, stop_process


def unique_file(directory, prefix, suffix):
    from datetime import datetime
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    return directory / f"{prefix}-{datetime.now():%Y-%m-%d_%H-%M-%S}-{uuid.uuid4().hex[:6]}.{suffix}"


class Engine:
    def __init__(self, config, directory):
        self.config, self.directory = copy.deepcopy(config), Path(directory)
        self.metadata = IcecastMetadata()
        self.captions = CaptionManager(directory)
        self.audio_cable = AudioCable()
        self.audio_time = 0.0
        self.playlist = self.playlist_importer = None
        self.lock = threading.RLock()
        self.sources, self.decoders, self.images, self.portal_frames = [], {}, {}, {}
        self.outputs, self.finalizing = {}, set()
        self.completions = queue.Queue()
        self.recordings = RecordingSessions(self.config, self.directory, self.completions)
        self.source_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="source-config")
        self.jobs = ThreadPoolExecutor(max_workers=4, thread_name_prefix="output-task")
        self.stop_event = threading.Event()
        self.master_levels = {"peak": -90.0, "rms": -90.0, "left": -90.0, "right": -90.0}
        self.source_levels, self.source_errors = {}, {}
        self.ducking = Ducking()
        self.ducking_levels = []
        self.track_levels = {number: {"peak": -90.0, "rms": -90.0} for number in RECORDING_TRACKS}
        self.preview = None
        self.frames, self.late_frames, self.audio_underruns = 0, 0, 0
        self.replay = None
        self.exporting = False
        self.export_future = None
        self.monitor = None
        self.monitor_thread = None
        self.monitor_error = ""
        self.monitor_queue = queue.Queue(maxsize=12)
        self.monitor_stop = threading.Event()
        self.playback_lock = threading.Lock()
        self.threads = []
        replay_root = self.directory / "replay-cache"
        # Only our disposable session directories; exported replays are elsewhere.
        if replay_root.exists():
            for path in replay_root.glob("session-*"):
                if path.is_dir():
                    shutil.rmtree(path, ignore_errors=True)

    def start(self):
        self.recordings.start()
        for target, name in ((self._mix, "audio-mixer"), (self._compose, "video-compositor")):
            thread = threading.Thread(target=target, name=name, daemon=True)
            self.threads.append(thread)
            thread.start()
        self.set_monitor(self.config["audio"]["monitor"])
        self.audio_cable.configure(self.config["audio_cable"]["enabled"])

    def set_sources(self, sources):
        definitions = copy.deepcopy(sources)
        with self.lock:
            self.sources = definitions
        return self.source_pool.submit(self._sync_sources, definitions)

    @staticmethod
    def _fingerprint(source, config):
        # Faders, routes, visibility, labels, position and opacity never reopen devices.
        s = source["settings"]
        if source["kind"] in PAD_KINDS:
            visual = [s["width"], s["height"], s["media_audio"], config["video"], config["encoder"]["ffprobe"]] if source["kind"] == "video_pad" else None
            pads = {key: {field: value for field, value in pad.items() if field != "loop"} for key, pad in s["pads"].items()}
            return json.dumps([source["kind"], pads, s["processing"], config["encoder"]["ffmpeg"], config["encoder"]["ffprobe"], visual], sort_keys=True)
        keys = ("device", "backend", "path", "loop", "processing", "frequency") if source["kind"] in AUDIO_KINDS else (
            "device", "path", "loop", "capture_width", "capture_height", "capture_fps", "capture_x", "capture_y", "display", "screen_backend", "width", "height")
        return json.dumps([source["kind"], {k: s.get(k) for k in keys}, config["video"]], sort_keys=True)

    def _sync_sources(self, definitions):
        with self.lock:
            config = copy.deepcopy(self.config)
            existing = dict(self.decoders)
        self.captions.reconcile(definitions, config["modules"]["captions"], self.audio_time, config["whisper"])
        original_ids = {s["id"] for s in definitions}
        expanded = list(definitions)
        for source in definitions:
            if source["kind"] == "video_file" and has_audio(source):
                expanded.append({**source, "id": source["id"] + ":audio", "kind": "audio_file"})
        wanted = {s["id"]: s for s in expanded}
        for identifier, decoder in existing.items():
            source = wanted.get(identifier)
            if source is None or decoder.fingerprint != self._fingerprint(source, config):
                with self.lock:
                    self.decoders.pop(identifier, None)
                decoder.stop()
        for source in expanded:
            identifier, kind, s = source["id"], source["kind"], source["settings"]
            with self.lock:
                current = self.decoders.get(identifier)
                present = current is not None and current.state != "failed"
            if current and not present:
                current.stop()
                with self.lock:
                    self.decoders.pop(identifier, None)
            if present:
                if isinstance(current, SamplePad):
                    for number, pad in s["pads"].items():
                        current.set_loop(int(number), pad.get("loop", False))
                continue
            try:
                if kind in PAD_KINDS:
                    plan = isolation_plan(s["processing"], config["encoder"]["ffmpeg"])
                    decoder = SamplePad(source, config, plan)
                elif kind in AUDIO_KINDS:
                    plan = isolation_plan(s["processing"], config["encoder"]["ffmpeg"])
                    decoder = Decoder(audio_command(source, config, plan), 960 * 2 * 4, audio=True)
                    decoder.processing = plan
                elif kind in {"camera", "video_file", "test_pattern"} or (kind == "screen" and s["screen_backend"] == "x11"):
                    command, width, height = video_command(source, config)
                    decoder = Decoder(command, width * height * 3)
                    decoder.width, decoder.height = width, height
                elif kind == "image":
                    image = QtGui.QImage(s["path"])
                    if image.isNull():
                        raise ValueError("Cannot open this image.")
                    with self.lock:
                        self.images[identifier] = image
                        self.source_errors.pop(identifier, None)
                    continue
                else:
                    continue
                decoder.fingerprint = self._fingerprint(source, config)
                decoder.start()
                with self.lock:
                    self.decoders[identifier] = decoder
                    self.source_errors.pop(identifier, None)
            except Exception as exc:
                with self.lock:
                    self.source_errors[identifier] = str(exc)
        with self.lock:
            self.images = {k: v for k, v in self.images.items() if k in original_ids}
            self.portal_frames = {k: v for k, v in self.portal_frames.items() if k in original_ids}
            self.source_errors = {k: v for k, v in self.source_errors.items() if k in wanted}
        self._sync_playback()

    def update_mix(self, source):
        local_changed = False
        with self.lock:
            for index, old in enumerate(self.sources):
                if old["id"] == source["id"]:
                    local_changed = old["settings"].get("local_output", False) != source["settings"].get("local_output", False)
                    self.sources[index] = copy.deepcopy(source)
                    break
            decoder = self.decoders.get(source["id"])
            if isinstance(decoder, SamplePad) and decoder.fingerprint == self._fingerprint(source, self.config):
                for number, pad in source["settings"]["pads"].items():
                    decoder.set_loop(int(number), pad.get("loop", False))
        if local_changed:
            self.source_pool.submit(self._sync_playback)
        if source["kind"] == "captions":
            with self.lock:
                definitions = copy.deepcopy(self.sources)
            self.source_pool.submit(self._sync_captions, definitions)

    def _sync_captions(self, definitions):
        self.captions.reconcile(definitions, self.config["modules"]["captions"], self.audio_time, self.config["whisper"])

    def sample_command(self, identifier, number=None, *, stop=False, position=None):
        with self.lock:
            source = next((s for s in self.sources if s["id"] == identifier and s["kind"] in PAD_KINDS), None)
            decoder = self.decoders.get(identifier)
            if source is None:
                raise ValueError("Choose an Audio Pad or Video Pad in the active scene.")
            if not isinstance(decoder, SamplePad) or decoder.fingerprint != self._fingerprint(source, self.config):
                raise ValueError("The pad bank is preparing. Try again in a moment.")
            if position is not None:
                decoder.seek(number, position)
            elif stop:
                decoder.stop_pad(number)
            elif number is None:
                decoder.stop_all()
            else:
                decoder.trigger(number)

    def sample_status(self):
        with self.lock:
            return {source["id"]: self.decoders[source["id"]].status()
                    for source in self.sources if source["kind"] in PAD_KINDS
                    and isinstance(self.decoders.get(source["id"]), SamplePad)}

    def set_portal_frame(self, identifier, image):
        with self.lock:
            self.portal_frames[identifier] = image.copy()
            self.source_errors.pop(identifier, None)

    def _mix(self):
        deadline = time.monotonic()
        while not self.stop_event.is_set():
            with self.lock:
                sources, decoders, outputs = list(self.sources), dict(self.decoders), list(self.outputs.values())
                settings = dict(self.config["audio"])
                ducking_settings = self.config["ducking"]
                if self.playlist and self.config["modules"]["playlists"] and self.config["playlists"]["primary"]:
                    sources.append(playlist_source(self.config))
                    decoders[PLAYLIST_SOURCE_ID] = self.playlist
            buses = {key: np.zeros((960, 2), dtype="<f4") for key in ("program", "radio", "monitor", "local")}
            tracks = {number: np.zeros((960, 2), dtype="<f4") for number in range(2, 7)}
            measured, blocks = {}, {}
            caption_sources = self.captions.snapshot()
            caption_audio = {identifier: np.zeros((960, 2), dtype="<f4") for identifier in caption_sources}
            local_enabled = False
            for source in sources:
                decoder = decoders.get(source["id"] + (":audio" if source["kind"] == "video_file" else ""))
                # Video Pad pictures also advance on this clock without a soundtrack.
                video_samples = decoder.pull() if source["kind"] == "video_pad" and decoder else None
                if not has_audio(source):
                    continue
                direct = (source["kind"] in PAD_KINDS or source["id"] == PLAYLIST_SOURCE_ID) and source["settings"].get("local_output", False)
                local_enabled |= direct
                samples = video_samples if source["kind"] == "video_pad" else decoder.pull() if decoder else None
                if samples is None:
                    samples = np.zeros((960, 2), dtype="<f4")
                    if decoder and decoder.state == "active" and decoder.primed:
                        self.audio_underruns += 1
                samples = np.nan_to_num(samples, nan=0.0, posinf=0.0, neginf=0.0)
                measured[source["id"]] = levels(samples)
                if source["muted"]:
                    continue
                blocks[source["id"]] = samples * amplitude(source["gain_db"])
            # Pull every source once before measuring sidechains, so source
            # order and recording assignments never change trigger timing.
            gains = self.ducking.process(sources, blocks, ducking_settings)
            for source in sources:
                identifier = source["id"]
                if identifier not in blocks:
                    continue
                samples = blocks[identifier]
                direct = (source["kind"] in PAD_KINDS or identifier == PLAYLIST_SOURCE_ID) and source["settings"].get("local_output", False)
                for identifier, runtime in caption_sources.items():
                    selected = runtime.settings["input"]
                    if ((selected == "microphones" and source["kind"] == "microphone" and source["settings"].get("program", True))
                            or selected == "source:" + source["id"]):
                        caption_audio[identifier] += samples
                for key in ("program", "radio"):
                    if source["settings"].get(key, True):
                        buses[key] += ducked(samples, gains, source["id"], key)
                # Union the two local routes: a pad is never heard twice when
                # both its regular output and headphone monitoring are enabled.
                if direct:
                    buses["local"] += ducked(samples, gains, source["id"], "local")
                elif settings["monitor"] and source["settings"].get("monitor", True):
                    buses["monitor"] += ducked(samples, gains, source["id"], "monitor")
                for number in tracks:
                    if source["settings"].get("recording_tracks", {}).get(str(number), False):
                        tracks[number] += ducked(samples, gains, source["id"], f"track:{number}")
            for key in buses:
                buses[key] = ceiling(buses[key] * amplitude(settings["master_gain_db"]), settings["limiter_db"])
            for number in tracks:
                tracks[number] = ceiling(tracks[number] * amplitude(settings["master_gain_db"]), settings["limiter_db"])
            tracks[1] = buses["program"]
            for identifier, runtime in caption_sources.items():
                if not any(source["id"] == identifier and source["visible"] for source in sources):
                    continue
                selected = runtime.settings["input"]
                samples = buses[selected] if selected in {"program", "radio"} else ceiling(
                    caption_audio[identifier] * amplitude(settings["master_gain_db"]), settings["limiter_db"])
                runtime.offer(samples, self.audio_time)
            self.audio_time += .020
            track_levels = {number: levels(tracks[number]) for number in RECORDING_TRACKS}
            program, radio = buses["program"].tobytes(), buses["radio"].tobytes()
            self.audio_cable.offer_audio(program)
            multitrack = (np.concatenate([tracks[number] for number in RECORDING_TRACKS], axis=1).astype("<f4").tobytes()
                          if any(output.multitrack for output in outputs) else None)
            for output in outputs:
                output.offer_audio(multitrack if output.multitrack else radio if output.kind == "icecast" else program)
            if settings["monitor"] or local_enabled:
                monitor = ceiling(buses["local"] + buses["monitor"] * amplitude(settings["monitor_gain_db"]),
                                  settings["limiter_db"]).astype("<f4").tobytes()
                try:
                    self.monitor_queue.put_nowait(monitor)
                except queue.Full:
                    pass
            master = levels(buses["program"])
            master.update(left=levels(buses["program"][:, 0])["peak"], right=levels(buses["program"][:, 1])["peak"])
            with self.lock:
                self.master_levels, self.source_levels, self.track_levels = master, measured, track_levels
                self.ducking_levels = self.ducking.status
            deadline += 0.020
            self.stop_event.wait(max(0, deadline - time.monotonic()))

    def _compose(self):
        deadline = time.monotonic()
        while not self.stop_event.is_set():
            with self.lock:
                sources, decoders, images = list(self.sources), dict(self.decoders), dict(self.images)
                portals, outputs = dict(self.portal_frames), list(self.outputs.values())
                v = dict(self.config["video"])
                playlist = self.playlist if self.config["modules"]["playlists"] else None
            playing = (playlist.status() if playlist and any(source["kind"] == "now_playing" and source["visible"]
                                                           for source in sources) else None)
            captions = self.captions.snapshot()
            frame = QtGui.QImage(v["width"], v["height"], QtGui.QImage.Format.Format_RGB888)
            frame.fill(QtGui.QColor(v["background"]))
            painter = QtGui.QPainter(frame)
            painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
            # Source list top is the front layer; draw back to front.
            for source in reversed(sources):
                if source["kind"] in AUDIO_KINDS or not source["visible"]:
                    continue
                s, kind, identifier = source["settings"], source["kind"], source["id"]
                if kind == "now_playing":
                    draw_overlay(painter, now_playing_text(playing, s), s, v["width"], v["height"], style_key="now_playing")
                    continue
                if kind == "captions":
                    runtime = captions.get(identifier)
                    if runtime:
                        draw_caption(painter, runtime.display(s["caption"]["hold_seconds"]), s, v["width"], v["height"])
                    continue
                rect = QtCore.QRectF(s["x"], s["y"], s["width"], s["height"])
                painter.setOpacity(s["opacity"])
                if kind == "color":
                    painter.fillRect(rect, QtGui.QColor(s["color"]))
                elif kind == "text":
                    font = QtGui.QFont(s["font_family"])
                    font.setPointSizeF(s["font_size"])
                    painter.setFont(font)
                    painter.setPen(QtGui.QColor(s["color"]))
                    flags = int(Qt.AlignmentFlag.AlignLeft) | int(Qt.AlignmentFlag.AlignTop) | int(Qt.TextFlag.TextWordWrap)
                    painter.drawText(rect, flags, s["text"])
                else:
                    image = images.get(identifier) if kind == "image" else portals.get(identifier)
                    if kind == "video_pad" and identifier in decoders:
                        picture = decoders[identifier].video_frame()
                        if picture:
                            data, width, height = picture
                            image = QtGui.QImage(data, width, height, width * 3, QtGui.QImage.Format.Format_RGB888)
                    elif identifier in decoders:
                        decoder = decoders[identifier]
                        data = decoder.pull()
                        if data is not None:
                            image = QtGui.QImage(data, decoder.width, decoder.height, decoder.width * 3, QtGui.QImage.Format.Format_RGB888)
                    if image is not None and not image.isNull():
                        size = image.size().scaled(int(rect.width()), int(rect.height()), Qt.AspectRatioMode.KeepAspectRatio)
                        target = QtCore.QRectF(rect.x() + (rect.width() - size.width()) / 2,
                                              rect.y() + (rect.height() - size.height()) / 2, size.width(), size.height())
                        painter.drawImage(target, image)
            painter.end()
            if any(o.has_video and o.state in {"starting", "active"} for o in outputs):
                # RGB888 scanlines can be padded. Strip padding before feeding FFmpeg.
                bits = frame.constBits()
                if hasattr(bits, "setsize"):
                    bits.setsize(frame.sizeInBytes())
                data = bytes(bits)
                row = v["width"] * 3
                if frame.bytesPerLine() != row:
                    data = np.frombuffer(data, dtype=np.uint8).reshape(v["height"], frame.bytesPerLine())[:, :row].copy().tobytes()
                for output in outputs:
                    output.offer_video(data)
            with self.lock:
                self.preview = frame
                self.frames += 1
            deadline += 1 / v["fps"]
            if time.monotonic() - deadline > 1 / v["fps"]:
                self.late_frames += 1
            self.stop_event.wait(max(0, deadline - time.monotonic()))

    def start_output(self, identifier):
        kind = output_kind(identifier)
        with self.lock:
            if identifier in self.finalizing or (identifier in self.outputs and self.outputs[identifier].state in {"starting", "active", "stopping"}):
                raise ValueError("This output is already running or finishing.")
            previous = self.outputs.get(identifier)
            if previous and not getattr(previous, "finalized", False):
                self.stop_output(identifier)
                raise ValueError("This output is still finishing. Retry after cleanup completes.")
            config = copy.deepcopy(self.config)
            if identifier in {"rtmp_2", "icecast_2"}:
                config[kind] = copy.deepcopy(config[identifier])
            if not config["modules"].get(kind, False):
                raise ValueError("Enable this module in Settings first.")
            destination = None
            if kind == "rtmp" and not config["rtmp"]["url"]:
                raise ValueError("Set the RTMP server and stream key in Settings first.")
            if kind == "icecast" and (not config["icecast"]["host"] or not config["icecast"]["password"]):
                raise ValueError("Set the Icecast server and source password in Settings first.")
            if kind == "record":
                r = config["recording"]
                suffix = ("mka" if r["multitrack"] else r["audio_format"]) if r["audio_only"] else r["format"]
                destination = unique_file(r["directory"], "Recording", suffix)
            if kind == "replay":
                destination = self.directory / "replay-cache" / f"session-{uuid.uuid4().hex}"
                self.replay = ReplayRing(destination, config["replay"])
            output = self.recordings.local_output(config, destination) if kind == "record" else Output(kind, config, destination)
            output.identifier = identifier
            self.outputs[identifier] = output
            output.record_started = now()
        try:
            output.start()
        except Exception:
            output.state = "failed"
            raise

    def stop_output(self, kind):
        with self.lock:
            output = self.outputs.get(kind)
            if not output or kind in self.finalizing or output.state == "stopped" or getattr(output, "finalized", False):
                return
            self.finalizing.add(kind)
            if output.state != "failed":
                output.state = "stopping"
        self.jobs.submit(self._finish, output)

    def _finish(self, output):
        output.stop()
        if output.kind == "record" and output.destination:
            self.recordings.local_completed(output)
        if output.kind == "replay" and self.replay:
            # A Save followed immediately by Stop must retain the requested clip.
            if self.export_future:
                self.export_future.result()
            self.replay.cleanup()
        with self.lock:
            output.finalized = True
            self.finalizing.discard(output.identifier)

    def poll(self):
        with self.lock:
            outputs = list(self.outputs.values())
            replay = self.replay
        for output in outputs:
            if output.state == "failed" and output.identifier not in self.finalizing and not getattr(output, "reported", False):
                output.reported = True
                self.completions.put(("error", output.identifier, output.error, False))
                self.stop_output(output.identifier)
        if replay:
            replay.refresh()

    def save_replay(self):
        with self.lock:
            if self.exporting:
                raise ValueError("A replay is already being saved.")
            output = self.outputs.get("replay")
            if not self.replay or not output or output.state not in {"active", "starting"}:
                raise ValueError("Start the replay buffer first.")
            ring, config = self.replay, copy.deepcopy(self.config)
            if not ring.status()["segments"]:
                raise ValueError("Replay is warming up. Wait for the first complete segment.")
            path = unique_file(config["recording"]["directory"], "Replay", "mka" if config["replay"]["audio_only"] else "mkv")
            self.exporting = True
        self.export_future = self.jobs.submit(self._export, ring, path, config)

    def _export(self, ring, path, config):
        try:
            ring.save(path, config)
            self.completions.put(("replay", str(path), now(), True))
        except Exception as exc:
            self.completions.put(("error", "Replay export", str(exc), False))
        finally:
            self.exporting = False

    def set_monitor(self, enabled):
        with self.lock:
            self.config["audio"]["monitor"] = enabled
        self._sync_playback()

    def _sync_playback(self):
        # Source reconciliation and GUI monitoring changes share one device.
        with self.playback_lock:
            with self.lock:
                enabled = not self.stop_event.is_set() and (self.config["audio"]["monitor"] or any(
                    source["kind"] in PAD_KINDS and has_audio(source) and source["settings"].get("local_output", False)
                    for source in self.sources) or bool(self.playlist and self.config["modules"]["playlists"] and
                    self.config["playlists"]["primary"] and self.config["playlists"]["local_output"]))
            self._set_playback(enabled)

    def _set_playback(self, enabled):
        if enabled and self.monitor is None:
            self.monitor_stop.clear()
            self.monitor_error = ""
            while not self.monitor_queue.empty():
                try:
                    self.monitor_queue.get_nowait()
                except queue.Empty:
                    break
            command = [self.config["encoder"]["ffplay"], "-hide_banner", "-loglevel", "error", "-nodisp", "-autoexit",
                       "-probesize", "32", "-analyzeduration", "1",
                       "-f", "f32le", "-ar", "48000", "-ch_layout", "stereo", "-i", "pipe:0"]
            try:
                self.monitor = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, bufsize=0)
                self.monitor_thread = threading.Thread(target=self._monitor, args=(self.monitor,), daemon=True, name="system-audio-output")
                self.monitor_thread.start()
            except OSError as exc:
                self.monitor_error = str(exc)
        elif not enabled and self.monitor:
            self.monitor_stop.set()
            stop_process(self.monitor)
            if self.monitor_thread:
                self.monitor_thread.join(timeout=2)
                self.monitor_thread = None
            self.monitor.stderr.close()
            self.monitor = None

    def _monitor(self, process):
        try:
            while not self.stop_event.is_set() and not self.monitor_stop.is_set():
                try:
                    data = self.monitor_queue.get(timeout=0.1)
                except queue.Empty:
                    continue
                view = memoryview(data)
                while view:
                    count = process.stdin.write(view)
                    view = view[count:]
        except (BrokenPipeError, OSError):
            if not self.monitor_stop.is_set() and not self.stop_event.is_set():
                self.monitor_error = process.stderr.read(1000).decode(errors="replace") or "System audio playback stopped."
        finally:
            process.stdin.close()

    def is_busy(self):
        with self.lock:
            return bool(self.recordings.busy() or self.finalizing or self.exporting or any(o.state in {"starting", "active", "stopping"} for o in self.outputs.values()))

    def source_status(self):
        with self.lock:
            result = {}
            for source in self.sources:
                identifier = source["id"]
                if source["kind"] == "captions":
                    runtime = self.captions.snapshot().get(identifier)
                    result[identifier] = {"state": runtime.state if runtime else "hidden",
                                          "error": runtime.error if runtime else "",
                                          "processing": ("Whisper API captions" if self.config["whisper"]["backend"] == "server"
                                                         else "Local Whisper captions"), "warning": ""}
                    continue
                decoder = self.decoders.get(identifier)
                portal = source["kind"] == "screen" and source["settings"]["screen_backend"] == "portal"
                state = decoder.state if decoder else ("waiting for screen" if portal and identifier not in self.portal_frames else "active")
                companion = self.decoders.get(identifier + ":audio")
                error = self.source_errors.get(identifier, decoder.error if decoder and decoder.state == "failed" else "")
                if companion and companion.state == "failed":
                    error = error or "Soundtrack: " + companion.error
                audio_decoder = companion or decoder
                processing = getattr(audio_decoder, "processing", {})
                result[identifier] = {"state": state, "error": error,
                                      "processing": processing.get("label", ""),
                                      "warning": processing.get("warning", "")}
            return result

    def shutdown(self):
        self.audio_cable.close()
        self.recordings.close()
        self.metadata.close()
        if self.playlist_importer:
            self.playlist_importer.close()
        # Keep the clocks alive until all encoders have received EOF and finalized.
        for kind in list(self.outputs):
            self.stop_output(kind)
        self.jobs.shutdown(wait=True)
        self.stop_event.set()
        for thread in self.threads:
            thread.join(timeout=3)
        self.source_pool.shutdown(wait=True)
        self.captions.close()
        for decoder in list(self.decoders.values()):
            decoder.stop()
        if self.playlist:
            self.playlist.close()
        self.set_monitor(False)
