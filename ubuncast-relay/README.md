# UbunCast Relay

An independent Python server that receives your studio's RTMP feed, records MP4 broadcasts, transcodes into web-ready HLS, and optionally pushes that live output to S3 compatible storage. A separate **Video.js** viewer can live on any static website and play directly from the selected bucket.

**0.5.1 · MIT · © 2026 Tyeme Clifford**

**[Mobile browser broadcaster](relay/broadcaster/README.md)** ·
**[MP4 recording](#record-incoming-streams-as-mp4)** ·
**[Install](#install-and-start)**

For the security review, fixed findings, deployment requirements, and audit commands,
see the repository's [security policy and audit](../SECURITY.md). When copying this
standalone directory for deployment, retain a copy of that audit with your release evidence.

Everything for this application lives in `ubuncast-relay/`. Copy this directory to another Linux server to run it independently. It does not import, install or change the UbunCast desktop application.

```mermaid
flowchart TD
    Studio["UbunCast / RTMP broadcaster"] --> Relay["Python receiver + FFmpeg"]
    Relay --> Bucket["S3 bucket / CDN"]
    Bucket --> Viewer["Video.js on your public domain"]
    Relay --> Local["Optional local HLS viewer"]
```

## Install and start

Use Linux, Python **3.11+**, FFmpeg with **libx264 / AAC**, and ffprobe. The Python server has no mandatory third-party packages. FFmpeg does the encoding; no GPU is required. MySQL uses an optional PyMySQL driver. The installer creates its own virtual environment and downloads a pinned Video.js **8.24.2** distribution and license for local hosting. It does not need Node or a JavaScript build step.

```bash
cd ubuncast-relay
sudo apt install python3 python3-venv ffmpeg
./install.sh
./run.sh serve
```

Choose an administrator password when prompted, then open **http://127.0.0.1:8788/**. Configuration and databases default to this application's private `data/` directory. The RTMP receiver listens on **0.0.0.0:1935**; the administrator web server binds to loopback by default. Streaming starts only when an authenticated publisher sends media.

For a different data directory, use the same `--data-dir /path` on installation and launch:

```bash
./install.sh --data-dir /var/lib/ubuncast-relay
./run.sh serve --data-dir /var/lib/ubuncast-relay
```

The chosen directory must already be writable by your service account. `--no-vendor` skips the player download. If downloads are unavailable, the viewer uses the pinned official CDN; run `./run.sh vendor-player` later and export again to host the player locally. `./run.sh init` resets the administrator password locally. For unattended setup, `init --password-stdin` and installer `--password-stdin` read one password line from standard input; do not put passwords in command arguments.

## Connect UbunCast

1. In **RTMP input**, set the server's reachable hostname / IP, RTMP port and application name; save. At home, forward that TCP port through your router. A relay behind CGNAT needs a reachable host or a VPN / tunnel that carries TCP.
2. Select **Reveal connection details**. A server URL looks like `rtmp://relay.example.com:1935/live`; the generated private key is separate.
3. In UbunCast's **Studio settings → RTMP → Server 1 or Server 2**, paste the URL and key. Select that destination and start it.
4. The receiver first reports **Preparing broadcast**, then **Live** after complete HLS output exists. Use **Overview → Open viewer** to check playback.

The desktop should show **Connecting…** while the remote connection opens. Its **Connection timeout** is configurable for each destination in **Studio settings → RTMP**, with a 15-second default. A failed destination displays the connection or publishing error directly in **Broadcast destinations**. If an older desktop immediately reports **Encoder cannot keep up**, update and restart it; earlier versions could fill their raw-video queue before a remote handshake finished. If the updated desktop times out, check the receiver's listening port, firewall and any router port forwarding. Use the RTMP address shown by the dashboard; the HTTPS dashboard / viewer address is a separate service.

The Python receiver validates the application and stream key **before** starting FFmpeg. It accepts one desktop publisher plus one enabled mobile publisher, refusing a second publisher in the same input slot. It remains available for the next stream after disconnects. The supported ingest is classic unencrypted RTMP with AVC / H.264 video and AAC audio, as sent by UbunCast / FFmpeg / OBS. It implements the simple handshake, AMF0 commands, chunk sizes and headers, extended timestamps, ACKs and ping responses. RTMP playback, encrypted RTMP, enhanced RTMP and aggregate messages are not implemented. Use a private network / VPN or a TLS TCP proxy if the RTMP connection needs transport encryption.

For a running feed, the desktop's **Stream buffer** absorbs short encoder or upload stalls, with a 3-second default. Audio is preserved while video can briefly repeat pictures to catch up without changing its clock. Watch the **Buffered** indicator in Broadcast destinations. Increase the buffer for occasional interruptions; reduce bitrate, resolution or FPS if it keeps filling. A persistent overload stops only that destination and reports which buffer filled.

## Broadcast from an iPhone or Android browser

The separate **UbunCast Mobile** page lives at **`/broadcast/`**, with its own
[source directory and setup guide](relay/broadcaster/README.md). It has camera /
microphone preview, audio-only mode, front / rear switching, mute, mobile-data
quality presets, status and dark / light themes. It is independent of the
desktop mobile console.

Enable **Mobile input** in the relay dashboard, set a separate publishing
password, configure LAN / VPN / source-IP restrictions and trusted reverse
proxies, then save. Open the relay's HTTPS `/broadcast/` address on the phone.
Mobile publishing is **disabled by default** and defaults to LAN / VPN sources
when enabled. Public / allowlisted access is an explicit administrator choice.

If the phone reports a secure media connection failure, check the HTTPS
proxy's WebSocket route as described in the
[mobile troubleshooting guide](relay/broadcaster/README.md#if-the-secure-media-connection-fails).
The dashboard can load even when the proxy rejects WebSocket upgrades.

A desktop and a mobile publisher can stay connected together. Mobile media takes
priority when ready; the desktop stays in standby and automatically resumes at
its live position when mobile stops or times out. Native mobile RTMP apps use
the separate mobile application and key, with the same network / priority rules.
HLS preparation delay applies during handovers, which create separate recording
sessions. See the mobile guide for resource limits, proxy setup and phone
foreground / lock-screen behavior.

## Record incoming streams as MP4

Open **Recordings** in the administrator dashboard. Choose **Automatically on every stream** to record whenever an authenticated broadcaster connects, or keep the default **Manual controls** and use **Start recording** while connected. **Disabled** prevents recording. Save these settings between broadcasts. Manual recording starts at the next incoming video keyframe; **Stop and combine** finishes a recording while the live stream continues. Publisher disconnects and receiver shutdown also finish recording. Reconnecting creates a separate archive.

The relay copies the original H.264 / AAC packets into **fragmented MP4 parts** without another encode. Choose incoming video and audio, or audio only, independently of the HLS broadcast mode. Parts default to **15 minutes**, configurable from 1 to 240 minutes. Video splits follow the broadcaster's keyframes, so actual lengths can be slightly longer. Use a regular keyframe interval in the broadcaster. A separate recording worker has a bounded 16 MiB / 512-item queue; recording errors stop that recording while live HLS continues.

When recording stops, its parts combine in the background into one regular MP4, with its playback index at the front. **Saved broadcasts → Download MP4** appears when the file is **Ready**. Stream copy reads media from disk instead of loading the whole broadcast into Python memory. Combining is serialized; at most four recording / combine jobs can be outstanding. Parts are deleted after the complete MP4 is published successfully. Downloads support byte ranges and require an administrator session. Recordings are private, separate from HLS cache cleanup, and are never uploaded through live S3 delivery or included in the viewer ZIP.

Media lives under `<data-dir>/recordings/<recording-id>/`, defaulting to `data/recordings/`. Use the existing `--data-dir` option to place relay data on another disk. Settings stay in private JSON; searchable recording history uses SQLite and participates in the optional MySQL / MariaDB migration.

| Storage setting | Default / behavior |
| --- | --- |
| Recording storage limit | 10,240 MB, separate from the rolling HLS cache |
| Keep disk space free | 256 MB; recording stops when this reserve is reached |
| Delete completed recordings after | 0 days keeps them until you delete them |
| Delete oldest completed recordings when needed | Off; enable to allow automatic removal for capacity / free space |

Limits are checked about twice per second; a burst / muxer buffer can briefly exceed them. **Combining temporarily needs approximately the archive's size in additional free space**, plus the reserve. Leave room for both parts and the final download. If combining fails, parts remain with a visible error. Free space or raise the saved limits, then select **Combine again**. Only completed recordings qualify for automatic age / capacity deletion. Active recordings and interrupted parts are preserved. **Delete** permanently removes the selected archive and its saved parts.

After an unclean restart, unfinished records show **Needs attention**. **Combine again** recovers readable parts; empty / unreadable parts are excluded with a visible warning. An interrupted fragment may have lost unflushed media, so a recovered download may be incomplete. Normal shutdown waits for recording / combining. The supplied service allows five minutes before a forced shutdown; increase that allowance for very large archives on slow disks.

## Set up S3 compatible delivery

In **S3 delivery**, choose **S3 compatible storage**, enter these values, then save:

| Setting | What to enter |
| --- | --- |
| API endpoint | Provider's HTTPS S3 endpoint, such as `https://us-east-1.linodeobjects.com` |
| Signing region | Region specified by your provider, matching that endpoint |
| Bucket | An existing bucket, such as `my-broadcasts` |
| Broadcast prefix | A dedicated folder, such as `ubuncast-live`; use a different prefix for every relay |
| Access / secret key | A key limited to writing, reading if needed, and deleting this prefix |
| Addressing | Path style by default; select virtual host if required by your provider |
| Public bucket URL | Public bucket root, such as `https://my-broadcasts.us-east-1.linodeobjects.com`, or the CDN URL for that root |

Select **Test saved S3 connection**. The test writes and deletes one random, small text object under the configured prefix. It does not require listing all your buckets and does not prove anonymous browser access. Temporary security tokens are supported for the generic S3 profile. Expiring tokens must be renewed by the administrator before expiration; automatic cloud-role credential discovery is not implemented.

For public playback:

1. Allow public **GetObject** for the broadcast prefix through your bucket policy / CDN, or select **public-read ACL** where the provider supports object ACLs. API upload access and anonymous playback access are separate permissions.
2. In **Public viewer**, enter the public viewer origin, such as `https://watch.example.com`.
3. Allow cross-origin **GET** and **HEAD** from that origin on the bucket or CDN. **Download policy templates** provides JSON examples. The **Replace bucket CORS policy** action replaces all existing bucket CORS rules and asks you to confirm that scope. It needs bucket-level CORS permission. Merge the downloaded template manually if the bucket already serves other applications.
4. Configure any CDN to bypass caching for **`.m3u8`**, **`live.json`** and their error responses. They are uploaded with `Cache-Control: no-store`. Unique `.m4s` and `init.mp4` objects can be cached immutably.
5. Save the selected delivery destination, then export the viewer ZIP. Open it at the actual viewer domain and check playback.

Akamai / Linode endpoint classes differ: the provider currently documents bucket CORS support for legacy E0 / E1 endpoints. If your endpoint cannot supply the necessary CORS response, use a CDN / proxy that can, and put that HTTPS origin in **Public bucket URL**. Check your actual region and endpoint instead of assuming every Linode location has the same features.

No bucket, permission, DNS or public deployment is created automatically. Keys remain in the private settings file; neither the viewer ZIP nor uploaded status files contain credentials.

## Separate public viewer

In **Public viewer**, set the title, welcome text, default theme, accent and public origins. Save and select **Download viewer ZIP**. Extract the whole ZIP into the public folder of your chosen static host, including `viewer-config.json`, scripts, styles and the local `vendor/` files if present. The host may be on a completely different machine or provider.

With S3 selected, the viewer reads **status, playlists and media directly from the bucket / CDN**. It does not depend on the relay's web server for playback. It handles live / offline transitions and new broadcast sessions, uses Video.js HLS playback with native Safari support, respects click-to-play rules, and provides keyboard-accessible controls and a dark / light toggle. HTTPS viewer pages require HTTPS playback URLs. Clients are modern browsers on Android, iPhone / iPad, macOS, Windows and Linux; actual device playback still needs to be checked on your target devices.

With local delivery selected, the viewer reads the relay's public `/media/` origin. Set a reachable **Public relay URL** and a **Public viewer origin** for CORS before exporting. Localhost is only usable by viewers on the same machine. A source-tree viewer is not a complete configured export; use the ZIP.

Optional aggregate visit / play counts are off by default. When enabled, the viewer sends counts to the relay, independently of playback. No visitor IPs or identifiers are stored. Counts cover requests reaching that endpoint and do not measure S3 bandwidth or exact concurrent viewers. Set the external viewer origin to allow those requests. If you want bucket-only browser traffic, leave statistics disabled.

## Encoding, latency and retention

Default output is one H.264 / AAC rendition, capped at 720 pixels high, 30 FPS, 2,500 kbps video and 128 kbps audio. **Transcoding** exposes CPU preset, thread count, dimensions, bitrates, segment length, live-window size and local cache limits. Select **Audio only · radio** to discard video and publish AAC HLS. Optional stream maps also allow an audio-only feed in video mode. Encoding changes apply between broadcasts.

Output uses **fragmented MP4 HLS**, with `init.mp4`, `.m4s` fragments, a rolling media playlist and a stable `live.m3u8` master playlist. Unique session directories prevent fragments from an old stream being reused after reconnects. Keyframes align with segment boundaries. Ordinary HLS has several segments of end-to-end latency; this is not sub-second / low-latency HLS. There is one quality rendition, with no automatic adaptive bitrate ladder.

Completed fragments upload **before** the media playlist, which uploads **before** the master playlist and online status. Partial `.tmp` files are excluded. Upload failures back off and retry the newest complete playlist rather than building an unbounded backlog. A slow or unavailable bucket may interrupt remote playback; local encoding continues within its cache budget. The online heartbeat expires in the viewer if a server crashes.

Old local segments and sessions expire automatically. Reaching the local size limit stops the encoder visibly rather than filling the drive indefinitely; choose enough space for the bitrate and retention window. Cleanup can temporarily exceed the limit by the current fragment / cleanup interval. Remote cleanup uses a persistent receipt ledger and only removes this relay's uploads after the retention grace period. It does not enumerate or delete unrelated bucket objects. Retention must cover at least twice the live playlist window. Upload deletion failures are retried. Disable deletion to retain media, but retained fragments do not form a complete on-demand archive and storage then grows; use **Recordings** for a complete MP4 download. Existing bucket versioning / lifecycle rules may retain billed previous versions; configure them with your provider.

## Host the relay

For a public server, place HTTPS in front of the loopback dashboard. Example Caddy configuration is in `deploy/Caddyfile.example`; a service template is in `deploy/ubuncast-relay.service`. Replace its account, installation path, data directory and domain before enabling it.

```bash
./run.sh serve --public-url https://relay.example.com
```

The reverse proxy must preserve the `Host` header. The origin must match the configured URL. To expose HTTP on a trusted LAN instead, use `--host 0.0.0.0 --public-url http://YOUR-LAN-IP:8788`. Web host / port changes are launch options; other settings are in the dashboard. Permit RTMP TCP 1935 for broadcasters and HTTPS TCP 443 for administrators / local-origin viewers. With S3 selected, viewers do not connect to the RTMP host. The built-in web server is bounded and suitable for administration and small local audiences; use bucket / CDN delivery for larger audiences.

Passwords use salted scrypt hashes. Administrator sessions expire, mutation requests require CSRF and origin checks, login attempts are limited, and the dashboard never sends saved cloud secrets back to the browser. Private data is mode 0700 and settings are mode 0600. These permissions protect files at rest through the OS; secrets are not encrypted with a separate key. Stream-key reveal is an explicit authenticated action. Reset the password with the process stopped so existing in-memory sessions end.

## Performance and hardware

See the [December 23 desktop and Relay capacity assessment](../docs/performance/UbunCast-Capacity-Assessment-2026-12-23.md) and [raw benchmark results](../docs/performance/UbunCast-Benchmark-Results-2026-12-23.json) for measured encoding costs, server sizing, bandwidth and theoretical viewer limits. Results cover commit `270691d`; concurrent viewer counts and Whisper server performance were not measured.

## Optional MySQL / MariaDB

Run `./install.sh --mysql`, create an empty database, then enter its connection in **Database** and save. Pause the receiver, select **Import all SQLite tables**, and confirm. Events, aggregate usage, upload receipts, broadcast history and recording history are imported together. Recording media remains on disk. A nonempty target is refused. A SQLite backup remains beside the original database. The server then uses MySQL; it never requires MySQL for default operation. If activation fails after the target commit, SQLite remains active; inspect / clear the dedicated target before retrying. Reverse migration is not included.

## Check and test

```bash
./run.sh diagnose
python3 -m unittest discover -s tests -v
bash -n install.sh run.sh
```

Tests exercise RTMP publishing, rejected keys, publisher isolation, real FFmpeg HLS encoding / decoding, audio-only output, reconnects, HTTP authentication / CSRF / CORS, export privacy, ordered S3 publication, signed requests against an emulated S3 service, retention and failure recovery. Recording checks cover actual MP4 splitting / assembly / decoding, manual starts at keyframes, audio-only archives, private ranged downloads, storage limits, retention and interrupted-file recovery. They use temporary directories. If the environment blocks sockets, HTTP / RTMP handlers and S3 requests use in-memory transports, and the two actual TCP integration tests are explicitly skipped. JavaScript behavior tests use an optional system JavaScriptCore runtime and skip if unavailable. No cloud account or public stream is needed. Real S3 provider credentials and physical mobile-device tests are separate deployment checks.

## References and third-party notices

- [FFmpeg HLS muxer](https://ffmpeg.org/ffmpeg-formats.html#hls-2) and [FFmpeg RTMP implementation](https://www.ffmpeg.org/doxygen/trunk/rtmpproto_8c_source.html).
- [Video.js 8 installation / distribution](https://legacy.videojs.org/getting-started/) and [HTTP streaming](https://github.com/videojs/http-streaming). Video.js is Apache-2.0; its license accompanies vendored downloads.
- [Amazon S3 Signature V4](https://docs.aws.amazon.com/AmazonS3/latest/API/sig-v4-authenticating-requests.html), [S3 CORS configuration](https://docs.aws.amazon.com/AmazonS3/latest/userguide/ManageCorsUsing.html), and [Akamai Object Storage CORS](https://techdocs.akamai.com/cloud-computing/docs/cors-policies-and-object-storage).

FFmpeg and optional PyMySQL remain separately installed dependencies with their own licenses. The RTMP receiver and S3 signing code here are independent implementations; no FFmpeg source is copied into this package.


### Desktop mobile recording

In **Mobile input → Desktop mobile recordings**, generate a dedicated key and configure the Desktop app’s Mobile recording settings. The authenticated desktop receives original mobile H.264/AAC packets independently of the public HLS player or the Relay MP4 recorder. Rotation or disabling desktop access discards queued media and clears the phone's recording request without stopping Relay's independent recorder. Phone logout affects only that browser's publisher. See the [setup guide](../docs/mobile-recording.md) and [security audit](../SECURITY.md).


## Live audience captions (optional)

Install the relay's optional local recognizer with `./install.sh --captions`
(combine with `--mysql` if needed). In the administrator dashboard, open
**Audience captions** between broadcasts. Enable captions independently of
mobile/relay recording, choose the source (mobile only or all inputs), model,
language, CPU/CUDA, recognition threads and whether model downloads are allowed.
The default is disabled. Cached models are stored in the relay data directory
under `whisper-models/`; the relay otherwise requires explicit permission to
download a model. Speech is processed locally in the default local mode.

Under **Audience captions → Whisper setup**, choose **Local Whisper** or
**Existing Whisper API server**. Local mode uses the **Local Whisper model**
selector above. Server mode uses the **Server model name** picker: choose a
suggestion or type the exact model ID installed on your server. Set the server
API URL (for example `http://127.0.0.1:8000/v1`), optional Bearer API key and
request timeout. An origin or complete `/audio/transcriptions` URL also works.
Localhost refers to the Relay computer. Use HTTP on trusted local networks and
HTTPS elsewhere. A blank key field keeps its saved value; **Remove saved API
key** clears it for a server without authentication.

The server must support OpenAI-compatible multipart audio transcription with
`response_format=verbose_json`. The Relay sends 16 kHz mono WAV windows, uses
returned segment timestamps and accepts plain JSON `text` timed over the window.
Server mode needs no local faster-whisper, NumPy or model installation, and ignores
local model / device / thread / download settings. The selected API is the only
transcription destination; failure never switches to another service. Requests
have a timeout and response-size limit, skip environment proxies and reject
redirects. The settings API hides the key, error reporting redacts it, and the
worker receives it through a private pipe. The desktop's Whisper selection is
independent of these Relay settings.

Set **Speech context window** (2–12 seconds, default 4) and **Additional audience
delay** (0–15 seconds, default 5). The worker groups finished HLS fragments for
recognition; the effective window rounds up to the next fragment. Publication
holds media for the configured recognition allowance plus time for the remaining
segments of the speech context. This fixed, bounded hold prevents the first
fragment in each batch from spending its recognition allowance waiting for audio.
Existing encoding, HLS and player buffering add their own latency.
If a model is unavailable, overloaded or late, the relay publishes an empty
subtitle segment and continues playing. Increase the delay or use a smaller
local model if cues arrive too late. The relay status shows model loading,
recognition, degraded or unavailable. The administrator also sees per-session
counts of fragments with recognized text, fragments where no speech was recognized,
and fragments that missed their publication deadline, plus the effective hold.
This distinguishes an empty caption rendition from a subtitle display problem. The latest worker batch
also reports decoded audio duration, input level (dBFS), inference time, cue
count and an error type, without exposing speech or credentials. Short live
audio batches use Whisper's own silence rejection by default, with optional
extra voice-activity filtering in the dashboard. Quiet microphone input is
gain-adjusted only for recognition; broadcast audio is unchanged. The worker
skips finalized fragments so it can catch up instead of wasting inference time.

For an end-to-end recognition diagnostic, speak while the mobile broadcast is
live, then run `./run.sh caption-probe --data-dir ./data` (use the running relay's
actual data directory). This reads a recent complete live audio window and
uses the configured recognizer without modifying the relay's settings. Local
mode uses installed cached weights without downloading anything; server mode
sends the window to the saved API using its selected model. It prints only audio
levels, timing and cue counts, never the transcript or API key. Run it once for
diagnosis only: a second local model may briefly use additional CPU/GPU and memory.

An HLS subtitle rendition provides a selectable **Auto-generated captions**
track in compatible players (the existing Video.js player / native controls).
Caption appearance uses the player/browser capabilities, not burned-in pixels.
Audio-only broadcasts also receive subtitle segments. Avoid selecting all inputs
if your desktop already broadcasts burned-in captions. Download an updated
viewer export for the caption-availability note; the new subtitle rendition is
advertised by the media master playlist itself.

Local and S3-compatible delivery both publish WebVTT segments before manifests.
Each new broadcast now advertises its own session-specific master playlist
in live.json; the viewer uses it when present, retaining compatibility with
the older global master. This keeps portrait/landscape and caption track
selection tied to the actual input session. Clear any CDN rules that cache
mutable HLS manifests or status responses.
If captions are set to Mobile only, a desktop fallback has no relay-generated
caption track by design; the administrator status distinguishes an excluded
desktop input from disabled captions and model errors.
Use the existing public media CORS and cache settings; do not cache live
playlists, and allow `.vtt` GET/HEAD. Captions are public wherever the broadcast is
public and follow the normal media retention. No permanent transcription history
or desktop cue-upload endpoint is provided yet. Delayed playback follows a new
session on input takeover; final late cues may be omitted when a source ends.
