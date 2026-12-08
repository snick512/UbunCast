"""Nonblocking Icecast mount title updates and radio-routed pad selection."""

import base64
from concurrent.futures import ThreadPoolExecutor
import copy
from pathlib import Path
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
import xml.etree.ElementTree as ET

from ..config import PLAYLIST_SOURCE_ID, has_audio
from ..security import redact
from .pad_timing import clean_tag


ICECAST_DESTINATIONS = ("icecast", "icecast_2")


def selected_title(settings, sources, pads, playlist=None):
    """Most recently started audible pad wins; repeats and seeks do not steal focus."""
    if settings["mode"] == "manual":
        return settings["manual_title"], "Manual title"
    kinds = ({"sample_pad", "video_pad"} if settings["mode"] in {"pads", "automatic"} else
             set() if settings["mode"] == "playlist" else {"sample_pad" if settings["mode"] == "audio_pad" else "video_pad"})
    candidates = []
    if playlist and settings["mode"] in {"playlist", "automatic"} and playlist.get("playing") and playlist.get("current") and playlist.get("state") == "playing":
        source = next((s for s in sources if s["id"] == PLAYLIST_SOURCE_ID), None)
        if source and not source["muted"] and source["settings"].get("radio", True):
            entry = playlist["current"]
            title, artist = clean_tag(entry["title"]), clean_tag(entry["artist"])
            candidates.append((playlist.get("started", 0), PLAYLIST_SOURCE_ID, 0,
                               f"{artist} - {title}" if artist else title, "Playlist player"))
    for source in sources:
        if source["kind"] not in kinds or source["muted"] or not has_audio(source) or not source["settings"].get("radio", True):
            continue
        for slot in pads.get(source["id"], []):
            if slot["state"] != "playing" or not slot.get("has_audio", False):
                continue
            pad = source["settings"]["pads"][str(slot["number"])]
            title, artist = clean_tag(slot.get("title", "")), clean_tag(slot.get("artist", ""))
            if title:
                title = f"{artist} - {title}" if artist else title
            else:
                title = pad["label"] or Path(pad["path"]).stem.removeprefix("builtin:")
            candidates.append((slot.get("started", 0), source["id"], slot["number"], clean_tag(title),
                               f"{source['name']} · Pad {slot['number']}"))
    if not candidates:
        return settings["idle_title"], "No eligible playback · idle title"
    winner = max(candidates)
    return winner[3], winner[4]


class MetadataError(ValueError):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise MetadataError("Icecast redirected the title update. Use the server's direct address.")


def send_title(profile, title):
    """Use the mount source account, not a second admin password or stream restart."""
    if profile["codec"] not in {"mp3", "aac"}:
        raise MetadataError("Live title updates require an MP3 or AAC Icecast mount; Ogg/Opus uses in-stream metadata.")
    scheme = "https" if profile["tls"] else "http"
    query = urlencode({"mount": profile["mount"], "mode": "updinfo", "charset": "UTF-8", "song": title})
    url = f"{scheme}://{profile['host']}:{profile['port']}/admin/metadata?{query}"
    credentials = base64.b64encode(f"{profile['username']}:{profile['password']}".encode("utf-8")).decode("ascii")
    request = Request(url, headers={"Authorization": "Basic " + credentials, "Accept": "application/xml", "User-Agent": "UbunCast"})
    opener = build_opener(ProxyHandler({}), NoRedirect())
    try:
        with opener.open(request, timeout=3) as response:
            body = response.read(32769)
    except HTTPError as exc:
        exc.close()
        if exc.code in {401, 403}:
            raise MetadataError("Icecast refused the title update. Check the mount's source account permissions.") from None
        if exc.code == 404:
            raise MetadataError("The Icecast mount is not active or the metadata endpoint was not found.") from None
        raise MetadataError(f"Icecast returned HTTP {exc.code} for the title update.") from None
    except (URLError, OSError, TimeoutError):
        raise MetadataError("Could not reach Icecast for the title update; retrying while the stream is active.") from None
    if len(body) > 32768 or b"<!DOCTYPE" in body.upper() or b"<!ENTITY" in body.upper():
        raise MetadataError("Icecast returned an invalid title-update response.")
    try:
        result = ET.fromstring(body)
    except ET.ParseError:
        raise MetadataError("Icecast did not return a valid title-update confirmation.") from None
    if result.findtext(".//return") != "1":
        message = clean_tag(result.findtext(".//message", "Server rejected the metadata update."))
        raise MetadataError(redact(message, {"icecast": profile}))


class IcecastMetadata:
    """At most one in-flight job per server, with coalescing and bounded retry."""

    def __init__(self):
        self.lock = threading.Lock()
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="icecast-title")
        self.closed = False
        self.targets = {key: {"wanted": None, "accepted": None, "future": None, "job": None,
                              "profile": {}, "retry_at": 0.0, "attempt": 0, "last_request": -10.0,
                              "state": "disabled", "error": "", "last_title": ""}
                        for key in ICECAST_DESTINATIONS}

    def reconcile(self, config, sources, pads, outputs, playlist=None):
        title, origin = selected_title(config["metadata"], sources, pads, playlist)
        with self.lock:
            if self.closed:
                return self._snapshot(config, title, origin)
            now = time.monotonic()
            for key, target in self.targets.items():
                profile = config[key]
                future = target["future"]
                if future is not None and future.done():
                    target["future"] = None
                    try:
                        future.result()
                    except Exception as exc:
                        if target["job"] == target["wanted"]:
                            target["error"] = redact(exc, {"icecast": target["profile"], "icecast_2": profile})
                            target["attempt"] = min(target["attempt"] + 1, 6)
                            target["retry_at"] = now + min(30, 2 ** (target["attempt"] - 1))
                            target["state"] = "retrying"
                    else:
                        if target["job"] == target["wanted"]:
                            target["accepted"] = target["job"]
                            target["last_title"] = target["job"][-1]
                            target["error"] = ""
                            target["attempt"] = 0
                            target["state"] = "updated"
                output = outputs.get(key, {})
                if not config["modules"]["icecast"] or not config["metadata"]["enabled"] or not config["metadata"]["destinations"][key]:
                    state, error = "disabled", ""
                elif output.get("state") != "active":
                    state, error = "waiting", "Start this Icecast stream to send its title."
                elif profile["codec"] not in {"mp3", "aac"}:
                    state, error = "unsupported", "Ogg/Opus needs in-stream metadata. Choose MP3 or AAC for live title updates."
                elif not profile["host"] or not profile["password"]:
                    state, error = "waiting", "Configure this Icecast server in Broadcast destinations."
                else:
                    state, error = "", ""
                if state:
                    target.update(wanted=None, accepted=None, state=state, error=error, attempt=0, retry_at=0)
                    if target["future"] is not None:
                        target["future"].cancel()
                    continue
                identity = tuple(profile[field] for field in ("host", "port", "mount", "username", "password", "tls", "codec"))
                wanted = (identity, output.get("session"), title)
                if target["wanted"] != wanted:
                    target.update(wanted=wanted, retry_at=0, attempt=0, error="", state="pending")
                if target["accepted"] == wanted:
                    target["state"] = "updated"
                    continue
                if target["future"] is not None or now < target["retry_at"] or now - target["last_request"] < 1:
                    continue
                target["profile"] = copy.deepcopy(profile)
                target["job"] = wanted
                target["accepted"] = None
                target["future"] = self.pool.submit(send_title, target["profile"], title)
                target["last_request"] = now
                target["state"] = "updating"
            return self._snapshot(config, title, origin)

    def _snapshot(self, config, title, origin):
        return {"enabled": config["metadata"]["enabled"], "mode": config["metadata"]["mode"], "title": title, "origin": origin,
                "destinations": [{"id": key, "name": config[key]["label"],
                                  **{field: target[field] for field in ("state", "error", "last_title")}}
                                 for key, target in self.targets.items()]}

    def close(self):
        with self.lock:
            self.closed = True
        self.pool.shutdown(wait=True, cancel_futures=True)
