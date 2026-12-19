"""Video pressure may simplify pictures, but must preserve its media clock."""

import queue
import threading
import unittest

from ubuncast.media.frame_buffer import FrameBuffer


class FrameBufferTests(unittest.TestCase):
    def test_normal_pictures_remain_in_order(self):
        buffer = FrameBuffer(20, image_limit=8)
        frames = [bytes([number]) for number in range(6)]
        for frame in frames:
            buffer.put_nowait(frame)
        self.assertEqual([buffer.get(timeout=0) for _ in frames], frames)
        self.assertEqual(buffer.repeated, 0)

    def test_pressure_keeps_all_frame_ticks_with_bounded_images_and_latest_picture(self):
        buffer = FrameBuffer(150, image_limit=4)
        for number in range(150):
            buffer.put_nowait(bytes([number]))
            self.assertLessEqual(buffer.stored_images, 4)
        self.assertEqual(buffer.qsize(), 150)
        with self.assertRaises(queue.Full):
            buffer.put_nowait(b"overflow")
        frames = [buffer.get(timeout=0) for _ in range(150)]
        self.assertEqual(frames[:3], [b"\0", b"\1", b"\2"])
        self.assertTrue(all(frame == bytes([149]) for frame in frames[3:]))
        self.assertEqual(buffer.repeated, 146)
        self.assertEqual(buffer.qsize(), 0)
        self.assertEqual(buffer.stored_images, 0)
        with self.assertRaises(queue.Empty):
            buffer.get(timeout=.01)

    def test_waiting_writer_wakes_when_a_picture_arrives(self):
        buffer = FrameBuffer(10)
        received = []
        writer = threading.Thread(target=lambda: received.append(buffer.get(timeout=1)))
        writer.start()
        buffer.put_nowait(b"picture")
        writer.join(2)
        self.assertFalse(writer.is_alive())
        self.assertEqual(received, [b"picture"])


if __name__ == "__main__":
    unittest.main()
