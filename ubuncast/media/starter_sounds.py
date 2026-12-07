"""Portable references to the original sounds shipped with UbunCast."""

from functools import lru_cache
import json
from pathlib import Path


AUDIO_ASSETS = Path(__file__).resolve().parents[1] / "assets" / "audio"
BUILTIN_PREFIX = "builtin:"


@lru_cache(maxsize=1)
def sound_catalog():
    return tuple(json.loads((AUDIO_ASSETS / "catalog.json").read_text(encoding="utf-8")))


def pad_media_path(value):
    """Resolve only known bundled files; ordinary user files stay where they are."""
    if value.startswith(BUILTIN_PREFIX):
        filename = value[len(BUILTIN_PREFIX):]
        if filename not in {sound["file"] for sound in sound_catalog()}:
            raise ValueError("Unknown built-in sound. Choose a starter sound or a local file.")
        return AUDIO_ASSETS / filename
    return Path(value).expanduser().resolve()


def add_starter_sounds(pads):
    """Fill empty, unlabelled slots without replacing user assignments or duplicates."""
    added = 0
    for sound in sound_catalog():
        reference = BUILTIN_PREFIX + sound["file"]
        if any(pad["path"] == reference for pad in pads.values()):
            continue
        empty = next((pad for pad in pads.values() if not pad["path"] and not pad["label"]), None)
        if empty is None:
            break
        empty.update(path=reference, label=f"{sound['role']} · {sound['title']} ({sound['seconds']}s)")
        added += 1
    return added
