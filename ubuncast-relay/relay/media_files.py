"""Bounded reads of encoder/worker output; never follow media symlinks."""

import os
import stat

MAX_MEDIA_BYTES = 64 * 1024 * 1024
MAX_PLAYLIST_BYTES = 128 * 1024
MAX_SUBTITLE_BYTES = 256 * 1024


def read_media_file(directory, name, limit):
    """Read one regular file via a directory descriptor; fail closed on growth.

    The directory's ancestors are the private relay data root. Neither the
    session directory itself nor the named file may be a symbolic link.
    """
    if not name or name in {".", ".."} or "/" in name or "\\" in name:
        raise ValueError("Invalid media filename")
    parent = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        with os.fdopen(fd, "rb") as handle:
            info = os.fstat(handle.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
                raise ValueError("Media file exceeds limit or is not regular")
            # Allocate for the actual file plus one sentinel byte, not the
            # entire maximum for each small segment. Reject truncation/growth.
            data = handle.read(info.st_size + 1)
            if len(data) != info.st_size:
                raise ValueError("Media file changed during read")
            return data
    finally:
        os.close(parent)
