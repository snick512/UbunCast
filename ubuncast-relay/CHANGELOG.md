# Changelog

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
