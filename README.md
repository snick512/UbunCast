# UbunCast

**Version 0.0.1.1-alpha** · MIT · © 2026 Tyeme Clifford

A Python desktop broadcast studio for video, voice, and internet radio. Build a scene, shape your microphone sound, and send the same live program to independent outputs without filling the dashboard with settings.

![UbunCast desktop dashboard with synthetic demo sources](docs/studio.png)

## Install and launch

Linux is the supported capture platform. Use Python **3.11 or newer**, FFmpeg / ffprobe, and Qt 6. PySide6 is installed by the project; a distribution-provided PyQt6 installation can also run it.

On Ubuntu / Debian, install the system prerequisites:

```bash
sudo apt install python3 python3-venv ffmpeg libegl1 libopengl0 libxcb-cursor0 libxkbcommon-x11-0
./install.sh
./run.sh
```

Or install manually:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/ubuncast
```

`./install.sh --desktop` also installs a launcher and icon for the current user. `./install.sh --mysql` installs the optional database driver. Nothing requires MySQL, PHP, a web framework, or OBS to run.

To try the dashboard with synthetic sources in a separate profile:

```bash
./run.sh --data-dir /tmp/ubuncast-demo --demo
```

The demo adds a title, background, and quiet test tone only if the scene is empty. It does not start a stream, recording, replay buffer, or headphone playback.

## Your first broadcast

1. Click **Add source**, choose **USB / system microphone**, then select the detected USB microphone. PulseAudio / PipeWire is the usual choice; ALSA devices and manual device names are also available.
2. Leave **Radio Ready Production** enabled in the source editor. New microphones start with CPU-based neural voice isolation, 80 Hz high-pass, 14 kHz low-pass, a gentle gate, voice EQ, two compressors, and a −1.5 dB oversampled limiter. Use **Voice isolation** to choose processing power and strength; every effect has its own switch. Existing microphones keep their saved settings: select the new preset to upgrade them.
3. Speak and watch the real meters. Set the microphone's physical gain to avoid clipping; the preset cannot repair an already clipped microphone signal. Use a fader for the mix level. The final master has a separate configurable sample-peak safety ceiling.
4. Add a **Camera**, **Screen / window share**, image, video, or text. Double-click a source for capture and placement settings. Check / uncheck a visual source to show / hide it. Move sources up and down to change layer order; select a visual source and drag in the preview to reposition it.
5. Open **Studio settings → RTMP → Server 1 / Server 2**, supply each service's URL and private key, and choose shared bitrate, frame rate and canvas settings in **Video & audio**. Select servers in **Broadcast destinations → RTMP servers**, then click **Start selected RTMP**. The clock begins after FFmpeg produces output. Each RTMP server can send audio only if its service accepts audio-only FLV.
6. Configure **Icecast → Server 1 / Server 2** separately, select them in **Broadcast destinations → Icecast servers**, then click **Start selected Icecast**. Two RTMP streams, two radio streams, recording and replay can run together.

**Clean** bypasses source processing. **Radio voice** and **Gentle voice** remain available. Voice presets are useful starting settings; microphone position and physical input gain still matter.

## Radio Ready Production

The live signal path is input gain → high-/low-pass → noise suppression → gentle gate → voice EQ → two compressors → source limiter → shared mixer. The microphone is processed once for all enabled outputs, including local recordings. Music and desktop-audio sources remain clean by default.

| Processing power | Method | Use |
| --- | --- | --- |
| Economy | FFmpeg `afftdn` FFT noise reduction | Lowest processing cost; adjust the noise floor for steady room noise |
| Balanced (default) | FFmpeg `arnndn` with the bundled RNNoise voice model | General speech isolation, without a GPU |
| Increased | RNNoise, then a mild FFT residual pass | More cleanup of remaining steady noise; can soften quiet speech |

The model is included with the application and verified before use. There is no model download at launch and audio stays on the computer. If RNNoise is unavailable, the source tooltip and Activity report the fallback to Economy. `./run.sh --diagnose` reports the actual backend. Install a full FFmpeg build with `arnndn` and `afftdn` for all modes. A blank custom-model path selects the bundled model; custom models must use FFmpeg's `.rnnn` text format.

In the source editor:

- **Audio processing:** master bypass, input gain, mono voice, high-/low-pass switches, gate and first compressor, with timing and gain controls.
- **Voice isolation:** suppression switch, power level, neural wet strength, model, FFT reduction, noise floor, optional floor tracking and smoothing. Tracking is optional because a fixed, adjusted floor can remove steady noise more predictably.
- **Production tone:** voice EQ switch and frequencies / gains / Q, second compressor switch and controls, source limiter switch, ceiling / look-ahead / release and optional oversampling.

Production tone and Voice isolation show plain-language explanations below each setting, including what changes when you raise or lower a value. Hover controls or labels for tooltips, or select the small **?** button to show or hide help. The same expandable help is available throughout Audio processing, Studio settings and production-copy settings.

The tone settings follow the supplied production script:

| Stage | Production defaults |
| --- | --- |
| Rumble / hiss filtering | 80 Hz high-pass / 14 kHz low-pass |
| Presence / body EQ | +3 dB at 3 kHz / −2 dB at 150 Hz, Q 1 |
| Compressor 1 | −18 dBFS, 3:1, 5 ms attack, 60 ms release, knee 3, 1.5× makeup |
| Compressor 2 | −12 dBFS, 2:1, 15 ms attack, 120 ms release, knee 2, 1.2× makeup |
| Source limiter | −1.5 dBFS, 5 ms look-ahead, 50 ms release; automatic level boost disabled |
| File mastering | −16 LUFS integrated, −1.5 dBTP, 11 LU range, 192 kbps AAC / MP3 |

### Completed-file production copies

Select a completed recording, then click **Recordings → Radio Ready Production**. You can also choose a raw media file. The dialog saves the loudness / bitrate / processing switches as administrator preferences. Leave **Apply voice processing** off for recordings that already contain the live voice chain; enable it for raw speech and choose either the preset or a saved audio source's processing settings. Stop outputs before mastering so the live program retains its CPU budget.

The first pass measures the file; the second uses those measurements to normalize it. The original is kept, the copy gets a new name, and video is copied without re-encoding. Silent input stays silent. Cancellation removes the partial copy. MP4 / MKV use AAC; audio files retain FLAC, 24-bit WAV, MP3 or M4A as appropriate. Loudness and true-peak values are targets; lossy encoding can alter the final decoded peaks.

```bash
./prod.sh raw-interview.mp4 produced-interview.mp4
# Finish a recording that already has live processing:
./run.sh --master-file recording.mkv --master-output mastered.mkv
```

Two-pass mastering needs a completed file. It is kept out of the live capture path, avoiding the multi-second look-ahead of dynamic live loudness normalization. The live preset uses compression and limiting instead. Oversampled source limiting reduces inter-sample overshoot; the mixer's master ceiling remains a separate sample-peak safety measure.

### CPU and GPU

All three suppression modes run in FFmpeg with one audio filter thread per source. Mono voice processes one channel, then feeds both stereo output channels. No PyTorch, CUDA, external inference server or GPU driver is required. RNNoise's small CPU inference cost does not justify a GPU dependency for this release. GPU speech inference is not implemented; selecting a GPU video encoder would not accelerate these audio filters.

Measure the complete preset on your own computer:

```bash
./run.sh --benchmark-audio
```

This reports FFmpeg CPU seconds divided by ten seconds of synthetic audio as a percentage of one core, plus processing speed. It excludes camera capture, composition, video encoding and network output, and is not a prediction of total system CPU. See [audio validation](docs/audio-validation.md) for local measurements and limits. Isolation reduces background sounds; it cannot reliably remove another person speaking over you, repair clipping, or eliminate severe room echo. Reduce neural strength if quiet syllables sound clipped.

Implementation references: [FFmpeg audio filters](https://ffmpeg.org/ffmpeg-filters.html#arnndn), [RNNoise](https://github.com/xiph/rnnoise), and [bundled model provenance](ubuncast/assets/models/NOTICE.md).

## Sources and scenes

| Source | Capture / behavior |
| --- | --- |
| Microphone | USB / system input through PulseAudio, PipeWire's PulseAudio compatibility service, or ALSA |
| Desktop audio | A PulseAudio / PipeWire monitor source, or a manually selected ALSA source |
| Camera | Linux V4L2 device, with configurable capture size and frame rate |
| Screen / window share | Qt desktop picker using the system portal on Wayland, or FFmpeg X11 region capture |
| Video file | Looping or one-shot video, optional soundtrack, independent audio routes |
| Audio file | Looping or one-shot audio, with routes and processing |
| Image / text / color | Position, bounds and opacity; text has its own font, size and color |
| Test pattern / tone | Synthetic inputs for checking the complete signal chain |

Only the selected scene contributes to the program. Scene changes are cuts; new capture sources initialize after the switch. Hidden visual sources continue decoding so they can be shown immediately. Muting affects all of a source's audio routes. A video source's visibility and soundtrack mute are separate controls.

Source order and all source properties persist. The source editor preserves aspect ratio inside the configured rectangle. File audio and video use separate paced decoders; this first version does not provide frame-accurate seeking or an A/V offset control.

### Screen capture on Wayland

Use **Desktop picker / PipeWire portal**. Your desktop presents its own screen / window selection dialog. Install PipeWire, `xdg-desktop-portal`, and your desktop's ScreenCast portal backend if screen sharing is unavailable. Qt Multimedia's FFmpeg backend must be available. X11 region capture requires a real X11 session; it does not capture an arbitrary Wayland desktop through XWayland.

See [Qt screen capture support](https://doc.qt.io/qt-6/qscreencapture.html) and [Qt Multimedia on Linux](https://doc.qt.io/qt-6/qtmultimedia-linux.html).

## Independent audio routes

Each audio source has three route switches:

| Route | Destination |
| --- | --- |
| Program | RTMP, local recording, replay buffer |
| Radio | Icecast output only |
| Monitor | Default system playback output, when headphone monitoring is enabled |

For example, send your microphone to both program and radio, while keeping a video soundtrack out of the radio mix. The USB microphone is opened once and shared across outputs. Live mute, gain and route changes do not reopen it. Capture and processing changes restart the affected source.

Meters show sample peak and RMS in **dBFS**, with green / yellow / red ranges and a peak hold marker. These are real signal measurements, not animations. Headphone monitoring uses ffplay and has software latency; hardware direct monitoring is preferable when you need immediate voice feedback. Use headphones to prevent feedback.

## Icecast setup

In **Studio settings → Icecast**, supply:

- Hostname or IPv4 address, without `http://` or a port suffix.
- Port, usually `8000`, and a mount such as `/live.mp3`.
- Source username, normally `source`, and the mount's **source password**.
- MP3, Opus / Ogg, or AAC / ADTS, bitrate, optional TLS, and station metadata.

Use a matching mount extension for your selected codec. MP3 is the compatibility default. TLS must match your server's actual listener. RTMP and Icecast have separate buttons, statuses and failure handling. A failed network output does not stop local recording or other outputs. Reconnect by starting the failed output again.

Protocol details: [FFmpeg Icecast and RTMP documentation](https://ffmpeg.org/ffmpeg-protocols.html).

## Multiple broadcast destinations

The dashboard's **Broadcast destinations** tab holds server selections and individual controls, with separate **RTMP servers** and **Icecast servers** pages. There are two independently configured destinations of each type. The existing server settings remain in Server 1; Server 2 starts unselected with empty credentials.

- **Configure…** opens the corresponding server's settings. Each has a friendly name and its own credentials. Icecast destinations also have independent codec, mount, TLS, bitrate and station metadata. RTMP destinations share video encoder settings and each has an audio-only switch.
- **Use …** saves whether a server participates in the main Start selected button. Changing selection does not start or stop a connection already running.
- A server's own **Start / Stop** button controls that connection regardless of its selection. The main Stop button stops all connections of that type, including any running server you subsequently unchecked.
- State and errors are independent. An unreachable server does not tear down healthy destinations, recordings or replay. Stop a failed connection before retrying if it is still finishing cleanup.

All destinations share the same captures and source processing. RTMP uses the program audio bus; both Icecast servers use the radio bus. Each destination has its own encoder and bounded queues, so total upload bandwidth and encoding CPU increase with the number of destinations. Check the intended resolution and frame rate on the broadcast machine.

The mobile console has its own **Broadcast destinations** tab with the same selections and individual controls. Server addresses and credentials remain editable only in the desktop settings and are omitted from the console's state response.

## Recording and replay

**Local recording** supports H.264 / AAC in MKV or MP4, and audio-only FLAC, 24-bit WAV, or MP3. Set the folder in **Recording & replay**. MKV is the default for video. Stop recording and allow finalization before opening the file; MP4 especially depends on a clean finish.

Recordings and replay exports appear in the searchable **Recordings** tab. Double-click one to open it, or use **Open folder**. Incomplete files are marked in the catalog rather than reported as successfully saved.

**Replay buffer** continuously writes short encoded segments to a disposable disk cache. Choose a time limit, an MB limit, or both. The oldest completed segments are deleted automatically. Save with **Save replay** or **F9**; the selected segments are copied and remuxed in the background without interrupting the broadcast. Video replays are MKV; audio-only replays are MKA / AAC.

- A replay becomes available after the first completed segment. The most recent in-progress segment is excluded, so the saved replay ends up to one segment behind the current moment.
- Limits apply to completed segments. The active segment, a small manifest, and an export snapshot can temporarily add disk use. Time limits round down to completed segments.
- Stopping the buffer discards its cache. Exported files remain in your recordings folder. Stale disposable caches are removed on the next launch.
- Each active output has its own encoder. Lower resolution / FPS or select a faster encoder preset if the computer cannot keep up. An overloaded encoder fails visibly instead of silently accumulating an unlimited queue or retiming the recording.

## Mobile web console

1. Open **Studio settings → Mobile console**.
2. Enable the console. Choose **Mobile / LAN**, set a password of at least eight characters, and leave the single port at **8787** or select another port.
3. Apply settings. The desktop footer shows the console address. On your phone, open `http://YOUR-COMPUTER-LAN-IP:8787` while connected to the same network.
4. Connect using the console password. Start / stop the selected RTMP or radio destinations, record, keep a replay, switch scenes, or mute sources. Use **Broadcast destinations** to select or control individual servers. Meters and buttons follow the desktop's actual state.

If hostname discovery cannot find your LAN IP, use the address shown by your system's network settings. Permit the chosen TCP port through your local firewall if needed. This is a trusted-LAN HTTP remote; passwords and cookies are not encrypted in transit. Do not expose the port directly to the public internet. A local-only console may run without a password.

Passwords are stored as salted scrypt hashes. Sessions expire, password / bind changes revoke sessions, login attempts are limited, and commands require a CSRF token and matching origin. The console cannot edit credentials or arbitrary files. Usage statistics count successful console visits and actions without storing visitor IP addresses.

## Screen readers and keyboard access

Source, studio and production settings give the actual input controls accessible names and descriptions, including file / color chooser buttons and expandable help. Icon-only dashboard buttons have meaningful names. Mixer mute buttons expose their checked state, and the gain controls report real decibels: the fader steps by 1 dB and the adjacent editor allows 0.1 dB adjustment.

Audio meters retain their visual bars and expose read-only peak / RMS text with dBFS units. The text updates at most once a second and refreshes when focused. Tables retain their items and selection across polling. Notices and errors have readable text; invalid dialog settings move focus to the error. Desktop announcements use Qt's announcement API when available, with native status-bar / focus fallbacks for other Qt bindings.

| Keyboard action | Behavior |
| --- | --- |
| Tab / Shift+Tab | Move through controls, including help buttons and meters |
| Enter on a selected source / recording | Edit the source / open the file |
| Space on a visual source checkbox | Show or hide it |
| Arrow keys in the program preview | Move the selected visual source one canvas pixel |
| Shift+arrow in the preview | Move ten canvas pixels |
| Space on a **?** button | Show / hide that setting's explanation |

The remote console supplies labelled actions and meters, native checkbox selections, keyboard-operated tabs, and separate status / error announcements. Ordinary polling keeps focus on the current control. Login and session expiry move focus into the appropriate view; meter polling is not a live announcement stream.

Linux screen readers use Qt's AT-SPI bridge. If Qt does not detect an active accessibility service on your desktop, try `QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1 ./run.sh`. See [accessibility validation](docs/accessibility-and-destinations.md) for the checks performed and the remaining desktop / live-server checks.

## Appearance, modules, and keyboard controls

Appearance follows the same configurable approach as UbunTunes: a black background and pink accent by default, six neon accents, dark / light mode, installed font selection, point size, and custom background, panel, text, secondary text and accent colors. Light mode uses darker accent variants for legibility. Blank custom colors follow the palette. Compact controls and preview visibility are configurable. Appearance changes work while broadcasting.

Modules can be disabled individually in the administrator dashboard. The mobile console follows the enabled modules. Capture, encoding, output, module and database changes require stopped outputs; live source faders, mute, routes, layout, appearance and console protection can change while broadcasting.

| Action | Default shortcut |
| --- | --- |
| Toggle local recording | Ctrl+R |
| Toggle RTMP | Ctrl+Shift+S |
| Toggle Icecast | Ctrl+I |
| Toggle replay buffer | Ctrl+B |
| Save replay | F9 |
| Mute all audio sources | Ctrl+M |

Shortcuts are editable in **Studio settings → Shortcuts** and apply while the studio window is focused.

## Data and optional MySQL / MariaDB

The default private data directory is `$XDG_CONFIG_HOME/ubuncast` or `~/.config/ubuncast`. Override it using `--data-dir PATH`.

| File | Contents |
| --- | --- |
| `config.json` | Appearance, modules, encoder / output settings, shortcuts, console password hash and service credentials |
| `studio.sqlite3` | Scenes, sources, recording catalog and bounded activity history |
| `usage.sqlite3` | Daily launch / console visit / control action counters |
| `replay-cache/session-*` | Disposable rolling replay segments |

Configuration is validated and saved atomically. JSON, SQLite files and database backups are private to the current user. RTMP, Icecast and database passwords must be available to their clients; service credentials are stored in the private JSON file, while the console password is hashed. FFmpeg destinations can also be visible in the local process list. Keep credentials out of source control.

To migrate:

```bash
.venv/bin/python -m pip install -e '.[mysql]'
```

Create an empty MySQL / MariaDB database and a user permitted to create and modify its tables. In **Studio settings → Database**, choose MySQL / MariaDB and provide the connection settings. **Apply** imports and verifies both SQLite databases, using `studio_` and `usage_` table prefixes, then switches the application to the new backend. Nonempty application tables in the destination are rejected. Existing SQLite files are retained. No running broadcast is migrated.

Switching back to SQLite copies the current data back and makes dated private backups of the previous SQLite databases. Do not edit the retained SQLite files while using MySQL; the active backend is authoritative. To move between two MySQL destinations, return to SQLite first, then migrate to the empty new destination.

## Diagnostics and tests

```bash
./run.sh --diagnose
QT_QPA_PLATFORM=offscreen python3 -m unittest discover -s tests -v
```

The tests exercise the actual FFmpeg encoders, simultaneous recording / replay, audio-only recording, replay exports and pruning, recorded mute behavior, radio DSP ceilings, route isolation, failure isolation, SQL persistence / migration logic, appearance controls, and HTTP authentication / CSRF handling. Synthetic inputs avoid opening a microphone or camera. Network endpoints, physical devices, portal permissions, headphone playback, and a real MySQL server still need verification on the target machine.

For an unattended studio, configure the console and non-interactive sources first, then run `./run.sh --headless`. Headless mode does not open the interactive desktop picker and never automatically starts an output. Stop with Ctrl+C; encoders are finalized before exit.

Source / encoder failures appear in **Activity**, source tooltips and the footer notice. Confirm selected devices, camera-supported sizes and frame rates, service credentials, and FFmpeg capabilities. Use the source editor's **Save** action to retry a failed capture source.

## Project scope

This is an OBS-inspired initial studio, with CPU composition / H.264 encoding, two RTMP destinations and two Icecast destinations. It does not yet include OBS plugins, browser sources, GPU encoders, transitions, automatic network reconnect, media transport / seeking controls, or per-source A/V delay correction. Capture adapters target Linux. See [ARCHITECTURE.md](ARCHITECTURE.md), [STYLE_GUIDE.md](STYLE_GUIDE.md), and [CHANGELOG.md](CHANGELOG.md).

Application source is MIT licensed, © 2026 Tyeme Clifford. External Qt bindings, FFmpeg and other dependencies retain their own licenses.
