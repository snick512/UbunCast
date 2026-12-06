# Changelog

## 0.0.1.4-alpha — 2026-12-06

- Added six independent stereo mixes: Main / track 1 and recording tracks 2–6. Inputs may feed any combination; new inputs default to Main. Existing program, radio and monitor routes are preserved. Source processing, faders, mute and per-mix master safety remain shared through the existing capture graph.
- Added Mixing selections below the program VU meters and a Mixing button beside each input meter. The native panel has per-input assignment checkboxes, six live meters, Reset inputs to Main and a six-track recording switch. Assignments persist with source settings in SQL and can change live without reopening inputs.
- Added optional six-track video recording in MKV / MP4 with AAC and audio-only recording in MKA with lossless FLAC. Record all six stereo streams, including silent mixes, with Main / Track 2–6 labels and Main as the default playback stream. Existing Main-only formats remain available; replay and RTMP use Main, while Icecast retains its radio mix.
- Carry all six clock-aligned mixes over one bounded interleaved PCM pipe, then map them to independent FFmpeg audio streams. Limit audio encoder threads and report the track count in recording status. File mode changes retain the stopped-output setting guard.
- Updated source routing controls and safe remote commands / state snapshots for track membership. Radio Ready Production now processes Main / the first audio stream while preserving additional tracks, supports MKA copies, and refuses output formats that would discard extra tracks.
- Added real MKA / MKV / MP4 checks for stream counts, stereo layout, names, defaults, frequency isolation, shared timing, combined inputs, empty tracks, live reassignment / mute, capture reuse, independent radio / RTMP routes and production-copy preservation. Added native keyboard, accessible matrix, default / validation and persistence checks.

## 0.0.1.3-alpha — 2026-12-06

- Renamed Sample Pad to Audio Pad throughout source selection, native controls, shortcuts, remote source labels and usage display. Retained saved audio banks, files, labels and shortcut keys under their compatible storage names.
- Added Video Pad with ten local video slots, optional soundtracks and the existing visual layer position / opacity / visibility controls. Each bank plays one clip once; choosing another clip replaces the picture and audio together. Silent clips and disabled soundtracks are supported.
- Changed both pad types to Play / Pause / Resume. Added a small accessible Stop button on every square tile to stop and rewind that slot, alongside bank-wide Stop all. Pause holds a video frame and silences its soundtrack; Stop and natural completion clear the video layer.
- Replaced dropping / wall-clock-paced file buffers with bounded, blocking pad buffers so paused media resumes from its retained position. Video pictures and soundtracks advance together on the shared mixer clock, even while the picture is hidden. Buffered decoders drain during shutdown to avoid paused-pipe cleanup delays.
- Stacked Video Pad above Audio Pad in the resizable Sources area, with responsive grids, independent bank selectors and scrolling when needed. Newly added Video Pad sources start at the front of the scene.
- Added a dedicated Video Pad shortcut section alongside Audio Pad and Studio controls, with shared collision checks and held-key repeat suppression. Added recording / local FLV / replay picture checks, pause continuity, replacement, individual stops, completion / scene cleanup, silent video and accessible native control tests.

## 0.0.1.2-alpha — 2026-12-06

- Added Sample pad as an audio source, with ten independently labelled WAV / FLAC / MP3 slots saved in the source's SQL-backed settings. New banks start silent; empty slots remain available for later assignment.
- Split the Sources view vertically when the active scene contains a sample pad. Added responsive square buttons, a bank selector, Edit sounds, Stop all, playing indicators, contextual accessible names and keyboard activation. The panel hides when the scene has no banks.
- Play each sound once, restart that slot when triggered again, and overlap different slots. A coalescing background worker starts / closes bounded FFmpeg decoders; the audio clock never starts a process or loads whole files. Preserve short final audio blocks and release voices after playback, edits, removal, scene changes and shutdown.
- Share each bank through the existing source gain, mute, audio processing and Program / Radio / Monitor routes. Added aggregate sample-trigger usage counts. Other capture sources and output encoders remain independent.
- Added Studio controls and Sample pad subsections under Shortcuts. Ten optional triggers and a bank stop shortcut default to blank, target the displayed bank, suppress held-key repetition, and reject duplicate / prefix conflicts across both shortcut sections.
- Added real-format playback, overlap / retrigger / stop, failure recovery, recording / radio / replay, source isolation, persistence, accessible desktop controls and keyboard shortcut checks. Updated the README with the audio-focused sample pad workflow.

## 0.0.1.1-alpha — 2026-12-04

### Follow-up updates — 2026-12-05

- Reverted experimental GPU encoding support and restored the software H.264 path. Reworked the main README around audio casts, voice production and radio, with basic video presented as an optional accompaniment; retained relay, S3 delivery, viewer and technical setup guidance.
- Added accessible names on actual form inputs, contextual labels for picker / icon buttons, screen-reader-readable help content, focusable validation messages and visible keyboard focus. Added keyboard source / recording activation and preview positioning.
- Exposed painted audio meters as native read-only peak / RMS text with bounded updates. Added a precise gain editor beside a fader whose native values use real decibels, and stable mute-toggle labels / states.
- Preserved table / list items and selection during refreshes. Added remote meter semantics, contextual action names, stable polling focus, keyboard tabs, login focus handling and separate status / error live regions.
- Added two independent RTMP servers and two independent Icecast servers, with saved selections and individual Start / Stop / Configure controls under Broadcast destinations. Added matching mobile-console controls in a separate tab.
- Preserved existing credentials in Server 1 and made Server 2 opt-in. Added per-server validation and credential redaction, independent cleanup / retry state, aggregate group status and separate connection failure reporting. Sources and voice processing remain shared across outputs.
- Added keyboard / accessibility, console-rendering and multi-destination integration checks, including simultaneous four-destination encoding alongside recording / replay, program / radio route isolation and failed-server isolation.

### Initial update — 2026-12-04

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
