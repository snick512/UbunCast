# Plan your computer, server and bandwidth

You do not need a huge station to get started. Start with a small private test; add capacity when your actual show needs it. Test with your intended microphone, scenes, caption model, outputs and network.

## Understand what uses resources

- Studio captures and processes sources once, but each destination has its own encoder. Recording and replay add more work. Basic video encoding uses CPU.
- Relay receives the broadcast and can transcode it into one HLS rendition. Mobile browser publishing may add a bridge encode. Captions have their own resource needs.
- When viewers fetch from your Relay, each uses some of its outbound bandwidth; when they fetch directly from object storage/CDN, audience delivery moves to that provider. Relay still needs to receive, encode and upload the feed.

The December 23, 2026 capacity assessment used a Ryzen 5 5500 with physical cores restricted for tests. Measured media-processing results are not tested concurrent audience counts. Results predate the newer Whisper server mode. VPS vCPUs and real network performance vary.

## A conservative starting point

For one 720p30/1080p30 Relay stream without speech recognition, the assessment recommends 4 sustained modern vCPUs, 4 GB RAM and a 40 GB SSD. For Desktop video, it recommends roughly six modern physical CPU cores and 16 GB RAM for a single video output, or 8–12 cores and 32 GB RAM for two video outputs plus recording/replay. These are planning starting points, not minimums or guarantees. Audio-only production may require much less; caption workloads need separate testing.

**Budget separately for Whisper.** The media benchmarks do not establish what caption models can run in real time. A 1-vCPU, 2 GB VPS is an experimental tiny/base-class recognition host at best; start by evaluating 2–4 sustained modern vCPUs and 4 GB RAM for dedicated base.en recognition, with additional headroom for Relay and encoding. Larger models may merit a separate recognition machine or compatible GPU. See [Whisper hardware and model selection](captions.md#how-much-hardware-does-whisper-need) for CPU and RAM planning ranges, measured examples, and a rehearsal checklist.

## Estimate bandwidth

At 720p30, a typical configured test profile was 2.5 Mbps video plus 0.128 Mbps audio. For planning, allow 15% headroom: approximately 3.02 Mbps per viewer. Ten simultaneous viewers served directly would need about 30.2 Mbps outbound just for playback, plus operational headroom. Audio-only at 128 kbps plus 15% is about 0.147 Mbps per viewer. Continuous viewer-hours, not just the number of accounts, determine transfer cost.

A rough decimal data estimate: bitrate in Mbps × total viewer-hours × 0.45 = GB. Use your actual delivered bitrate and provider pricing rather than treating these examples as exact. The provider might charge for transfer, storage, requests or other services. Keep HLS retention, private recording capacity and temporary combining space separate.

## Budget for your hosting location

When viewers are on your LAN, direct delivery consumes local network capacity but not your household internet upload for playback within that LAN. VPN viewers outside the property use the capacity of the network links carrying their traffic. With direct playback from a home connection over the internet, you pay the upload cost in bandwidth for each remote viewer; a remote VPS or dedicated server can accept your single outgoing contribution stream and serve viewers from the remote network. Remote delivery still needs usable home upload for each configured publisher destination, and the remote server has its own sustained bandwidth and transfer limits.

For example, ten simultaneous 720p viewers at the planning profile above require roughly 30.2 Mbps of outbound delivery from the serving network. That is separate from the broadcaster's contribution upload. A static viewer file by itself uses little traffic compared with its media; hosting the viewer elsewhere does not move media delivery unless you change the media origin. [Compare LAN, VPN, remote and S3 delivery](own-website.md).

For a plain-English explanation of the factory audio/video defaults and how to scale them for your show, see [choose audio and video settings](quality-settings.md).

## Practical ways to reduce load

Choose audio-only when video does not add value. Start at 720p30 rather than 1080p if it works for your audience. Lower resolution, frame rate or bitrate when overloaded; use faster CPU encoding settings where appropriate. Test one destination before adding more. Select an appropriate caption model. Avoid publishing unnecessary video, and use storage/CDN delivery if your audience outgrows direct Relay bandwidth.

**Tip:** Observe real CPU, memory, disk, upload, output errors, viewer playback and recognition latency during a rehearsal of the same length as your show. Leave headroom for other tasks.

[Performance results and capacity calculator](https://ubuncast.org/performance/) · [Desktop results](https://ubuncast.org/performance/#desktop-results) · [Relay results](https://ubuncast.org/performance/#relay-results) · [Hardware](https://ubuncast.org/performance/#hardware) · [Benchmark evidence](https://github.com/snick512/UbunCast/blob/main/docs/performance/UbunCast-Capacity-Assessment-2026-12-23.md)
