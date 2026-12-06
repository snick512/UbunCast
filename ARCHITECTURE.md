# Architecture

## Boundaries

| Module | Responsibility |
| --- | --- |
| `config.py` | Defaults, radio presets, source validation, atomic private JSON |
| `storage.py` | SQLite / optional MySQL repositories, studio and usage tables, migration |
| `controller.py` | Shared commands, persistence, remote command queue, public state snapshots |
| `media/sources.py` | Bounded FFmpeg capture / decoder readers |
| `media/sample_pad.py` | Ten triggered file voices, coalesced commands, bank mixing and decoder cleanup |
| `media/dsp.py` | Radio filter graph, live mix gain, measurement, master safety ceiling |
| `media/isolation.py` | Cached FFmpeg / model checks, CPU speech suppression, explicit FFT fallback |
| `media/production.py` | Cancellable two-pass completed-file mastering, safe new copies and CPU benchmark |
| `media/engine.py` | Audio clock, video compositor, source reconciliation, output lifecycle |
| `media/output.py` | Independent encoders / muxers and bounded nonblocking input queues |
| `media/replay.py` | Completed segment tracking, oldest-first pruning, protected export snapshots |
| `screen_capture.py` | Qt / PipeWire desktop picker on the GUI thread |
| `console.py`, `security.py`, `web/` | HTTP remote, scrypt sessions, request protection, responsive controls |
| `ui/` | Desktop administrator dashboard and configuration dialogs |
| `ui/accessibility.py` | Native control labels, readable messages and stable table updates |
| `ui/destinations.py` | Separate RTMP / Icecast destination selections and per-server controls |
| `ui/sample_pad.py` | Responsive native pad buttons, displayed bank selection and playback state |

## Signal path

Capture opens each audio input once. FFmpeg applies the configured source processing and outputs stereo 48 kHz float PCM. Radio Ready Production downmixes voice to mono for one RNNoise inference path before the decoder duplicates it into the stereo mix. Suppression precedes the gate, EQ, dual compressors and optional oversampled source limiter. Economy uses FFT reduction; Increased adds a mild FFT residual pass to RNNoise. The source worker checks capabilities and model loading once per cached binary / model revision, and records an explicit fallback warning. It does not run model checks on the audio clock.

The mixer consumes 960-frame blocks on a 20 ms clock, applies live faders / mute, sums the enabled program, radio and monitor routes, applies master gain and a sample-peak ceiling, then publishes measurements and audio. Adding a destination never adds another suppression instance. Existing processing dictionaries receive legacy-compatible defaults rather than silently receiving the new preset.

File production is a separate worker on the output executor. It measures a completed file, then encodes a new normalized copy using those measurements, with optional source processing. Video packets are copied. Cancellation terminates the FFmpeg process and removes its temporary file; publication never overwrites an existing destination. Live capture does not run a two-pass analysis or dynamic loudnorm. Production preferences are private JSON; finished copies and usage counters enter the existing SQL repositories.

The compositor runs at the configured frame rate on a worker thread. It paints QImages, decoded frames, portal frames and text into one RGB canvas. Each encoder receives that same composed video and its selected audio bus. NumPy and Qt are the only mandatory Python dependencies beyond the standard library; FFmpeg / ffprobe are external programs and ffplay provides optional monitoring.

No network encoder owns the microphone or camera. Starting or stopping a destination does not reconstruct the capture graph. Source capture / processing changes reconcile only affected decoders. File soundtracks use a companion audio decoder tied to the visual source's controls. Changing scenes changes the source set; the program clocks and outputs keep running.

Sample pads implement the same audio-source pull / stop interface. Their ten slot assignments and labels live in the source settings JSON within the studio SQL repository. No sample plays until triggered. Each bank owns a command worker with at most one pending request per slot and one active file decoder per slot. A generation counter immediately excludes stopped / replaced voices from the mix and prevents stale starts from surviving a rapid retrigger or stop. The worker opens local files, uses the existing processing chain without looping, pads the final short block, and reaps completed / failed voices. Only bounded PCM queues sit in memory; files decode on demand. The bank sums its voices on the 20 ms clock, before the existing source fader, mute, route switches and master ceiling. Source reconciliation stops banks on edits / removal / scene changes; worker shutdown closes its remaining voices.

The Sources column contains a vertical splitter whose lower sample-pad panel is visible only when banks exist in the active scene. Buttons persist across state polls; selecting a sample pad source or using the panel selector changes the target. Studio and sample-pad keyboard shortcuts have separate settings sections, share conflict validation, and apply only in the main studio window. Sample triggers have auto-repeat disabled. Dedicated controller commands validate the active source and slot before reaching the engine; runtime snapshots contain slot states and errors, not file assignments. Optional trigger counts use the existing aggregate usage database.

Queues and decoder frame stores are bounded. Latest-frame video capture is retained, source audio buffering is limited, and headphone queues may drop delayed monitor blocks. Encoder queues instead fail the overloaded output to avoid silently dropping frames and changing the encoded A/V timeline. Video and audio retain their nominal frame / sample clocks; the UI reports missed deadlines and missing input blocks.

## Output lifecycle

An output moves through starting, active, stopping and stopped, or failed. Active status requires FFmpeg progress. Stops drain bounded queues, close the raw input pipes and wait for FFmpeg to write its trailer; termination is a fallback and incomplete recordings are cataloged as such. File completion and failure events return to the controller through a queue. Shutdown finalizes outputs before stopping the shared clocks and closing capture processes.

Network outputs have independent identifiers (`rtmp`, `rtmp_2`, `icecast`, `icecast_2`) and retain their base protocol as `Output.kind`. Thus both Icecast encoders receive the radio bus, while RTMP encoders receive the program bus and shared composed frames. Finalization, failure reporting and retries use the unique identifier. A failed instance must finish cleanup before replacement. Original credentials remain under their legacy JSON keys, and the secondary profiles default to unselected.

Group commands operate on selected servers for starts and all servers of that protocol for stops. A command may also target one destination. Controller snapshots aggregate group state and expose a separate sanitized destination roster. Selection changes can persist during a broadcast; connection / encoder edits retain the existing stopped-output requirement.

Replay is a dedicated segment encoder. Its small rolling CSV manifest reports closed segments, so pruning never deletes the file currently being written. Export snapshots copy closed segments under a lock, then remux in a background worker. The active segment and temporary export copies sit outside the closed-segment limit. Saved exports live outside the disposable cache.

## Remote control

The GUI thread owns controller commands. HTTP threads enqueue bounded requests with deadlines and wait for a result; expired requests are not executed later. State is copied into a locked public snapshot, omitting credentials and arbitrary settings. The HTTP server has bounded concurrent request slots and socket timeouts.

Native forms label the actual input or focus proxy rather than its layout wrapper. The painted audio meter is also a native read-only text control; its text updates at a bounded rate. Source, recording, activity and statistics items are updated in place. The web console similarly preserves DOM controls across polls, exposes meter values with units, and announces connection transitions separately from continuously changing levels / timers.

LAN mode requires a password. The remote uses salted scrypt, random HttpOnly / SameSite cookies, bounded expiring in-memory sessions, rate-limited login, CSRF tokens, strict Origin checks, private-IP / localhost Host validation, no CORS, and a restrictive content policy. Password / listener changes restart the console and invalidate sessions. This is an HTTP trusted-network console; transport encryption requires external deployment configuration.

## Persistence

SQLite is the default and requires no setup. Studio objects and recording search use `studio.sqlite3`; aggregate daily usage is in `usage.sqlite3`. JSON holds miscellaneous preferences and service credentials. SQL values are parameterized. Activity is bounded to the most recent 2,000 entries; no raw audience or IP tracking occurs.

The optional MySQL backend shares a transactional connection, namespaces the two schemas with table prefixes and uses InnoDB. Migration takes an application-level snapshot while writes are locked, imports all application tables, checks row counts and commits before changing the saved backend. Nonempty MySQL destination tables are refused. Returning to SQLite first backs up both previous SQLite databases. Live outputs must be stopped. Real-server migration and recovery should be verified with the target server before production use.

## Validation limits

Automated tests use synthetic capture inputs and real FFmpeg encoding / probing. HTTP handlers are tested through their real request parser using in-memory sockets. This environment supplies Qt 6.10 / PyQt6 for the compatibility path; the primary PySide6 installation should also be checked on the target system. This development sandbox does not permit opening network sockets, and it does not validate a physical USB device, live platform handshake, desktop portal permission, headphone device, or actual MySQL server. Test those on the deployment machine. CPU composition and separate encoders should be load-tested at the intended resolution / FPS and output count.
