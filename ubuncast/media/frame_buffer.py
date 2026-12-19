"""Bounded video catch-up without changing the fixed-rate input clock."""

from collections import deque
import queue
import threading


class FrameBuffer:
    """Repeat a recent picture under pressure while retaining every frame tick.

    Keeping only a few distinct images bounds raw-video memory independently
    of the allowed stall duration. Audio is buffered separately, without drops.
    A full timeline raises Full so a persistent overload cannot grow forever.
    """

    def __init__(self, maxsize, image_limit=8):
        if maxsize < 1 or image_limit < 1:
            raise ValueError("Frame buffer limits must be positive.")
        self.maxsize = maxsize
        self.image_limit = min(maxsize, image_limit)
        self._images = deque()
        self._frames = 0
        self._condition = threading.Condition()
        self.repeated = 0

    def put_nowait(self, data):
        with self._condition:
            if self._frames >= self.maxsize:
                raise queue.Full
            if len(self._images) >= self.image_limit:
                _, count = self._images[-1]
                self._images[-1] = data, count + 1
                self.repeated += 1
            else:
                self._images.append((data, 1))
            self._frames += 1
            self._condition.notify()

    def get(self, timeout=None):
        with self._condition:
            if not self._condition.wait_for(lambda: self._frames > 0, timeout):
                raise queue.Empty
            data, count = self._images[0]
            if count == 1:
                self._images.popleft()
            else:
                self._images[0] = data, count - 1
            self._frames -= 1
            return data

    def qsize(self):
        with self._condition:
            return self._frames

    @property
    def stored_images(self):
        with self._condition:
            return len(self._images)
