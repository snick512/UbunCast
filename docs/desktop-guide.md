# UbunCast desktop guide

[Readme and screenshot tour](../README.md) · [Install](../README.md#install) · [Quick guide](../README.md#quick-guide) · [Relay guide](../ubuncast-relay/README.md)

**An audio studio for the shows you want to share.**

UbunCast is a Linux desktop studio focused on producing **audio casts**: internet radio, live talk shows, interviews, and recorded voice programs. Shape your microphone sound, build your mix, send the show to multiple destinations, and keep recordings and replay clips from the same program.

**Video is basic and serves presentation.** Add cover art, titles, a camera, or a screen share to accompany what listeners hear. Audio production is the focus; the visual tools give your cast a simple on-screen presence.

Add the optional **UbunCast Relay** when you want an audio-only broadcast or a cast with a visual presentation to play on your own website.

**UbunCast Desktop 0.0.2-alpha** · Linux · MIT · © 2026 Tyeme Clifford

This milestone adds an optional **UbunCast** microphone carrying the processed
Main mix into other applications where possible. Bring the broadcast-ready sound
you prepare for RTMP and Icecast into calls, meetings and everyday conversations.
The virtual microphone carries Main, not an independent Radio-only mix. See the
[audio cable guide](audio-cable.md) for activation, Linux audio-server requirements
and routing.

The completed [mobile recording workflow](mobile-recording.md) captures the
original phone feed on Desktop independently of the local studio recording,
with automatic or manual capture, optional phone requests and live caption
exports. Update Desktop and Relay from the same repository revision. The
[0.0.2-alpha release notes](../CHANGELOG.md#desktop-002-alpha--2026-12-27)
cover these additions, local / server Whisper settings and validation limits.

**[Live caption sources](captions.md)** — local or server Whisper recognition, model selection, nine anchored placements, font styling and searchable SRT / WebVTT transcripts.

The **Playlists workspace** offers **Real Shuffle** and configurable **secondary-playlist rotation** for commercials or station IDs. File / folder imports work on first use, show errors and progress, and preserve playback and settings during library updates. Switch back to Studio while the music keeps playing. Icecast Metadata can follow playlist titles, and the existing pad jingles, looping and preview playback controls remain available. See the [changelog](../CHANGELOG.md) and [version history](../VERSIONING.md).

![UbunCast desktop studio with synthetic demo sources](screenshots/studio.png)

[Audio studio features](#audio-tools-for-your-show) · [Host your own broadcast](#put-your-broadcast-on-your-own-website) · [Get started](#get-started) · [Technical details](#technical-details)

## Audio tools for your show

### Give your voice a radio-ready sound

**Radio Ready Production** combines real-time voice isolation, filtering, a gentle gate, voice EQ, compression, and limiting. Reduce background noise, adjust Body and Presence, and keep speech levels more consistent while you stream or record.

Choose Economy, Balanced, or Increased processing power. Voice isolation runs locally on the CPU, and the speech model is bundled with the application. Each effect has its own switch, with plain-language explanations to help you find the sound you want.

For finished recordings, create a **Radio Ready Production** copy with two-pass loudness normalization. Keep the original and prepare a separate version for publishing.

### Build the mix your listeners hear

Bring in microphones, desktop audio, music, and video soundtracks. Use live faders, mute controls, and real peak / RMS meters to manage the mix. Separate **Program**, **Radio**, and **Monitor** routes let you choose what each audience hears: send your microphone to both broadcasts, keep a video soundtrack out of the radio mix, and choose what reaches your headphones.

Audio capture and source processing are shared across outputs, so adding a destination does not open a second microphone or add another voice-isolation pass.

### Keep separate tracks for editing

Record **six independent stereo mixes**: **Main** plus **Tracks 2–6**. Put voice, music, guests, or pad banks on their own tracks, combine several inputs on one track, or send an input to several tracks at once. New inputs feed Main by default.

Select **Mixing…** below the program VU meters, or **Mixing** beside an input's meter, to choose assignments and see all six levels. Enable **Record six stereo tracks** to save them: video recordings use MKV / MP4 with six AAC streams, and audio-only recordings use MKA with six lossless FLAC streams. Main stays the default playback track. Main-only recording remains available.

### Cue sounds and presentation clips from Audio Pad and Video Pad

Add an **Audio Pad** source for up to **10 WAV, FLAC, or MP3 sounds**, or a **Video Pad** for up to **10 video clips**. Their square buttons stack below Sources, with Video Pad above Audio Pad when both are loaded. Click to play, click again to pause, and click again to resume. Every tile has a small **■ Stop** button to stop and rewind it; **Stop all** resets the displayed bank.

Audio sounds can overlap. Each Video Pad bank plays one clip at a time, replacing its picture and soundtrack together when you choose another clip. Slots play once by default. Pausing holds a video's frame, and stopping or finishing clears that video layer to reveal the scene underneath. Bank faders, mute, and Program / Radio / Monitor routes control their audio.

For a background bed during talk, enable the tile's **↻ Loop** button or **Loop** beside the preview's playback controls. The setting is saved for that slot and is also editable in **Edit sounds / Edit clips**. Turning Loop on does not start an idle slot; turning it off lets the current pass finish. Pause, resume, seek and Stop still work. One upcoming repeat is preloaded in bounded buffers, without caching the entire file. Use the bank fader to place a bed behind your microphone.

**Seek and control playback below the program preview.** The selector identifies the Audio Pad sound or Video Pad clip being controlled; triggering a pad selects it automatically. Use **Play / Pause / Resume**, click anywhere on the seek bar, or drag and release to change position. The readout shows elapsed time, total duration and time remaining. Keyboard controls include Left / Right for one second, Page Up / Down for ten seconds, and Home / End for the beginning / end.

Seeking while paused keeps the clip paused and shows the new video frame. Seeking a stopped slot cues it at that position, ready to resume. A playing clip continues from its new position, with video and soundtrack seeking together. Seeking one Audio Pad sound preserves other overlapping sounds; Video Pad keeps one clip per bank. Seeking to the end finishes the slot; Play restarts it, and Stop rewinds to zero. The controls remain available when the preview is hidden. Duration inspection runs in the background; a file with no readable duration can still play, with seeking disabled. These controls change the pad heard on its enabled broadcast, recording and local routes.

New Audio Pads include four original futuristic / chiptune sounds, ready to play:

| Slot | Sound | Use | Length |
| --- | --- | --- | --- |
| 1 | **Neon Boot** | Space-synth intro with a build, breakdown and landing | 1:00 |
| 2 | **Packet Shift** | Mid-show segue / musical catch | 0:08 |
| 3 | **Orbit Offline** | Closing groove and soft sign-off | 0:16 |
| 4 | **Quantum Quiz** | Original game-show thinking bed with clock ticks and an answer chime | 0:30 |

They ship as stereo 48 kHz lossless FLAC, with matched loudness and faded edges, under the project's MIT license. Replace or clear any slot as usual. For an existing bank, select **Edit sounds → Add starter sounds to empty slots**; assigned files and reserved labels are preserved. Existing banks keep their current assignments.

Each Audio Pad and Video Pad bank has a **Play on system output** switch directly above its tiles and in its source settings. It lets you hear the bank through your default speakers or headphones without enabling **Headphone monitor**. New banks enable it; existing banks keep it off until selected. Source gain, master gain, mute, pause and Stop apply, while stream and recording routing stays independent. If both local playback and monitoring are on, the bank plays once through the same output device. Regular pad playback uses its normal mix level; the Headphone gain setting applies to sources heard through the monitor route. Use headphones when a microphone or desktop capture could pick up the local output.

Use **Studio settings → Shortcuts → Audio Pad** or **Video Pad** for optional play / pause keys and a bank stop shortcut. Each has its own section and starts disabled. Existing Sample Pad assignments and shortcuts are retained as Audio Pad.

### Play music and rotate commercials in a separate workspace

Select **Playlists** at the top left, or press **Alt+2**. **Studio / Alt+1** returns to the live production view. Workspaces share the same broadcast, recording and audio engine; switching views or scenes keeps playlist playback running.

1. Choose **Add files** or **Add folder** directly, or use **New** to name an empty playlist first. With no selected playlist, accepting the picker creates one named **Music** or after the selected folder, and selects it as Primary if none is configured. Cancelling the picker leaves the library unchanged. Folder import includes subfolders and skips duplicate paths within that playlist. Imports read artist, title and duration in the background, show progress, and can be cancelled. Audio formats include WAV, FLAC, MP3, Ogg, Opus, AAC, M4A and AIFF; video files can supply their soundtracks.
2. Search the track list by title, artist or filename. Select entries to remove them, or clear the search and use **↑ / ↓** to change their order. Deleting a playlist or removing entries keeps the media files on disk. Playlists reference the original files, so keep their folders available.
3. Set each playlist to **In order** or **Real Shuffle**. Real Shuffle follows the UbunTunes concept: play every available track once before another cycle, prefer tracks outside the adjustable recent-memory window, and avoid repeating the last song at the cycle boundary when another is available. The full-cycle exclusion is independent of the memory size. Cycle progress and recent history survive app restarts; **Clear history** starts a fresh cycle while excluding the track still playing.
4. Choose **Primary playlist**, set **Repeat primary playlist**, and select **Apply rotation & routing**. The editor's playlist selector only chooses what you edit. Use **Play / Pause**, **Stop**, **Previous**, **Next**, or double-click a track in the primary playlist. The seek bar supports mouse and keyboard control, with elapsed, duration and remaining time. Previous / Next follow the recent playback timeline before choosing another shuffle pick.
5. For commercials or station IDs, create a different playlist, select it as **Secondary playlist**, and enable **rotation breaks**. The defaults insert **1–3 tracks after 30–45 minutes of music**. Configure minimum / maximum music minutes and tracks per break here or in **Studio settings → Playlists**. Set each pair equal for a fixed interval or track count, then apply.

Imports stay with the playlist selected when their picker opened. Adding media clears the selected playlist's search filter so new tracks are visible, and tracks appear during the import. The status names the destination and counts additions, duplicates, unsupported files and failures; error details identify issues such as unreadable folders, invalid media or a missing `ffprobe` executable. A bad subfolder does not prevent importing other files. Fix the reported issue and select the files again to retry; existing entries are skipped without probing again. Cancelling retains files already imported. Rotation edits remain in the form when live gain or routing changes elsewhere.

Rotation counts primary audio actually consumed by the mixer. Pauses, commercial playback and time skipped by seeking do not count. A song always finishes before a scheduled break; after the break, music resumes where its ordered or shuffle cycle left off. The secondary playlist has its own playback order and saved position, advances across breaks, and never repeats an entry inside one break. A shorter secondary list limits the break count. Missing / unreadable files are skipped; if all music entries fail, the player stops with a notice. An empty or unavailable secondary list lets music continue.

**Playlist player** appears as an input in Studio's Audio mixer and **Mixing selections**. It feeds Main and Icecast radio by default; assign it to any combination of recording tracks 2–6 as well. Configure its gain, mute, Program / Radio / Monitor routes and **Play through regular output** in the workspace or Studio settings. Regular output uses the default audio device without enabling Monitor and does not duplicate monitored playback. Two bounded decoders prepare current / upcoming tracks; files are not cached or loaded entirely into memory. Playlist playback starts stopped after app launch; streams and recordings still use their own Start controls.

Playlists, searchable track metadata and shuffle state are stored in the studio SQL database and included in optional SQLite ↔ MySQL / MariaDB migration. Rotation and routing preferences live in JSON. Stop playlist playback and finish or cancel imports before migrating databases. The Playlists module can be hidden in Studio settings.

### Show the current song on your picture

Select **Add source → Now playing (Playlist)**. It automatically follows the current artist / title, including shuffle, Next / Previous and secondary rotation. **Position** offers nine one-click screen presets and safe margins; **Font & background** controls font, size, style, colors and transparency. The live preview shows your layout while editing. It starts at the top left, clears when stopped by default and appears in video recordings, RTMP and replay. See the [now-playing guide](now-playing.md) for pause / idle options and setup.

### Set the song title your Icecast listeners see

Open **Metadata**, beside **Audio mixer** and **Recordings**. Enter a song / title and select **Publish manual title**, or choose **Follow Audio Pad**, **Follow Video Pad**, **Follow Audio and Video Pads**, **Follow playlist player**, or **Follow playlists and pads**, then **Save & apply**. Choose either or both Icecast servers; each active destination has its own confirmation and retry status.

Automatic mode uses the most recently started or resumed eligible input sent to the radio mix. It reads embedded artist / title tags, then falls back to the pad label or filename. Playlist mode follows the current music or commercial track; the combined mode also considers pad playback. Paused, stopped, muted, silent and non-radio inputs are excluded. Repeating beds and seeking do not replace a newer foreground title. Set **Title when nothing is playing** to your show name, or leave it blank to clear the previous song when no eligible input is playing. Manual publishing switches back to Manual mode.

Live title changes use Icecast's mount metadata interface with the source account already saved in Broadcast destinations. **MP3 and AAC** mounts support this method; **Ogg/Opus** needs in-stream metadata and is reported as unsupported here. Updates run separately from the audio engine and retain the current stream connection. New installations leave title updates disabled until enabled or a manual title is published.

### Reach more listeners at once

Send your program to **two Icecast servers and two RTMP destinations simultaneously**, while making a local recording and keeping a replay buffer. Icecast carries your radio mix; RTMP can carry audio alone or audio with a basic visual presentation. Each destination has its own start, stop, status, and error handling, so one failed connection can be handled while the others continue.

The **Broadcast destinations** tab keeps server selections together, with separate pages for internet radio and RTMP streaming.

### Keep the full show and the moments worth sharing

Record audio locally while you broadcast, or save audio with its visual presentation. Choose Main-only FLAC, 24-bit WAV, or MP3, six-track MKA / FLAC, or H.264 / AAC video in MKV or MP4 with one or six audio tracks. Find completed files in the searchable **Recordings** tab, open their folder, or make a production copy.

The rolling replay buffer keeps recent material within your chosen time and storage limits. Press **F9** or **Save replay** to export a clip from completed segments in the background. Older cached segments are cleared automatically.

### Give your audio cast a simple visual presentation

Use saved scenes to display artwork, text, color layers, a camera, a screen or window share, or a video file alongside the audio. Arrange visual sources in the live preview, show or hide layers, and switch scenes with simple cuts.

These are basic presentation tools for the audio program. Video composition and H.264 encoding run on the CPU; keep resolution, frame rate, and the number of active outputs appropriate for your computer. Audio-only broadcasting, recording, and replay are available when you do not need a picture.

### Run the studio from your phone

Use the password-protected **mobile web console** on your local network to start or stop destinations, switch scenes, mute sources, record, and save replays. Its controls and meters follow the desktop studio's actual state.

### Make the workspace yours

Start with a black background and pink accent, or choose light mode and green, purple, blue, red, or orange accents. Adjust fonts, sizes, colors, keyboard shortcuts, and visible modules from Studio settings.

Labelled controls, keyboard navigation, readable meter values, and expandable help make the studio easier to operate and learn. See the accessibility notes below for platform validation details.

## Built for the way you broadcast

| Your show | What UbunCast brings to it |
| --- | --- |
| Internet radio | Live voice processing, independent radio routing, and two Icecast destinations |
| Audio casts and recorded voice | Microphone processing, music / desktop-audio mixing, searchable recordings, and separate production copies |
| Live talk shows and interviews | Consistent voice levels, multiple streaming destinations, a local recording, and optional camera / title presentation |
| Audio-led lessons and demonstrations | Microphone and desktop audio, replay clips, and an optional screen or window share |
| Community broadcasts | An audio production studio plus an optional relay and a player on your own public domain |
| Casts with a visual presentation | Basic scenes, artwork, titles, camera / screen sources, and audio with video recording |

## Put your broadcast on your own website

**UbunCast Relay** extends the studio with an independent broadcast server for audio-only casts or casts with video presentation. Run it on a reachable Linux machine at home or on a hosted server, then connect UbunCast as its RTMP source.

The relay receives your feed, transcodes it for browser playback, and offers two delivery choices:

- **Local delivery:** serve the live media from the relay server.
- **S3 delivery:** automatically upload completed live segments and playlists to S3 compatible storage. Viewers retrieve the media directly from the bucket or its CDN.

Export the **Video.js viewer** as a ZIP and put it on your public website. The viewer can live on a different machine and domain from the relay. In S3 mode, playback and broadcast status come from the bucket, so the relay's web dashboard can remain private. Optional visitor counts operate separately from playback.

The player supports audio-only and video broadcasts, live/offline status, and reconnection between shows. Its playback formats target modern browsers on Android, iPhone/iPad, macOS, Windows, and Linux; check your intended devices when deploying.

| Part | Its role |
| --- | --- |
| **UbunCast desktop** | Process and mix audio, stream, record, save replays, and add an optional visual presentation |
| **UbunCast Relay** — optional | Receive the broadcast, transcode it, and publish the live media locally or to S3 |
| **Video.js public viewer** | Let your audience listen, or watch the accompanying presentation, from your website |

The relay has its own installer and password-protected dashboard for input keys, encoding, storage, viewer branding, and retention. It lives entirely in [`ubuncast-relay/`](../ubuncast-relay/README.md) and can be installed independently of the desktop studio.

## Get started

### Install the desktop studio

From the repository root on Ubuntu or Debian:

```bash
sudo apt install python3 python3-venv ffmpeg libegl1 libopengl0 libxcb-cursor0 libxkbcommon-x11-0
./install.sh --desktop
./run.sh
```

The installer sets up the Python environment. `--desktop` also adds a launcher and icon for the current user. Requirements, manual installation, and a demo profile are in the technical section below.

### Build your first audio cast

1. **Add your microphone.** Select **Add source → USB / system microphone** and choose your device.
2. **Set your sound.** New microphones start with **Radio Ready Production**. Check the meters as you speak, set your physical input gain to avoid clipping, and adjust Voice isolation or Production tone as needed.
3. **Build your mix.** Add music or desktop audio if needed, set source faders, and choose the Program, Radio, and Monitor routes.
4. **Connect your destinations.** Enter server addresses and credentials in **Studio settings → Icecast** or **RTMP**. Each supports Server 1 and Server 2. For audio-only RTMP, enable **Send audio only** in that server's profile.
5. **Go live.** Open **Broadcast destinations**, select the servers you want, and use **Start selected Icecast** and/or **Start selected RTMP**.
6. **Keep a copy.** Start local recording or the replay buffer when you want to save the show or capture clips. In **Studio settings → Recording & replay**, select **Record audio only** and **Audio-only replay** for an audio-only workflow.

To add a visual presentation, place artwork, titles, a camera, a screen share, or video in the scene. Double-click a source to edit it and drag visual sources in the preview to position them. Turn off the corresponding audio-only output switches when you want those visuals included.

The optional relay can occupy one RTMP destination while another carries the same program to a different service.

### Add your own relay and public viewer

On the Linux machine that will host the relay, use the `ubuncast-relay/` directory:

```bash
cd ubuncast-relay
sudo apt install python3 python3-venv ffmpeg
./install.sh
./run.sh serve
```

Choose an administrator password during installation, then open **http://127.0.0.1:8788/** on that machine.

1. In **RTMP input**, set the hostname your studio can reach, then reveal the server URL and private stream key.
2. Paste those into an RTMP server profile in the desktop studio, select that destination, and start streaming.
3. In the relay's **S3 delivery** page, choose **Local server only** or configure **S3 compatible storage** and its public playback URL.
4. In **Public viewer**, configure your viewer origin and appearance, then download the viewer ZIP and extract it into your website's public folder. Re-export after changing the source or branding.

Public deployment needs reachable addresses, HTTPS, and the appropriate playback permissions. The [relay setup guide](../ubuncast-relay/README.md) covers router access, S3 credentials, CORS, retention, and service deployment.

## Technical details

Expand the sections below for setup requirements, signal paths, formats, deployment behavior, and development notes.

<details>
<summary><strong>Desktop requirements, installation options, and demo mode</strong></summary>

### Install and launch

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
.venv/bin/python -m pip install --upgrade --no-deps --only-binary=:all: --require-hashes -r requirements-bootstrap.txt
.venv/bin/python -m pip install -e .
.venv/bin/ubuncast
```

`./install.sh --desktop` also installs a launcher and icon for the current user. `./install.sh --mysql` installs the optional database driver. Nothing requires MySQL, PHP, a web framework, or OBS to run.

To try the dashboard with synthetic sources in a separate profile:

```bash
./run.sh --data-dir /tmp/ubuncast-demo --demo
```

The demo adds a title, background, and quiet test tone only if the scene is empty. It does not start a stream, recording, replay buffer, or headphone playback.

</details>

<details>
<summary><strong>Voice isolation, Radio Ready Production, and file mastering</strong></summary>

### Radio Ready Production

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

#### Completed-file production copies

Select a completed recording, then click **Recordings → Radio Ready Production**. You can also choose a raw media file. The dialog saves the loudness / bitrate / processing switches as administrator preferences. Leave **Apply voice processing** off for recordings that already contain the live voice chain; enable it for raw speech and choose either the preset or a saved audio source's processing settings. Stop outputs before mastering so the live program retains its CPU budget.

The first pass measures the file; the second uses those measurements to normalize it. The original is kept, the copy gets a new name, and video is copied without re-encoding. Silent input stays silent. Cancellation removes the partial copy. MP4 / MKV use AAC; audio files retain FLAC, 24-bit WAV, MP3 or M4A as appropriate. Loudness and true-peak values are targets; lossy encoding can alter the final decoded peaks.

```bash
./prod.sh raw-interview.mp4 produced-interview.mp4
# Finish a recording that already has live processing:
./run.sh --master-file recording.mkv --master-output mastered.mkv
```

Two-pass mastering needs a completed file. It is kept out of the live capture path, avoiding the multi-second look-ahead of dynamic live loudness normalization. The live preset uses compression and limiting instead. Oversampled source limiting reduces inter-sample overshoot; the mixer's master ceiling remains a separate sample-peak safety measure.

#### Local processing and CPU use

All three suppression modes run locally on the CPU in FFmpeg with one audio filter thread per source. Mono voice processes one channel, then feeds both stereo output channels. No PyTorch, CUDA, external inference server or GPU driver is required. The same processed audio feeds every enabled output; voice isolation is not repeated for each destination.

Measure the complete preset on your own computer:

```bash
./run.sh --benchmark-audio
```

This reports FFmpeg CPU seconds divided by ten seconds of synthetic audio as a percentage of one core, plus processing speed. It excludes camera capture, composition, video encoding and network output, and is not a prediction of total system CPU. See [audio validation](audio-validation.md) for local measurements and limits. Isolation reduces background sounds; it cannot reliably remove another person speaking over you, repair clipping, or eliminate severe room echo. Reduce neural strength if quiet syllables sound clipped.

Implementation references: [FFmpeg audio filters](https://ffmpeg.org/ffmpeg-filters.html#arnndn), [RNNoise](https://github.com/xiph/rnnoise), and [bundled model provenance](../ubuncast/assets/models/NOTICE.md).

</details>

<details>
<summary><strong>Sources, scenes, screen capture, and audio routing</strong></summary>

### Sources and scenes

| Source | Capture / behavior |
| --- | --- |
| Microphone | USB / system input through PulseAudio, PipeWire's PulseAudio compatibility service, or ALSA |
| Desktop audio | A PulseAudio / PipeWire monitor source, or a manually selected ALSA source |
| Camera | Linux V4L2 device, with configurable capture size and frame rate |
| Screen / window share | Qt desktop picker using the system portal on Wayland, or FFmpeg X11 region capture |
| Video file | Looping or one-shot video, optional soundtrack, independent audio routes |
| Audio file | Looping or one-shot audio, with routes and processing |
| Audio Pad | Up to ten WAV / FLAC / MP3 sounds; four original starter cues, optional per-slot looping, play / pause / resume, seek / timing, individual stops and independent local playback |
| Video Pad | Up to ten video clips; optional per-slot looping, synchronized picture / soundtrack playback and seeking, pause / resume, stop / clear, independent local playback, position and opacity |
| Image / text / color | Position, bounds and opacity; text has its own font, size and color |
| Test pattern / tone | Synthetic inputs for checking the complete signal chain |

Only the selected scene contributes to the program. Scene changes are cuts; new capture sources initialize after the switch. Hidden visual sources continue decoding so they can be shown immediately. Muting affects all of a source's audio routes. A video source's visibility and soundtrack mute are separate controls.

Source order and all source properties persist. The source editor preserves aspect ratio inside the configured rectangle. Ordinary **Audio file** and **Video file** sources use paced file readers. Interactive seeking is available through **Audio Pad / Video Pad**, where video and soundtrack advance on the shared mixer clock. A per-source A/V offset control is not available.

#### Screen capture on Wayland

Use **Desktop picker / PipeWire portal**. Your desktop presents its own screen / window selection dialog. Install PipeWire, `xdg-desktop-portal`, and your desktop's ScreenCast portal backend if screen sharing is unavailable. Qt Multimedia's FFmpeg backend must be available. X11 region capture requires a real X11 session; it does not capture an arbitrary Wayland desktop through XWayland.

See [Qt screen capture support](https://doc.qt.io/qt-6/qscreencapture.html) and [Qt Multimedia on Linux](https://doc.qt.io/qt-6/qtmultimedia-linux.html).

### Independent audio routes

Each audio input can feed Main, any combination of recording tracks 2–6, and the independent radio / monitor routes:

| Route | Destination |
| --- | --- |
| Main / program · track 1 | RTMP, Main recording track, replay buffer |
| Recording tracks 2–6 | Additional stereo mixes saved in six-track recordings |
| Radio | Icecast output only |
| Monitor | Default system playback output, when headphone monitoring is enabled |
| Regular pad playback | Default system output for banks with **Play on system output** enabled, independently of headphone monitoring |

For example, send your microphone to both program and radio, while keeping a video soundtrack out of the radio mix. The USB microphone is opened once and shared across outputs. Live mute, gain and route changes do not reopen it. Capture and processing changes restart the affected source.

Meters show sample peak and RMS in **dBFS**, with green / yellow / red ranges and a peak hold marker. These are real signal measurements, not animations. Headphone monitoring uses ffplay and has software latency; hardware direct monitoring is preferable when you need immediate voice feedback. Use headphones to prevent feedback.

### Six-track recording and Mixing selections

1. Select **Mixing…** below the program VU meters or **Mixing** beside an input's VU. The panel shows each input against **Main · 1** and **Tracks 2–6**, with six live meters above the assignments.
2. Check any combination in a row. Several inputs may share a track, and each input may feed several tracks. New inputs start on Main only. **Reset inputs to Main** restores that selection for the current scene; existing saved routes are preserved until changed.
3. Enable **Record six stereo tracks**, then Apply. The same setting is available under **Studio settings → Recording & replay**. Stop outputs before changing the file mode. Assignments themselves can change live without reopening capture devices.
4. Start recording. Choose MKV or MP4 for video with six AAC audio streams. For audio-only recording, six-track mode automatically creates an MKA file with six FLAC streams. Turn the mode off to use the existing Main-only FLAC, WAV, or MP3 choice.

For example:

| Input | Main | Track 2 | Track 3 | Track 4 | Track 5 | Track 6 |
| --- | --- | --- | --- | --- | --- | --- |
| Voice microphone | Yes | Yes | — | — | Yes | — |
| Music / desktop audio | Yes | — | Yes | — | — | — |
| Guest microphone | Yes | — | — | Yes | Yes | — |
| Audio Pad | Yes | — | — | — | — | Yes |

Main contains the live mix; Track 5 combines the two microphones. Every recorded track is stereo at 48 kHz. Empty mixes are recorded as silence, keeping all six streams aligned. Track names are embedded in the file and Main is its default playback track; use an editor or player with audio-track selection to access the other mixes.

Removing an input from Main removes it from RTMP, Main-only recordings and replay while leaving its other track assignments independent. Radio and headphone switches keep their own routing. Source processing, gain and mute apply to every assigned track, and the master gain / safety ceiling is applied to each mix. Track membership is also editable in the source's **Audio routes** tab. Replay continues to save Main.

### Audio Pad and Video Pad setup

1. Select **Add source → Audio Pad** or **Video Pad** and name the bank.
2. In **Sounds** or **Clips**, choose up to ten files and optional button labels. New Audio Pads start with the four included jingles listed above; replace or clear them as needed. Use **Add starter sounds to empty slots** to add them to an existing bank. Audio Pad accepts WAV, FLAC and MP3. Video Pad accepts MP4, M4V, MKV, MOV, WebM, AVI, MPEG / MPG and TS, subject to FFmpeg's codec support. Blank labels use filenames; clear a file field to empty that slot. Your files stay in their original location; included sounds ship with the application.
3. Choose **Play on system output** to hear the bank without enabling Headphone monitor. New banks enable this switch; existing banks remain opt-in. Configure **Audio routes** for the stream and recording mixes. Video Pad also offers **Include soundtrack** and **Position** settings; enable the soundtrack to hear its audio. New Video Pad sources start at the front of the scene; use source ordering, position, visibility and opacity to arrange the presentation.
4. Save. Controls appear below Sources, with Video Pad above Audio Pad when both exist. Drag the Sources divider to resize the area; the grid adapts to its width and the bank stack scrolls on smaller windows. **Edit sounds** / **Edit clips** reopens the displayed bank's settings.
5. Click a tile to play once, click again to pause, and click again to resume from the same position. The tile's small **■** button stops and rewinds that slot. **Stop all** resets the displayed bank. Empty slots are disabled.
6. Use the playback strip **below the program preview** to select a sound / clip, Play / Pause / Resume, and seek by clicking or dragging the slider. The strip follows newly triggered slots and shows elapsed time, duration and time remaining in tenths of a second. Paused or stopped clips stay paused at a new cue position; playing clips continue. With the slider focused, Left / Right seek one second, Page Up / Down ten seconds, and Home / End the beginning / end. The controls stay available when the preview is hidden.
7. For pad trigger shortcuts, open **Studio settings → Shortcuts → Audio Pad** or **Video Pad**. For example, assign `Ctrl+1` to audio slot 1 and `Alt+1` to video slot 1. Optional keys perform the same play / pause / resume action. Each type has a bank stop shortcut. Blank entries disable keys; duplicates and prefix conflicts across all shortcut sections are rejected.
8. Enable **Loop** on any slot you want to repeat. Use the tile's **↻** button, the selected slot's preview control, or **Loop pad …** in source settings. Switching it off finishes the current pass. Stop, Stop all, scene changes and seeking to the end finish the active playback even when the saved Loop preference is on.

Audio slots can overlap. Each Video Pad bank has one current clip: choosing a different slot stops the previous clip and switches both video and soundtrack. Pause holds the current frame and silences that clip's audio; resume continues both. Stop and completion with Loop off remove the Video Pad picture so other scene sources or the canvas background become visible. A later Play begins at the start. Loop repeats the same clip's picture and soundtrack together. To send video, turn off the relevant output's audio-only switch.

Selecting a pad source or choosing its bank below Sources changes that type's shortcut target. Shortcuts act in the main studio window; holding a key does not repeatedly trigger a pad. Leaving a scene, removing a bank, or editing its media / processing configuration stops it. Returning does not start it automatically. Existing audio-bank names, files and shortcut assignments remain saved through the Sample Pad rename.

Duration inspection runs in the background; decoding starts when a pad is played or cued. Media decodes into bounded buffers. Paused decoders retain their buffered position instead of skipping ahead; no full-file memory cache is required. Allow for FFmpeg startup and buffering. Video and soundtrack advance on the shared mixer clock, including hidden or silent video clips. Optional source processing applies to each sound / soundtrack; source faders, mute and routes control the bank mix sent to streams, recordings, replay and local output. Regular pad playback and headphone monitoring share one output player, so a bank enabled on both is heard once. Video composition and encoding remain CPU based. Leave headroom when overlapping audio.

Looping prepares at most one upcoming playback voice per active slot; a video voice coordinates picture and soundtrack readers. Audio keeps valid partial blocks and fills repeat boundaries from the next pass, while video replaces its picture and soundtrack together on the shared clock. Turning the loop switch on or off does not reopen the current voice. Playback position wraps for each pass; automatic title selection retains the original start / resume priority.

</details>

<details>
<summary><strong>RTMP, Icecast, multiple destinations, recording, and replay</strong></summary>

### Basic video presentation and encoding

Visual outputs use CPU-based H.264 / AAC encoding. In **Studio settings → Video & audio**, configure the canvas size, frame rate, encoder speed, stream bitrate, recording / replay CRF, and stream keyframe interval. Lower CRF values increase file quality and size. Keep these settings modest when the computer is also handling voice processing and several outputs.

For an audio-only cast, enable **Send audio only** for each RTMP destination and choose **Record audio only** / **Audio-only replay** under **Recording & replay** as needed. Icecast is always audio-only. Video remains available for basic scene presentation when those switches are off.

### Icecast setup

In **Studio settings → Icecast**, supply:

- Hostname or IPv4 address, without `http://` or a port suffix.
- Port, usually `8000`, and a mount such as `/live.mp3`.
- Source username, normally `source`, and the mount's **source password**.
- MP3, Opus / Ogg, or AAC / ADTS, bitrate, optional TLS, and station metadata.

Use a matching mount extension for your selected codec. MP3 is the compatibility default. TLS must match your server's actual listener. RTMP and Icecast have separate buttons, statuses and failure handling. A failed network output does not stop local recording or other outputs. Reconnect by starting the failed output again.

Protocol details: [FFmpeg Icecast and RTMP documentation](https://ffmpeg.org/ffmpeg-protocols.html).

### Icecast current-song metadata

The **Metadata** tab saves its mode, manual / idle titles and target-server selections in private JSON preferences. Use **Publish manual title** for an immediate manual override; a blank title clears the song. **Save & apply** enables or disables following pads and can be used while broadcasting. The configured title is also sent when an Icecast destination becomes active again.

| Title control | Behavior |
| --- | --- |
| Manual | Publish the exact entered title / song text |
| Follow Audio Pad | Follow eligible Audio Pad sounds only |
| Follow Video Pad | Follow eligible Video Pad soundtracks only |
| Follow Audio and Video Pads | The most recently started / resumed eligible slot wins |

Only unmuted, playing slots with audio and a radio route qualify. When a foreground clip finishes or pauses, a still-playing background bed can supply the title again. With no eligible clip, the idle title is used. Seek operations and automatic repeats preserve priority. Embedded tags are read by the existing FFprobe dependency; no music database or cloud lookup is involved.

Each selected active server receives its own authenticated UTF-8 `/admin/metadata` request. The client checks Icecast's success response, coalesces superseded titles, limits update frequency, retries failures independently and reapplies the title after reconnecting. Failed title requests do not stop audio, recording, replay or other destinations. Credentials, server addresses and request details are omitted from the public metadata status. Source accounts need permission to update their mount; no additional administrator password is stored.

This title-update method supports MP3 and AAC / ADTS mounts. Ogg/Opus would require new in-stream tags from the encoder and is explicitly marked unsupported for live title changes. See the [Icecast admin interface](https://www.icecast.org/docs/icecast-latest/admin_interface/) and its [metadata-update form and codec notice](https://github.com/xiph/Icecast-Server/blob/master/admin/updatemetadata.xsl).

### Multiple broadcast destinations

The dashboard's **Broadcast destinations** tab holds server selections and individual controls, with separate **RTMP servers** and **Icecast servers** pages. There are two independently configured destinations of each type. The existing server settings remain in Server 1; Server 2 starts unselected with empty credentials.

- **Configure…** opens the corresponding server's settings. Each has a friendly name and its own credentials. Icecast destinations also have independent codec, mount, TLS, bitrate and station metadata. RTMP destinations share video encoder settings and each has an audio-only switch.
- **Use …** saves whether a server participates in the main Start selected button. Changing selection does not start or stop a connection already running.
- A server's own **Start / Stop** button controls that connection regardless of its selection. The main Stop button stops all connections of that type, including any running server you subsequently unchecked.
- State and errors are independent. An unreachable server does not tear down healthy destinations, recordings or replay. Stop a failed connection before retrying if it is still finishing cleanup.

All destinations share the same captures and source processing. RTMP uses the program audio bus; both Icecast servers use the radio bus. Each destination has its own encoder and bounded queues, so total upload bandwidth and CPU encoding work increase with the number of destinations. Check the intended audio configuration and, when using visual presentation, resolution and frame rate on the broadcast machine.

The mobile console has its own **Broadcast destinations** tab with the same selections and individual controls. Server addresses and credentials remain editable only in the desktop settings and are omitted from the console's state response.

### Recording and replay

**Local recording** supports Main-only FLAC, 24-bit WAV, or MP3, six-track audio-only MKA / FLAC, and H.264 / AAC in MKV or MP4 with one or six stereo audio tracks. Set the folder, audio-only switch and **Record six stereo tracks** option in **Recording & replay** or use the Mixing panel. Main-only mode is retained by default for existing workflows; choose six-track mode to save the extra mixes. MKV is the default video container. Stop recording and allow finalization before opening the file; MP4 especially depends on a clean finish.

**Radio Ready Production** processes the Main / first audio stream of a multitrack recording and copies its additional streams unchanged into an MKV, MP4 or MKA production copy. It rejects a single-track output format when that would discard additional tracks. Video packets are copied as before.

Recordings and replay exports appear in the searchable **Recordings** tab. Double-click one to open it, or use **Open folder**. Incomplete files are marked in the catalog rather than reported as successfully saved.

**Replay buffer** continuously writes short encoded segments to a disposable disk cache. Choose a time limit, an MB limit, or both. The oldest completed segments are deleted automatically. Save with **Save replay** or **F9**; the selected segments are copied and remuxed in the background without interrupting the broadcast. Video replays are MKV; audio-only replays are MKA / AAC.

- A replay becomes available after the first completed segment. The most recent in-progress segment is excluded, so the saved replay ends up to one segment behind the current moment.
- Limits apply to completed segments. The active segment, a small manifest, and an export snapshot can temporarily add disk use. Time limits round down to completed segments.
- Stopping the buffer discards its cache. Exported files remain in your recordings folder. Stale disposable caches are removed on the next launch.
- Each active output has its own encoder. Lower resolution / FPS or select a faster encoder preset if the computer cannot keep up. An overloaded encoder fails visibly instead of silently accumulating an unlimited queue or retiming the recording.

</details>

<details>
<summary><strong>Mobile console, accessibility, appearance, and keyboard controls</strong></summary>

### Mobile web console

1. Open **Studio settings → Mobile console**.
2. Enable the console. Choose **Mobile / LAN**, set a password of at least eight characters, and leave the single port at **8787** or select another port.
3. Apply settings. The desktop footer shows the console address. On your phone, open `http://YOUR-COMPUTER-LAN-IP:8787` while connected to the same network.
4. Connect using the console password. Start / stop the selected RTMP or radio destinations, record, keep a replay, switch scenes, or mute sources. Use **Broadcast destinations** to select or control individual servers. Meters and buttons follow the desktop's actual state.

If hostname discovery cannot find your LAN IP, use the address shown by your system's network settings. Permit the chosen TCP port through your local firewall if needed. This is a trusted-LAN HTTP remote; passwords and cookies are not encrypted in transit. Do not expose the port directly to the public internet. A local-only console may run without a password.

Passwords are stored as salted scrypt hashes. Sessions expire, password / bind changes revoke sessions, login attempts are limited, and commands require a CSRF token and matching origin. The console cannot edit credentials or arbitrary files. Usage statistics count successful console visits and actions without storing visitor IP addresses.

### Screen readers and keyboard access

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

Linux screen readers use Qt's AT-SPI bridge. If Qt does not detect an active accessibility service on your desktop, try `QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1 ./run.sh`. See [accessibility validation](accessibility-and-destinations.md) for the checks performed and the remaining desktop / live-server checks.

### Appearance, modules, and keyboard controls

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

Separate **Audio Pad** and **Video Pad** subsections each provide ten optional play / pause triggers plus **Stop all pads in this bank**. All new assignments start blank; existing Audio Pad keys are preserved. They control the displayed bank of that type below Sources. Studio shortcuts remain under **Studio controls**.

</details>

<details>
<summary><strong>Relay server, S3 delivery, and public viewer deployment</strong></summary>

### From studio to audience

```mermaid
flowchart TD
    Studio["UbunCast desktop"] -->|RTMP| Relay["UbunCast Relay"]
    Relay -->|"Local HLS delivery"| Viewer["Video.js viewer on your website"]
    Relay -->|"Automatic HLS uploads"| Bucket["S3 bucket or CDN"]
    Bucket -->|"Playlists and media"| Viewer
```

The relay accepts one authenticated publisher at a time. Its default output is a single H.264/AAC HLS rendition using fragmented MP4 segments, capped at 720 pixels high, 30 FPS, 2,500 kbps video, and 128 kbps audio. Bitrates, picture height, encoder preset, CPU threads, segment length, live window, and retention are configurable. Audio-only mode publishes AAC HLS.

The relay uses Python 3.11+ and FFmpeg/ffprobe. Its Python server has no mandatory third-party packages. It has its own virtual environment, private JSON settings, SQLite database, administrator password, and optional MySQL/MariaDB driver. The viewer is static HTML, CSS, and JavaScript with Video.js; the installer downloads the player assets for local hosting, with a pinned CDN fallback.

### Three distinct web and input surfaces

| Surface | Default | Purpose |
| --- | --- | --- |
| Desktop mobile console | Port `8787`, when enabled | Trusted-LAN control of the desktop studio |
| Relay administrator dashboard | `http://127.0.0.1:8788/` | Relay configuration and operations |
| Relay RTMP input | Port `1935`, application `live` | Stream-key-protected broadcaster input |
| Exported public viewer | Your chosen website/domain | Audience playback from the configured media origin |

Classic RTMP ingest is unencrypted. Configure a reachable host, router forwarding where needed, and a private network or TLS proxy when transport encryption is required. The relay dashboard binds to loopback by default; use an HTTPS reverse proxy for remote administration. Deployment examples are in [`ubuncast-relay/deploy/`](../ubuncast-relay/deploy).

### S3 delivery and retention

Configure the provider's API endpoint, signing region, bucket, dedicated prefix, access/secret keys, and public bucket or CDN URL. Select the supported addressing style and, when required, object ACL behavior. Temporary session tokens can be entered for generic S3 credentials; renewing expiring credentials remains an administrator task.

The relay uploads initialization data and completed media fragments before publishing the playlists that reference them. Failed uploads back off and retry the newest complete window. Unique session paths prevent fragments from different shows being mixed. Local cache limits and optional remote deletion control storage use; retained fragments are not a complete on-demand recording archive.

The public bucket/CDN must allow anonymous reads and cross-origin GET/HEAD access from the viewer origin. Keep `.m3u8` playlists, `live.json`, and error responses out of CDN caches; immutable media fragments may be cached. The dashboard provides a connection test and CORS/policy helpers. Its CORS replacement action affects the whole bucket and requires explicit confirmation.

The exported ZIP contains public playback URLs and appearance settings. Cloud credentials and stream keys stay on the relay. Optional visit/play counters send aggregate events back to the relay without storing visitor IPs or identifiers, and their availability does not control playback.

Ordinary HLS introduces several segments of viewing delay. Validate the actual storage provider, network, browser, and target devices during deployment. Full instructions, deployment examples, and relay-specific checks are in the [UbunCast Relay README](../ubuncast-relay/README.md).

</details>

<details>
<summary><strong>Desktop storage, optional MySQL/MariaDB, diagnostics, and tests</strong></summary>

### Data and optional MySQL / MariaDB

The default private data directory is `$XDG_CONFIG_HOME/ubuncast` or `~/.config/ubuncast`. Override it using `--data-dir PATH`.

| File | Contents |
| --- | --- |
| `config.json` | Appearance, workspaces, modules, encoder / output settings, playlist rotation / routing, metadata titles, shortcuts, console password hash and service credentials |
| `studio.sqlite3` | Scenes, sources and per-slot loop settings, playlists / searchable media entries / shuffle state, recording catalog and bounded activity history |
| `usage.sqlite3` | Daily launch / console visit / control action / playlist track and rotation counters |
| `captions.sqlite3` | Live caption sessions and searchable timestamped transcript cues |
| `whisper-models/` | Downloaded optional faster-whisper model weights |
| `replay-cache/session-*` | Disposable rolling replay segments |

Configuration is validated and saved atomically. JSON, SQLite files and database backups are private to the current user. RTMP, Icecast and database passwords must be available to their clients; service credentials are stored in the private JSON file, while the console password is hashed. FFmpeg destinations can also be visible in the local process list. Keep credentials out of source control.

To migrate:

```bash
.venv/bin/python -m pip install -e '.[mysql]'
```

Create an empty MySQL / MariaDB database and a user permitted to create and modify its tables. In **Studio settings → Database**, choose MySQL / MariaDB and provide the connection settings. **Apply** imports and verifies the three SQLite databases, using `studio_`, `usage_` and `captions_` table prefixes, then switches the application to the new backend. Nonempty application tables in the destination are rejected. Existing SQLite files are retained. Stop outputs and hide caption sources, then wait for transcription to finish before migration.

Switching back to SQLite copies the current data back and makes dated private backups of the previous SQLite databases. Do not edit the retained SQLite files while using MySQL; the active backend is authoritative. To move between two MySQL destinations, return to SQLite first, then migrate to the empty new destination.

### Diagnostics and tests

```bash
./run.sh --diagnose
QT_QPA_PLATFORM=offscreen python3 -m unittest discover -s tests -v
```

Current **0.0.2-alpha** version, diagnostics, audio benchmark and wheel checks passed. The desktop suite recorded 256 passes, one optional runtime skip and one sandbox socket error; Relay recorded 125 passes and 32 runtime / socket skips. Website links and offline repository policy passed. See the [release verification](../CHANGELOG.md#version-and-documentation-verification) and [security audit limits](../AUDIT.md) before deployment.

Recorded **0.0.1.11-alpha** validation: 203 desktop tests completed (202 passed; one optional JavaScriptCore check skipped in the virtual environment), with both console JavaScript checks passing separately on the system runtime. Now-playing / caption / migration checks, placement / accessibility checks, offline repository policy, CLI diagnostics / audio benchmark and wheel source / asset / version verification passed. The new overlay follows actual Playlist PCM transitions and reaches a real FFmpeg recording without GUI polling. See the [now-playing guide](now-playing.md) for placement and setup; previous Whisper accuracy / CUDA limitations are documented in the [caption guide](captions.md).

Recorded validation for **0.0.1.9-alpha**: **150 automated tests passed**, including actual Add files / Add folder dialogs from empty and existing libraries, editing, import failure / retry / cancellation, playback during refresh, live settings preservation, Real Shuffle and secondary rotation. The playlist workspace also passed its 900×600 / larger-font checks. CLI version / diagnostics, the audio benchmark and the wheel build passed; current Python sources, bundled assets / notices, the MIT license and normalized package version `0.0.1.9a0` were verified.

The tests exercise actual FFmpeg encoders, simultaneous recording / replay, six-track audio and video files, replay exports and pruning, recorded mute behavior, radio DSP ceilings, route isolation, failure isolation, SQL persistence / migration logic, appearance controls, and HTTP authentication / CSRF handling. Playlist checks cover ordered playback, complete shuffle cycles, restart history, edits, background imports, short-track lookahead races, pause / seek / Previous / Next, music-only rotation timing, unique commercial breaks, continued secondary position, missing-file recovery, workspace / scene independence and real six-track / two-radio encodes. Pad checks cover the bundled sounds, regular system playback, seek / pause / resume / end behavior, picture / soundtrack synchronization, recorded seek order and paused silence, overlapping and looping beds, native mouse / keyboard controls and compact dark / light layouts. Metadata checks cover encoded requests / responses, artist / title tags, retries, privacy, manual overrides and foreground selection with two independently encoded radio outputs. Device playback uses a simulated output, and metadata network calls use HTTP fixtures / simulated acknowledgements. Live Icecast handshakes, other network endpoints, physical devices, portal permissions, headphone playback, and a real MySQL server still need verification on the target machine.

For an unattended studio, configure the console and non-interactive sources first, then run `./run.sh --headless`. Headless mode does not open the interactive desktop picker and never automatically starts an output. Stop with Ctrl+C; encoders are finalized before exit.

Source / encoder failures appear in **Activity**, source tooltips and the footer notice. Confirm selected devices, camera-supported sizes and frame rates, service credentials, and FFmpeg capabilities. Use the source editor's **Save** action to retry a failed capture source.

</details>

## Current scope

UbunCast is an alpha audio-casting studio: voice isolation, audio processing and routing, internet radio, multi-destination broadcasting, local recording, and replay are its core purpose. Its video support is deliberately basic, providing scenes and visual sources for presentation alongside the audio. Composition and H.264 encoding use the CPU. The desktop supports two RTMP destinations and two Icecast destinations, with capture adapters targeting Linux.

GPU encoding, OBS plugins, browser sources, scene transitions, automatic broadcast-output reconnect and per-source A/V delay correction are not implemented. Audio / Video Pads and the playlist player have transport and seeking controls; ordinary file sources still use their source settings.

The relay is a separate application, currently version **0.3.0**. It receives one publisher and creates one encoded HLS quality rendition. Ordinary HLS latency and the single-rendition design should be considered when planning a broadcast. Its rolling media cache is separate from the desktop's recordings and replay exports.

## Project guides and license

- [Relay server and viewer guide](../ubuncast-relay/README.md)
- [Architecture](../ARCHITECTURE.md)
- [Style guide](../STYLE_GUIDE.md)
- [Desktop changelog](../CHANGELOG.md) and [relay changelog](../ubuncast-relay/CHANGELOG.md)
- [Versioning](../VERSIONING.md)
- [Audio validation](audio-validation.md) and [accessibility/destination validation](accessibility-and-destinations.md)

UbunCast application source is [MIT licensed](../LICENSE.txt), © 2026 Tyeme Clifford. Qt bindings, FFmpeg, Video.js, and other dependencies retain their own licenses.
