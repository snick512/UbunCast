"""Optional, bounded live WebVTT rendition for the public HLS broadcast.

The recognizer runs outside the relay process and never participates in ingest.
The publication deadline is independent of recognition success.
"""
from dataclasses import dataclass
from array import array
import html
import json
import math
import os
import signal
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

from .config import atomic_write, validate
from .media_files import MAX_MEDIA_BYTES, MAX_PLAYLIST_BYTES, MAX_SUBTITLE_BYTES, read_media_file
from .whisper_api import WHISPER_DEFAULTS, WhisperAPI

SEGMENT = re.compile(r"segment_([0-9]+)\.m4s")
MAX_INPUT = MAX_MEDIA_BYTES
MAX_CUES = 128
EMPTY = "WEBVTT\nX-TIMESTAMP-MAP=LOCAL:00:00:00.000,MPEGTS:0\n\n"


@dataclass(frozen=True)
class Segment:
    sequence: int
    file: str
    duration: float
    date: str = ""

    @property
    def subtitle(self):
        return self.file.replace(".m4s", ".vtt")


def parse_playlist(text):
    """Only accept the relay encoder's generated, single-rendition playlist."""
    if len(text) > 128 * 1024 or not text.startswith("#EXTM3U"):
        raise ValueError("Invalid encoder playlist")
    target, sequence, duration, date, segments = 0, 0, None, "", []
    for line in text.splitlines():
        if line.startswith("#EXT-X-TARGETDURATION:"):
            target = int(line.split(":", 1)[1])
        elif line.startswith("#EXT-X-MEDIA-SEQUENCE:"):
            sequence = int(line.split(":", 1)[1])
        elif line.startswith("#EXTINF:"):
            duration = float(line.split(":", 1)[1].split(",")[0])
        elif line.startswith("#EXT-X-PROGRAM-DATE-TIME:"):
            date = line
        elif line and not line.startswith("#"):
            if not SEGMENT.fullmatch(line) or duration is None or not 0 < duration <= 120:
                raise ValueError("Invalid encoder segment")
            segments.append(Segment(sequence + len(segments), line, duration, date))
            duration, date = None, ""
    if not 1 <= target <= 120 or sequence < 0 or len(segments) > 100:
        raise ValueError("Invalid encoder playlist")
    return target, segments


def manifest(target, segments, subtitle=False, ended=False):
    lines = ["#EXTM3U", "#EXT-X-VERSION:7", f"#EXT-X-TARGETDURATION:{target}",
             f"#EXT-X-MEDIA-SEQUENCE:{segments[0].sequence}"]
    if not subtitle:
        lines += ['#EXT-X-MAP:URI="init.mp4"', "#EXT-X-INDEPENDENT-SEGMENTS"]
    for segment in segments:
        if segment.date:
            lines.append(segment.date)
        lines.extend((f"#EXTINF:{segment.duration:.6f},", segment.subtitle if subtitle else segment.file))
    if ended:
        lines.append("#EXT-X-ENDLIST")
    return "\n".join(lines) + "\n"


def stamp(seconds):
    ms = max(0, round(seconds * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02}.{ms:03}"


def vtt(pts, cues, lower, upper):
    lines = ["WEBVTT", f"X-TIMESTAMP-MAP=LOCAL:00:00:00.000,MPEGTS:{round(pts * 90000) % (1 << 33)}", ""]
    for start, end, text in cues[:MAX_CUES]:
        if end <= lower or start >= upper:
            continue
        # HLS requires the full cue on each segment it overlaps.
        text = html.escape(" ".join(str(text)[:512].split()), quote=False)
        text = "".join(c for c in text if c.isprintable())
        if text and end > start and stamp(end) != stamp(start):
            lines.extend((f"{stamp(start)} --> {stamp(end)}", text, ""))
    return "\n".join(lines) + "\n"


def recognize(directory, group, model, language, vad_filter=False, details=None):
    """Decode a small contiguous fMP4 batch; map recognizer time to audio PTS."""
    if details is None:
        details = {}
    details["stage"] = "decoding"
    if not group:
        raise ValueError("No complete media segment")
    data = bytearray()
    for name in ("init.mp4", *(s.file for s in group)):
        data.extend(read_media_file(directory, name, MAX_INPUT - len(data)))
    probe = subprocess.run(["ffprobe", "-v", "quiet", "-max_alloc", str(MAX_INPUT), "-protocol_whitelist", "pipe", "-f", "mp4", "-select_streams", "a:0",
                            "-read_intervals", "%+#1", "-show_entries", "packet=pts_time",
                            "-of", "csv=p=0", "pipe:0"], input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=8, check=True)
    values = probe.stdout.decode().strip().splitlines()
    if not values:
        raise ValueError("No audio timestamp in this batch")
    pts = float(values[0].split(",")[0])
    if not math.isfinite(pts) or abs(pts) > 1e9:
        raise ValueError("Invalid audio timing")
    limit = min(32, sum(s.duration for s in group) + 2)
    audio = subprocess.run(["ffmpeg", "-nostdin", "-v", "quiet", "-max_alloc", str(MAX_INPUT), "-threads", "1", "-protocol_whitelist", "pipe", "-f", "mp4", "-i", "pipe:0",
                            "-map", "0:a:0", "-vn", "-ar", "16000", "-ac", "1", "-t", str(limit),
                            "-f", "f32le", "pipe:1"], input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=12, check=True)
    if isinstance(model, WhisperAPI):
        samples = array("f")
        samples.frombytes(audio.stdout)
        if sys.byteorder != "little":
            samples.byteswap()
    else:
        import numpy as np
        samples = np.frombuffer(audio.stdout, dtype="<f4")
    if len(samples) > 32 * 16000 + 1600:
        raise ValueError("Decoded audio exceeds sample limit")
    if not len(samples):
        raise ValueError("No decoded audio samples")
    remote = isinstance(model, WhisperAPI)
    finite = all(math.isfinite(value) for value in samples) if remote else bool(np.isfinite(samples).all())
    if not finite:
        raise ValueError("Invalid decoded audio samples")
    duration = len(samples) / 16000
    if remote:
        rms = math.sqrt(sum(float(value) ** 2 for value in samples) / len(samples))
        peak = max(abs(value) for value in samples)
    else:
        rms = float(np.sqrt(np.mean(samples.astype(np.float64) ** 2)))
        peak = float(np.max(np.abs(samples)))
    details.update(audio_seconds=round(duration, 2), audio_dbfs=round(20 * math.log10(max(rms, 1e-6)), 1))
    if rms < .0001 and peak < .001:
        details.update(stage="silent", inference_seconds=0, cues=0)
        return pts, []
    # Amplify quiet phone speech for recognition ONLY: no audio sent to the
    # audience changes. Cap gain and peak to avoid clipping or amplifying silence.
    gain = min(8.0, max(1.0, .08 / max(rms, 1e-6)), .98 / max(peak, 1e-6))
    if gain != 1:
        samples = array("f", (value * gain for value in samples)) if remote else np.ascontiguousarray(samples * gain, dtype=np.float32)
    # Short, pre-cut live windows do not need a second voice-activity gate.
    # The model's own no-speech rejection remains active; optional VAD is
    # retained for particularly noisy sources.
    details["stage"] = "transcribing"
    started = time.monotonic()
    segments, _ = model.transcribe(samples, language=None if language == "auto" else language,
                                   vad_filter=vad_filter, beam_size=1, condition_on_previous_text=False,
                                   temperature=0.0, no_speech_threshold=0.6, log_prob_threshold=-1.0,
                                   **({"vad_parameters": {"min_silence_duration_ms": 300}} if vad_filter else {}))
    cues = []
    for item in segments:
        a, b = float(item.start), float(item.end)
        # Whisper can return an end timestamp past the end of a short padded
        # chunk. Keep the real, overlapping portion rather than dropping the
        # entire spoken cue. Never render a cue beyond decoded audio.
        if math.isfinite(a) and math.isfinite(b) and b > 0 and a < duration:
            a, b = max(0, a), min(duration, b)
            text = str(item.text).strip()[:512]
            if b > a and text:
                cues.append((a, b, text))
        if len(cues) >= MAX_CUES:
            break
    details.update(stage="recognized" if cues else "no-speech",
                   inference_seconds=round(time.monotonic() - started, 2), cues=len(cues))
    return pts, cues


def pending_segments(directory, segments, last):
    """Never queue immutable, already-published VTT fragments for inference."""
    pending = [segment for segment in segments if segment.sequence > last]
    # Start after the newest finalized fragment (publication is sequential).
    for index in range(len(pending) - 1, -1, -1):
        if (directory / pending[index].subtitle).exists():
            return pending[index + 1:]
    return pending


def probe_capture(data_directory, model_factory=None):
    """One bounded, read-only diagnostic against recent complete live media.

    Only aggregate levels/timing/counts are returned. Model downloads are
    prohibited and temporary fragments are erased on exit.
    """
    root = Path(data_directory)
    settings = validate(json.loads((root / "settings.json").read_text()))
    options, connection = settings["audience_captions"], settings["whisper"]
    status = json.loads((root / "media" / "live.json").read_text())
    session = status.get("session", "")
    if not status.get("live") or not status.get("captions") or not re.fullmatch(r"[a-f0-9]{32}", session):
        raise ValueError("A caption-enabled broadcast must be live")
    directory = root / "media" / session
    _, segments = parse_playlist(read_media_file(directory, "encoder.m3u8", MAX_PLAYLIST_BYTES).decode("utf-8"))
    group, duration = [], 0
    for segment in reversed(segments):
        group.insert(0, segment)
        duration += segment.duration
        if duration >= options["speech_window"]:
            break
    if not group:
        raise ValueError("No complete audio fragments are available")
    names = ["init.mp4", *(segment.file for segment in group)]
    # Snapshot before loading a second model; the live relay may roll the
    # files out of its playlist while the diagnostic is running.
    with tempfile.TemporaryDirectory(prefix="ubuncast-caption-probe-") as temporary:
        snapshot = Path(temporary)
        remaining = MAX_INPUT
        for name in names:
            body = read_media_file(directory, name, remaining)
            remaining -= len(body)
            (snapshot / name).write_bytes(body)
        if connection["backend"] == "server" and model_factory is None:
            model = WhisperAPI(connection)
            model_name = connection["api_model"]
        else:
            if model_factory is None:
                os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
                os.environ["HF_HUB_OFFLINE"] = "1"
                from faster_whisper import WhisperModel
                model_factory = WhisperModel
            model_name = connection["local_model"] or options["model"]
            model = model_factory(model_name, device=options["device"],
                                  compute_type="int8" if options["device"] == "cpu" else "float16",
                                  cpu_threads=options["threads"], num_workers=1,
                                  download_root=str(root / "whisper-models"), local_files_only=True)
        details = {"model": model_name, "vad_filter": options["vad_filter"]}
        recognize(snapshot, group, model, options["language"], options["vad_filter"], details)
        return details


def worker(directory, options, models):
    def status(value):
        atomic_write(directory / "caption-status", value)

    def report(metrics):
        atomic_write(directory / "caption-worker-metrics.json", json.dumps(metrics, separators=(",", ":")))
    try:
        status("loading")
        connection = {**WHISPER_DEFAULTS, **options.get("whisper", {})}
        if connection["backend"] == "server":
            model = WhisperAPI(connection)
        else:
            os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
            if not options["download_model"]:
                os.environ["HF_HUB_OFFLINE"] = "1"
            from faster_whisper import WhisperModel
            model = WhisperModel(connection["local_model"] or options["model"], device=options["device"],
                                 compute_type="int8" if options["device"] == "cpu" else "float16",
                                 cpu_threads=options["threads"], download_root=str(models),
                                 local_files_only=not options["download_model"], num_workers=1)
        status("listening")
    except Exception as exc:
        report({"stage": "model-error", "error_type": type(exc).__name__})
        status("unavailable")
        return
    last = -1
    while True:
        try:
            _, segments = parse_playlist(read_media_file(directory, "encoder.m3u8", MAX_PLAYLIST_BYTES).decode("utf-8"))
            pending = pending_segments(directory, segments, last)
            if not pending:
                time.sleep(.25)
                continue
            # Skip stale windows after a slow model load (bounded live backlog).
            while len(pending) > 1 and sum(s.duration for s in pending[1:]) >= options["speech_window"] + options["delay_seconds"]:
                last = pending.pop(0).sequence
            group, total = [], 0
            for segment in pending:
                group.append(segment)
                total += segment.duration
                if total >= options["speech_window"]:
                    break
            if total < options["speech_window"] and time.time() - (directory / group[-1].file).stat().st_mtime < options["speech_window"]:
                time.sleep(.25)
                continue
            last = group[-1].sequence
            details = {"sequence": last}
            try:
                pts, cues = recognize(directory, group, model, options["language"],
                                      vad_filter=options.get("vad_filter", False), details=details)
                lower = 0
                for segment in group:
                    upper = lower + segment.duration
                    # Only drafts are written here; published objects never change.
                    if not (directory / segment.subtitle).exists():
                        atomic_write(directory / (segment.subtitle + ".draft"), vtt(pts, cues, lower, upper))
                    lower = upper
                report(details)
                status("listening")
            except Exception as exc:
                details.update(error_type=type(exc).__name__)
                report(details)
                status("degraded")
        except (OSError, ValueError):
            time.sleep(.25)


class AudienceCaptions:
    """Publication holds complete segments for a bounded time, never for the model."""
    def __init__(self, directory, options, transcode, models, start_worker=True):
        self.directory, self.options, self.transcode = directory, options, transcode
        self.seen = {}
        # Completion of the first fragment is not completion of the speech
        # batch. Reserve the time needed for its remaining context, then give
        # inference the configured processing allowance. Keep a fixed bounded
        # latency even if the recognizer is unavailable.
        segment = transcode["segment_seconds"]
        self.hold_seconds = options["delay_seconds"] + max(0, math.ceil(options["speech_window"] / segment) * segment - segment)
        self.published = {"with_cues": 0, "empty": 0, "missed_deadline": 0}
        self.process = None
        if start_worker:
            try:
                self.process = subprocess.Popen([sys.executable, "-m", "relay.audience_captions",
                                                 str(directory), str(models)],
                                                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                                stderr=subprocess.DEVNULL, start_new_session=True)
                # Credentials travel over a private pipe, never process arguments.
                try:
                    self.process.stdin.write(json.dumps(options).encode())
                finally:
                    self.process.stdin.close()
            except OSError:
                pass

    def stop(self):
        if self.process is not None and self.process.poll() is None:
            try:
                os.killpg(self.process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                self.process.wait(1)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(self.process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                self.process.wait(1)

    def state(self):
        try:
            state = read_media_file(self.directory, "caption-status", 64).decode("utf-8")
            if state in {"loading", "listening", "unavailable", "degraded"}:
                if self.process is not None and self.process.poll() is not None and state != "unavailable":
                    return "unavailable"
                return state
        except (OSError, ValueError):
            pass
        return "loading" if self.process is not None and self.process.poll() is None else "unavailable"

    def diagnostics(self):
        # Aggregate session counters only; never disclose transcribed text.
        result = {**self.published, "hold_seconds": self.hold_seconds}
        try:
            metrics = json.loads(read_media_file(self.directory, "caption-worker-metrics.json", 2048))
            if isinstance(metrics, dict):
                public_metrics = {}
                for key in ("sequence", "audio_seconds", "audio_dbfs", "inference_seconds", "cues"):
                    value = metrics.get(key)
                    if type(value) in (int, float) and abs(value) <= 1e12 and math.isfinite(value):
                        public_metrics[key] = value
                stage = metrics.get("stage")
                if isinstance(stage, str) and stage in {"decoding", "silent", "transcribing", "recognized", "no-speech", "decode-error", "inference-error", "model-error", "error"}:
                    public_metrics["stage"] = stage
                error_type = metrics.get("error_type")
                if isinstance(error_type, str) and error_type in {
                    "ValueError", "FileNotFoundError", "PermissionError", "OSError",
                    "RuntimeError", "TimeoutExpired", "CalledProcessError", "ImportError",
                    "ModuleNotFoundError", "MemoryError", "TypeError", "UnicodeDecodeError",
                    "LocalEntryNotFoundError", "HTTPError", "ConnectionError",
                }:
                    public_metrics["error_type"] = error_type
                result["worker"] = public_metrics
        except (OSError, ValueError):
            pass
        return result

    def publish(self, now=None):
        now = time.monotonic() if now is None else now
        try:
            raw = read_media_file(self.directory, "encoder.m3u8", MAX_PLAYLIST_BYTES).decode("utf-8")
            target, segments = parse_playlist(raw)
        except (OSError, ValueError):
            return False
        self.seen = {s.sequence: self.seen.get(s.sequence, now) for s in segments}
        eligible = [s for s in segments if now - self.seen[s.sequence] >= self.hold_seconds]
        if not eligible:
            return False
        selected = eligible[-self.transcode["window_segments"]:]
        # An empty subtitle segment keeps the media playable on failure/overload.
        for segment in selected:
            if not (self.directory / segment.file).is_file():
                return False
            final = self.directory / segment.subtitle
            draft = self.directory / (segment.subtitle + ".draft")
            if not final.exists():
                try:
                    content = read_media_file(self.directory, draft.name, MAX_SUBTITLE_BYTES).decode("utf-8")
                    if not content.startswith("WEBVTT"):
                        raise ValueError("Invalid caption draft")
                    outcome = "with_cues" if any(" --> " in line for line in content.splitlines()) else "empty"
                except (OSError, ValueError):
                    content, outcome = EMPTY, "missed_deadline"
                atomic_write(final, content)
                self.published[outcome] += 1
            draft.unlink(missing_ok=True)
        ended = "#EXT-X-ENDLIST" in raw and selected[-1] == segments[-1]
        for name, content in (("captions.m3u8", manifest(target, selected, True, ended)),
                              ("stream.m3u8", manifest(target, selected, False, ended))):
            path = self.directory / name
            if not path.exists() or read_media_file(self.directory, path.name, MAX_PLAYLIST_BYTES).decode("utf-8") != content:
                atomic_write(path, content)
        # FFmpeg removes old media; retain matching caption files only until the
        # same local retention boundary. Never grow a second unbounded cache.
        for path in self.directory.glob("segment_*.vtt*"):
            media = self.directory / (path.name.split(".vtt", 1)[0] + ".m4s")
            if not media.exists():
                path.unlink(missing_ok=True)
        return True


if __name__ == "__main__":
    worker(Path(sys.argv[1]), json.loads(sys.stdin.buffer.read(65536)), Path(sys.argv[2]))
