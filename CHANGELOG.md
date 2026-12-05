# Changelog

## 0.0.1.1-alpha — 2026-12-04

- Added plain-language explanations for every Production tone and Voice isolation control, including Presence, Body, EQ width, compression, limiting and noise-reduction tradeoffs. Added tooltips and compact, keyboard-accessible expandable help throughout source, studio and file-production settings, styled for dark and light modes.
- Added **Radio Ready Production**, based on the supplied `prod.sh`: 80 Hz / 14 kHz filtering, presence and body EQ, two compression stages, and a −1.5 dB source ceiling with optional 4× oversampling.
- Added real-time RNNoise voice isolation with a bundled, integrity-checked voice model. New microphones use this preset; existing sources retain their selected processing until changed.
- Added configurable Economy (FFT), Balanced (RNNoise), and Increased (RNNoise plus residual FFT) CPU modes. Missing RNNoise support or an invalid model falls back explicitly to Economy; missing suppression support reports an error.
- Exposed per-effect switches, mono processing, neural strength, custom FFmpeg-compatible models, FFT reduction / floor / tracking / smoothing, EQ frequencies / gains / Q, gate timing / range, both compressors, and limiter timing in the source editor.
- Shared the processed source across RTMP, Icecast, local recording, replay and monitor routes, without opening a second microphone or running suppression per destination.
- Added **Recordings → Radio Ready Production** for cancellable, non-destructive two-pass file mastering. Configurable defaults follow the script: −16 LUFS, −1.5 dBTP, 11 LU and 192 kbps AAC. Video packets are copied; FLAC / WAV exports remain lossless.
- Kept two-pass loudness analysis outside the live signal path. Production copies can optionally apply the voice chain to raw files; already-processed recordings default to loudness-only finishing.
- Added `prod.sh`, `--master-file`, `--master-output`, `--apply-voice-chain`, `--benchmark-audio`, and voice-isolation diagnostics. No GPU, cloud service, extra Python package, or runtime model download is required.
- Fixed preset loading to update controls together without re-entering preset callbacks. Inactive effect settings now follow their toggles.
- Established one release version in `ubuncast.__version__`, used by packaging, `--version`, diagnostics, and the desktop title. Python packaging normalizes this release to `0.0.1.1a0`.
- Confirmed the MIT license and **Copyright (c) 2026 Tyeme Clifford**; package metadata now references the license file. Added model provenance and third-party notices.
- Added tests for speech preservation, noise reduction with the gate disabled, model / fallback behavior, unusual model paths, recorded and radio output cleanup, mastering targets, video packet preservation, cancellation, settings persistence, and legacy source compatibility.

## 0.0.1-alpha — 2026-12-04

- Built the initial Python / Qt desktop administrator dashboard with source layers, scenes, a live program preview, drag positioning and persistent settings.
- Added USB / system microphones, desktop audio, V4L2 cameras, desktop picker / Wayland portal and X11 screen capture, video / audio files, images, text, color layers and synthetic test sources.
- Added radio voice and gentle voice presets, configurable filtering, gate, compression, makeup gain, limiting and optional noise reduction.
- Added live faders, source mute / visibility, separate program / radio / monitor routes, real stereo meters and optional headphone monitoring.
- Added independent H.264 / AAC RTMP streaming, audio-only RTMP, Icecast MP3 / Opus / AAC, local video / audio recording, and recording search.
- Added time / MB constrained disk replay, automatic eviction, background exports, audio-only replay and disposable cache cleanup.
- Added a responsive, single-port mobile console with password login, expiring sessions, throttling, CSRF / origin protection and live studio controls.
- Added UbunTunes-style font / size / color configuration, six neon accents, dark / light modes, compact controls, preview visibility and configurable shortcuts.
- Added SQLite repositories for studio data and usage counters, private JSON preferences, optional MySQL / MariaDB import / backend switching and SQLite return backups.
- Added modular feature switches, local usage statistics, bounded activity history, credential redaction, diagnostics, installers and automated checks with synthetic media.
