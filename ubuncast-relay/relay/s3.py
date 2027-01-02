"""Small S3 REST client using AWS Signature V4. No cloud SDK is required."""

from datetime import datetime, timezone
import base64
import hashlib
import hmac
import json
import re
import time
from urllib import error, parse, request
from xml.etree import ElementTree as ET

from .media_files import MAX_MEDIA_BYTES, MAX_PLAYLIST_BYTES, MAX_SUBTITLE_BYTES, read_media_file
from .xml_security import parse_xml

def media_cache_control(retention_seconds):
    # Local deletion does not recall copies from browsers or CDNs. Keep
    # freshness short and require validation instead of allowing year-long reuse.
    return f"public, max-age={min(60, retention_seconds)}, must-revalidate"


class S3Error(RuntimeError):
    pass


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # Never forward signed credentials to a redirect destination.


def signed_headers(method, url, body, settings, extra=None, now=None):
    """Sign the exact escaped S3 object path, without normalizing its slashes."""
    now = now or datetime.now(timezone.utc)
    stamp, day = now.strftime("%Y%m%dT%H%M%SZ"), now.strftime("%Y%m%d")
    parsed = parse.urlsplit(url)
    payload = hashlib.sha256(body).hexdigest()
    headers = {"host": parsed.netloc, "x-amz-date": stamp, "x-amz-content-sha256": payload}
    headers.update({key.lower(): str(value).strip() for key, value in (extra or {}).items()})
    if settings.get("session_token"):
        headers["x-amz-security-token"] = settings["session_token"]
    keys = sorted(headers)
    canonical_headers = "".join(key + ":" + " ".join(headers[key].split()) + "\n" for key in keys)
    query = "&".join(parse.quote(k, safe="-_.~") + "=" + parse.quote(v, safe="-_.~")
                     for k, v in sorted(parse.parse_qsl(parsed.query, keep_blank_values=True)))
    canonical = "\n".join((method, parsed.path or "/", query, canonical_headers, ";".join(keys), payload))
    scope = f"{day}/{settings['region']}/s3/aws4_request"
    to_sign = "AWS4-HMAC-SHA256\n" + stamp + "\n" + scope + "\n" + hashlib.sha256(canonical.encode()).hexdigest()
    key = ("AWS4" + settings["secret_key"]).encode()
    for part in (day, settings["region"], "s3", "aws4_request"):
        key = hmac.new(key, part.encode(), hashlib.sha256).digest()
    signature = hmac.new(key, to_sign.encode(), hashlib.sha256).hexdigest()
    headers["authorization"] = (f"AWS4-HMAC-SHA256 Credential={settings['access_key']}/{scope}, "
                                f"SignedHeaders={';'.join(keys)}, Signature={signature}")
    return headers


class S3:
    def __init__(self, settings):
        self.settings = settings
        self.label = settings.get("label", "S3")
        self.opener = request.build_opener(NoRedirect)

    def url(self, key="", query=""):
        endpoint = parse.urlsplit(self.settings["endpoint"])
        bucket = self.settings["bucket"]
        host = bucket + "." + endpoint.netloc if self.settings["addressing"] == "virtual" else endpoint.netloc
        raw_path = "/" + (bucket + "/" if self.settings["addressing"] == "path" else "") + key
        return parse.urlunsplit((endpoint.scheme, host, parse.quote(raw_path, safe="/-_.~"), query, ""))

    def call(self, method, key="", body=b"", headers=None, query=""):
        url = self.url(key, query)
        headers = dict(headers or {})
        if method == "PUT":
            headers["Content-MD5"] = base64.b64encode(hashlib.md5(body, usedforsecurity=False).digest()).decode()
        signed = signed_headers(method, url, body, self.settings, headers)
        req = request.Request(url, data=body if method == "PUT" else None, headers=signed, method=method)
        try:
            with self.opener.open(req, timeout=5) as response:
                result = response.read(1024 * 1024 + 1)
                if len(result) > 1024 * 1024:
                    raise S3Error("S3 response exceeded its byte limit.")
                return result
        except error.HTTPError as exc:
            code = "RequestFailed"
            try:
                root = parse_xml(exc.read(8193), max_bytes=8192)
                candidate = root.findtext("Code") or code
                if re.fullmatch(r"[A-Za-z0-9_-]{1,80}", candidate):
                    code = candidate
            except ET.ParseError:
                pass
            finally:
                exc.close()
            raise S3Error(f"{self.label} returned HTTP {exc.code} ({code}). Check endpoint, region and bucket permissions.") from None
        except (error.URLError, OSError, TimeoutError):
            raise S3Error(f"{self.label} connection failed. Check the endpoint and network connection.") from None

    def put(self, key, body, content_type, mutable=False):
        headers = {"Content-Type": content_type, "Cache-Control": "no-store, max-age=0" if mutable else media_cache_control(self.settings["retention_seconds"])}
        if self.settings["public_read"]:
            headers["x-amz-acl"] = "public-read"
        self.call("PUT", key, body, headers)

    def delete(self, key):
        self.call("DELETE", key)

    def test(self):
        # Test actual scoped object permissions, rather than requiring ListAllBuckets.
        import secrets
        key = self.settings["prefix"] + "/connection-test-" + secrets.token_hex(8) + ".txt"
        self.put(key, b"UbunCast Relay connection test\n", "text/plain", mutable=True)
        self.delete(key)

    def cors(self, origin):
        root = ET.Element("CORSConfiguration", xmlns="http://s3.amazonaws.com/doc/2006-03-01/")
        rule = ET.SubElement(root, "CORSRule")
        for tag, value in (("ID", "ubuncast-relay-viewer"), ("AllowedOrigin", origin),
                           ("AllowedMethod", "GET"), ("AllowedMethod", "HEAD"), ("AllowedHeader", "*"),
                           ("ExposeHeader", "ETag"), ("ExposeHeader", "Content-Length"), ("MaxAgeSeconds", "300")):
            ET.SubElement(rule, tag).text = value
        # The dashboard makes the bucket-wide replacement explicit before this action.
        self.call("PUT", body=ET.tostring(root), headers={"Content-Type": "application/xml"}, query="cors=")


def references(text):
    """Accept only the filenames generated by our HLS encoder."""
    if len(text.encode("utf-8")) > MAX_PLAYLIST_BYTES:
        raise ValueError("HLS playlist exceeds limit.")
    files = []
    for line in text.splitlines():
        if line.startswith("#EXT-X-MAP:"):
            match = re.search(r'URI="([^"]+)"', line)
            if not match or match[1] != "init.mp4":
                raise ValueError("Unexpected HLS initialization filename.")
            files.append(match[1])
        elif line and not line.startswith("#"):
            if not re.fullmatch(r"segment_[0-9]+\.m4s", line):
                raise ValueError("Unexpected HLS segment filename.")
            files.append(line)
    if len(files) > 101 or len(set(files)) != len(files):
        raise ValueError("Unexpected HLS playlist references.")
    if not files or "init.mp4" not in files or len(files) < 2:
        raise ValueError("Waiting for the first complete HLS segment.")
    return files


def master_playlist(session, bandwidth=3000000, caption_language=None, relative=False):
    # One media rendition; the optional independent WebVTT track is selectable.
    prefix = "" if relative else session + "/"
    result = "#EXTM3U\n#EXT-X-VERSION:7\n"
    if caption_language is not None:
        language = "und" if caption_language == "auto" else caption_language
        if not re.fullmatch(r"[a-z]{2,3}", language):
            raise ValueError("Invalid caption language")
        result += (f'#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="speech",NAME="Auto-generated captions",'
                   f'LANGUAGE="{language}",DEFAULT=NO,AUTOSELECT=YES,FORCED=NO,URI="{prefix}captions.m3u8"\n')
    result += f"#EXT-X-STREAM-INF:BANDWIDTH={bandwidth}"
    if caption_language is not None:
        result += ',SUBTITLES="speech"'
    return result + f"\n{prefix}stream.m3u8\n"


class Publisher:
    def __init__(self, settings, store, client=None, bandwidth=3000000):
        self.settings, self.store = settings, store
        self.client = client or S3(settings)
        self.bandwidth = bandwidth
        self.target = hashlib.sha256((settings["endpoint"] + "|" + settings["bucket"] + "|" + settings["addressing"]).encode()).hexdigest()
        self.last_playlist, self.last_status = None, None
        self.protected = set()

    def key(self, relative):
        return self.settings["prefix"] + "/" + relative

    def sync(self, directory, text, status, caption_language=None):
        session = directory.name
        if not re.fullmatch(r"[a-f0-9]{32}", session):
            raise ValueError("Invalid HLS session.")
        files = references(text)
        subtitle_text = None
        if caption_language is not None:
            subtitle_text = read_media_file(directory, "captions.m3u8", MAX_PLAYLIST_BYTES).decode("utf-8")
            subtitles = [line for line in subtitle_text.splitlines() if line and not line.startswith("#")]
            expected = [name.replace(".m4s", ".vtt") for name in files if name.endswith(".m4s")]
            if subtitles != expected:
                raise ValueError("Caption playlist does not match media")
            files += subtitles
        protected = {self.key(session + "/" + name) for name in files}
        # Media always commits before either playlist. A failed PUT leaves the previous playlist intact.
        for name in files:
            key = self.key(session + "/" + name)
            if not self.store.has_upload(key, self.target):
                body = read_media_file(directory, name, MAX_SUBTITLE_BYTES if name.endswith(".vtt") else MAX_MEDIA_BYTES)
                self.client.put(key, body, "video/mp4" if name == "init.mp4" else "text/vtt; charset=utf-8" if name.endswith(".vtt") else "video/iso.segment")
                self.store.uploaded(key, len(body), self.target)
        identity = (session, text, subtitle_text, caption_language)
        if identity != self.last_playlist:
            if subtitle_text is not None:
                key = self.key(session + "/captions.m3u8")
                body = subtitle_text.encode()
                self.client.put(key, body, "application/vnd.apple.mpegurl", mutable=True)
                self.store.uploaded(key, len(body), self.target)
            key = self.key(session + "/stream.m3u8")
            body = text.encode()
            self.client.put(key, body, "application/vnd.apple.mpegurl", mutable=True)
            self.store.uploaded(key, len(body), self.target)
            # A unique session path prevents CDN/browser caches of the global
            # master from silently keeping the viewer on the previous input.
            key = self.key(session + "/master.m3u8")
            body = master_playlist(session, self.bandwidth, caption_language, relative=True).encode()
            if not self.store.has_upload(key, self.target):
                self.client.put(key, body, "application/vnd.apple.mpegurl", mutable=True)
                self.store.uploaded(key, len(body), self.target)
            self.client.put(self.key("live.m3u8"), master_playlist(session, self.bandwidth, caption_language).encode(), "application/vnd.apple.mpegurl", mutable=True)
            self.last_playlist = identity
        self.protected = protected | {self.key(session + "/stream.m3u8"), self.key(session + "/master.m3u8")}
        if subtitle_text is not None:
            self.protected.add(self.key(session + "/captions.m3u8"))
        self.status(status)

    def status(self, status):
        body = json.dumps(status, separators=(",", ":")).encode()
        if body != self.last_status:
            self.client.put(self.key("live.json"), body, "application/json", mutable=True)
            self.last_status = body

    def cleanup(self):
        if not self.settings["delete_expired"]:
            return
        cutoff = time.time() - self.settings["retention_seconds"]
        rows = self.store.query("SELECT object_key FROM uploads WHERE at < ? AND target=? LIMIT 100", (cutoff, self.target))
        for row in rows:
            key = row["object_key"]
            # The ledger records only this application's completed uploads. Never scan a bucket.
            owned = re.fullmatch(re.escape(self.settings["prefix"]) + r"/[a-f0-9]{32}/(?:init\.mp4|(?:master|stream|captions)\.m3u8|segment_[0-9]+\.(?:m4s|vtt))", key)
            if key not in self.protected and owned:
                self.client.delete(key)
                self.store.query("DELETE FROM uploads WHERE object_key=? AND target=?", (key, self.target))
