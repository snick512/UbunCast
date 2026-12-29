# Choose audio and video settings that fit your show

UbunCast starts with a deliberately modest, useful configuration: readable video, clear speech, a manageable initial CPU and network budget, and room to experiment. It is not intended to force everyone to sound or look the same. You can change your settings as your goals, equipment, network and audience change.

These are the factory defaults in Desktop 0.0.2-alpha and Relay 0.5.1, verified against the project configuration and encoder. The explanations are practical engineering reasons to treat them as a starting point, not promises that the default is ideal on every machine. The [voice production guide](voice.md) explains every Radio Ready source processor, including the default compressor, EQ and limiter values.

## Where you change settings

- **Source editor:** Audio processing, Voice isolation, Production tone, capture device and requested camera size/frame rate, visual position and opacity, and independent audio routes.
- **Studio settings → Video & audio:** Main canvas dimensions, frame rate, background, encoder speed, stream bitrate, program audio bitrate, recording/replay quality, keyframe interval, master gain, master ceiling and headphone monitoring.
- **Broadcast destinations:** Each server's RTMP audio-only mode or Icecast codec/bitrate, connection timeout and buffer.
- **Recording & replay:** File type, tracks, duration and storage options; Radio Ready Production has independent finished-file settings.
- **Relay dashboard → Transcoding / Mobile input:** The settings of the hosted viewer's delivered media and phone publisher. They are separate from the Studio's outgoing contribution settings.

Use the defaults first, make a private rehearsal, change one variable at a time, and save the settings that work for your own show.

## Audio quality and overall mixer settings

| Factory setting | Why start here; how to adapt |
| --- | --- |
| Mixer: 48 kHz stereo, 20 ms blocks | One consistent clock and block size across sources, video and outputs simplifies synchronization and gives relatively small processing blocks. These are fixed by this implementation, not adjustable mixer settings. Audio devices or media with other formats are converted as needed. |
| Source gain: 0 dB initially | Unity gain at the source fader gives a neutral starting point. Adjust the fader to fit that source into the overall mix. It is after source processing, so it does not fix raw input clipping or directly change the compressor's input threshold. |
| Master gain: 0 dB | Does not boost the sum by default. Let the source faders establish a balance first. Lower the master or individual sources if the combined sound approaches overload. |
| Master safety ceiling: −1 dBFS | A final sample-peak clamp after mixing helps keep individual mix samples below full scale. It is not a smooth mastering limiter or true-peak guarantee; frequent clamping is distortion. Keep mix headroom instead of trying to hit the ceiling. |
| Headphone monitoring: Off | Avoids unexpected playback or microphone feedback at launch. Turn it on when needed and use headphones. |
| Headphone gain: −12 dB | Starts monitored sound at a reduced level. Adjust to a comfortable level; this is not a guarantee of physical loudness or hearing safety. It does not control the stream or recording volume. |
| Program audio bitrate: 192 kbps | A useful starting data rate for AAC program audio, including music and speech. Reduce for narrow networks/speech-only use, or raise modestly if quality, the encoder and destination allow. This setting also applies to the appropriate lossy recording/replay formats, not lossless FLAC or PCM WAV. |
| Icecast: MP3, 192 kbps | An independent radio audio profile with a commonly supported codec and a general-purpose music/speech bitrate. Use AAC or Opus instead if your server, players and encoding build support them. Set each destination's own bitrate; do not assume the program bitrate controls Icecast. |

The full broadcast uses a stereo mix even when a single microphone starts with mono processing. Leave stereo music and already-processed sound clean unless you have a specific reason to process it. A new microphone sends processed sound to the mix; sources default to Main, Radio and Monitor routing enabled, but actual playback depends on which outputs and monitoring are running. Recording tracks 2–6 start unassigned. Your source gain, mute and routing can be changed for different audiences; see [mixing](mixing.md) and [audio cable](audio-cable.md).

### Finished recordings: why the mastering defaults differ

| Production-copy setting | Why start here |
| --- | --- |
| Apply voice processing: Off | Live recordings may already contain the selected voice chain. Applying compression, noise removal and EQ a second time can degrade the sound. Enable only for an appropriate untreated file. |
| Normalize: On; target −16 LUFS integrated | A useful starting average loudness target for spoken content, podcasts and mixed publishing copies. LUFS estimates perceived loudness across the file; it is not a peak meter. Other delivery platforms may specify other targets. |
| Target true peak: −1.5 dBTP | Leaves a margin for playback and lossy encoding. It is a target, not a promise about every decoded file; measure or listen to the completed copy. |
| Loudness range target: 11 LU | A moderate starting target for long-term variations in loudness; the normalization may not force every program to exactly that value. Preserve dynamics where they are intentional. |
| AAC/MP3 bitrate: 192 kbps | A sensible compressed publishing copy starting point; lossless output does not use a lossy bitrate. |

Production copies use two-pass file analysis and normalization, a different process from the live compressor and limiter. Keeping that job out of the live path avoids additional look-ahead/processing load. Preserve the original and select appropriate targets for each destination or audience. See [finished recordings](recording.md#finish-a-publishing-copy).

## Video canvas and source capture

| Factory setting | Why start here; how to adapt |
| --- | --- |
| Canvas width / height: 1280 × 720 (720p, 16:9) | Gives enough room for a speaker, large titles and simple visuals without the processing and bandwidth demands of larger frames. 1080p has 2.25 times as many pixels as 720p; 4K has 9 times. Use an appropriate canvas for the target display, not simply the largest available. |
| Canvas frame rate: 30 FPS | A practical balance for talking heads, presentations, still artwork and typical motion. 60 FPS can look smoother but presents twice as many frames per second to process at the same resolution, usually requiring more CPU and bitrate. Lower FPS for a slow-moving show if necessary. |
| Canvas background: #09090d | A near-black neutral backdrop keeps uncovered areas understated. Choose a different color for your artwork or accessibility needs; the background is actually visible in the picture. |
| Camera capture: 1280 × 720, 30 FPS requested | A matching starting capture size avoids needless high-resolution capture for a 720p canvas. Use modes that your camera actually supports. Raising camera capture alone does not raise output resolution. |
| Visual bounds: 1280 × 720, X/Y 0, opacity 1 | A full-size visible baseline in the initial canvas. Fit, move or resize a source as needed, preserving its aspect ratio; set opacity lower for a translucent overlay. A taller or wider canvas may need new source placement. |
| Screen capture: desktop picker / portal | Lets the user choose a source on modern Wayland systems instead of blindly capturing a display. Use the correct backend for your desktop, and test readability and privacy. |

Even canvas dimensions are required for the current implementation. Aspect ratio, resolution and frame rate are separate choices. You may choose a portrait canvas for a vertical production and rearrange the sources accordingly; verify that your receiving service supports that layout. Do not stretch a face or crop important information to fill the frame.

Use the source settings for position, font, size, color, opacity and margins. The default caption overlay is bottom-centered with a dark semi-transparent background; the now-playing overlay starts top-left with readable white text. These are reasonable common positions, but move them to avoid faces, important content or overlapping text. Choose high contrast and check on the smallest intended display. [Visual source guide](visuals.md) · [Captions](captions.md) · [Accessibility](accessibility.md).

## Desktop output encoding

Video and audio encoding turns the raw mixed sound and picture into a stream or file. Different settings apply to live output and local recording.

| Factory setting | Why start here; how to adapt |
| --- | --- |
| Video: H.264 / libx264, 2 encoder threads | A widely supported CPU encoding path appropriate to the project's general Linux workflow; 2 threads bound per-encoder parallel work. Codec and thread selection are implementation choices here, not all exposed controls. Each simultaneous output still brings its own encoder cost. |
| Pixel format: yuv420p; zero-latency tuning | A common distributed video format with low buffering in the encoder. The zero-latency tuning is not a promise of zero audience delay; HLS, network and playback add latency. These are implementation choices. |
| Encoder speed: veryfast | A practical CPU-versus-compression-efficiency compromise for live video. Faster presets such as superfast or ultrafast can reduce CPU work, but may need higher bitrate for comparable detail. Slower presets can encode more efficiently at higher CPU cost. Test in real time. |
| Stream video bitrate: 4,500 kbps | A quality-oriented initial target/max rate for the default 720p30 contribution stream, with room for moving subjects and legible graphics depending on content. The chosen rate is a starting budget, not a required platform bitrate, a guaranteed quality score or exact constant wire rate. Lower it for limited upload or increase only within receiver limits and available capacity. |
| Program audio: 192 kbps AAC | Independent of the video rate, keeping room in the stream budget for sound. Choose the audio rate for actual content and service compatibility. |
| Stream keyframe interval: 2 seconds | Regular full reference frames help a receiving server recover and segment media predictably. At 30 FPS that is a GOP of 60 frames. A shorter interval may improve recovery at the cost of compression efficiency; use the receiving service's requirement. |
| Recording / replay CRF: 20 | CRF (constant rate factor) targets video quality rather than a fixed stream rate. Lower values increase quality and often file size, higher values reduce size at the cost of detail. 20 is a quality-oriented starting point, not a promise of lossless recording. Replay uses its segment interval for keyframes. |

The 4,500 kbps Desktop video target plus 192 kbps audio totals approximately 4.692 Mbps of encoded payload for one live RTMP destination, before protocol/connection overhead. Two matching destinations need approximately twice that payload upload (about 9.384 Mbps). Real network demand varies with the actual output; leave headroom and measure a sustained upload test. Recording and replay add CPU/disk work, not an equivalent additional internet upload.

Desktop's video recording defaults to MKV and its audio-only format default is FLAC. MKV is a broadly useful container for local capture, while MP4 is often convenient for sharing and needs a clean finalization. Single audio-only recordings can use FLAC or 24-bit WAV for lossless output, or MP3 for smaller files. Six-track recording starts disabled: Main-only is a simpler, smaller starting workflow. Enable separate tracks for later editing, understanding extra audio encoding/storage. Replay starts stopped; if enabled, its default rolling limit uses both 120 seconds and 256 MB with 2-second segments. This provides a short recoverable window while bounding storage; change it for your show.

### Connections and buffering

The default network connection timeout is 15 seconds and stream buffer 3 seconds per destination. A short buffer helps absorb brief encoding or upload stalls without making the queue unlimited. Increasing it might help occasional interruptions, but cannot repair a persistently slower upload or overloaded encoder. For sustained trouble, reduce competing outputs, resolution, FPS or bitrate, then check the producing and receiving servers. A destination's requirements take precedence over these defaults.

## UbunCast Relay: the audience's delivered settings

Relay can receive your Desktop or phone broadcast and produce a different HLS output for your viewers. Changing Desktop's bitrate does not automatically change Relay's delivery rate, and putting the viewer on another website does not itself reduce the media bitrate.

| Relay transcode factory setting | Why start here; how to adapt |
| --- | --- |
| Mode: Video; maximum height 720 px; maximum 30 FPS | Limits the processing and delivery demands of video while retaining a useful starting picture for many shows. Lower for constrained servers/networks, or raise only with sufficient resources. The setting is a cap and preserves the source aspect; it is not always exactly 1280 × 720. |
| H.264/AAC, video 2,500 kbps; audio 128 kbps | A more bandwidth-conscious audience delivery starting profile than the Desktop contribution stream. Video bitrate affects each viewer's data use; audio gets its own budget. Choose audio-only mode if the picture adds no value. |
| Preset: veryfast; threads: 2 | Starts with moderate compression work and bounded encoder parallelism. Faster presets or lower resolution/FPS can help a small CPU. Extra threads may help throughput on capable hardware but compete with captions, mobile conversion and other work. |
| Segment length: 2 seconds | Small HLS chunks permit reasonably frequent playlist updates while aligning keyframes with segment boundaries. Longer segments can reduce request frequency but usually add delay; shorter ones increase overhead. |
| Live window: 8 segments | Roughly 16 seconds of recent media at the default segment length; lets a viewer find a recent playback point without retaining an entire show in the playlist. This is not the exact audience latency. |
| Local retention: 120 seconds; cache limit: 512 MB | Maintains a rolling availability window and prevents uncontrolled storage growth. Retention and capacity must cover the configured window and playback needs. Increase appropriately with bitrate or retention and test cleanup. Reaching a limit can stop encoding, so watch disk space. |

These are starting choices for **one** quality rendition; Relay does not automatically generate a full adaptive bitrate ladder. Ordinary HLS delay includes segments, player buffering, upload/delivery and potential caption synchronization. If your server struggles with captions, choose a smaller Whisper model or another recognition host; see [Whisper hardware](captions.md#how-much-hardware-does-whisper-need). Adjust transcoding settings between broadcasts.

## Phone broadcaster quality

A phone has a different camera, network and battery budget. Relay Mobile input defaults to a maximum **720 px height, 24 FPS, 1,400 kbps video and 96 kbps audio**, with an 8 Mbps upload limit. These caps are a starting compromise for mobile publishing. The browser requests compatible camera modes, and actual media quality depends on device, browser, connection and server limits.

| Phone selection | Requested caps, subject to administrator limits |
| --- | --- |
| Data saver | 480 px, 15 FPS, 700 kbps video, 64 kbps audio. Try for weak connections or battery/data constraints. |
| Standard | 720 px, 24 FPS, 1,400 kbps video, 96 kbps audio. A balanced default-style profile. |
| Highest allowed by relay | The administrator's configured caps, not necessarily a higher quality than Standard under factory settings. Use only if the phone, uplink and Relay can sustain it. |

Choose audio-only for field interviews where the picture is unnecessary. The browser requests echo cancellation, noise suppression and automatic gain control for its microphone; actual behavior is browser/device-dependent and is not the Desktop's Radio Ready preset. Portrait and landscape options shape the picture as explained in [mobile broadcasting](mobile.md). Stop the phone broadcast before changing quality/orientation if required by the interface. Keep a private rehearsal on real mobile data or Wi-Fi.

## Example approaches rather than mandatory presets

| What you want to create | Try first |
| --- | --- |
| Audio-first live conversation or radio | Radio Ready for the mic (or Gentle/Clean if it suits the input); audio-only output; 96–128 kbps for speech if the service supports it, or the default 192 kbps for a broader music mix. |
| A talking-head show or music show with artwork | Default 720p30 canvas, veryfast, and the service's acceptable stream rate. With Relay, compare its default 2,500/128 kbps delivery. |
| An event with more fine detail | Try 1080p30 only after the default works. Increase bandwidth and CPU as required by the actual content/receiver and check playback from another device. |
| Low-powered computer or constrained VPS | Start lower than 720p30 if necessary, use faster encoding, minimize simultaneous outputs, choose modest caption workloads, or choose audio-only. |
| High-motion material | Try a higher frame rate only if motion really matters and the camera, encoder, destination and uplink can sustain it. Test detail at the delivered bitrate. |
| Editing an archive later | Keep a verified original, choose lossless audio if useful, separate tracks where needed, and use CRF for local video quality. Make a separately mastered publishing copy. |

These are suggested tests rather than extra named presets in the current app. Prefer a dependable broadcast that everyone can hear and understand to a larger resolution that constantly buffers.

## When to change settings

You are free to tune the starting approach whenever your needs change, but not every setting can be applied without interrupting a live feed.

- **During a show:** Source fader, mute, routing, and many visual layout controls are designed for live adjustments. Use small intentional changes, and listen to the actual program and radio mixes.
- **Between takes or broadcasts:** Changes to camera/audio capture and source DSP restart the affected source. Major Studio canvas, encoder, output and recording format changes require stopped outputs. Relay transcode settings apply between broadcasts; phone quality and orientation may require stopping and starting. Avoid an unexpected interruption in the middle of a show.
- **After recording:** File mastering can take substantial CPU and should normally run after live outputs stop. Keep the original.

Test for 15–30 minutes with the actual microphone, scenes, destinations, captions and recordings you need. Check intelligibility, peaks, video motion/text readability, encoder status, CPU/RAM, available disk space, upload headroom and actual audience playback. If quality suffers, change one thing, compare, and retain the configuration that works for you.

[Radio Ready Production](voice.md) · [Performance and hardware planning](performance.md) · [Desktop defaults in source](https://github.com/snick512/UbunCast/blob/main/ubuncast/config.py) · [Desktop encoder implementation](https://github.com/snick512/UbunCast/blob/main/ubuncast/media/output.py) · [Relay configuration defaults](https://github.com/snick512/UbunCast/blob/main/ubuncast-relay/relay/config.py) · [Relay documentation](https://github.com/snick512/UbunCast/blob/main/ubuncast-relay/README.md)
