import csv
from pathlib import Path
import tempfile
import unittest

from ubuncast.media.replay import ReplayRing


class ReplayTests(unittest.TestCase):
    def make_ring(self, directory, mode, seconds=5, megabytes=2):
        ring = ReplayRing(directory, {"mode": mode, "seconds": seconds, "megabytes": megabytes})
        with (Path(directory) / "index.csv").open("w", newline="") as handle:
            writer = csv.writer(handle)
            for n in range(4):
                name = f"part-{n:09}.ts"
                (Path(directory) / name).write_bytes(b"x" * (1024 * 1024))
                writer.writerow([name, n * 2, n * 2 + 2])
        return ring

    def test_time_limit_discards_oldest_and_never_deletes_active_segment(self):
        with tempfile.TemporaryDirectory() as directory:
            ring = self.make_ring(directory, "seconds")
            active = Path(directory) / "part-000000004.ts"
            active.write_bytes(b"still being written")
            ring.refresh()
            self.assertEqual(ring.status()["seconds"], 4)
            self.assertFalse((Path(directory) / "part-000000000.ts").exists())
            self.assertTrue(active.exists())
            ring.refresh()  # Old manifest entries cannot resurrect pruned files.
            self.assertEqual(ring.status()["segments"], 2)

    def test_size_and_combined_limits(self):
        for mode in ("megabytes", "both"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                ring = self.make_ring(directory, mode, megabytes=1)
                ring.refresh()
                self.assertEqual(ring.status()["megabytes"], 1)
                self.assertEqual(ring.status()["segments"], 1)
                ring.cleanup()
                self.assertFalse(Path(directory).exists())


if __name__ == "__main__":
    unittest.main()
