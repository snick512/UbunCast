# Changelog

## Unreleased — 2027-01-02

- Reject encoded DTD/entity declarations and excessive XML structures in S3 error responses; reject oversized success bodies.
- Bound FFprobe response capture during recording assembly, retaining timeouts and child cleanup.
- Bootstrap a hash-pinned pip before application installation, and disable implicit redirects/proxies for the fixed HTTPS player download URLs.
- Limit wheel discovery to the Relay package, regular subpackages and declared browser assets; exclude prefix siblings, namespace children and stale build sources.
- Identify the unchanged RFC WebSocket accept digest as a non-authentication operation. Add XML/response regressions; see the root AUDIT.md and SECURITY.md for the complete branch review.


## Companion changes for Desktop 0.0.2-alpha — 2026-12-27

These source updates accompany the desktop audio-cable / mobile-recording
milestone. Relay retains its independent **0.5.1** package version; update both
components from the same repository revision for the paired features below.

### Whisper API setup

- Add independent **Audience captions → Whisper setup** controls for local faster-whisper or an existing OpenAI-compatible API server, including URL, optional Bearer key, editable server model selection and timeout.
- Keep local recognition as the default; API mode needs no local Whisper weights or NumPy. Continue publishing media when recognition is unavailable or late.
- Redact API keys, hide them from settings responses, support explicit key removal and pass worker configuration through stdin instead of command arguments. Add settings, worker and dashboard regression checks.

### Desktop mobile recording

- Security: prevent queued login reuse after credential revocation; validate strict mobile JSON and reject oversized control frames before reading their payloads; use bounded, no-follow media reads for captioning and delivery; cap decoder allocations and filter private caption diagnostics; shorten public media cache freshness and require exact HTTPS public origins. See [follow-up audit](../SECURITY.md#december-22-2026--follow-up-live-publishing-and-captions-audit-unreleased).
- Improve mobile speech recognition: normalize quiet decoded audio within bounded gain, avoid pre-filtering short live speech by default (optional VAD), clip padded Whisper timestamps to actual audio, and skip finalized fragments. Report private audio-level, inference time, result and error-type diagnostics without storing transcripts. Provide an offline-model caption-probe CLI for numeric end-to-end checks against recent live audio.
- Give batched live caption recognition its full configured processing allowance after the speech context has accumulated, instead of consuming that allowance waiting for future media. Report captioned, empty and missed-deadline fragments and the effective publication hold in the administrator dashboard.
- Fix portrait-to-landscape viewer handover with actual media dimensions, per-session HLS masters and preserved CC selection. Publish the exact session only after matching media and caption manifests are ready. Diagnose desktop exclusion versus disabled captions, and prefer browser-selected H.264 levels for mobile capture.
- Enlarge the mobile camera viewfinder with native fullscreen and a page-filling fallback, including live/stop controls. Add remembered Auto, Landscape (16:9) and Portrait (9:16) capture modes, validated relay-side aspect framing, and quality-height limits.
- Add a dedicated, revocable recording key, mobile-only session state and bounded original-stream subscription. No administrator or publishing privileges are granted to the recording key.
- The mobile broadcaster can request or stop desktop capture for its own WebSocket session. Relay MP4 recording remains independent.
- Security: bind mobile logout to its own publishing session, revalidate WebSocket startup, hide other sessions' recording requests, enforce exact tap bounds and discard queued bytes on recording-key rotation/disable. Restrict key replacement to the administrator rotation action. See [security review](../SECURITY.md#december-22-2026--mobile-recording-security-review-unreleased).


## 0.5.1 — 2026-12-19

- Accept one explicit `Content-Length: 0` during a mobile WebSocket upgrade for compatibility with HTTP proxies. Continue rejecting request bodies, transfer encoding and conflicting lengths.
- Diagnose failed secure media connections using the authenticated HTTPS state endpoint, preserving current network-policy / session errors and identifying the WebSocket proxy route when HTTPS still works. Bound HTTP checks with a timeout and release capture after startup failures.
- Preserve setup rejection messages when socket close follows an error, and record authenticated handshake rejections in administrator Activity without credentials or request headers.
- Add Nginx / Apache mobile WebSocket configuration examples and troubleshooting steps. Updating source does not change a running proxy; operators must apply the appropriate upgrade routing when missing.

Validation: **110 relay tests ran: 108 passed, two socket-dependent checks skipped**. Tests include the reported connection-error branch, policy / setup message preservation, capture cleanup, proxy upgrade rejection logging, strict body framing and native WebSocket media ingestion with a zero request length. Repository policy, shell syntax and native 0.5.1 diagnostics passed. The Apache route passed a syntax-only check with Apache 2.4.66; listener sockets were disabled for that check. The physical iPhone incident and production Apache configuration were not verified here.

## 0.5.0 — 2026-12-19

- Added a separate mobile browser broadcaster in `relay/broadcaster/`, served at `/broadcast/`, with iPhone / Android-oriented capture, preview, camera switching, microphone mute, audio-only mode, quality presets and dark / light themes.
- Bridge feature-detected MP4 / WebM browser media over a same-origin authenticated WebSocket into the relay's H.264 / AAC RTMP media pipeline. Keep uploads, decoder dimensions / threads and control frames bounded; no extra Python dependency or browser media port is required.
- Added one desktop plus one mobile input slot. Mobile takes priority only when usable media arrives; keep consuming the desktop feed in standby, then resume at its live edge / next keyframe when mobile ends or times out. Handover starts a new HLS / recording session and uses existing viewer session recovery.
- Added a separate mobile RTMP application / key, publisher-only password / sessions, CSRF and Origin checks, login throttling, LAN / VPN / public / IP-CIDR modes and explicit trusted-proxy address handling.
- Added a Mobile input administrator tab with live scoped policy saves, mobile disconnection, key rotation and camera / upload limits. Policy changes revoke mobile sessions and restore an attached desktop without closing its RTMP connection.
- Added real MP4 / WebM-to-HLS / recording checks, two-input priority / live-edge fallback, live policy changes, source-IP / forwarding tests, masked WebSocket framing and browser / dashboard behavior checks. Physical mobile-device testing remains a deployment check.

Validation: **104 relay tests ran: 102 passed, two actual TCP listener checks skipped** in this restricted environment. Actual FFmpeg MP4 / WebM conversion, HLS and recording decoding, native RTMP stacking / fallback, live policy revocation and phone JavaScript behavior were exercised. The offline repository policy, shell syntax, native diagnostics and 0.5.0 wheel contents / broadcaster assets / license checks passed. Physical phones and public HTTPS proxy / mobile networks were not tested here.

## 0.4.0 — 2026-12-19

- Added a Recordings dashboard with disabled, manual and automatic recording modes, source video / audio or audio-only capture, and controls that work during live broadcasts.
- Copy incoming H.264 / AAC into fragmented MP4 parts, split at a configurable interval (15 minutes by default). Combine parts on disk into one complete MP4 after stopping / disconnecting, without re-encoding; remove temporary parts only after the final download is published.
- Flush internal MP4 fragments by duration / size as well as keyframes, keeping recording memory bounded even when the source uses long gaps between keyframes.
- Preserve segment timing when joining reordered video: use the segment boundary ledger and disable per-part negative-timestamp shifts. A 125-second source retains every video / audio packet across two joins without added timestamp gaps.
- Keep recording work outside the live encoder with bounded queues and serialized background assembly. Added separate archive quotas, a free-space reserve, opt-in age retention and oldest-completed eviction; interrupted parts remain available for recovery.
- Added searchable SQL recording history, authenticated streamed / ranged downloads, delete and retry-combine actions, and recovery after unclean shutdowns. Include recording history in the optional SQLite-to-MySQL migration.
- Added real FFmpeg recording / split / combination / decode checks, manual keyframe / audio-only / reconnect coverage, recovery and quota checks, dashboard behavior checks and download authorization / CSRF / symlink checks.

Validation: the complete relay suite ran 69 tests (67 passed, two local TCP tests skipped), including a real 125-second, three-part MP4 capture with B-frames, packet-count and timestamp-continuity assertions, and full decoding. The full desktop suite also passed (175 tests, one optional runtime check skipped), along with the offline repository policy. Native prerequisites, the relay 0.4.0 wheel, its source / dashboard contents and MIT license were verified.

## Unreleased

- Hardened HTTP framing/JSON/Host/Origin/CSRF boundaries and administrator CSP. Stream public media and byte ranges in 64 KiB chunks; HEAD uses file metadata, and all public-file path components refuse symlinks.
- Repair private settings-file permissions at startup and redact URL-encoded credential variants. Added adversarial regression checkpoints; see the repository's `SECURITY.md` for audit evidence, release gates, and remaining deployment checks.

## 0.3.0 — Unreleased

- Removed the dedicated Cloudflare R2 profile, credential handling, endpoints, dashboard controls and setup documentation.
- Kept S3 compatible storage and local delivery available through the dashboard.
- Migrate older settings by removing the retired profile and its stored keys; installations that used it return to local delivery without activating a different saved bucket.

## 0.2.0 — Unreleased

- Added a separate Cloudflare R2 delivery profile using Cloudflare's Account ID, Bucket name, Access Key ID, Secret Access Key and public-domain fields.
- Added a delivery selector for local playback, S3 compatible storage or R2; each provider retains its own settings and credentials.
- Automatically derive R2's upload endpoint from Account ID and bucket jurisdiction, with region `auto`, path addressing and no object ACLs.
- Added an R2 connection test, key removal, Cloudflare-ready CORS JSON download and optional confirmed CORS replacement.
- Routed uploads, retention cleanup, status and exported Video.js viewers through the selected provider. Existing S3 configurations keep their destination on upgrade.
- Added provider-switching, R2 signing, configuration, dashboard, export privacy and media-delivery regression checks.

## 0.1.0 — 2026-12-05

- Independent Python broadcast relay, with its own package, installer, configuration, data and dashboard.
- Authenticated single-publisher RTMP input, automatic reconnect readiness, CPU H.264 / AAC encoding and fragmented MP4 HLS output.
- Optional S3 compatible delivery using AWS Signature V4, ordered uploads, retry backoff, rolling cleanup and restart-safe upload receipts.
- Exportable static Video.js viewer with bucket-only playback, online / offline detection, reconnection, mobile controls and dark / light themes.
- Local playback origin, configurable public domains, bucket CORS / policy helpers and scoped connection test.
- Password-protected dashboard, CSRF protection, bounded connections, key rotation, secret redaction and private settings.
- SQLite operational history and optional aggregate visitor counts, with administrator-triggered import into MySQL / MariaDB.


### Live audience captions — mobile-desktop-recording branch

- Optional local faster-whisper recognition of HLS fMP4 audio, independent of
  desktop/local recording captions; selectable mobile-only or all inputs.
- Administrator controls for model, language, compute device, speech context
  and bounded additional publication delay. Missing/late recognition falls
  back to empty WebVTT rather than blocking the broadcast.
- HLS timestamp-mapped subtitle rendition for local and S3-compatible delivery;
  the existing player offers its native caption controls. Public auto-caption
  availability note, scoped retention and private worker status.
- Added real fMP4 timestamp extraction, bounded deadline and S3 publication
  tests. Real model and browser validation remain deployment checks.
