"""Bounded native metadata/control replies; mirrored in the standalone Relay."""

import math
import os
import select
import subprocess
import time


OUTPUT_LIMIT = 1024 * 1024


class OutputLimitError(RuntimeError):
    pass


def bounded_lines(stream, limit=4096):
    """Drain oversized lines without exposing truncated credential fragments."""
    if type(limit) is not int or limit <= 0:
        raise ValueError("Use a positive diagnostic-line byte budget.")
    while line := stream.readline(limit + 1):
        if len(line) > limit:
            while line and not line.endswith(b"\n"):
                line = stream.readline(limit + 1)
            yield b"[oversized native diagnostic omitted]\n"
        else:
            yield line


def run_bounded(command, *, timeout, output_limit=OUTPUT_LIMIT, env=None, cwd=None, text=False, check=False):
    """Cap combined retained stdout/stderr and kill/reap on timeout or overflow.

    Intended for Linux control commands and file probes, not live audio pipes.
    Process creation and the child's own memory are outside these I/O bounds.
    """
    if (type(output_limit) is not int or output_limit <= 0 or type(timeout) not in (int, float)
            or not math.isfinite(timeout) or timeout <= 0):
        raise ValueError("Use positive native-command time and byte budgets.")
    process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, env=env, cwd=cwd, bufsize=0)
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
                    raise OutputLimitError("Native command output exceeded its safety limit.")
                output[descriptor].extend(chunk)
        remaining = deadline - time.monotonic()
        if remaining <= 0 and process.poll() is None:
            raise subprocess.TimeoutExpired(command, timeout)
        result = process.wait(timeout=max(.01, remaining))
        stdout, stderr = bytes(output[process.stdout.fileno()]), bytes(output[process.stderr.fileno()])
        if text:
            stdout, stderr = stdout.decode("utf-8", errors="replace"), stderr.decode("utf-8", errors="replace")
        if check and result:
            raise subprocess.CalledProcessError(result, command, output=stdout, stderr=stderr)
        return subprocess.CompletedProcess(command, result, stdout, stderr)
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
