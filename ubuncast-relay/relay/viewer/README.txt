UbunCast Relay public viewer

Extract every file into the public folder of your static website, such as
https://watch.example.com/. This folder needs only static HTTP(S) hosting.
It does not need Python, PHP, Node, the relay server, or administrator keys.

viewer-config.json contains public playback URLs and appearance settings.
Export again from the dashboard after changing those settings. You may also
edit this public JSON file directly. Keep API keys out of the viewer files.

Video.js 8.24.2 is loaded from vendor/ when the installer has downloaded it;
otherwise the loader uses the pinned official Video.js CDN. Run
./run.sh vendor-player on the relay before exporting for local player assets.
Video.js includes HLS playback support; Safari can use native HLS.

With S3 delivery selected, all status, playlists and media come from the bucket
or its CDN. The public bucket URL must be publicly readable over HTTPS and
return CORS headers for this website's origin. Configure the CDN to bypass
caching of .m3u8 and live.json, including error responses. Immutable media
segments may be cached. No credentials are embedded in this folder.

Statistics are optional and disabled by default. When enabled, analytics_url
receives aggregate visit / play counts. It never controls media playback.

With local server delivery selected, the source URL points to the relay's public /media/
endpoint. That relay must remain reachable by viewers. Do not use localhost
as the public relay URL for a viewer hosted on a separate website.

Open this page through HTTP(S), not as a file:// URL. A click is required to
start playback; mobile browser autoplay policies are respected. This is live
HLS with a rolling window, not an on-demand recording archive.

The viewer's CC button toggles available caption/subtitle tracks after the
player discovers them. The selection is remembered across input changes.
The player resizes to the incoming video dimensions, whether landscape or
portrait. Updated relays advertise a per-broadcast master playlist so a
previous session cannot be reused by a cached global master. Use the Video.js captions menu to choose a language
or customize captions. Picture-in-Picture opens a floating video window on
supported browsers after video loads; its availability and whether captions
appear in that window depend on the browser. Audio-only feeds do not have PiP.

UbunCast Relay: MIT, Copyright (c) 2026 Tyeme Clifford.
Video.js: Apache-2.0, Copyright Brightcove, Inc. and contributors.
