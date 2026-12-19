# Changelog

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
