# Architecture

## Boundaries

| Module | Responsibility |
| --- | --- |
| `config.py` | Defaults, radio presets, source validation, atomic private JSON |
| `storage.py` | SQLite / optional MySQL repositories, studio and usage tables, migration |
| `controller.py` | Shared commands, persistence, remote command queue, public state snapshots |
| `media/sources.py` | Bounded FFmpeg capture / decoder readers |
| `media/dsp.py` | Radio filter graph, live mix gain, measurement, master safety ceiling |
| `media/engine.py` | Audio clock, video compositor, source reconciliation, output lifecycle |
| `media/output.py` | Independent encoders / muxers and bounded nonblocking input queues |
| `media/replay.py` | Completed segment tracking, oldest-first pruning, protected export snapshots |
| `screen_capture.py` | Qt / PipeWire desktop picker on the GUI thread |
| `console.py`, `security.py`, `web/` | HTTP remote, scrypt sessions, request protection, responsive controls |
| `ui/` | Desktop administrator dashboard and configuration dialogs |

## Signal path

Capture opens each audio input once. FFmpeg converts it to stereo 48 kHz float PCM and applies its configured source processing. The mixer consumes 960-frame blocks on a 20 ms clock, applies live faders / mute, sums the enabled program, radio and monitor routes, applies master gain and a sample-peak ceiling, then publishes measurements and audio.

The compositor runs at the configured frame rate on a worker thread. It paints QImages, decoded frames, portal frames and text into one RGB canvas. Each encoder receives that same composed video and its selected audio bus. NumPy and Qt are the only mandatory Python dependencies beyond the standard library; FFmpeg / ffprobe are external programs and ffplay provides optional monitoring.

No network encoder owns the microphone or camera. Starting or stopping a destination does not reconstruct the capture graph. Source capture / processing changes reconcile only affected decoders. File soundtracks use a companion audio decoder tied to the visual source's controls. Changing scenes changes the source set; the program clocks and outputs keep running.

Queues and decoder frame stores are bounded. Latest-frame video capture is retained, source audio buffering is limited, and headphone queues may drop delayed monitor blocks. Encoder queues instead fail the overloaded output to avoid silently dropping frames and changing the encoded A/V timeline. Video and audio retain their nominal frame / sample clocks; the UI reports missed deadlines and missing input blocks.

## Output lifecycle

An output moves through starting, active, stopping and stopped, or failed. Active status requires FFmpeg progress. Stops drain bounded queues, close the raw input pipes and wait for FFmpeg to write its trailer; termination is a fallback and incomplete recordings are cataloged as such. File completion and failure events return to the controller through a queue. Shutdown finalizes outputs before stopping the shared clocks and closing capture processes.

Replay is a dedicated segment encoder. Its small rolling CSV manifest reports closed segments, so pruning never deletes the file currently being written. Export snapshots copy closed segments under a lock, then remux in a background worker. The active segment and temporary export copies sit outside the closed-segment limit. Saved exports live outside the disposable cache.

## Remote control

The GUI thread owns controller commands. HTTP threads enqueue bounded requests with deadlines and wait for a result; expired requests are not executed later. State is copied into a locked public snapshot, omitting credentials and arbitrary settings. The HTTP server has bounded concurrent request slots and socket timeouts.

LAN mode requires a password. The remote uses salted scrypt, random HttpOnly / SameSite cookies, bounded expiring in-memory sessions, rate-limited login, CSRF tokens, strict Origin checks, private-IP / localhost Host validation, no CORS, and a restrictive content policy. Password / listener changes restart the console and invalidate sessions. This is an HTTP trusted-network console; transport encryption requires external deployment configuration.

## Persistence

SQLite is the default and requires no setup. Studio objects and recording search use `studio.sqlite3`; aggregate daily usage is in `usage.sqlite3`. JSON holds miscellaneous preferences and service credentials. SQL values are parameterized. Activity is bounded to the most recent 2,000 entries; no raw audience or IP tracking occurs.

The optional MySQL backend shares a transactional connection, namespaces the two schemas with table prefixes and uses InnoDB. Migration takes an application-level snapshot while writes are locked, imports all application tables, checks row counts and commits before changing the saved backend. Nonempty MySQL destination tables are refused. Returning to SQLite first backs up both previous SQLite databases. Live outputs must be stopped. Real-server migration and recovery should be verified with the target server before production use.

## Validation limits

Automated tests use synthetic capture inputs and real FFmpeg encoding / probing. HTTP handlers are tested through their real request parser using in-memory sockets. This environment supplies Qt 6.10 / PyQt6 for the compatibility path; the primary PySide6 installation should also be checked on the target system. This development sandbox does not permit opening network sockets, and it does not validate a physical USB device, live platform handshake, desktop portal permission, headphone device, or actual MySQL server. Test those on the deployment machine. CPU composition and separate encoders should be load-tested at the intended resolution / FPS and output count.
