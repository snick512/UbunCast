"""Format the track actually playing; lookahead and local paths are never shown."""


def now_playing_text(status, settings):
    options = settings["now_playing"]
    idle = options["idle_text"].strip()
    if not status or status.get("state") not in {"playing", "paused"}:
        return idle
    if status["state"] == "paused" and not options["show_when_paused"]:
        return idle
    current = status.get("current")
    if not current or (current.get("role") == "secondary" and not options["show_secondary"]):
        return idle
    title = " ".join(str(current.get("title") or "").split())[:512]
    artist = " ".join(str(current.get("artist") or "").split())[:512] if options["show_artist"] else ""
    track = " — ".join(part for part in (artist, title) if part)
    if not track:
        return idle
    return " ".join(part for part in (options["prefix"].strip(), track) if part)
