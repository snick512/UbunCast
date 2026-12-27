"""Optional Linux virtual microphone, fed only by the finished Main mix."""

from __future__ import annotations

from collections import deque
import os
import select
import shlex
import shutil
import subprocess
import sys
import threading
import time
import uuid


SINK_NAME = "ubuncast_main"
SOURCE_NAME = "ubuncast"
DEVICE_NAME = "UbunCast"
BLOCK_BYTES = 960 * 2 * 4  # The shared 20 ms, stereo float32 mixer clock.
CONTROL_OUTPUT_LIMIT = 1024 * 1024  # Combined stdout / stderr for one pactl call.


def _run_control(command, *, timeout=3, env=None, output_limit=CONTROL_OUTPUT_LIMIT):
    """Read a native control response with both a time and a byte budget."""
    process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, env=env, bufsize=0)
    output = {process.stdout.fileno(): bytearray(), process.stderr.fileno(): bytearray()}
    readers = list(output)
    deadline, size = time.monotonic() + timeout, 0
    try:
        while readers:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(command, timeout)
            ready, _, _ = select.select(readers, [], [], min(.1, remaining))
            for descriptor in ready:
                chunk = os.read(descriptor, min(65536, output_limit - size + 1))
                if not chunk:
                    readers.remove(descriptor)
                    continue
                size += len(chunk)
                if size > output_limit:
                    raise RuntimeError("Audio cable control output exceeded its safety limit.")
                output[descriptor].extend(chunk)
        remaining = deadline - time.monotonic()
        if remaining <= 0 and process.poll() is None:
            raise subprocess.TimeoutExpired(command, timeout)
        result = process.wait(timeout=max(.01, remaining))
        return subprocess.CompletedProcess(command, result,
            output[process.stdout.fileno()].decode("utf-8", errors="replace"),
            output[process.stderr.fileno()].decode("utf-8", errors="replace"))
    finally:
        try:
            if process.poll() is None:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
                process.wait(timeout=1)
        finally:
            process.stdout.close()
            process.stderr.close()


class _Cancelled(Exception):
    pass


class AudioCable:
    """Own the virtual devices and playback process on one control / I/O worker.

    The mixer only offers bytes to a bounded queue. Device creation, pipe writes
    and removal never run on the mixer or GUI thread. Disabling invalidates the
    current generation immediately, including a partially completed startup.
    """

    def __init__(self):
        self._condition = threading.Condition()
        self._blocks = deque(maxlen=5)
        self._thread = None
        self._closed = self._enabled = False
        self._generation = 0
        self._owner = "ubuncast.owner=" + uuid.uuid4().hex
        self._state, self._error = "off", ""
        self._dropped = 0

    def configure(self, enabled):
        with self._condition:
            if self._closed:
                return
            if enabled == self._enabled and self._state != "failed":
                return
            self._enabled = enabled
            self._generation += 1
            self._blocks.clear()
            self._state, self._error = ("starting" if enabled else "stopping"), ""
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name="audio-cable", daemon=True)
                self._thread.start()
            self._condition.notify_all()

    def offer_audio(self, data):
        with self._condition:
            if not self._enabled or self._state != "active":
                return
            if len(self._blocks) == self._blocks.maxlen:
                self._dropped += 1
            self._blocks.append(data)

    def status(self):
        with self._condition:
            return {"enabled": self._enabled, "state": self._state, "name": DEVICE_NAME,
                    "error": self._error, "dropped_blocks": self._dropped}

    def close(self):
        with self._condition:
            self._closed, self._enabled = True, False
            self._generation += 1
            self._blocks.clear()
            self._condition.notify_all()
        if self._thread:
            self._thread.join()  # All native operations have bounded timeouts.

    def _current(self, generation):
        with self._condition:
            return not self._closed and self._enabled and generation == self._generation

    @staticmethod
    def _pactl(*arguments):
        try:
            result = _run_control(["pactl", *arguments], timeout=3,
                                  env={**os.environ, "LC_ALL": "C"})
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("The audio server did not respond. Check PipeWire / PulseAudio and try again.") from exc
        if result.returncode:
            detail = result.stderr.strip()[-600:]
            raise RuntimeError("Cannot configure the audio cable. Check PipeWire / PulseAudio. " + detail)
        return result.stdout.strip()

    def _load(self, modules, module, marker, *arguments):
        identifier = self._pactl("load-module", module, marker, *arguments)
        if not identifier.isascii() or not identifier.isdecimal():
            raise RuntimeError("The audio server did not return a module identifier.")
        modules.append((identifier, module, marker))

    def _create_devices(self, modules, generation):
        if not sys.platform.startswith("linux"):
            raise RuntimeError("Audio cable currently requires Linux with PipeWire / PulseAudio.")
        if not all(shutil.which(name) for name in ("pactl", "pacat")):
            raise RuntimeError("Install pulseaudio-utils (pactl and pacat), then apply Audio cable settings again.")
        for kind, name in (("sinks", SINK_NAME), ("sources", SOURCE_NAME)):
            if not self._current(generation):
                raise _Cancelled()
            for line in self._pactl("list", "short", kind).splitlines():
                fields = line.split()
                if len(fields) > 1 and fields[1] == name:
                    raise RuntimeError("An UbunCast audio device already exists. Disable the other UbunCast audio cable "
                                       "or remove the leftover device before trying again.")
        # Mark both devices as filters so desktop device-switch policies can
        # distinguish them from newly plugged-in physical microphones / speakers.
        for module, marker, properties in (
            ("module-null-sink", "sink_name=" + SINK_NAME,
             'sink_properties="device.description=UbunCast-Main device.class=filter"'),
            ("module-remap-source", "source_name=" + SOURCE_NAME,
             'source_properties="device.description=UbunCast device.class=filter"')):
            if not self._current(generation):
                raise _Cancelled()
            self._load(modules, module, marker,
                       *(["master=" + SINK_NAME + ".monitor", "remix=no"] if module == "module-remap-source" else []),
                       "format=float32le", "rate=48000", "channels=2", "channel_map=front-left,front-right",
                       properties[:-1] + " " + self._owner + '"')

    @staticmethod
    def _start_process():
        return subprocess.Popen(
            ["pacat", "--playback", "--raw", "--format=float32le", "--rate=48000", "--channels=2",
             "--channel-map=front-left,front-right", "--latency-msec=60", "--process-time-msec=20",
             "--device=" + SINK_NAME, "--client-name=" + DEVICE_NAME, "--stream-name=Main", "--volume=65536"],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, bufsize=0)

    def _stream(self, process, generation):
        os.set_blocking(process.stdin.fileno(), False)
        os.set_blocking(process.stderr.fileno(), False)
        pending, errors, blocked_since = memoryview(b""), b"", None
        error_pipe_open = True
        while self._current(generation):
            if not pending:
                with self._condition:
                    if self._blocks:
                        pending = memoryview(self._blocks.popleft())
                        blocked_since = time.monotonic()
            readable, writable, _ = select.select([process.stderr] if error_pipe_open else [],
                                                 [process.stdin] if pending else [], [], .02)
            if readable:
                chunk = os.read(process.stderr.fileno(), 4096)
                error_pipe_open = bool(chunk)
                errors = (errors + chunk)[-2000:]
            if process.poll() is not None:
                raise RuntimeError(errors.decode(errors="replace").strip() or "Audio cable disconnected. Apply its settings to reconnect.")
            if writable:
                try:
                    count = os.write(process.stdin.fileno(), pending)
                    pending = pending[count:]
                except BlockingIOError:
                    pass
            if pending and time.monotonic() - blocked_since > 1:
                raise RuntimeError("Audio cable stopped accepting sound. Check the audio server and try again.")

    def _owns_arguments(self, arguments, marker):
        """Require an exact, unambiguous device name and ownership property."""
        try:
            values = shlex.split(arguments)
            key = marker.split("=", 1)[0]
            if key not in {"sink_name", "source_name"}:
                return False
            if [item for item in values if item.startswith(key + "=")] != [marker]:
                return False
            property_key = "sink_properties=" if key == "sink_name" else "source_properties="
            properties = [item[len(property_key):] for item in values if item.startswith(property_key)]
            if len(properties) != 1:
                return False
            owners = [item for item in shlex.split(properties[0]) if item.startswith("ubuncast.owner=")]
            return owners == [self._owner]
        except ValueError:
            return False

    def _cleanup(self, process, modules):
        problems = []
        if process:
            try:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=1)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=1)
            except (OSError, subprocess.TimeoutExpired) as exc:
                problems.append(str(exc))
            finally:
                process.stdin.close()
                process.stderr.close()
        if modules:
            try:
                # A restarted server can recycle numeric IDs. Never unload an
                # unrelated device that now occupies an old module identifier.
                current = {}
                for line in self._pactl("list", "short", "modules").splitlines():
                    fields = line.split("\t")
                    if len(fields) >= 3:
                        current[fields[0]] = (fields[1], fields[2])
                for identifier, module, marker in reversed(modules):
                    actual = current.get(identifier)
                    if actual and actual[0] == module and self._owns_arguments(actual[1], marker):
                        try:
                            self._pactl("unload-module", identifier)
                        except (RuntimeError, OSError) as exc:
                            problems.append(str(exc))
            except (RuntimeError, OSError) as exc:
                problems.append(str(exc))
        return "; ".join(problems)

    def _run(self):
        generation = 0
        while True:
            with self._condition:
                self._condition.wait_for(lambda: self._closed or generation != self._generation)
                if self._closed:
                    self._state = "off"
                    return
                generation = self._generation
                if not self._enabled:
                    self._state = "failed" if self._error else "off"
                    continue
                self._dropped = 0
            modules, process, problem = [], None, ""
            try:
                self._create_devices(modules, generation)
                if not self._current(generation):
                    raise _Cancelled()
                process = self._start_process()
                with self._condition:
                    if self._current(generation):
                        self._state = "active"
                self._stream(process, generation)
            except _Cancelled:
                pass
            except (RuntimeError, OSError, ValueError) as exc:
                problem = str(exc)
            finally:
                cleanup_error = self._cleanup(process, modules)
                with self._condition:
                    self._blocks.clear()
                    if generation == self._generation:
                        self._state, self._error = "failed", problem or cleanup_error or "Audio cable stopped. Try again."
                    elif cleanup_error:
                        # A disabled cable can still need attention after a
                        # server-side cleanup failure; keep that error visible.
                        self._state, self._error = "failed", cleanup_error
