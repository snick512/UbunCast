# UbunCast Concept Archive

This document preserves historical design discussions, rejected ideas, and explicitly implemented concepts. It is **not a development roadmap or backlog**. An entry marked discarded must not be implemented, prototyped, scheduled, or treated as an approved architectural change unless the project owner explicitly requests its revival. Existing functionality is not affected by the archive.

## UbunCast Private Desktop Link

- **Status:** DISCARDED — DO NOT IMPLEMENT
- **Archived:** 2026-12-22
- **Decision:** The project owner explicitly rejected this concept and requested that it be retained only for reference. Do not implement it in future releases, even as an optional feature, without a new explicit request from the project owner. Do not automatically revive it in connection with networking or mobile-recording fixes.

### Historical motivation

Mobile-triggered desktop recording was reported to work only when the Cloudflare proxy was disabled. The existing desktop recording implementation uses the configured Relay HTTPS URL to poll `/api/desktop-recording/state` and retrieve the original mobile feed via `/api/desktop-recording/stream/{session}`. Both must succeed before recording can begin. The cause of the proxy-dependent failure was not verified; the following was a conceptual alternative, not an established fix.

### Discarded design (reference only)

Separate the public broadcast/viewer interface from a hypothetical desktop-only service. Example hostnames discussed were `watch.tyclifford.com` for public broadcasting and viewing, and `desktop.tyclifford.com` for private, authenticated desktop communication. The latter would have used Cloudflare Tunnel private network routing and enrolled desktop clients, or a self-hosted private-network alternative, rather than a DNS-only record pointing at the relay origin.

The suggested private link had two independent transport paths:

- **Control:** authenticated persistent WebSocket for start/stop requests, session status, heartbeats and acknowledgments; reconnect and HTTPS state polling as fallback.
- **Media:** authenticated private transport of the original, session-specific mobile audio/video feed to the existing desktop FFmpeg recording and optional captioning pipeline.

The hypothetical flow was: desktop pairs and connects; mobile broadcaster requests recording; relay sends a session-bound command; desktop validates the request and opens the private media feed; desktop reports actual recording status back to the relay and phone. This would have distinguished a request from confirmation of local capture.

Proposed administrative controls included device pairing/revocation, per-device permissions, configurable private hostname, online status, heartbeat and latency diagnostics, recording state, command history and bandwidth statistics. Structured registrations, history and statistics could have used SQLite. Desktop settings would have exposed the private hostname, device authentication and connection diagnostics.

Proposed safeguards included separate revocable credentials, encrypted authenticated connections, session-bound expiring commands, replay and duplicate-command protection, no remote shell or arbitrary command execution, no automatic insecure/public fallback, no caching of authenticated state, and no new publicly exposed desktop or relay ports. A private link alone would not conceal the origin if other public services, DNS-only records or historical DNS data exposed it.

### Disposition

No code, schema, settings, infrastructure, DNS, Cloudflare configuration, or deployment changes are authorized by this concept. It is neither a pending task nor an alternative that should be implemented during unrelated maintenance. Preserve existing UbunCast behavior. Any future work on the reported recording issue must be considered independently; this archived proposal may only be reconsidered after an explicit new request from the project owner.

## UbunCast Live Audience Captions

- **Status:** IMPLEMENTED (relay-side first implementation)
- **Branch:** `feature/mobile-desktop-recording`
- **Approved:** 2026-12-22
- **Scope:** Mobile-triggered desktop recording and existing recording captions remain independent. This does not revive the discarded Private Desktop Link.

The relay optionally recognizes the selected broadcast audio locally using faster-whisper (CPU INT8 or CUDA FP16), batches complete fMP4 segments into a configurable 2–12 second speech window and publishes selectable, timestamp-mapped WebVTT alongside its HLS media. The administrator controls the added 0–15 second publication delay, model, language, recognition threads and model downloads. Defaults are mobile-only, disabled, base.en, English, CPU, 4 seconds of speech context and 5 seconds of additional delay. Both local HTTP and S3-compatible output use matching subtitle playlists. The player exposes the built-in HLS subtitle controls, and recognition failure produces empty subtitle segments rather than blocking media. No video re-encode is performed just for captions.

The earlier concept also considered desktop-produced cue forwarding, independently styled caption placement, optional scrollable transcript/searchable SQL history and configurable retention. Those optional follow-on ideas are not part of this first implementation and must not be represented as shipped. Live WebVTT files follow the existing bounded media retention and are not a permanent transcript archive. The desktop recording caption pipeline is unchanged.

Validation uses real encoded fragmented MP4, a separate-process deterministic fixture recognizer on actual mobile video, local HLS and fake S3 delivery. The existing mobile-takeover start timestamp assertion also fails on the clean pre-feature snapshot (2.021029 seconds versus less than 2 seconds); it is unrelated and not changed here. Real faster-whisper models, actual microphone recognition accuracy and browser playback across target devices still require deployment validation.
