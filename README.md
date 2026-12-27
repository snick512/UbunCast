# UbunCast

**[Project website](https://snick512.github.io/UbunCast/) · [Relay guide](ubuncast-relay/README.md) · [Install](#install) · [Quick guide](#quick-guide)**

**Your voice. Your broadcast.**

UbunCast is a Linux desktop studio for internet radio, live talk shows, interviews, and recorded audio casts. Shape your microphone sound, cue music and jingles, stream to several destinations, and keep recordings of the same show. Bring the broadcast-ready sound you shape for RTMP broadcasts and Icecast streams into conversations with peers, friends and family. Use **UbunCast** as an input in other applications where possible, sharing the finished Main mix as a virtual microphone. Broadcast from your phone through Relay and record its original feed on your desktop, independently of your studio recording. Add artwork, titles, a camera, or screen sharing when your audio needs a visual presentation.

**Desktop 0.0.2-alpha** · Linux · MIT · © 2026 Tyeme Clifford

[Studio](#studio) · [Audio cable](#use-ubuncast-as-an-input-in-other-applications) · [Mobile recording](#record-your-mobile-broadcast-on-the-desktop) · [Now playing](#now-playing-overlay) · [Captions](#live-captions) · [Playlists](#playlists-and-real-shuffle) · [Pads](#audio-pad-and-video-pad) · [Voice](#radio-ready-production) · [Mixing](#six-track-mixing) · [Recording](#recording-and-replay) · [Broadcasting](#broadcast-destinations) · [Technical guide](docs/desktop-guide.md)

## What's new in 0.0.2-alpha

- **Your studio becomes a microphone.** The optional Linux audio cable exposes **UbunCast** as a microphone input for compatible voice and video calls, meetings and recording applications, using the processed Main mix while streaming and recording can remain stopped.
- **Keep the phone feed and studio separately.** Record mobile broadcasts automatically or manually on the desktop, allow optional phone start / stop requests, and save MKV / MP4 parts with optional selectable captions, burned-in captions or SRT.
- **Choose your Whisper setup.** Use local recognition or an existing compatible API server, with model selection shared by studio and mobile recording captions.

See the [release notes](CHANGELOG.md#desktop-002-alpha--2026-12-27) for the full changes, security review and validation limits. Update Desktop and Relay from the same repository revision for mobile recording and Whisper server support.

## Studio

Build a show with scenes and sources on the left, a program preview and audio mixer in the center, and output controls and stereo meters on the right. Keep your voice, music, and jingles on separate faders. Program, Radio, and Monitor routes let you choose what goes to RTMP, Icecast, and your headphones.

![UbunCast Studio running the Night Shift demo with a looping Audio Pad, live mixer meters, six-track recording, and an active replay buffer](docs/screenshots/studio.png)

*The Studio in action: original demo artwork, real audio playback, six-track local recording, and a rolling replay buffer.*

The screenshots throughout this guide come from the running application in an isolated demo profile, using bundled sounds and synthetic media. The broadcast servers remain stopped; the microphone menus show setup options without opening a physical microphone.

## Install

From the repository root on Ubuntu or Debian:

```bash
sudo apt install python3 python3-venv ffmpeg libegl1 libopengl0 libxcb-cursor0 libxkbcommon-x11-0
./install.sh --desktop
./run.sh
```

The installer creates the Python environment; `--desktop` also installs a launcher and icon for the current user. The desktop needs **Python 3.11+**, **FFmpeg / ffprobe**, and **Qt 6**. PySide6 and NumPy are installed by the project. SQLite works out of the box.

To try a separate profile with a title, background, and quiet test tone:

```bash
./run.sh --data-dir /tmp/ubuncast-demo --demo
```

This basic demo starts with all outputs stopped. See the [desktop setup guide](docs/desktop-guide.md#install-and-launch) for manual installation, diagnostics, and other options.

## Performance and hardware

The [December 23 capacity assessment](docs/performance/UbunCast-Capacity-Assessment-2026-12-23.md) includes measured desktop / Relay processing costs, suggested hardware, bandwidth estimates and theoretical viewer limits. The [raw benchmark results](docs/performance/UbunCast-Benchmark-Results-2026-12-23.json) contain commands, timings and validation records. Tests used commit `270691d`; viewer counts are bandwidth estimates, and the new Whisper server mode was not part of those benchmarks.

## Quick guide

1. **Add your microphone.** In **Studio**, select **Add source → USB / system microphone** and choose your device. Double-click a source to edit it later.
2. **Set your voice sound.** New microphones start with **Radio Ready Production**. Check the meters as you speak and adjust Voice isolation and Production tone. Set physical input gain to avoid clipping.
3. **Add music and cues.** Use **Playlists / Alt+2** to import files or folders, choose a primary playlist, and start playback. Add an **Audio Pad** for jingles and a **Video Pad** for presentation clips. **Studio / Alt+1** returns to your mix while playlists continue playing.
4. **Choose your mix.** Adjust faders, mute, and Program / Radio / Monitor routes. Select **Mixing…** below the program meters to assign inputs to Main and recording tracks 2–6.
5. **Connect and broadcast.** Open **Broadcast destinations → Configure…**, enter your RTMP or Icecast server details, and select the destinations you want. Use the output Start buttons or control each server independently.
6. **Keep your show.** Start local recording, the replay buffer, or both. **Save replay / F9** exports the recent completed buffer segments. Find finished files under **Recordings**.

For an audio-only show, enable **Record audio only** and **Audio-only replay** in **Studio settings → Recording & replay**, and **Send audio only** in each RTMP profile you use. Icecast uses the independent radio mix.

<a id="use-ubuncast-in-discord-and-other-apps"></a>

## Use UbunCast as an input in other applications

Take the sound you prepare for your broadcasts into everyday conversations, voice or video calls, meetings and recordings. Enable **Studio settings → Audio cable → UbunCast microphone**, then select **UbunCast** as the microphone / input device in any application that supports it. The cable sends the finished **Main mix**, including source processing, Main routing, faders, mute and master level. It works while streams and recordings are stopped, independently of headphone monitoring.

The virtual microphone carries the same Main audio as program outputs. If you use a separate Icecast Radio mix, route the desired sources to Main as well. Radio-only sources remain excluded; receiving applications may apply their own audio processing.

The microphone switch and connection status also appear beside the program meters. Linux requires PipeWire / PulseAudio and `pulseaudio-utils` (`pactl` / `pacat`). Disabling the cable or closing the studio removes its virtual devices. [Setup, routing and troubleshooting](docs/audio-cable.md)

## Now playing overlay

Tell viewers what they are hearing with **Add source → Now playing (Playlist)**. The artist and song title update automatically as the Playlist player changes tracks, including shuffle, Next / Previous and rotation breaks.

Click a position in the **nine-button placement grid**: top, center or bottom with left, centered or right alignment. Adjust the font, size, bold / italic, text color, background, transparency and safe margin, with a live layout preview. The source starts at the top left and appears in the program preview, video streams, recordings and replay. It uses the existing Playlist player and needs no extra dependency.

Customize the label, show or hide the artist, keep or hide the title while paused, include or hide rotation tracks, and set an optional idle message. By default it clears when playback stops. [Placement and setup guide](docs/now-playing.md)

## Live captions

Put your words on the picture with **Add source → Live captions (Whisper)**. Choose **top, center, or bottom**, then **left, centered, or right** alignment. Adjust the font, size, bold / italic styling, text color, background, transparency, safe margins and line limits in the source editor, with a sample preview.

For local recognition, install the optional engine once:

```bash
./install.sh --captions
```

Show the source to start Whisper recognition; hide it to stop and finish its transcript. By default it listens to unmuted microphones routed to Main, using the English `base.en` model on CPU. Choose a specific audio source, the Main mix, or Radio instead. In local mode, first use downloads model weights unless you turn off downloads or supply a local converted model folder. Speech stays on your computer in local mode.

Open **Settings → Whisper** to choose **Local Whisper** or an **Existing Whisper API server**. Choose a local model for all desktop captions, or keep each source / mobile recording model. For a server, enter its API URL (for example `http://192.168.1.20:8000/v1`), optional API key, model name and timeout. Choose a suggested server model or type its exact installed model ID. Server mode sends speech only to that endpoint and needs no local Whisper installation. Studio and mobile recording captions use this setting; the standalone Relay has matching controls under **Audience captions → Whisper setup**.

Captions appear in the program preview and video outputs, including RTMP, local recordings and replay. The **Captions** tab provides recognition status, searchable saved transcripts and **SRT / WebVTT export**. Speech is decoded in short windows, so text follows the audio with a delay that depends on the model and hardware. These are burned-in captions; viewers cannot switch them off. [Caption setup, languages, subtitle timing and troubleshooting](docs/captions.md)

## Playlists and Real Shuffle

Switch to **Playlists** for a dedicated music workspace with a searchable library, transport controls, seeking, and rotation settings. Add individual files or entire folders, including subfolders. Metadata imports run in the background and report progress, duplicates, and unreadable files.

![Playlists workspace playing tagged demo music with Real Shuffle, a secondary station-ID playlist, and configurable 30–45 minute rotation breaks](docs/screenshots/playlists.png)

Choose **In order** or **Real Shuffle** for each playlist. Real Shuffle plays every available track before beginning another cycle, keeps a configurable recent-memory window, and saves its history across launches. Previous and Next follow your playback history before drawing another shuffle pick.

Use a **secondary playlist** for commercials or station IDs. The default rotation adds **1–3 tracks after 30–45 minutes of music**; both ranges are configurable. The current song finishes before a break, and music resumes afterward. Pauses, commercials, and time skipped by seeking do not count toward the music interval.

Select your primary and secondary playlists, then **Apply rotation & routing**. The playlist selector above the library chooses what you edit. Playback continues when you switch workspaces or scenes, and its **Playlist player** input remains available in Studio's mixer and six-track assignments.

[Playlist setup, import behavior, and rotation details](docs/desktop-guide.md#play-music-and-rotate-commercials-in-a-separate-workspace)

## Audio Pad and Video Pad

Keep up to **10 sounds per Audio Pad** or **10 clips per Video Pad**. Click a tile to play, click again to pause, and click again to resume. Each tile has Stop and Loop controls; the transport below the preview adds seeking, elapsed time, and remaining time.

![Video Pad playing the Station Break demo clip in the program preview while audio mixing, recording, and replay continue](docs/screenshots/video-pad.png)

Audio Pad sounds can overlap, making jingles and looping talk beds easy to combine. A Video Pad bank plays one clip at a time, replacing its picture and soundtrack together. Clips play once by default; stopping or finishing reveals the scene underneath. The **Play on system output** switch lets you hear a bank through your regular speakers or headphones.

New Audio Pads include four original, MIT-licensed futuristic sounds:

| Sound | Purpose | Length |
| --- | --- | --- |
| **Neon Boot** | Intro | 1:00 |
| **Packet Shift** | Segue | 0:08 |
| **Orbit Offline** | Outro | 0:16 |
| **Quantum Quiz** | Thinking bed | 0:30 |

Replace any slot with your own media, or use **Edit sounds → Add starter sounds to empty slots** for an existing bank. Configure optional pad shortcuts in Studio settings.

## Radio Ready Production

Start with real-time voice isolation, then shape your microphone with filtering, a gentle gate, EQ, compression, and limiting. Effects are processed once per source and shared by streams, recordings, replay, and monitoring.

### Voice isolation

Choose **Economy**, **Balanced**, or **Increased** processing power. Balanced uses the bundled RNNoise voice model locally on your CPU. Adjustable suppression and inline explanations help you find a useful balance between noise reduction and natural speech.

![Microphone Voice isolation settings showing the Balanced RNNoise mode, suppression strength, and inline explanations](docs/screenshots/voice-isolation.png)

### Production tone

Adjust **Presence** for speech clarity and **Body** for warmth and fullness. A second compressor smooths remaining louder passages, and source limiting controls peaks. Each stage has its own switch and explanatory help.

![Production tone menu with voice EQ, Presence, Body, EQ width, and second-compressor settings explained inline](docs/screenshots/production-tone.png)

[Voice processing, signal path, and CPU considerations](docs/desktop-guide.md#radio-ready-production)

## Six-track mixing

Select **Mixing…** below the program VU meters, or **Mixing** on an input, to assign any input to **Main plus Tracks 2–6**. Combine several inputs on one track or place the same input on several tracks. Main is selected by default and feeds the live program.

![Mixing selections with six live meters and independent track assignments for jingles, a video bank, the demo voice signal, and playlist music](docs/screenshots/mixing.png)

The example separates voice, playlist music, jingles, and video soundtracks while retaining their Main mix. Radio and headphone routes remain independent. Enable **Record six stereo tracks** to save all six mixes for later editing.

## Recording and replay

Record locally while broadcasting, or record without a stream. Main-only audio supports **FLAC, 24-bit WAV, and MP3**. Six-track audio uses **MKA with six lossless FLAC streams**; video recordings use **MKV or MP4 with H.264 video and one or six AAC streams**.

![Recording and replay settings with audio-only recording, six stereo tracks, audio-only replay, and time and disk limits](docs/screenshots/recording-settings.png)

The replay buffer keeps recent material within your chosen time and disk limits. **Save replay / F9** exports completed segments in the background, and older cached segments are removed automatically. Finished recordings and exported clips appear in the searchable **Recordings** tab.

### Finish a production copy

Open **Radio Ready Production** from Recordings to make a separate publishing copy with two-pass loudness normalization. Choose your loudness and true-peak targets. Leave **Apply voice processing** off when the file already contains your live processing chain.

![Radio Ready Production copy dialog with a completed demo recording, two-pass normalization, integrated loudness, and true-peak targets](docs/screenshots/production-copy.png)

[Recording formats, replay behavior, and limits](docs/desktop-guide.md#recording-and-replay)

## Record your mobile broadcast on the desktop

Keep the original phone broadcast while your desktop studio continues its own recording. In the Relay dashboard, enable **Mobile input → Desktop mobile recordings** and generate a dedicated recording key. In Desktop **Settings → Mobile recording**, enter the Relay HTTPS URL and that key, choose a destination, and enable capture. Update both components from the same repository revision before pairing.

Choose automatic capture when mobile media becomes ready, or use the separate **Mobile recording** card manually. Optionally allow the signed-in phone broadcaster to request start / stop for its own live session. The desktop must be running and connected; a phone request displays the requested state rather than confirmation that a file is recording. Relay's own MP4 recorder stays independent.

Save source-specific, keyframe-aligned MKV (recommended) or MP4 parts with searchable recording history, a free-space reserve and reconnect attempts. Optional live Whisper captions can finish as a selectable subtitle track, burned into video, or a separate SRT file. Raw media is retained if caption export fails; disconnected media cannot be recovered, and desktop mobile parts are not automatically combined.

[Pairing, captions, recovery and deployment guide](docs/mobile-recording.md)

## Icecast song titles

Open **Metadata** beside Audio mixer and Recordings. Publish a manual title or follow Audio Pad, Video Pad, playlist playback, or a combination. Automatic mode reads embedded artist and title tags, with pad labels and filenames as fallbacks.

![Icecast Metadata controls following playlists and pads, with a resolved bundled-track title and both servers waiting for a stream](docs/screenshots/metadata.png)

Choose either or both Icecast servers and set an idle show title. Each server reports its own update status. Live mount-title updates support **MP3 and AAC**; Ogg/Opus requires in-stream metadata. The demo shows the desired title while the servers are stopped.

## Broadcast destinations

Stream to **two RTMP destinations and two Icecast servers simultaneously**, with independent selection, start, stop, status, and error handling. RTMP uses the program mix; Icecast uses the radio mix. Keep a local recording and replay buffer running alongside your broadcasts.

![Broadcast destinations menu with separate RTMP and Icecast pages and independent Configure and Start controls for two Icecast servers](docs/screenshots/destinations.png)

Open **Broadcast destinations → Configure…** to set each profile. RTMP can send audio alone or include your basic visual presentation. Capture and source processing are shared across outputs, so additional destinations reuse the same inputs and voice-processing passes.

Remote servers show **Connecting…** while the connection opens. Each profile has a **Connection timeout** (15 seconds by default, adjustable from 2 to 120 seconds). Failed destinations show their error directly below the server name. For UbunCast Relay, copy the RTMP server URL and separate stream key from the relay dashboard's **Reveal connection details**.

Each destination also has a **Stream buffer** (3 seconds by default, adjustable from 0.5 to 10 seconds) for brief encoder or upload stalls. Audio stays intact; the picture may briefly repeat while catching up, with audio/video timing preserved. The destination shows **Buffered** when media queues up. Persistent overload stops that destination with a specific buffer error; lower bitrate, resolution or FPS if this keeps happening.

## Appearance, access, and remote control

Choose a black background and pink accent, light mode, or green, purple, blue, red, and orange accents. Change fonts, sizes, custom colors, visible modules, and shortcuts in **Studio settings**. Controls have accessible labels, keyboard navigation, readable meter values, and expandable help.

![Appearance settings with dark and light modes, neon accents, font controls, custom colors, and preview visibility](docs/screenshots/appearance.png)

The same Studio is available in light mode:

![UbunCast Studio in light mode with active playlist and Audio Pad playback and live audio meters](docs/screenshots/studio-light.png)

Enable the password-protected **mobile web console** to control destinations, scenes, mute, recording, and replay from a phone on your trusted local network. The console follows the desktop studio's actual state. [Console setup and accessibility notes](docs/desktop-guide.md#mobile-web-console)

## Relay: broadcast on your own website

**[UbunCast Relay setup and README](ubuncast-relay/README.md)**

The optional relay is an independent server that receives your RTMP feed and publishes browser-playable audio or video. Run it on a reachable Linux machine, serve live media locally or through S3-compatible storage, and export the **Video.js public viewer** to your website.

The relay also provides a separate **[mobile browser broadcaster](ubuncast-relay/relay/broadcaster/README.md)** at `/broadcast/`. An iPhone or Android browser can publish camera / microphone media with mobile priority over a connected desktop, automatic return to desktop, and administrator-controlled LAN / VPN / source-IP restrictions.

| Component | Role |
| --- | --- |
| **UbunCast desktop** | Produce, mix, stream, record, and save replays |
| **UbunCast Relay** | Receive the feed, record complete MP4 downloads, and publish HLS locally or to S3 |
| **Public viewer** | Let listeners hear or watch your broadcast from your website |

The relay has its own installer and administrator dashboard. Its guide covers RTMP input, [MP4 recording](ubuncast-relay/README.md#record-incoming-streams-as-mp4), passwords, HTTPS, S3 and CORS, viewer branding, retention, and deployment. It can be installed independently of the desktop.

## Technical details and project guides

The [complete desktop guide](docs/desktop-guide.md) retains the detailed setup and feature reference, including source routing, pad transport, playlist imports and rotation, DSP, screen capture, recording, replay, remote control, and optional SQLite ↔ MySQL / MariaDB migration. Preferences live in JSON; searchable studio data and local usage counters live in SQLite by default.

| Guide | Contents |
| --- | --- |
| [Desktop guide](docs/desktop-guide.md) | Full feature reference, installation, diagnostics, storage, and tests |
| [Relay README](ubuncast-relay/README.md) | Relay installation, S3 delivery, and the public viewer |
| [Audio cable](docs/audio-cable.md) | Use the Main mix as an UbunCast microphone in other applications |
| [Mobile recording](docs/mobile-recording.md) | Pair Relay and Desktop, capture phone broadcasts, and export captions |
| [Architecture](ARCHITECTURE.md) | Application structure and media flow |
| [Style guide](STYLE_GUIDE.md) | UI and design conventions |
| [Desktop changelog](CHANGELOG.md) / [Relay changelog](ubuncast-relay/CHANGELOG.md) | Release history |
| [Versioning](VERSIONING.md) | Version scheme |
| [Security audit and policy](SECURITY.md) | Findings, regression checkpoints, release gates, and compliance limits |
| [Audio validation](docs/audio-validation.md) | Audio verification notes |
| [Accessibility and destinations](docs/accessibility-and-destinations.md) | Accessibility audit, keyboard/screen-reader validation and platform limitations |
| [Screenshot gallery](docs/screenshots/README.md) | Demo captures and how to regenerate them |

UbunCast is **alpha software**. Audio production is its focus; video composition and H.264 encoding use the CPU. GPU encoding, OBS plugins, browser sources, transitions, automatic broadcast-output reconnect, and per-source A/V delay correction are not implemented. The relay currently produces one HLS quality rendition with ordinary HLS latency. Check physical devices and live services on your target setup before a show.

UbunCast is [MIT licensed](LICENSE.txt), © 2026 Tyeme Clifford. Dependencies retain their own licenses.


### Record a mobile broadcast on your desktop

See the [mobile recording guide](docs/mobile-recording.md) for pairing, automatic mobile-only capture, phone controls, dual recording and live caption options. Relay recording remains independent. Mobile publishing and desktop-recording credentials are separate; revoked/unavailable mobile feeds stop desktop capture. See the [security policy and audit](SECURITY.md).
