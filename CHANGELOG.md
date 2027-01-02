# Changelog

## Unreleased — 2027-01-01

### Security follow-up — 2027-01-02

- Retire old console sessions on stop/reconfiguration and recheck authorization before queued control commands execute.
- Reject DTDs and excessive XML responses regardless of encoding, bound native media-probe output and diagnostic lines, and retain process deadlines/cleanup.
- Make the security gate reject incomplete Bandit scans and missing advisory coverage. Update the Bandit pin and add a verified, hash-pinned pip bootstrap to both installers and existing audit automation.
- Restrict both wheel builds to their intended application packages and declared assets; exclude sibling projects, tests and stale build sources.
- Add repository-state exclusions, adversarial security regressions and a tested GitHub-to-local ducking sync helper. Preserve all assertions while synchronizing the playlist retry test with its rendered GUI update.
- Record scope, findings, validation and deployment limits in [AUDIT.md](AUDIT.md), [SECURITY.md](SECURITY.md) and dated JSON evidence. No application version or production deployment changes.


### Radio ducking

- Add optional radio ducking with multiple rules. Any microphone, a selected input, Main or recording tracks 2–6 can trigger Audio Pads, Video Pad soundtracks, playlists or other inputs to play at a configurable lower dB level.
- Apply each rule across all routes and recording channels, or only Main, Radio, headphone monitoring, local playback or a selected recording track. Microphone triggers are independent of their channel assignments; channel sidechains exclude target inputs to prevent self-triggering.
- Add stereo-linked gain ramps, adjustable speech threshold, hysteresis, attack, hold and recovery. Multiple rules use the deepest reduction; disabling, deleting or moving a rule releases its previous reduction smoothly. Source faders and decoders remain unchanged.
- Add live ducking controls beside the program meters and in Mixing, plus a shared Studio settings tab with accessible explanations, rule management, saved preferences and trigger / gain-reduction feedback. Existing profiles start with ducking bypassed.

## Desktop 0.0.2-alpha — 2026-12-27

The next alpha milestone brings the finished Main mix to other applications as
an **UbunCast** microphone and completes mobile broadcast recording on the
desktop. Studio and phone recordings remain independently controlled. Shared
Whisper setup, model selection and the security fixes below are included.
Update Desktop and Relay from the same repository revision for the paired
features; Relay retains its independent 0.5.1 package version.

### Version and documentation verification

- CLI version and diagnostics report **0.0.2-alpha**; the three-mode audio CPU benchmark completed successfully. The wheel built as **0.0.2a0**, with all 57 desktop Python modules, bundled models / audio / notices and the MIT license verified.
- The current desktop run completed **258 tests: 256 passed, one optional JavaScriptCore check skipped, and one existing mobile integration check blocked by the sandbox's socket permission**. Relay completed **157 tests: 125 passed and 32 skipped** for unavailable JavaScriptCore / Node runtimes or local TCP access. The earlier security audit below records its separate runtime supplements; those results are not a fresh release-gate pass.
- Offline repository policy, Markdown file links, website section anchors / local assets and whitespace checks passed. The README, desktop guide, version policy and both GitHub Pages introductions now cover the audio cable and completed mobile recording workflow. Physical audio-server / receiving-application input checks (including Discord), public mobile / proxy tests and the full external security gate remain target-environment checks.

### Accessibility follow-up — 2026-12-27

- Improve native focus visibility, light/dark and accent contrast, error colors, form wrapping and scalable help targets. Keep virtual microphone descriptions neutral toward receiving applications.
- Improve keyboard focus and skip navigation, visible control names, link recognition and media controls across the project website, remote console and Relay frontends. Avoid repeating unchanged live-region text during polls.
- Extend accessibility tests and document the audit, results and remaining manual screen-reader checks in [Accessibility and destinations](docs/accessibility-and-destinations.md) and [STYLE_GUIDE.md](STYLE_GUIDE.md). No package version change.

### Audio cable

- Security audit (2026-12-27): require exact, unambiguous audio-device ownership during cleanup; reject malformed / duplicate ownership arguments and non-ASCII module IDs. Bound native control replies to 1 MiB combined output, enforce the child-I/O deadline and reap failed commands. Add 16 adversarial / authorization checks; record findings and validation limits in [AUDIT.md](AUDIT.md) and [SECURITY.md](SECURITY.md).
- Add an optional Linux virtual microphone named **UbunCast**, carrying the finished **Main** mix into other applications where possible, including calls, meetings and recording applications, without starting a stream or recording.
- Add **Studio settings → Audio cable**, a microphone toggle and live status beside the program meters, saved enable preferences and reconnect controls. Main routing, faders, mute, master gain and the safety ceiling apply independently of headphone monitoring.
- Create PipeWire / PulseAudio virtual devices on a separate worker with bounded audio buffering; report missing utilities, conflicts, disconnections and dropped blocks. Remove only the cable's own modules on disable, startup failure and exit.
- Add setup / routing documentation and audio cable lifecycle, mixer and desktop regression checks.

Validation: **all 18 audio cable tests passed on the standalone feature changes, and all 30 focused desktop / accessibility checks passed in the project checkout**. Coverage includes PCM delivery through a real child-process pipe, Main routing / gain / mute / ceiling, startup cancellation, reconnect, stalled playback, module ownership, shutdown, persistence and accessible dashboard controls. Broader regression testing found one existing mobile-recording test blocked by this sandbox's socket restriction; the same error reproduces in the original checkout. Repository policy, shell syntax and CLI checks passed. Actual virtual-device registration and input selection in compatible receiving applications (including Discord) require a local desktop audio server.

Security validation (2026-12-27): **34 focused checks passed; 412 of 415 distinct desktop / Relay tests passed after JavaScript-runtime supplements**. One desktop socket test remains blocked and two Relay socket tests remain skipped. Bandit / fresh dependency-advisory checks could not run because their pinned tools were unavailable. The full release gate remains incomplete; see [AUDIT.md](AUDIT.md) and [JSON evidence](docs/security-audit.json).

### Whisper setup

- Add **Settings → Whisper** with local faster-whisper (default) or an existing OpenAI-compatible Whisper server, API URL, masked optional API key, editable server model picker and request timeout.
- Add a local model selector for all desktop captions, with an option to retain each source / mobile recording model and custom folder. Existing profiles retain their current models. Studio and mobile recording captions share the backend selection; the standalone Relay has independent matching dashboard controls.
- Send bounded mono WAV speech windows to the selected server without local model dependencies. Preserve word / segment timing and text-only responses, show connection / authentication / timeout errors, reject redirects, redact keys and pass Relay worker settings through a private pipe.
- Add backend, model, settings, protocol, privacy and dashboard regression checks; update caption setup documentation.

Validation: 64 focused desktop checks and 157 Relay checks completed successfully (63 and 147 passed; 11 checks skipped for unavailable environment capabilities). The combined revision retains the newer caption diagnostics, publication timing and media protections. Live Whisper server connectivity remains untested because this environment blocks network sockets.

### Performance assessment — 2026-12-23

- Publish the earlier desktop / Relay capacity assessment and raw benchmark results under `docs/performance/`, with README links. Preserve the tested commit, measured results and limits: viewer counts are bandwidth estimates, and the Whisper server enhancement was not benchmarked.

### Mobile recording

- Shared recording-session manager retains the existing studio encoder and adds a source-bound mobile stream recorder. Start both independently for dual recordings.
- Add mobile-only automatic capture, phone-scoped start / stop requests, keyframe-aligned MKV / MP4 steps, reconnect attempts, disk reserve, searchable saved files and optional live Whisper subtitle track, burn-in or SRT finalization.
- Relay exposes a revocable, read-only capability for original mobile FLV; its own recording mode is unchanged. See [mobile recording setup](docs/mobile-recording.md).
- Security review: enforce direct HTTPS and scoped recording credentials; stop mobile capture on invalid/unavailable state; isolate browser logout; discard revoked taps and reset phone requests. Bound captions and temporary exports, protect raw media on failure, and add regression tests. See [SECURITY.md](SECURITY.md#december-22-2026--mobile-recording-security-review-unreleased).

### Broadcast reliability and documentation

- Validation: a four-minute synthetic 1280×720 / 30 FPS H.264 + AAC run recovered from five 0.8-second encoder pauses, with a drained buffer and 9 ms difference between final audio/video timestamps. The complete desktop suite ran 175 tests successfully (one optional JavaScript runtime check skipped); the offline repository policy check passed. The long run used a local output with simulated stalls.
- Fixed running network streams stopping on brief encoder / upload stalls. Added a bounded, configurable Stream buffer that preserves audio and the video clock while repeating pictures under pressure. Show queued media in desktop / mobile destination status and report persistent audio / video buffer exhaustion explicitly. Added mid-stream stall, synchronization, memory-bound, audio-only and independent-output recovery checks.
- Fixed remote RTMP / Icecast startup failing with “Encoder cannot keep up” while a connection was still opening. Prime synchronized inputs with a short bounded sample, then begin live feeding after FFmpeg confirms output progress. Added a per-destination connection timeout, retained server rejection diagnostics, and displayed errors directly in Broadcast destinations. Regression checks cover delayed startup, audio/video timing, audio-only codecs, rejected credentials, timeouts and pipe cleanup.
- Added a scoped security audit, offline repository/asset/license checkpoints, adversarial HTTP regression tests, and optional fail-closed Bandit/dependency release gates with a pinned Gitea CI workflow. Findings and deployment/compliance limits are documented in `SECURITY.md`.
- Hardened desktop and relay HTTP framing, JSON validation, Host/Origin and CSRF checks; stream relay public files in bounded chunks without following symlinked paths. Tightened administrator browser policy, repaired existing private-settings permissions, and redacted encoded relay credentials.
- Require explicit FFmpeg peer verification and the destination hostname for RTMPS and TLS-enabled Icecast outputs instead of relying on build-specific TLS defaults.

- Rebuilt the README as an illustrated feature tour with quick links to the relay guide, installation, and first-show instructions. Added real demo screenshots of Studio, Playlists, pads, mixing, voice processing, recording, metadata, destinations, and appearance, including light mode.
- Preserved the complete feature and technical reference in `docs/desktop-guide.md`. Added an offscreen screenshot capture script that uses an isolated temporary profile, original demo media, real playback and local recording / replay, and no connected broadcast destinations.

## Desktop 0.0.1.11-alpha — 2026-12-21

- Added **Now playing (Playlist)** as an addable visual source. Artist and title follow the actual Playlist player automatically, including natural track changes, Next / Previous, shuffle and secondary rotation. Lookahead tracks are not shown early, and Stop clears the overlay by default.
- Added a nine-button placement grid for top / center / bottom with left / centered / right alignment, safe margins, live preview, font family / size, bold / italic, text / background colors, transparency and line limits. New overlays start at the top left and in front of existing sources.
- Configure the prefix, artist display, paused title, rotation-track display and idle message in the source editor. Source settings persist with scenes and participate in optional SQLite ↔ MySQL / MariaDB migration. Visibility changes leave playlist playback running.
- Render the source into the shared preview / RTMP / recording / replay picture using the existing in-memory Playlist status. It updates headless without GUI ticks, additional capture, file probing or network access. Captions and now-playing sources share their plain-text layout code while retaining the caption renderer API. No extra dependency is required.

Validation: **203 desktop tests completed (202 passed, one optional JavaScriptCore check skipped in the virtual environment)**; both console JavaScript checks passed separately with the system runtime. The 31 focused now-playing / caption / migration checks and seven focused placement / accessibility checks passed, including nine native placement presets, persisted font controls, preview-timer cleanup, actual Playlist PCM transitions and a real FFmpeg video recording without GUI polling. CLI version / diagnostics, the existing audio CPU benchmark, offline repository policy and wheel verification passed; normalized version `0.0.1.11a0`, every current desktop Python source, new overlay modules, bundled assets / notices and MIT license were verified. See the [setup guide](docs/now-playing.md).

## Desktop 0.0.1.10-alpha — 2026-12-20

- Added **Live captions (Whisper)** as an addable visual source. Choose top / center / bottom and left / centered / right placement, font, size, bold / italic, colors, background transparency, source opacity, safe margins and line limits, with an appearance preview. New caption layers start above existing sources.
- Reuse processed studio audio from Main microphones, a specific source, Main or Radio, respecting gain and mute. Run optional local faster-whisper recognition in isolated processes with bounded PCM / inference / presentation queues, silence gating, pre-roll / overlap, capture-time timestamps, visible overload errors and cancellable model loading. Hide or remove a source to clear its picture and finish its transcript; appearance changes preserve the loaded recognizer.
- Draw captions into the existing program compositor so preview, video recording, replay and RTMP receive the same open captions. Add a Captions dashboard tab, authenticated mobile text / visibility controls, searchable private transcript history and paged SRT / WebVTT export with a recording-start offset. Caption data participates in optional SQLite ↔ MySQL / MariaDB migration.
- Added `./install.sh --captions`, the optional `.[captions]` dependency, model / CPU / CUDA / language / translation / offline controls and diagnostics. Keep recognition optional for existing installations. See [caption setup and validation limits](docs/captions.md).
- Detached retired source-editor pages from their tab stack before deferred deletion, fixing a native Qt crash when switching source type, closing the editor and later opening a file picker. Kept the existing first three studio tabs in their original order.

Validation: **197 desktop tests completed (196 passed, one optional JavaScriptCore check skipped in the virtual environment)**. Both console JavaScript checks passed separately with the system runtime, including caption text / visibility behavior. The 25 targeted caption / migration checks, offline repository policy, shell syntax, CLI version / diagnostics, existing audio CPU benchmark and wheel verification passed; normalized version `0.0.1.10a0`, all current desktop Python sources, optional caption dependency metadata, bundled assets / notices and MIT license were checked. Caption pipeline tests use an isolated known-text inference fixture and real Qt / FFmpeg video output. Optional Whisper installation / model download was blocked by package-network access; actual speech accuracy, latency and CUDA remain target-machine checks.

## Website — 2026-12-19

- Added mobile broadcasting to the UbunCast GitHub Pages homepage, including iPhone / Android camera and microphone capture, a desktop / mobile handover illustration, network controls and HTTPS proxy setup links.
- Updated the relay overview to 0.5.1 with desktop + mobile input and MP4 recording. Kept the desktop remote console and relay broadcaster clearly described as separate interfaces.
- Added a brief mobile broadcasting mention and direct feature link to the main GitHub Pages homepage at tyclifford.com.

## Relay 0.5.1 — 2026-12-19

- Fixed mobile WebSocket upgrades being rejected when a proxy explicitly supplies an empty `Content-Length: 0`.
- Added actionable mobile connection errors, authenticated upgrade rejection entries in dashboard Activity, HTTP request timeouts and startup error / capture cleanup regression checks.
- Added Nginx / Apache WebSocket route examples and a [troubleshooting guide](ubuncast-relay/relay/broadcaster/README.md#if-the-secure-media-connection-fails) for phones that can open the broadcaster but cannot establish its secure media connection. Production proxy configuration remains an operator deployment step.

Validation: **108 relay tests passed, two socket-dependent checks skipped**; repository policy, shell syntax and native 0.5.1 diagnostics passed. Physical iPhone / production Apache verification remains a deployment check.

## Relay 0.5.0 — 2026-12-19

- Added the independent mobile browser broadcaster at `/broadcast/` in its own `ubuncast-relay/relay/broadcaster/` directory, with camera / microphone preview, iPhone MP4 / Android WebM capture, front / rear camera switching, mute, audio-only mode and mobile-data quality presets.
- Added desktop + mobile stacking: mobile has priority when ready, desktop remains connected in standby and resumes at the live edge after mobile stops / times out. HLS and MP4 recording use a new session at each handover.
- Added separate mobile publishing credentials / RTMP keys, LAN / VPN / public / IP-CIDR restrictions, trusted-proxy checks and administrator controls that can revoke mobile access during a desktop broadcast.
- Kept browser publishing separate from the desktop mobile console. See the [mobile setup guide](ubuncast-relay/relay/broadcaster/README.md) and [relay changelog](ubuncast-relay/CHANGELOG.md).

Validation: **102 relay tests passed, two socket-dependent checks skipped**; native media conversion / playback / recording, phone JavaScript, priority / fallback and network / authentication boundaries were checked. Repository policy, native diagnostics and relay wheel verification passed. Physical phone / production proxy testing remains a deployment check.

## Relay 0.4.0 — 2026-12-19

- Updated the independent relay to 0.4.0 with manual / automatic MP4 recording, configurable temporary parts, automatic assembly into a complete download, private recording history / download controls, storage limits and restart recovery. See `ubuncast-relay/CHANGELOG.md`.
- Copy incoming video / audio or audio only without re-encoding. Split into configurable MP4 parts (15 minutes by default), then combine into one complete private download when recording stops or the stream ends.
- Keep memory bounded with separate recording queues and small internal fragments. Preserve source packet counts and audio / video timing across part joins, including reordered video.
- Add archive quotas, a free-space reserve, opt-in retention / oldest-recording deletion, and recovery for interrupted MP4 parts. Recording failures leave live HLS running.

Validation: **67 relay tests passed, two local TCP checks skipped**; a 125-second broadcast was recorded in three parts, combined, checked for packet / timestamp continuity and fully decoded. The desktop suite also passed (**174 passed, one optional runtime check skipped**), along with the offline repository policy and relay wheel verification. Complete recording behavior and limitations are in the [relay changelog](ubuncast-relay/CHANGELOG.md).

## 0.0.1.9-alpha — 2026-12-08

- Fixed Add files / Add folder silently returning when the playlist library was empty. Both now open their picker on first use and create / select a playlist after media is chosen. Cancelling does not create an empty playlist or change playback settings. Keep the import's original destination if the editor selection changes while its picker is open, and clear the destination's search filter so newly added tracks are visible.
- Publish imported tracks during a job, coalesce refresh notifications, and include the destination, duplicates, unsupported files and actionable errors in progress. Continue past unreadable subfolders, support cancellation and retries, skip already-imported paths before probing, and retain each job's encoder configuration. Empty / unsupported selections and failed inspection no longer appear as unexplained successful imports.
- Preserve unsaved playlist / rotation settings when live mixer gain or routes change. Disable editing actions that have no applicable playlist or track selection, and retain space for controls when import errors or long metadata are displayed.
- Fixed Play and track selection racing with an in-flight library refresh. Discard outdated catalogs and resolve queued track selections after the current refresh. Previous / Next skip deleted entries in playback history instead of navigating in the wrong direction.
- Added native button / file-dialog regressions from an empty studio, full playlist editing and rotation-form checks, import failure / retry / cancellation / nested-folder coverage, and deterministic refresh / history tests. Rechecked ordered playback, Real Shuffle, transports, secondary rotation, routing, persistence and scene / workspace independence.

Validation: **150 automated tests passed**, including actual native file / folder picker flows for first use and saved libraries. CLI version / diagnostics, audio CPU benchmark and wheel build passed; normalized version `0.0.1.9a0`, current sources, README, bundled assets / notices and MIT license were verified. Encoders use real local output files; physical audio devices and live server handshakes remain outside these automated checks.

## 0.0.1.8-alpha — 2026-12-08

- Added top-left Studio / Playlists workspace tabs with Alt+1 / Alt+2 shortcuts and a saved workspace choice. Playlist playback, streams and recordings continue when changing workspaces or scenes.
- Added SQL-backed playlist creation, renaming, deletion, searchable artist / title / filename entries, ordering, removal, multi-file and recursive folder import. Imports probe metadata on a cancellable worker, skip duplicate paths and retain the original media files. Playlist entries and shuffle state participate in SQLite ↔ MySQL / MariaDB migration.
- Added ordered playback and UbunTunes-style Real Shuffle with full-cycle exclusions, adjustable recent memory, persistent cycle progress and history, no immediate cross-cycle repeat when another track is available, and Clear history. Cancelled lookahead does not consume a shuffle pick. Previous / Next preserve the recent music timeline.
- Added a global playlist transport with Play / Pause, Stop, Previous / Next, current / next track, mouse / keyboard seeking, and elapsed / duration / remaining time. Open files through finite FFmpeg decoders with bounded current / upcoming PCM buffers; preserve partial blocks across prepared transitions, reuse lookahead that finishes after EOF and skip unreadable media without retry loops. Startup leaves playback stopped.
- Added a separate secondary playlist for commercial / station-ID rotation. Defaults are 1–3 tracks after 30–45 minutes of music, with configurable minimum / maximum intervals and track counts in the workspace and Studio settings. Count consumed primary audio only, finish the current song before a break, exclude pause / commercial / skipped seek time, avoid duplicates inside a break, retain secondary position between breaks and resume the primary sequence afterward. Unavailable secondary entries do not stop music.
- Added Playlist player to Audio mixer and the six-track Mixing matrix. Main and Radio are enabled by default; gain, mute, independent broadcast routes and regular system output are configurable. Share the existing output device without duplicated monitoring. Added Follow playlist player / Follow playlists and pads to Icecast Metadata while retaining manual control.
- Added scheduling / shuffle / SQL persistence tests, real audio transport and failure recovery checks, a delayed-lookahead regression, secondary rotation checks, native workspace / keyboard / compact dark / light layout checks, database migration coverage and real six-track / two-radio recording validation across scene changes.

Validation: **135 automated tests passed**. CLI version / diagnostics, CPU audio benchmark and wheel build passed; normalized version `0.0.1.8a0`, current sources, bundled assets / notices and license were verified. Radio outputs use real local encoders; device playback and metadata network acknowledgements are simulated. Live server handshakes and a real MySQL server were not tested here.

## 0.0.1.7-alpha — 2026-12-07

- Added Metadata beside Audio mixer and Recordings, with a manual title / song setter and automatic Audio Pad, Video Pad or combined modes. Save target-server selections and a fallback show title; publish a manual override or clear the current song while broadcasting.
- Follow the most recently started / resumed audible pad routed to radio. Read embedded artist / title tags with label / filename fallbacks, ignore paused / stopped / muted / silent clips, and restore a still-playing background bed or idle title when a foreground clip ends. Seeking and automatic repeats preserve title priority.
- Send independent, coalesced UTF-8 title updates to each selected active Icecast mount using its saved source account. Verify success responses, retry failures separately, deduplicate unchanged titles and resend on reconnect. Requests run off the GUI / mixer clocks, use timeouts, reject redirects and omit credentials / endpoints from public status. MP3 / AAC are supported; Ogg/Opus is explicitly reported as requiring in-stream metadata.
- Added a saved Loop switch for every Audio Pad and Video Pad slot: a tile toggle, preview transport checkbox and source-editor setting. Default and legacy slots remain one-shot. Turning Loop off finishes the current pass; pause / resume / seek / individual Stop / Stop all and scene cleanup remain available.
- Preload one upcoming repeat per active looping slot into bounded buffers. Preserve partial audio blocks across repeat boundaries and switch video / soundtrack together. Loop changes do not restart the current voice, and repeats do not change automatic metadata priority.
- Preserve untouched high-precision numeric settings when saving rounded form controls, so editing a loop preference does not inadvertently change DSP values and restart media. Updated tab handling to use widget identity as Metadata sits beside Recordings.
- Added request encoding / response / auth / codec / retry / privacy checks, real embedded-tag reads, metadata policy and native control tests, audio / video loop playback and cleanup tests, and a two-radio-encoder test for foreground titles over a looping bed with live manual override.

Validation: **115 automated tests passed**, plus a final compact Metadata page check. CLI version / diagnostics, CPU audio benchmark and wheel build passed; package version `0.0.1.7a0` and its current sources / bundled assets were verified. Radio encoders are real; metadata requests / acknowledgements and audio-device playback are simulated. A live Icecast server handshake was not tested here.

## 0.0.1.6-alpha — 2026-12-06

- Added a playback strip at the bottom of the program preview for Audio Pad and Video Pad: a sound / clip selector, Play / Pause / Resume, a clickable / draggable seek bar, elapsed / duration and remaining-time readouts. It follows newly triggered slots, supports selecting an overlapping sound, and stays available with the preview hidden.
- Added accurate forward / backward seeking for file-backed and bundled pads. Playing clips continue; paused or stopped clips stay paused at the new cue position. Paused video seeks display the target frame without consuming soundtrack audio. Video and audio seek from the same offset on the existing mixer clock; other Audio Pad voices and output encoders continue.
- Probe duration metadata in a separate bounded worker, advance positions only as the mixer consumes samples, and expose sanitized runtime timing through the shared controller. Audio playback remains available if duration inspection fails. Coalesce seek requests by slot and discard stale decoder generations, retaining one video frame while a seek prepares.
- Added native keyboard seeking, descriptive screen-reader labels and read-only timing, stable selection / drag behavior during refreshes, and cancellation of pending drag actions on media or scene changes. Seek actions use existing usage counters and a validated active-scene command boundary.
- Show elapsed, duration and remaining time in tenths of a second. Passive timing updates and a focused slider update at most once per second; dragging and accepted playback actions receive immediate feedback.
- Kept the playback controls readable at 900×600 and with larger fonts in dark / light modes. The preview and scrollable lower pages share space without overlapping, while existing splitter choices are retained when they fit.
- Added real WAV / FLAC / MP3 and keyframe-spanning video seek checks, pause / resume / end behavior, bundled cueing, overlap isolation, unavailable metadata, bounded requests, native mouse / keyboard controls and an encoded recording check for picture / soundtrack order and paused silence.

Validation: **100 automated tests passed**, followed by **24 focused desktop checks** after the final layout adjustments. Version output, diagnostics, audio benchmark and wheel build passed. The final package was checked against the playback / UI sources and bundled sound / model assets, including their notices and the MIT license. Application version `0.0.1.6-alpha` matches package version `0.0.1.6a0`.

## 0.0.1.5-alpha — 2026-12-06

- Added four original futuristic / chiptune defaults: Neon Boot (60-second intro), Packet Shift (8-second segue), Orbit Offline (16-second outro) and Quantum Quiz (30-second game-show thinking bed). The stereo 48 kHz FLAC files, catalog and MIT notice ship in the package; no sample downloads, new dependencies or runtime synthesis are needed.
- New Audio Pads start with these four cues. Existing banks keep their assignments and can add the defaults into empty, unlabelled slots from Edit sounds. Portable built-in references survive a change of installation path; normal user media remains in its original location.
- Added an independent, persistent Play on system output checkbox above each Audio Pad / Video Pad bank and in source settings. New banks enable local playback; legacy banks remain opt-in. The switch follows the displayed bank, is keyboard / screen-reader accessible, and changes live without reopening its media.
- Share one bounded system-output player between regular pad playback and headphone monitoring. Local pads retain normal source / master gain and mute, and do not double when monitoring is also enabled. Stream and recording assignments remain independent; stopping, pausing, switching scenes and disabling the last local route release or silence playback appropriately.
- Reduced raw-audio player probing so short cues start promptly rather than waiting for the default analysis buffer. A real FFplay / simulated-device timing check began playback in about 0.13 seconds; physical device latency depends on the user's audio setup.
- Added file duration / format / level checks, safe default insertion and persistence checks, deterministic mixer route isolation / non-duplication checks, native switch tests and real FFplay output lifecycle checks with a simulated audio device. Included the reproducible NumPy / FFmpeg composition script.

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
