# UbunCast

### Cast your creativity. Free and open source.

**The open-source, audio-first production studio for a decentralized world.**

Create the sound you want. Broadcast it wherever you want. Record it, share it, and bring it into everyday conversations.

UbunCast brings internet radio, live podcasting, audio production, video broadcasting, and your everyday microphone into one Linux desktop application.

**Free and open source · MIT licensed · Linux · Version 0.0.2-alpha**

[Explore UbunCast](https://ubuncast.org/) · [Get started](docs/desktop-guide.md) · [Wiki](https://ubuncast.org/wiki/) · [UbunTunes](https://ubuncast.org/Tunes/) · [Performance results](https://ubuncast.org/performance/)

[Install](#install) · [Quick guide](#quick-guide) · [Feature walkthrough](#feature-walkthrough) · [Ducking](#radio-ducking) · [Relay guide](ubuncast-relay/README.md) · [Technical glossary](#technical-glossary)

![UbunCast Studio running the Night Shift demo with a looping Audio Pad, live mixer meters, six-track recording, and an active replay buffer](docs/screenshots/studio.png)

*UbunCast in action. The screenshots throughout this README are actual application captures from an isolated demo profile with bundled sounds and synthetic media. Broadcast destinations remain stopped.*

---

## Stop building your studio around a platform. Build it around yourself.

Your creativity shouldn't depend on where you broadcast, which application you use to communicate, or whether a platform changes its rules tomorrow.

UbunCast gives you the freedom to create locally, broadcast independently, and choose the infrastructure that delivers your content.

Stream to established platforms. Operate an internet radio station. Host a live show on your own website. Record a podcast without going live at all.

**The studio is yours. The destination is your decision.**

## Meet your audience wherever they are.

Some people want to watch. Others simply want to listen. Some want to join the conversation themselves.

UbunCast lets you manage these experiences from the same studio, with independently controlled audio, video, and recording outputs.

| Your audience | Their experience |
|---|---|
| Watching on your website | Live video and program audio through UbunCast Relay |
| Listening to internet radio | An independently mixed Icecast audio stream |
| Watching on social platforms | RTMP broadcasts to compatible services |
| Catching up afterward | Recorded audio, video, and exported replay clips |
| Speaking with you directly | Your processed UbunCast microphone in compatible applications |

**One studio. Multiple ways to connect.**

## Your best microphone is no longer just for broadcasting.

### Sound like yourself, only better.

The voice you carefully prepare for a podcast, radio show, or live broadcast is the same voice you might want to share with your friends, family, colleagues, and communities.

With the UbunCast audio cable, your entire processed Main mix becomes a virtual microphone.

- Bring your voice processing into meetings and everyday conversations.
- Share music, sound effects, and audio cues where appropriate.
- Control your microphone with real-time faders and mute controls.
- Create a consistent sound across compatible applications.

You don't even need to start a broadcast. Enable the audio cable and select **UbunCast** as your microphone input wherever supported.

Whether you're interviewing someone, playing an online game with friends, teaching a class, or catching up with family, your studio can come along.

*Requires compatible Linux audio infrastructure. Receiving applications may apply their own audio processing or microphone limitations.*

[Discover the UbunCast microphone](docs/audio-cable.md)

---

## Give your voice the production it deserves.

### Radio Ready Production

You shouldn't need a complicated collection of equipment and independent audio applications just to sound clear.

UbunCast includes a configurable voice-production chain designed to help you reduce distracting background noise, improve speech clarity, and control uneven volume.

**Find your sound:**

- **Voice isolation:** Reduce unwanted background noise with local RNNoise processing.
- **Presence:** Bring speech clarity forward.
- **Body:** Add warmth and fullness.
- **Compression:** Manage changes in vocal intensity.
- **Limiting:** Control peaks and reduce the risk of digital clipping.

Choose how much processing you want. Keep your voice natural, or shape it toward a more polished broadcasting sound.

The processing happens on your computer, without requiring an external voice-processing subscription.

![Microphone Voice isolation settings showing the Balanced RNNoise mode, suppression strength, and inline explanations](docs/screenshots/voice-isolation.png)

![Production tone menu with voice EQ, Presence, Body, EQ width, and second-compressor settings explained inline](docs/screenshots/production-tone.png)

## Your music. Not an algorithm's idea of your music.

### Introducing Real Shuffle

Rediscover the songs you already love.

Real Shuffle is designed to play every available track in your selected playlist before beginning another shuffle cycle. It remembers playback history and gives you control over your listening experience.

Create music rotations, schedule station identifications, insert promotional announcements, or organize your own commercial breaks.

- Search and organize your local music library.
- Automatically rotate between music and secondary playlists.
- Display the currently playing artist and song title.
- Keep your music playing while you work elsewhere in the studio.

A radio station doesn't need to sound repetitive. Neither should your playlist.

![Playlists workspace playing tagged demo music with Real Shuffle, a secondary station-ID playlist, and configurable 30–45 minute rotation breaks](docs/screenshots/playlists.png)

## Turn moments into productions.

Some moments are planned. Others happen live.

UbunCast's **Audio Pads and Video Pads** give you immediate access to the sounds and visuals that shape your show.

Trigger an introduction. Add a subtle background bed. Play a station identification. Introduce a video segment.

Pause, resume, loop, or stop whenever the moment calls for it.

Give your show a recognizable identity without interrupting your workflow.

![Video Pad playing the Station Break demo clip in the program preview while audio mixing, recording, and replay continue](docs/screenshots/video-pad.png)

## Go live wherever life happens.

Your studio doesn't have to remain behind a desk.

UbunCast Relay allows you to broadcast directly from a compatible iPhone or Android browser using its camera and microphone.

Go from your desktop studio to an event, a conversation outdoors, a remote location, or wherever inspiration takes you.

When mobile priority is enabled, your phone can temporarily take over the audience broadcast while the desktop remains connected. Return to the studio when you're ready.

### Keep both perspectives.

Record the original mobile broadcast on your desktop while independently recording your studio production.

Preserve separate material for editing, interviews, documentaries, event coverage, and future publication.

No need to treat everything as one finished recording.

## Make every word more accessible.

### Real-time captions, powered by Whisper.

Content should be accessible to more people, in more environments.

Add live captions to your production, including for audiences watching without sound.

- Choose local Whisper recognition or connect to your own compatible Whisper server.
- Position captions wherever they fit your presentation.
- Customize typography, size, colors, and appearance.
- Search saved transcripts and export subtitles.
- Include captions in your recordings.

UbunCast Relay also supports optional audience captions for its compatible public viewer.

Local speech recognition keeps the recognition process on your own computer. Accuracy and latency depend on your model, hardware, and audio quality.

**AI that assists your creativity, rather than replacing it.**

## Now playing. Always relevant.

Automatically display the current artist and song title during playlist playback.

Give listeners a way to discover the music they hear, while making your production feel more complete without constantly updating text overlays yourself.

## Record today. Create tomorrow.

Your live production is only the beginning.

UbunCast lets you record independently of broadcasting, preserve six stereo tracks, and save recent material using its replay buffer.

Record your microphone, music, sound effects, and other sources separately. When it's time to edit, you're working with more than a single mixed soundtrack.

**Create once, then reuse your material:**

- Podcast episodes
- Interviews
- Radio archives
- Social media clips
- Highlight reels
- Documentary material

Finished recordings are available locally, and you can create a separate publishing copy with loudness normalization.

Your content remains yours to work with.

![Mixing selections with six live meters and independent track assignments for jingles, a video bank, the demo voice signal, and playlist music](docs/screenshots/mixing.png)

## Decentralize your broadcast.

### Introducing UbunCast Relay.

What if your own website could become a broadcasting platform?

UbunCast Relay is an optional, independently hosted server that turns your broadcast into a browser-playable experience.

| Component | What it does |
|---|---|
| **UbunCast Studio** | Creates, mixes, records, and broadcasts your production |
| **UbunCast Relay** | Receives your broadcast, transcodes it, and delivers live media |
| **Your website** | Gives your audience somewhere independent to watch or listen |
| **Your Icecast server** | Delivers your separately mixed radio experience |

Use local server storage or compatible object storage and CDN infrastructure to deliver your stream.

Continue broadcasting to established platforms if you want their reach, while developing a direct relationship with your audience through your own domain.

You don't have to abandon the platforms you use today to begin building something independent.

[Explore UbunCast Relay](ubuncast-relay/README.md) · [Explore performance benchmarks](https://ubuncast.org/performance/)

## Where does UbunCast fit?

UbunCast isn't trying to replace every production application. It's designed around a particular philosophy: **audio comes first, creativity comes second to nothing, and distribution remains your choice.**

| Traditional workflow | UbunCast approach |
|---|---|
| Video-first streaming software | Audio-first production with optional video |
| Dedicated internet radio automation | Music management combined with live production |
| Separate virtual microphone utilities | A virtual microphone connected to your finished studio mix |
| Standalone recording applications | Local recording and replay integrated into broadcasting |
| Hosted broadcasting platforms | Optional self-hosted distribution |
| Cloud-dependent speech recognition | Local or independently configured Whisper recognition |
| Multiple disconnected tools | An integrated production environment |

For elaborate video effects, GPU encoding, advanced transitions, or comprehensive multitrack editing, specialized applications may still be the better choice.

UbunCast is about bringing essential production tools together without making the workflow unnecessarily complicated.

## Built for people, not just screens.

Technology should adapt to the person using it.

UbunCast includes customizable fonts, adjustable interface sizes, dark and light themes, keyboard navigation, accessible control labels, readable audio meter values, and expandable explanations of production settings.

Accessibility is an ongoing development priority, with automated checks and manual screen-reader validation guiding future improvements.

[Read the accessibility audit](docs/accessibility-and-destinations.md)

## Open source is the way.

No mandatory cloud account. No software subscription. No exclusive broadcasting destination.

UbunCast is released under the MIT license, giving you the freedom to inspect, modify, and build upon the application.

Run it on your own computer. Host the Relay on your own infrastructure. Choose your own services and decide how much of the experience you want to manage yourself.

Hosting, bandwidth, storage, and third-party services may carry their own costs.

---

## Start creating.

Whether you're a broadcaster, musician, podcaster, educator, independent journalist, community organizer, or someone who simply enjoys experimenting with audio:

**Make something worth listening to.**

[Get UbunCast](https://github.com/snick512/UbunCast) · [Visit the website](https://ubuncast.org/) · [Read the installation guide](docs/desktop-guide.md#install-and-launch)

*Your creativity deserves its own frequency.*

---

## Feature walkthrough

A practical look at the tools behind the experience. For detailed settings, troubleshooting and examples, see the [complete desktop guide](docs/desktop-guide.md).

[Studio](#studio) · [Voice isolation](#voice-isolation) · [Production tone](#production-tone) · [Audio cable](#use-ubuncast-as-an-input-in-other-applications) · [Playlists](#playlists-and-real-shuffle) · [Pads](#audio-pad-and-video-pad) · [Captions](#live-captions) · [Now playing](#now-playing-overlay) · [Mixing](#six-track-mixing) · [Recording](#recording-and-replay) · [Destinations](#broadcast-destinations) · [Relay](#relay-broadcast-on-your-own-website)

### What's new in 0.0.2-alpha

The audio cable exposes the Main mix to compatible applications, mobile recording can capture the phone feed independently of the studio, and Whisper supports local model selection or a compatible API server. Update Desktop and Relay from the same repository revision for these shared features. [Release notes](CHANGELOG.md#desktop-002-alpha--2026-12-27)

### Studio

Scenes, sources, preview, faders and stereo meters form the production workspace. Add microphones, audio, images, camera, screen capture, and text. Independently route sources to Program (Main), Radio (Icecast), and Monitor (headphones). [Sources and scenes](docs/desktop-guide.md#sources-and-scenes) · [Audio routes](docs/desktop-guide.md#independent-audio-routes)

### Voice isolation

The Radio Ready Production preset helps shape new microphone sources. Choose Economy, Balanced (bundled RNNoise on CPU), or Increased processing power; adjust suppression to balance noise reduction and natural speech. Filtering and a gentle gate manage unwanted frequencies and quiet passages. Effects are processed once per source and shared across routed outputs.

### Production tone

Presence emphasizes speech clarity; Body shapes warmth and fullness. EQ width adjusts how broadly those controls affect nearby frequencies. Compression evens out loud and quiet passages; limiting controls peaks. Each stage can be toggled and has inline explanations. Set hardware input gain carefully: processing cannot repair a clipped input.

[Radio Ready Production controls and signal path](docs/desktop-guide.md#radio-ready-production)

<a id="use-ubuncast-in-discord-and-other-apps"></a>

### Use UbunCast as an input in other applications

Enable **Settings → Audio cable → UbunCast microphone** and choose UbunCast as the input in a compatible application. It carries the processed Main mix, including faders, mute and master level, even when broadcasts are stopped. Radio-only sources are excluded unless also routed to Main. Requires PipeWire/PulseAudio and `pulseaudio-utils`. [Setup and troubleshooting](docs/audio-cable.md)

### Playlists and Real Shuffle

Import files and folders into the searchable Playlists workspace. Shuffle through available tracks before repeating a cycle; history persists and supports Previous/Next. Rotate a secondary playlist of station IDs, announcements or commercials (default: 1–3 tracks after 30–45 minutes of music, configurable). Playback remains active when returning to Studio, with an independent mixer input. [Playlist setup](docs/desktop-guide.md#play-music-and-rotate-commercials-in-a-separate-workspace)

### Audio Pad and Video Pad

Each bank supports up to ten slots, with play/pause/resume, stop, loop, seek and optional system-output monitoring. Audio Pad sounds may overlap; a Video Pad plays one clip at a time, replacing picture and sound together. Four original starter sounds are included for intros, segues, outros and thinking beds. [Pad setup and shortcuts](docs/desktop-guide.md#audio-pad-and-video-pad-setup)

### Live captions

Add **Live captions (Whisper)** as a source. Choose an audio input, alignment, font, color, background, margin and model. Install the optional local recognizer with `./install.sh --captions` or configure your own compatible Whisper API server and model under Settings. Local model weights may require an initial download; server mode transmits speech to the configured endpoint. Studio captions are burned into video; saved transcripts export to SRT/WebVTT. Relay has separate optional audience captions. [Caption setup](docs/captions.md)

### Now playing overlay

Add **Now playing (Playlist)** and position it in the nine-point placement grid. Customize the font, color, background, artist, idle message, paused behavior and rotation-track visibility. The overlay updates automatically with playlist playback. [Now playing guide](docs/now-playing.md)

### Six-track mixing

Assign each source to Main and/or Tracks 2–6 using **Mixing…**. Main feeds the live program by default; separate Radio and Monitor routes remain available. Enable six stereo recording tracks to preserve independently assigned mixes for future editing. [Track assignment guide](docs/desktop-guide.md#six-track-recording-and-mixing-selections)

### Radio ducking

Keep your voice clear over music and jingles. Open **Ducking…** beside the program meters, **Mixing → Ducking…**, or **Studio settings → Ducking**. Enable automatic ducking, choose the microphone or channel that triggers it, and select Audio Pads, Video Pad soundtracks, the Playlist player or another input to lower.

Choose **All routes / recording channels** to lower that input everywhere it plays, even when the microphone is assigned to a different channel. Or lower it only in Main, Radio, headphones, local pad playback or one recording track. Set the change in dB: **−18 dB** plays 18 dB below its normal fader level while speech is detected.

The radio defaults use a **15 ms attack, 300 ms hold and 700 ms volume recovery**, with adjustable speech threshold and release margin. Stereo-linked, smooth gain changes keep both channels balanced; overlapping rules use the deepest reduction. Apply changes live and watch the trigger and reduction meters. Ducking starts disabled. [Setup and channel examples](docs/ducking.md)

### Recording and replay

Record audio to FLAC, WAV or MP3, six-track lossless audio to MKA, or H.264 video to MKV/MP4 with one or six AAC tracks. Set recording/replay options and disk/time limits; **F9** saves completed recent replay segments. From Recordings, create a separate two-pass loudness-normalized publishing copy. [Recording formats and replay](docs/desktop-guide.md#recording-and-replay)

<details>
<summary>Recording and mastering screenshots</summary>

![Recording and replay settings with audio-only recording, six stereo tracks, audio-only replay, and time and disk limits](docs/screenshots/recording-settings.png)

![Radio Ready Production copy dialog with a completed demo recording, two-pass normalization, integrated loudness, and true-peak targets](docs/screenshots/production-copy.png)

</details>

### Record your mobile broadcast on the desktop

Pair Relay and Desktop using a dedicated recording key. Capture mobile media automatically or manually while the studio records separately; optional authenticated phone start/stop requests control its own session. Save MKV/MP4 parts, with optional selectable subtitles, burned-in captions or separate SRT. Relay recording remains independent. Desktop must stay connected; missing/disconnected media cannot be recovered. [Mobile recording guide](docs/mobile-recording.md)

### Icecast song titles

Set manual titles or automatically follow the Playlist, Audio Pad and Video Pad metadata. Choose either or both servers and a fallback show title. Live mount metadata updates support MP3/AAC; Ogg/Opus requires in-stream metadata. [Icecast metadata setup](docs/desktop-guide.md#icecast-current-song-metadata)

<details>
<summary>Icecast metadata screenshot</summary>

![Icecast Metadata controls following playlists and pads, with a resolved bundled-track title and both servers waiting for a stream](docs/screenshots/metadata.png)

</details>

### Broadcast destinations

Stream simultaneously to two RTMP and two Icecast destinations, with independent profiles, start/stop, timeouts, status and bounded stream buffers. RTMP supports audio-only or basic video presentation; Icecast uses an independent radio mix. Recording and replay can run concurrently. [Broadcast configuration](docs/desktop-guide.md#multiple-broadcast-destinations)

![Broadcast destinations menu with separate RTMP and Icecast pages and independent Configure and Start controls for two Icecast servers](docs/screenshots/destinations.png)

### Appearance, access, and remote control

Use dark/light modes, adjustable fonts, neon accents, custom colors, module visibility and keyboard shortcuts. Accessible control labels, readable meter values and inline help support keyboard and screen-reader use. Enable the password-protected desktop mobile web console to control scenes, destinations, mute, recording and replay on a trusted network. [Accessibility notes](docs/accessibility-and-destinations.md) · [Mobile web console](docs/desktop-guide.md#mobile-web-console)

<details>
<summary>Appearance and light mode screenshots</summary>

![Appearance settings with dark and light modes, neon accents, font controls, custom colors, and preview visibility](docs/screenshots/appearance.png)

![UbunCast Studio in light mode with active playlist and Audio Pad playback and live audio meters](docs/screenshots/studio-light.png)

</details>

### Relay: broadcast on your own website

The independently installed Relay receives RTMP, transcodes live HLS, optionally publishes to S3-compatible storage, and exports a Video.js viewer for your website. Its administrator dashboard configures publishing, recordings, retention, captions, branding, and mobile priority. The mobile browser broadcaster at `/broadcast/` can temporarily take priority over a connected desktop. [Relay guide](ubuncast-relay/README.md) · [Mobile broadcaster](ubuncast-relay/relay/broadcaster/README.md)

## Install

From the repository root on Ubuntu or Debian:

```bash
sudo apt install python3 python3-venv ffmpeg libegl1 libopengl0 libxcb-cursor0 libxkbcommon-x11-0
./install.sh --desktop
./run.sh
```

Python 3.11+, FFmpeg/ffprobe and Qt 6 are required; Python dependencies are installed by the project. SQLite works out of the box. Try an isolated demo with `./run.sh --data-dir /tmp/ubuncast-demo --demo` (outputs stopped). [Installation details](docs/desktop-guide.md#install-and-launch)

## Quick guide

1. Add a USB/system microphone in Studio; use Radio Ready Production and check levels.
2. Import music in Playlists (Alt+2), add pads and return to Studio (Alt+1).
3. Set faders, Program/Radio/Monitor routing and optional six-track assignments. Use **Ducking…** to lower pads or music automatically while you speak.
4. Configure RTMP and/or Icecast destinations and start the desired outputs.
5. Record locally, enable replay and save recent material with F9.

For audio-only production, enable audio-only recording/replay and use audio-only RTMP profiles or Icecast. [Full quick-start guide](docs/desktop-guide.md#build-your-first-audio-cast)

## Technical details and project guides

[Desktop guide](docs/desktop-guide.md) · [Architecture](ARCHITECTURE.md) · [Style guide](STYLE_GUIDE.md) · [Changelog](CHANGELOG.md) · [Versioning](VERSIONING.md) · [Security audit](SECURITY.md) · [Accessibility audit](docs/accessibility-and-destinations.md) · [Audio validation](docs/audio-validation.md) · [Screenshot gallery](docs/screenshots/README.md)

Settings use JSON; searchable studio data and local usage counters use SQLite by default, with optional MySQL/MariaDB migration. UbunCast is alpha software: CPU-based video composition/encoding, basic visuals, one Relay HLS rendition, and ordinary HLS latency. GPU encoding, OBS plugins, browser sources, transitions, automatic broadcast-output reconnect, and per-source A/V delay correction are not implemented. Validate devices and live services before a production show.

[MIT license](LICENSE.txt) · © 2026 Tyeme Clifford. Dependencies retain their own licenses.

**Directed by Ty Clifford, built with AI.**

## Technical glossary

<details>
<summary>Expand the technical glossary — terms and quick references</summary>

| Term | Meaning and where to find it |
|---|---|
| RNNoise / voice isolation | Local noise suppression to help make speech clearer. [Voice isolation](#voice-isolation) |
| DSP / EQ | Digital signal processing; equalization shapes frequency balance. [Radio Ready Production](docs/desktop-guide.md#radio-ready-production) |
| Compressor / limiter | Controls changes in volume and peaks; does not repair already-clipped input. [Production tone](#production-tone) |
| Virtual microphone / audio cable | A software input carrying the processed Main mix into compatible apps. [Audio cable](docs/audio-cable.md) |
| Main / Radio / Monitor | Separate program, Icecast and headphone routes. [Routing](docs/desktop-guide.md#independent-audio-routes) |
| VU meter / clipping | Level display and distortion caused by exceeding signal limits. [Mixing and levels](#studio) |
| Multitrack / replay buffer | Separate recorded mixes; a bounded cache of recent media. [Recording and replay](#recording-and-replay) |
| LUFS / true peak | Loudness and peak-level measurements used when finishing recordings. [Production copies](docs/desktop-guide.md#completed-file-production-copies) |
| Real Shuffle / rotation | Full-playlist shuffle cycles and scheduled insertion of secondary tracks. [Playlists](#playlists-and-real-shuffle) |
| Whisper / SRT / WebVTT | Speech recognition and timed subtitle formats. [Captions](docs/captions.md) |
| RTMP / Icecast | Live publishing protocol for compatible video/audio destinations; audio streaming server. [Broadcast destinations](#broadcast-destinations) |
| HLS / S3 / CDN | Segmented HTTP media delivery; compatible object storage; distributed content delivery. [Relay](ubuncast-relay/README.md) |
| Bitrate / FPS / latency | Data per second, video frames per second and delivery delay. [Performance and hardware](#performance-and-hardware) |

</details>

## Performance and hardware

[Performance overview](https://ubuncast.org/performance/) · [Desktop results](https://ubuncast.org/performance/#desktop-results) · [Relay results](https://ubuncast.org/performance/#relay-results) · [Hardware recommendations](https://ubuncast.org/performance/#hardware) · [Viewer capacity](https://ubuncast.org/performance/#capacity) · [Storage and bandwidth](https://ubuncast.org/performance/#storage)

<details>
<summary>Benchmark evidence and methodology</summary>

- [December 23, 2026 capacity assessment](docs/performance/UbunCast-Capacity-Assessment-2026-12-23.md)
- [Raw benchmark results (JSON)](docs/performance/UbunCast-Benchmark-Results-2026-12-23.json)
- [Test methodology](https://ubuncast.org/performance/#methodology)

Measured desktop/Relay processing costs are distinct from theoretical bandwidth-based viewer estimates. The benchmarks used commit `270691d`; the newer Whisper server mode was not included. Actual capacity depends on hardware, bitrate, network, storage and delivery architecture.

</details>
