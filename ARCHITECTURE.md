# Architecture

## Relay mobile inputs

`relay/inputs.py` provides one desktop and one mobile publisher slot. Each retains only bounded codec headers; standby media is read / acknowledged and discarded. Mobile becomes selected at usable media, while fallback resets the desktop clock and waits for its next keyframe. The selected input owns one HLS job; handovers finalize that job / recording and use a fresh output session, avoiding mixed decoder state.

The independent `relay/broadcaster/` page sends native MediaRecorder MP4 / WebM over the same-origin WebSocket in `mobile_http.py` / `websocket.py`. `mobile.py` bounds the upload queue / rate and normalizes media to AVC / AAC FLV with FFmpeg before feeding the mobile slot. Native mobile RTMP shares that slot using its own application / key. `mobile_access.py` applies IPv4 / IPv6 network policy to both paths; HTTP trusts client-address headers only from explicitly configured proxies. Publisher cookies / CSRF capabilities are isolated from administrator sessions. Mobile policy has a dedicated save action so revoking it need not disconnect desktop RTMP.

## Relay recording

The independent relay's `relay/recording.py` receives authenticated FLV tags after the live encoder pipe. It caches codec headers for manual starts, waits for an incoming video keyframe and normalizes each recording's timestamps. A separate bounded queue / nonblocking writer feeds FFmpeg stream-copy MP4 segmentation, so storage errors stop the recording independently of HLS. Capture threads drain and close their muxer before joining a serialized background assembly queue.

Each recording owns a private directory outside `media/`. Fragmented MP4 parts become a single atomic, regular MP4 download through the concat demuxer and stream copy. The segment boundary ledger supplies concat durations, and the segment muxer preserves decode timestamps to avoid introducing gaps with reordered video. A ready download replaces its parts; unsuccessful combinations retain them for retry. Startup marks unfinished records recoverable, and recovery excludes unreadable parts with a visible warning. JSON stores recording policy; the SQL recording catalog participates in the existing optional MySQL migration. Private downloads reuse bounded file streaming / ranges and refuse symlinked path components after authentication. Storage cleanup only deletes eligible completed recordings in the catalog.

## Boundaries

| Module | Responsibility |
| --- | --- |
| `config.py` | Defaults, radio presets, source validation, atomic private JSON |
| `storage.py` | SQLite / optional MySQL repositories, studio and usage tables, migration |
| `controller.py` | Shared commands, persistence, remote command queue, public state snapshots |
| `media/sources.py` | Bounded FFmpeg capture / decoder readers |
| `media/sample_pad.py` | Audio Pad / Video Pad state, bounded commands, pause / stop, bank mixing and voice cleanup |
| `media/starter_sounds.py`, `assets/audio/` | Original packaged cues, catalog, portable references and non-destructive default insertion |
| `media/video_pad.py` | Coordinated one-shot video / soundtrack decoding and retained presentation frames |
| `media/pad_timing.py` | Small FFprobe metadata reads and audio positions driven by consumed mixer blocks |
| `media/metadata.py` | Radio-routed pad title selection and independent asynchronous Icecast mount updates |
| `media/dsp.py` | Radio filter graph, live mix gain, measurement, master safety ceiling |
| `media/isolation.py` | Cached FFmpeg / model checks, CPU speech suppression, explicit FFT fallback |
| `media/production.py` | Cancellable two-pass completed-file mastering, safe new copies and CPU benchmark |
| `media/engine.py` | Audio clock, video compositor, source reconciliation, output lifecycle |
| `media/captions.py`, `media/caption_worker.py` | Per-source bounded speech windows, isolated optional Whisper processes, transcript events and cancellation |
| `media/caption_render.py`, `ui/captions.py` | Nine caption anchors, font / background controls, sample preview, status and transcript export UI |
| `media/text_overlay.py`, `media/now_playing.py`, `ui/now_playing.py` | Shared plain-text layout, current Playlist title policy, one-click placement presets and live overlay preview |
| `captions.py` | Searchable SQL transcript sessions and paged atomic SRT / WebVTT export |
| `media/output.py` | Independent encoders / muxers and bounded nonblocking input queues |
| `media/audio_cable.py`, `ui/audio_cable.py` | Optional Main-mix virtual microphone, owned Linux audio modules, bounded worker I/O and dashboard controls |
| `media/replay.py` | Completed segment tracking, oldest-first pruning, protected export snapshots |
| `screen_capture.py` | Qt / PipeWire desktop picker on the GUI thread |
| `console.py`, `security.py`, `web/` | HTTP remote, scrypt sessions, request protection, responsive controls |
| `ui/` | Desktop administrator dashboard and configuration dialogs |
| `ui/accessibility.py` | Native control labels, readable messages and stable table updates |
| `ui/destinations.py` | Separate RTMP / Icecast destination selections and per-server controls |
| `ui/sample_pad.py` | Responsive Audio Pad / Video Pad tiles, individual Stop controls and bank selection |
| `ui/pad_transport.py` | Preview-bottom pad selection, native seeking, Play / Pause and clip timing |
| `ui/metadata.py` | Manual / automatic current-song settings and per-server confirmation status |
| `ui/mixing.py` | Six-track input assignment matrix, live mix meters and recording mode |

## Signal path

The optional audio cable consumes the finished stereo Main / program PCM after routing, faders, mute, master gain and the safety ceiling. Its own control / I/O worker creates a PulseAudio-compatible null sink plus a remapped source described as `UbunCast`, then uses `pacat` to feed only that sink. The same API works with PipeWire's PulseAudio service. A five-block latest-audio queue and nonblocking pipe writes isolate its backpressure from the shared 20 ms mixer; one second without pipe progress fails only the cable. Generation changes cancel startup and streaming, and cleanup checks module identity before unloading owned modules in reverse order. The audio cable preference is private JSON; connection state and dropped-block counters are runtime snapshots. It neither depends on monitoring / encoders nor belongs to the capture-change guard, so it can be toggled while broadcasting.

Audio Pad / Video Pad banks may also route to regular system playback independently of the global headphone-monitor switch. The mixer sends each local pad once at its normal post-fader / master level; only other monitor-routed inputs receive headphone gain. The combined local block has a safety ceiling and uses the existing bounded playback queue and one FFplay process. Source reconciliation and live checkbox changes reconcile that process outside the audio clock, serializing its lifecycle with global monitor changes. With neither route needed, or on shutdown, the device closes. This route does not change program, radio or recording-track membership.

New-source UI initialization fills four original starter sounds into an Audio Pad and enables regular output for both pad types. Validation defaults stay empty / local-off so existing scenes do not acquire unexpected media or sound. Starter references use `builtin:<catalog filename>` in SQL; the pad decoder resolves them against the installed package only when triggered, restricting resolution to catalog entries. User files keep their ordinary paths. The composition script in `tools/` uses existing NumPy / FFmpeg dependencies at development time; all four finished files ship with wheels.

Each pad bank probes its assigned media on one metadata worker, with five-second per-file timeouts and bounded slot counts. UI / controller polling only reads cached timing. The existing command worker handles seek decoder replacement and refreshes metadata when opening media. Seek requests replace the pending request for that slot and increment its generation before touching a process, silencing stale audio immediately. A paused seek stays paused; VideoVoice primes its first picture without consuming the soundtrack. Video and audio readers use the same accurate input seek offset; the video frame index is relative to that offset, while the displayed position is absolute. Playback advances only when shared-clock reads consume data. The stream / recording clocks keep running across seeks. Finish retains the ending position; explicit Stop resets it.

The preview-bottom transport lists assigned slots by bank and type, follows the latest accepted pad trigger / seek, and supports choosing another overlapping Audio Pad voice. Duration and remaining time are runtime data, not saved playheads. Native slider values use milliseconds (seconds for unusually long media), with one- and ten-second keyboard steps. Dragging previews a position locally; release sends one validated seek command. Polling preserves a drag, and definition changes cancel stale drag targets. Timing and slot state snapshots omit media paths.

Capture opens each audio input once. FFmpeg applies the configured source processing and outputs stereo 48 kHz float PCM. Radio Ready Production downmixes voice to mono for one RNNoise inference path before the decoder duplicates it into the stereo mix. Suppression precedes the gate, EQ, dual compressors and optional oversampled source limiter. Economy uses FFT reduction; Increased adds a mild FFT residual pass to RNNoise. The source worker checks capabilities and model loading once per cached binary / model revision, and records an explicit fallback warning. It does not run model checks on the audio clock.

The mixer consumes 960-frame blocks on a 20 ms clock, applies live faders / mute, sums the enabled Main / program, five additional recording, radio and monitor routes, applies master gain and a sample-peak ceiling independently to each mix, then publishes measurements and audio. Main is recording track 1. Its existing `program` assignment remains authoritative; source `recording_tracks` booleans cover tracks 2–6 and default off. Additional assignments are outside capture fingerprints, so live membership changes do not reopen decoders. Adding a destination never adds another suppression instance. Existing processing dictionaries receive legacy-compatible defaults rather than silently receiving the new preset.

File production is a separate worker on the output executor. It measures a completed file, then encodes a new normalized copy using those measurements, with optional source processing. Video packets are copied. Cancellation terminates the FFmpeg process and removes its temporary file; publication never overwrites an existing destination. Live capture does not run a two-pass analysis or dynamic loudnorm. Production preferences are private JSON; finished copies and usage counters enter the existing SQL repositories.

For multitrack files, production measures / processes only Main (the first audio stream), maps all audio streams, and copies the additional tracks unchanged. MKA is a supported production target; single-stream-only targets are refused for multi-stream inputs rather than silently discarding stems.

The compositor runs at the configured frame rate on a worker thread. It paints QImages, decoded frames, portal frames and text into one RGB canvas. Each encoder receives that same composed video and its selected audio bus. NumPy and Qt are the only mandatory Python dependencies beyond the standard library; FFmpeg / ffprobe are external programs and ffplay provides optional monitoring.

No network encoder owns the microphone or camera. Starting or stopping a destination does not reconstruct the capture graph. Source capture / processing changes reconcile only affected decoders. File soundtracks use a companion audio decoder tied to the visual source's controls. Changing scenes changes the source set; the program clocks and outputs keep running.

Audio Pad retains the `sample_pad` storage kind and shortcut keys so old assignments need no SQL migration. Video Pad uses `video_pad`. Both store ten slot paths / labels in the source settings JSON within the studio SQL repository and start idle. Each bank owns a coalescing command worker; generation counters immediately exclude stopped / replaced voices and cancel stale starts. A repeated trigger pauses or resumes its voice without opening a new decoder. Individual and bank-wide Stop invalidate playback and rewind by closing the voice. Source reconciliation closes voices on media / processing edits, removal, scene changes and shutdown.

Pad decoders run without file read pacing and block at bounded PCM / picture buffers instead of dropping data. Pausing consumption freezes file position; backpressure bounds read-ahead. During shutdown a stopped buffered reader drains FFmpeg's final writes so SIGTERM cannot get stuck on a full pipe. Audio Pad sums independent sound voices on the 20 ms mixer clock. Video Pad allows one clip per bank, probes its stream types, and coordinates picture / optional soundtrack consumption on that same clock. The compositor only reads the retained frame. Hidden and silent video still advances; pause holds its image, and Stop / EOF clears it. Gain, mute, routes and the master ceiling apply through the existing shared buses. Capture adapters retain their original paced / latest-frame behavior.

The Sources splitter has a scrolling lower bank stack, with Video Pad above Audio Pad. Tile widgets and their native Play / Pause and Stop controls persist across polls. Each type has its own displayed-bank selector and shortcut section; original Audio Pad keys are retained. Studio / Audio Pad / Video Pad shortcuts share collision checks and disable pad auto-repeat. Controller commands validate active-scene sources and slot numbers; state snapshots include slot states / errors, not media assignments. Aggregate pad actions use the existing usage database.

Queues and decoder frame stores are bounded. Latest-frame video capture is retained, source audio buffering is limited, and headphone queues may drop delayed monitor blocks. Recording and replay encoder queues fail an overloaded output. Network destinations have a configurable 0.5–10 second queue budget, with a 3-second default. Audio samples are retained; video stores at most eight distinct pictures within a 32 MiB budget (or one larger frame), coalescing excess pictures into repeated-frame runs. Every accepted video tick is still written, so brief stalls preserve the encoded A/V timeline without allocating seconds of raw video. Persistent overload fails only that destination. Destination snapshots report queued duration and repeated-picture counts, and desktop / mobile controls display a buffered state. Video and audio retain their nominal frame / sample clocks; the UI reports missed deadlines and missing input blocks.

## Output lifecycle

Icecast title updates are separate from the streaming encoders. The controller resolves a manual title or the most recently started / resumed eligible pad using cached runtime tags. A looping bed retains its priority across repeats and seeks; paused, muted, silent and non-radio inputs are excluded. Preferences and selected target servers live in private JSON; loop flags remain in each source's SQL-backed pad settings.

One metadata job per Icecast destination may run at a time on a two-worker pool. New titles replace pending desired state, acknowledgements are matched to their request / output session, and retries use capped backoff without blocking the GUI or audio clock. Requests reuse source credentials, encode UTF-8 query values, verify XML success, use socket timeouts and reject redirects. Each server has its own deduplication / error / reconnect state. Only MP3 and AAC mounts use this external title-update path; Opus needs in-stream tags. Engine shutdown closes this pool before finalizing encoders.

Pad loops retain the existing finite readers and prepare one next voice per active looping slot. The mixer swaps a ready repeat on its clock, merging a partial audio tail with the next pass; decoder creation and retirement stay on the pad worker. Video uses a coordinated next VideoVoice. Stop, seek and scene changes invalidate pending generations and discard preloaded repeats. Turning a loop flag off retires the upcoming voice and lets the current pass end. Loop flags are excluded from capture fingerprints; source reconciliation and live mix updates apply them without reopening the current reader.

An output moves through starting, active, stopping and stopped, or failed. Active status requires FFmpeg progress. Stops drain bounded queues, close the raw input pipes and wait for FFmpeg to write its trailer; termination is a fallback and incomplete recordings are cataloged as such. File completion and failure events return to the controller through a queue. Shutdown finalizes outputs before stopping the shared clocks and closing capture processes.

Optional six-track recording receives one 12-channel interleaved float PCM block per mixer tick, ordered as Main L/R, then Track 2 L/R through Track 6 L/R. It uses the existing single bounded audio queue / pipe, avoiding six independently blocking pipe clocks. An FFmpeg split / indexed stereo pan graph creates six audio streams. MKV / MP4 video records AAC; audio-only six-track recording uses MKA / FLAC. Stream titles / handler names identify each mix; only Main has the default disposition. Empty tracks still receive samples, keeping stream duration aligned. Other outputs retain the existing stereo input and bus selection. Main-only recording stays the default; output mode is captured at launch and cannot change inside a running file.

The Mixing panel is available near master and source VUs. It presents native labelled checkboxes for each input / track and stable live meters. A validated `source.tracks` command updates Main and recording membership in source SQL settings, then updates the live mix without source reconstruction. Recording mode remains private JSON and follows the existing stopped-output configuration guard. State snapshots expose assignments and levels without credentials or capture paths.

Network outputs have independent identifiers (`rtmp`, `rtmp_2`, `icecast`, `icecast_2`) and retain their base protocol as `Output.kind`. Thus both Icecast encoders receive the radio bus, while RTMP encoders receive the program bus and shared composed frames. Finalization, failure reporting and retries use the unique identifier. A failed instance must finish cleanup before replacement. Original credentials remain under their legacy JSON keys, and the secondary profiles default to unselected.

Group commands operate on selected servers for starts and all servers of that protocol for stops. A command may also target one destination. Controller snapshots aggregate group state and expose a separate sanitized destination roster. Selection changes can persist during a broadcast; connection / encoder edits retain the existing stopped-output requirement.

Replay is a dedicated segment encoder. Its small rolling CSV manifest reports closed segments, so pruning never deletes the file currently being written. Export snapshots copy closed segments under a lock, then remux in a background worker. The active segment and temporary export copies sit outside the closed-segment limit. Saved exports live outside the disposable cache.

## Remote control

The GUI thread owns controller commands. HTTP threads enqueue bounded requests with deadlines and wait for a result; expired requests are not executed later. State is copied into a locked public snapshot, omitting credentials and arbitrary settings. The HTTP server has bounded concurrent request slots and socket timeouts.

Native forms label the actual input or focus proxy rather than its layout wrapper. The painted audio meter is also a native read-only text control; its text updates at a bounded rate. Source, recording, activity and statistics items are updated in place. The web console similarly preserves DOM controls across polls, exposes meter values with units, and announces connection transitions separately from continuously changing levels / timers.

LAN mode requires a password. The remote uses salted scrypt, random HttpOnly / SameSite cookies, bounded expiring in-memory sessions, rate-limited login, CSRF tokens, strict Origin checks, private-IP / localhost Host validation, no CORS, and a restrictive content policy. Password / listener changes restart the console and invalidate sessions. This is an HTTP trusted-network console; transport encryption requires external deployment configuration.

## Persistence

The `now_playing` visual source reads the Playlist player's public in-memory status once per composed frame when a visible overlay needs it. It formats `current`, never the decoder lookahead, and follows playback / rotation state without GUI polling, SQL or file inspection on the render path. Per-source prefix / artist / pause / rotation / idle settings determine the label. A shared anchored text renderer serves both now-playing sources and captions; caption entry points retain their existing API. Source visibility and layer order use the standard visual-source path. The editor provides a 3×3 preset grid, font controls and a preview timer that stops when its page is hidden. Existing source JSON / SQL persistence and optional migration apply unchanged.

SQLite is the default and requires no setup. Studio objects and recording search use `studio.sqlite3`; aggregate daily usage is in `usage.sqlite3`; caption sessions and searchable cues use `captions.sqlite3`. Source JSON settings contain caption recognition and appearance preferences. JSON holds miscellaneous preferences and service credentials. SQL values are parameterized. Activity is bounded to the most recent 2,000 entries; no raw audience or IP tracking occurs.

The optional MySQL backend shares a transactional connection, namespaces all three schemas with table prefixes and uses InnoDB. Migration takes an application-level snapshot while writes are locked, imports all application tables, checks row counts and commits before changing the saved backend. Nonempty MySQL destination tables are refused. Returning to SQLite first backs up the previous SQLite databases. Live outputs must be stopped; caption sources must be hidden and their pending events collected. Real-server migration and recovery should be verified with the target server before production use.

## Caption sources

Each visible `captions` source starts an independent optional faster-whisper recognizer on the source reconciliation worker. The audio clock offers post-processing / gain / mute PCM through a nonblocking 50-block queue. The supervisor applies a streaming anti-alias FIR, converts stereo 48 kHz to mono 16 kHz, gates speech with pre-roll, and submits short overlapping phrase windows through a two-job process queue. A spawned process owns model loading, VAD and lazy transcription. Returned capture-time word timestamps discard already committed overlap and form short subtitle cues; bounded presentation blocks appear in order. Dropped windows leave timestamp gaps instead of moving later speech earlier.

The compositor draws the source at its normal layer depth using top / center / bottom and left / center / right anchors. Font pixel size scales with canvas height. Appearance edits do not restart inference; engine / input changes, hiding, deletion or scene removal retire that worker and clear its picture immediately. Retiring workers flush the remaining phrase, use a bounded finish deadline, and are reaped during shutdown. Model errors stay in that source's status.

The controller drains transcript events into SQL. Public status exposes recent recognized text, engine state and diagnostics; complete source settings stay local. The desktop can search history and export the selected session in pages, atomically writing a private SRT / WebVTT file. Export zero is source activation plus the optional recording-start offset. Captions are burned into video; no switchable HLS rendition or embedded RTMP closed-caption packets are generated. See [caption setup and validation limits](docs/captions.md).

## Validation limits

Automated tests use synthetic capture inputs and real FFmpeg encoding / probing. HTTP handlers are tested through their real request parser using in-memory sockets. This environment supplies Qt 6.10 / PyQt6 for the compatibility path; the primary PySide6 installation should also be checked on the target system. This development sandbox does not permit opening network sockets, and it does not validate a physical USB device, live platform handshake, desktop portal permission, headphone device, or actual MySQL server. Test those on the deployment machine. CPU composition and separate encoders should be load-tested at the intended resolution / FPS and output count.
