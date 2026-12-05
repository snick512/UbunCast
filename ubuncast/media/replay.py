"""Disk-backed rolling, closed MPEG-TS segments with a bounded manifest."""

from dataclasses import dataclass
import csv
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading

from ..security import redact


@dataclass
class Segment:
    path: Path
    start: float
    end: float
    size: int


class ReplayRing:
    def __init__(self, directory, options):
        self.directory, self.options = Path(directory), dict(options)
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.segments = {}
        self.lock = threading.RLock()

    def refresh(self):
        with self.lock:
            try:
                with (self.directory / "index.csv").open(newline="") as handle:
                    entries = list(csv.reader(handle))
            except OSError:
                entries = []
            for row in entries:
                if len(row) != 3:
                    continue
                path = self.directory / Path(row[0]).name
                if not path.name.startswith("part-") or path.suffix != ".ts":
                    continue
                try:
                    start, end = float(row[1]), float(row[2])
                    if end <= start:
                        continue
                    self.segments[path.name] = Segment(path, start, end, path.stat().st_size)
                except (ValueError, OSError):
                    continue
            segments = sorted(self.segments.values(), key=lambda s: s.start)
            total = sum(s.size for s in segments)
            end = segments[-1].end if segments else 0
            for segment in segments:
                over_time = self.options["mode"] in {"seconds", "both"} and end - segment.start > self.options["seconds"]
                over_size = self.options["mode"] in {"megabytes", "both"} and total > self.options["megabytes"] * 1024 * 1024
                if not over_time and not over_size:
                    break
                segment.path.unlink(missing_ok=True)
                total -= segment.size
                self.segments.pop(segment.path.name, None)

    def status(self):
        with self.lock:
            segments = list(self.segments.values())
            return {"seconds": round(sum(s.end - s.start for s in segments), 1),
                    "megabytes": round(sum(s.size for s in segments) / (1024 * 1024), 1),
                    "segments": len(segments)}

    def save(self, destination, config):
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        # Copies protect the selected snapshot from concurrent pruning and stop.
        with tempfile.TemporaryDirectory(prefix="ubuncast-export-") as temporary:
            snapshot = Path(temporary)
            with self.lock:
                segments = sorted(self.segments.values(), key=lambda s: s.start)
                if not segments:
                    raise ValueError("Replay is warming up. Wait for the first complete segment.")
                for segment in segments:
                    shutil.copyfile(segment.path, snapshot / segment.path.name)
            listing = snapshot / "concat.txt"
            listing.write_text("".join(f"file '{s.path.name}'\n" for s in segments))
            partial = destination.with_name(destination.stem + ".partial" + destination.suffix)
            command = [config["encoder"]["ffmpeg"], "-hide_banner", "-loglevel", "error", "-nostdin",
                       "-y", "-f", "concat", "-safe", "1", "-i", str(listing), "-map", "0:a:0"]
            if not config["replay"]["audio_only"]:
                command += ["-map", "0:v:0"]
            command += ["-c", "copy", "-avoid_negative_ts", "make_zero", str(partial)]
            try:
                result = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=120)
                if result.returncode:
                    raise RuntimeError(redact(result.stderr.decode(errors="replace"), config))
                partial.replace(destination)
            finally:
                partial.unlink(missing_ok=True)
        return destination

    def cleanup(self):
        with self.lock:
            shutil.rmtree(self.directory, ignore_errors=True)
            self.segments.clear()
