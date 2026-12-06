# UbunCast Relay

An independent Python server that receives your studio's RTMP feed, transcodes it into web-ready HLS, and optionally pushes that live output to S3 compatible storage or **Cloudflare R2**. A separate **Video.js** viewer can live on any static website and play directly from the selected bucket.

**0.2.0 · MIT · © 2026 Tyeme Clifford**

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

The Python receiver validates the application and stream key **before** starting FFmpeg. It accepts one publisher and refuses a second one. It remains available for the next stream after disconnects. The supported ingest is classic unencrypted RTMP with AVC / H.264 video and AAC audio, as sent by UbunCast / FFmpeg / OBS. It implements the simple handshake, AMF0 commands, chunk sizes and headers, extended timestamps, ACKs and ping responses. RTMP playback, encrypted RTMP, enhanced RTMP and aggregate messages are not implemented. Use a private network / VPN or a TLS TCP proxy if the RTMP connection needs transport encryption.

## Set up S3 compatible delivery

In **Delivery · S3 / R2**, choose **S3 compatible storage**, enter these values, then save:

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

## Simplified Cloudflare R2 setup

In **Delivery · S3 / R2**, choose **Cloudflare R2**. The R2 form uses Cloudflare's field names:

| Field | Value from Cloudflare |
| --- | --- |
| Account ID | The 32-character ID from R2 Overview |
| Bucket name | Your existing bucket's name |
| Access Key ID | The R2 API token confirmation screen |
| Secret Access Key | The same confirmation screen; Cloudflare displays this secret once |
| Custom Domain / Public Development URL | The HTTPS public address from the bucket's Settings, without a folder path |

Create an R2 API token through **R2 object storage → Overview → Manage API Tokens**, with **Object Read & Write** scoped to this bucket. Enter the resulting S3 credential pair in the form. No additional Cloudflare bearer token is needed.

The application derives the upload endpoint and sets signing region `auto`. Expand **Broadcast folder, jurisdiction and retention** if your bucket uses EU, US or FedRAMP jurisdiction; otherwise leave **Default**. The R2 form needs no region or ACL settings. Uploads and cleanup share the generic S3 pipeline's ordering, retries and retention.

For public playback, connect a **Custom Domain** in the bucket's Settings. Its rate-limited `r2.dev` **Public Development URL** is suitable for testing. Enter that public address here; the authenticated S3 API endpoint cannot serve as a public viewer URL.

Save, then **Test saved R2 connection**. Set and save **Public viewer → Public viewer origin**, download **R2 CORS JSON**, and paste the array into Cloudflare's **bucket Settings → CORS Policy → JSON** editor. Review or merge existing rules before saving. The optional **Replace R2 bucket CORS policy** action requires bucket-configuration permissions, such as **Admin Read & Write**, and replaces every CORS rule in the bucket. Configure CORS in Cloudflare to keep using bucket-scoped object credentials.

Set Cloudflare Cache Rules to bypass `.m3u8` and `live.json`, including cached errors; immutable fragments may be cached. Purge cached responses after CORS changes so the new headers take effect. Re-export the Video.js viewer after selecting R2; playback and status URLs then use its saved public domain.

Only one delivery destination is active. **Local server only** switches off bucket delivery. S3 and R2 retain separate profiles, and existing S3 installations keep their provider on upgrade. Test buttons check the saved profile without changing the active destination. Blank key fields keep saved credentials; each profile has its own removal action. Disconnect the broadcaster before changing providers.

Cloudflare references: [credentials](https://developers.cloudflare.com/r2/api/tokens/), [S3 compatibility](https://developers.cloudflare.com/r2/api/s3/api/), [public domains](https://developers.cloudflare.com/r2/buckets/public-buckets/), and [CORS](https://developers.cloudflare.com/r2/buckets/cors/).

## Separate public viewer

In **Public viewer**, set the title, welcome text, default theme, accent and public origins. Save and select **Download viewer ZIP**. Extract the whole ZIP into the public folder of your chosen static host, including `viewer-config.json`, scripts, styles and the local `vendor/` files if present. The host may be on a completely different machine or provider.

With S3 or R2 selected, the viewer reads **status, playlists and media directly from the bucket / CDN**. It does not depend on the relay's web server for playback. It handles live / offline transitions and new broadcast sessions, uses Video.js HLS playback with native Safari support, respects click-to-play rules, and provides keyboard-accessible controls and a dark / light toggle. HTTPS viewer pages require HTTPS playback URLs. Clients are modern browsers on Android, iPhone / iPad, macOS, Windows and Linux; actual device playback still needs to be checked on your target devices.

With local delivery selected, the viewer reads the relay's public `/media/` origin. Set a reachable **Public relay URL** and a **Public viewer origin** for CORS before exporting. Localhost is only usable by viewers on the same machine. A source-tree viewer is not a complete configured export; use the ZIP.

Optional aggregate visit / play counts are off by default. When enabled, the viewer sends counts to the relay, independently of playback. No visitor IPs or identifiers are stored. Counts cover requests reaching that endpoint and do not measure S3 bandwidth or exact concurrent viewers. Set the external viewer origin to allow those requests. If you want bucket-only browser traffic, leave statistics disabled.

## Encoding, latency and retention

Default output is one H.264 / AAC rendition, capped at 720 pixels high, 30 FPS, 2,500 kbps video and 128 kbps audio. **Transcoding** exposes CPU preset, thread count, dimensions, bitrates, segment length, live-window size and local cache limits. Select **Audio only · radio** to discard video and publish AAC HLS. Optional stream maps also allow an audio-only feed in video mode. Encoding changes apply between broadcasts.

Output uses **fragmented MP4 HLS**, with `init.mp4`, `.m4s` fragments, a rolling media playlist and a stable `live.m3u8` master playlist. Unique session directories prevent fragments from an old stream being reused after reconnects. Keyframes align with segment boundaries. Ordinary HLS has several segments of end-to-end latency; this is not sub-second / low-latency HLS. There is one quality rendition, with no automatic adaptive bitrate ladder.

Completed fragments upload **before** the media playlist, which uploads **before** the master playlist and online status. Partial `.tmp` files are excluded. Upload failures back off and retry the newest complete playlist rather than building an unbounded backlog. A slow or unavailable bucket may interrupt remote playback; local encoding continues within its cache budget. The online heartbeat expires in the viewer if a server crashes.

Old local segments and sessions expire automatically. Reaching the local size limit stops the encoder visibly rather than filling the drive indefinitely; choose enough space for the bitrate and retention window. Cleanup can temporarily exceed the limit by the current fragment / cleanup interval. Remote cleanup uses a persistent receipt ledger and only removes this relay's uploads after the retention grace period. It does not enumerate or delete unrelated bucket objects. Retention must cover at least twice the live playlist window. Upload deletion failures are retried. Disable deletion to retain media, but retained fragments do not form a complete on-demand archive and storage then grows. Existing bucket versioning / lifecycle rules may retain billed previous versions; configure them with your provider.

## Host the relay

For a public server, place HTTPS in front of the loopback dashboard. Example Caddy configuration is in `deploy/Caddyfile.example`; a service template is in `deploy/ubuncast-relay.service`. Replace its account, installation path, data directory and domain before enabling it.

```bash
./run.sh serve --public-url https://relay.example.com
```

The reverse proxy must preserve the `Host` header. The origin must match the configured URL. To expose HTTP on a trusted LAN instead, use `--host 0.0.0.0 --public-url http://YOUR-LAN-IP:8788`. Web host / port changes are launch options; other settings are in the dashboard. Permit RTMP TCP 1935 for broadcasters and HTTPS TCP 443 for administrators / local-origin viewers. With S3 or R2 selected, viewers do not connect to the RTMP host. The built-in web server is bounded and suitable for administration and small local audiences; use bucket / CDN delivery for larger audiences.

Passwords use salted scrypt hashes. Administrator sessions expire, mutation requests require CSRF and origin checks, login attempts are limited, and the dashboard never sends saved cloud secrets back to the browser. Private data is mode 0700 and settings are mode 0600. These permissions protect files at rest through the OS; secrets are not encrypted with a separate key. Stream-key reveal is an explicit authenticated action. Reset the password with the process stopped so existing in-memory sessions end.

## Optional MySQL / MariaDB

Run `./install.sh --mysql`, create an empty database, then enter its connection in **Database** and save. Pause the receiver, select **Import all SQLite tables**, and confirm. Events, aggregate usage, upload receipts and broadcast history are imported together. A nonempty target is refused. A SQLite backup remains beside the original database. The server then uses MySQL; it never requires MySQL for default operation. If activation fails after the target commit, SQLite remains active; inspect / clear the dedicated target before retrying. Reverse migration is not included.

## Check and test

```bash
./run.sh diagnose
python3 -m unittest discover -s tests -v
bash -n install.sh run.sh
```

Tests exercise RTMP publishing, rejected keys, publisher isolation, real FFmpeg HLS encoding / decoding, audio-only output, reconnects, HTTP authentication / CSRF / CORS, export privacy, ordered S3 publication, signed requests against an emulated S3 service, retention and failure recovery. They use temporary directories. If the environment blocks sockets, HTTP / RTMP handlers and S3 requests use in-memory transports, and the two actual TCP integration tests are explicitly skipped. JavaScript behavior tests use an optional system JavaScriptCore runtime and skip if unavailable. No cloud account or public stream is needed. Real S3 provider credentials and physical mobile-device tests are separate deployment checks.

## References and third-party notices

- [FFmpeg HLS muxer](https://ffmpeg.org/ffmpeg-formats.html#hls-2) and [FFmpeg RTMP implementation](https://www.ffmpeg.org/doxygen/trunk/rtmpproto_8c_source.html).
- [Video.js 8 installation / distribution](https://legacy.videojs.org/getting-started/) and [HTTP streaming](https://github.com/videojs/http-streaming). Video.js is Apache-2.0; its license accompanies vendored downloads.
- [Amazon S3 Signature V4](https://docs.aws.amazon.com/AmazonS3/latest/API/sig-v4-authenticating-requests.html), [S3 CORS configuration](https://docs.aws.amazon.com/AmazonS3/latest/userguide/ManageCorsUsing.html), and [Akamai Object Storage CORS](https://techdocs.akamai.com/cloud-computing/docs/cors-policies-and-object-storage).

FFmpeg and optional PyMySQL remain separately installed dependencies with their own licenses. The RTMP receiver and S3 signing code here are independent implementations; no FFmpeg source is copied into this package.
