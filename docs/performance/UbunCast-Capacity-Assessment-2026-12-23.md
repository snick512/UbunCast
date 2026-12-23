**UbunCast and UbunCast Relay — capacity assessment, December 23, 2026**

A practical production starting point is **4 sustained modern vCPUs, 4 GB RAM and a 40 GB SSD for one 720p30/1080p30 relay stream without speech recognition**. Use bucket/CDN delivery for a substantial public audience. For local broadcasting, budget **6 modern physical CPU cores and 16 GB RAM** for a single video output, or **8–12 cores and 32 GB RAM** for two video outputs plus recording and replay. Caption workloads need their own speech benchmark.

These recommendations combine measured media-processing costs with engineering headroom. Audience counts below are **bandwidth-based planning limits**, not demonstrated concurrent-viewer capacities. No application code, repository configuration, or existing documentation was edited. The pre-existing README modification was preserved.

The checkout tested was `270691d03d3a78ef7cfc7691a08973a7433e89f5` on branch `feature/mobile-desktop-recording`. All temporary configuration, media and benchmark outputs were kept outside the repository.

| Test environment | Observed value |
| --- | --- |
| Processor | AMD Ryzen 5 5500, 6 physical cores / 12 logical CPUs |
| RAM | Approximately 32 GB installed |
| CPU allocation | Affinity limited tests to 1, 2, 4 or 6 distinct physical cores; sibling threads excluded |
| Media tools | FFmpeg 8.0.1; Python 3.14.4; existing PySide6 environment |
| Input | 60 seconds of moving 1920×1080, 30 FPS testsrc2, H.264 4.5 Mbps / AAC 192 kbps |
| Network | This execution environment rejected local listening sockets with EPERM |
| GPU | RTX 4060 detected; GPU runtime unavailable for benchmarking in this environment |

The relay tests used its actual, imported FFmpeg command builders with file-fed FLV input and normal HLS output. The mobile tests chained its actual MP4-to-FLV bridge into its actual HLS encoder. They exercised encoding and decoding without a network handshake. A physical-core affinity limit does not reproduce the performance or scheduling guarantees of an arbitrary VPS vCPU.

**Measured relay processing.** Speed measures how quickly the program processed 60 seconds of media; 1× is the real-time threshold. CPU core-equivalents are total process CPU seconds divided by 60 seconds of media. Memory is the sampled encoder process RSS, excluding the Python relay and operating system.

| Output / preset | Physical cores available | Encoder threads | Speed versus real time | CPU core-equivalents at real time | Peak encoder RSS |
| --- | ---: | ---: | ---: | ---: | ---: |
| AAC 128 kbps | 2 | 2 | 64.19× | 0.02 | 63 MiB |
| 720p30 / veryfast | 1 | 2 | 2.42× | 0.41 | 206 MiB |
| 720p30 / veryfast, run 1 | 2 | 2 | 4.29× | 0.44 | 221 MiB |
| 720p30 / veryfast, run 2 | 2 | 2 | 4.37× | 0.44 | 221 MiB |
| 720p30 / veryfast | 4 | 2 | 6.16× | 0.49 | 235 MiB |
| 1080p30 / veryfast, run 1 | 2 | 2 | 2.53× | 0.73 | 341 MiB |
| 1080p30 / veryfast, run 2 | 2 | 2 | 2.62× | 0.71 | 340 MiB |
| 1080p30 / veryfast | 4 | 4 | 3.12× | 0.82 | 398 MiB |
| 1080p30 / medium | 4 | 4 | 2.45× | 1.33 | 604 MiB |

The default relay settings are 720p maximum height, 30 FPS, x264 veryfast with two encoder threads, 2,500 kbps video and 128 kbps audio. Its recent HLS output window measured approximately 2.65–2.66 Mbps including fragment overhead. The 1080p planning profile used 4,500 kbps video plus 128 kbps audio and measured about 4.65–4.66 Mbps. The bandwidth model uses configured bitrates plus a separate 15% allowance.

**Measured browser mobile processing.** The tested path was fragmented MP4/H.264 input at 1080p30, bridge output at the default 720p24 / 1,400 + 96 kbps, followed by the default 720p30 HLS encoder. The bridge adds a second encode. WebM/VP8/VP9 input was not measured.

| Cores available | Combined speed | CPU core-equivalents | Combined FFmpeg RSS |
| --- | ---: | ---: | ---: |
| 2 | 3.29× | 0.59 | 323 MiB |
| 4 | 5.08× | 0.70 | 332 MiB |

Relay source-copy recording processed the 60-second fixture in 0.123 seconds and used about 63 MiB RSS. Combining its single MP4 part took 0.180 seconds. This demonstrates low processing cost for packet-copy recording; the short, cached file operations do not qualify a disk for sustained recording or large-archive assembly.

**Measured local desktop operation.** These runs used the real mixer, Qt compositor, source decoders and output objects. Radio Ready Production, including balanced RNNoise, was enabled on a generated tone. Remote destinations were replaced by local file sinks. Actual camera/screen capture, interactive GUI rendering, speech recognition and Internet transmission were outside the test.

| Desktop workload | Measurement | Result | Peak Python + child-process RSS |
| --- | --- | --- | ---: |
| Audio only: two AAC outputs, six-track FLAC recording and replay | 20 seconds; 2 cores available | All four outputs active; no audio underruns | 382 MiB |
| 720p30: one video output | 30 seconds; 4 cores available | 30.00 FPS; no late frames or audio underruns | 306 MiB |
| 1080p30: one video output | 30 seconds; 4 cores available | 30.00 FPS; no late frames or audio underruns | 398 MiB |
| 1080p30: two video outputs, six-track recording and replay | 60 seconds after warmup; 6 cores available | 30.01 FPS; 3 late compositor frames / 1801; no audio underruns or output failures | 1044 MiB |

The heavier desktop run consumed **5.57 physical-core equivalents**, or **92.8% of the six available cores**. Its 95th-percentile one-second CPU sample was 5.71 core-equivalents. That leaves little margin for additional sources, captions, other desktop software or a relay running on the same machine. Eight cores are a sensible minimum recommendation for this combination; 10–12 give more working room. The initial 30-second desktop CPU figures in the raw results include child-process warmup/finalization and are labeled upper bounds; the separate steady-state result is the appropriate CPU sizing measurement.

**Suggested relay allocations.** These are starting configurations for a single shared public program and must be checked on the chosen host. RAM recommendations include operating-system, Python, proxy and buffer headroom. Archive storage is additional.

| Relay workload | CPU allocation | RAM | SSD before recording archives |
| --- | --- | --- | --- |
| Audio only, captions off | 1 vCPU trial floor; 2 recommended | 2 GB | 40 GB |
| Default 720p30, captions off | 2 vCPU trial floor; 4 recommended | 4 GB | 40 GB |
| 1080p30 or default mobile browser ingest, captions off | 4 sustained modern vCPUs | 4 GB | 40–80 GB |
| Video/mobile with CPU speech captions | Budget 6–8 vCPUs, subject to speech testing | 8–16 GB | 80 GB plus archives/models |

The caption allocation is provisional. No Whisper model inference or real speech was benchmarked. Faster-Whisper publishes approximately 1,477 MB RAM for its small/int8 CPU benchmark on an i7-12700K with eight threads, but that is a different model, decoding configuration and batch workload. It cannot establish UbunCast's live caption latency or base.en capacity. Confirm that each speech-context window is transcribed faster than new audio arrives, including FFprobe/FFmpeg extraction overhead.

A sustained 100 Mbps connection is ample for sending one default-quality stream to object storage, with room for short upload bursts. Direct audience delivery needs the much larger bandwidth amounts below. Choose the actual sustained outbound allowance and monthly transfer quota when evaluating a host; a nominal 1 Gbps port alone does not establish usable capacity. GPU video encoding is not selected by this checkout: both video paths use libx264. CUDA can be selected for optional Whisper inference, which needs separate validation.

**Suggested local hardware.**

| Local workload | CPU | RAM | Storage | Stable upload planning target |
| --- | --- | --- | --- | --- |
| Audio first | Modern 2–4 physical cores | 8 GB | 256 GB SSD plus archives | 2–5 Mbps |
| 720p30 / 1080p30 with one video destination | Modern 6 physical cores | 16 GB | 500 GB SSD plus archives | 10 Mbps |
| Two video destinations, recording and replay | Modern 8–12 physical cores | 32 GB | 1 TB SSD/NVMe plus archives | 20 Mbps or more |

The desktop default per-video-destination payload is 4.5 Mbps video + 192 kbps audio. With the same 15% allowance, that is approximately 5.40 Mbps per RTMP destination. Two such outputs plus two 192 kbps Icecast outputs total approximately 11.23 Mbps before keeping additional connection headroom. Desktop destinations, recording and replay each launch independent output encoders; sending to several services therefore increases local processing work. An external Icecast server carries its own listener fanout.

**Theoretical audience bandwidth.** Let R be combined video + audio bitrate in Mbps. Budget 1.15 × R per viewer, then keep 20% of the outbound link spare. The planning count is `floor(0.80 × available outbound Mbps / (1.15 × R))`. The 15% factor is an allowance for media packaging, HTTP/TLS and small ancillary traffic; it was not measured over a network. Decimal GB/TB units are used for transfer calculations.

| Playback profile | Payload bitrate | Planned bandwidth / viewer | Planned transfer / viewer-hour |
| --- | ---: | ---: | ---: |
| AAC 128 kbps | 0.128 Mbps | 0.147 Mbps | 0.066 GB |
| 720p30 default | 2.628 Mbps | 3.022 Mbps | 1.360 GB |
| 1080p30 planning | 4.628 Mbps | 5.322 Mbps | 2.395 GB |

| Available outbound link | AAC 128 kbps | Default 720p30 | 1080p30 at 4.5 Mbps video |
| --- | ---: | ---: | ---: |
| 10 Mbps | 54 | 2 | 1 |
| 25 Mbps | 135 | 6 | 3 |
| 50 Mbps | 271 | 13 | 7 |
| 100 Mbps | 543 | 26 | 15 |
| 1,000 Mbps | 5,434 | 264 | 150 |
| 10,000 Mbps | 54,347 | 2,647 | 1,503 |

These figures are bandwidth ceilings for planning, **not validated capacities of the built-in Python HTTP server**. The application has 48 simultaneous HTTP connection slots and a listen backlog of 32. A viewer makes multiple short requests, so 48 slots is not a 48-viewer limit. Slow downloads, synchronized segment requests, mobile WebSockets, dashboard use, TLS/proxy handling and request scheduling all affect the real limit. A reverse proxy forwarding every media request to Python retains this bottleneck.

| Default 720p30 audience | Aggregate planned delivery bandwidth | Transfer per broadcast hour |
| --- | ---: | ---: |
| 25 viewers | 75.6 Mbps | 34.0 GB |
| 100 viewers | 302.2 Mbps | 136.0 GB |
| 250 viewers | 755.6 Mbps | 340.0 GB |
| 500 viewers | 1,511.1 Mbps | 680.0 GB |
| 1,000 viewers | 3,022.2 Mbps | 1,360.0 GB |

One hundred viewers watching two hours per day for 30 days consume approximately **8.16 TB**. A 5 TB monthly allowance covers about **36.8 broadcast hours with 100 continuous viewers** at this profile. These are transfer estimates, not prices; providers may bill multiple delivery legs or requests separately.

**Bucket/CDN delivery changes the scaling boundary.** In the existing S3 delivery mode, the relay encodes and uploads one rendition. Viewers fetch the published status, playlists and media from the bucket/CDN. The relay upload is roughly one stream, approximately 3 Mbps at the default planning rate, while 1,000 viewers require approximately 3.02 Gbps at the delivery provider. A suitable CDN can distribute audience requests across its edge locations; provider quotas, geographical distribution and transfer costs still apply. No 1,000-viewer test was conducted. Optional viewer analytics can still generate requests to the relay.

Preserve the application's intended caching behavior: unique media fragments may be cached immutably; live playlists/status must remain current. The current application emits one rendition and one selected public program. It does not provide an adaptive bitrate ladder or multiple independent channels per relay instance. It accepts a desktop publisher plus an enabled mobile publisher with priority switching. More viewer CPU is not required for another video encode; another independent channel or quality rendition would be separate work.

**Storage estimates.**

| Data | Approximate budget |
| --- | --- |
| 120 seconds of default 720p relay media | 39.4 MB payload; allow at least 50–100 MB working space |
| Desktop source-copy archive at 4.5 Mbps + 192 kbps | 2.11 GB/hour before small container overhead; budget about 2.2 GB/hour |
| Ten hours of those source-copy archives | About 22 GB plus OS, cache, retention and assembly room |
| MP4 assembly | Keep approximately one additional archive-size free while source parts and final MP4 coexist |

Relay recording preserves incoming media, so size it using the incoming bitrate. The default relay recording cap is 10,240 MiB and its free-space reserve is 256 MiB; configure retention and a larger operational reserve for unattended use. Local desktop recording/replay use CRF encoding, so their video bitrate varies with scene complexity. Their disk use should be measured with representative content rather than assumed equal to the RTMP bitrate. SSDs help with several concurrent outputs and archive assembly; the short copy test does not measure SSD endurance or sustained random I/O.

**Validation and remaining qualification.** All 11 generated HLS outputs passed FFprobe inspection and a two-second FFmpeg decode check. Six selected desktop media files passed probing, including the six-track recordings. Three public HLS file requests through the unchanged HTTP handler returned status 200 with exact response bodies in an in-memory transport. Repository status and the initially hashed source/document files matched the baseline. The raw results contain these 21 validation records.

The in-memory HTTP checks validate function only. Listening sockets were blocked, so no real concurrent-viewer, RTMP/WebSocket transport, HTTPS, S3 or CDN load measurement is available. These short runs also do not qualify multi-hour stability, 4K, 60 FPS, physical capture devices or live speech captions.

Before committing to a host, run the actual intended inputs, caption model and destinations on that host for at least 30 minutes, then a multi-hour broadcast. Load the viewer from separate clients at the intended audience size and test a simultaneous join burst. Keep production CPU below roughly 70% sustained, retain memory/disk headroom, verify that complete HLS segments arrive before their playback deadlines, and check for rising buffers, failed requests, dropped audio and increasing caption delay. These are proposed acceptance checks, not tests reported as completed here.

Primary references for the underlying media tools and delivery architecture:

- [FFmpeg benchmarking and real-time input options](https://ffmpeg.org/ffmpeg.html#Advanced-options)
- [FFmpeg codec options and threading](https://ffmpeg.org/ffmpeg-codecs.html)
- [Faster-Whisper primary benchmark and requirements](https://github.com/SYSTRAN/faster-whisper#benchmark)
- [AWS: live media delivery and edge caching](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/IntroductionUseCases.html#UseCaseStreaming)
- [Python HTTP server implementation](https://docs.python.org/3.14/library/http.server.html)

Project evidence was read from `ubuncast-relay/relay/config.py`, `runtime.py`, `mobile.py`, `http.py`, `inputs.py`, `recording.py`, `audience_captions.py`, and desktop `ubuncast/config.py`, `media/engine.py`, `media/output.py`, `media/sources.py`, `media/isolation.py`, plus the existing READMEs. Measured data and command arguments are included in the accompanying JSON.
