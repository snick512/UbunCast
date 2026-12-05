# Audio validation — 0.0.1.1-alpha

Validated on 2026-12-04 using an AMD Ryzen 5 5500, Linux, Python 3.14.4,
Qt 6 and FFmpeg 8.0.1. These are local measurements, not minimum hardware
requirements or guarantees for another machine or microphone.

## Live processing cost

`./run.sh --benchmark-audio` processes ten seconds of seeded synthetic noise
through the complete Radio Ready Production chain, including mono conversion,
filtering, gate, EQ, both compressors and oversampled source limiting.

| Mode | CPU time as % of one core at real time | Processing speed |
| --- | ---: | ---: |
| Economy | 1.1% | 76.6× real time |
| Balanced | 1.6% | 53.7× real time |
| Increased | 1.9% | 46.9× real time |

CPU percentage is FFmpeg user + system CPU seconds divided by audio duration;
speed uses wall time including process startup. Video encoding, source capture,
composition, mixing and output transport are outside this benchmark. Actual
live scheduling and overall CPU load must be checked on the broadcast machine.
Mono voice uses one neural channel per source; preserving stereo costs more.

These results support keeping neural inference on the CPU. This release has
no GPU speech backend. A GPU video encoder does not accelerate RNNoise audio.

## Signal checks

An FFmpeg Flite-generated spoken sentence was padded with pauses and mixed
with seeded white noise at 0.015 RMS. With the gate, high-/low-pass, EQ,
compressors and limiter disabled, Balanced neural isolation reduced pause noise
by about 31 dB and retained about 96% of speech RMS. This is a synthetic fixture,
not a perceptual listening score or a claim about overlapping voices. The
automated test separately checks that speech remains audible and pause noise
falls below 0.003 RMS.

The FFT-only noise fixture verifies reduction independently of the gate. Its
adjustable floor matters: automatic tracking did not suppress this fixture as
strongly as a suitable fixed floor, so tracking is available but off by default.
Increased mode caps its residual FFT pass at 9 dB to limit speech damage.

The production-preset ceiling check disables isolation so a muted test tone
cannot pass as successful limiting. A separate integration test records the
processed mix to FLAC and radio MP3 simultaneously, confirms noise reduction
in both decoded files, and verifies that they share one source-decoder process.
The existing suite also exercises RTMP, replay, source routing and live mute.

## File mastering and packaging

The two-pass tests verify integrated loudness within 0.5 LU of the configured
target on a lossless fixture, true-peak targeting, silent-input handling,
cancellation cleanup and refusal to overwrite the original or an existing
output. Video packet hashes match before and after a production export.
The desktop workflow test verifies saved preferences and catalog registration.

All **38 automated tests passed**:

```bash
QT_QPA_PLATFORM=offscreen python3 -m unittest discover -s tests -v
```

The wheel build was checked for the bundled model, its provenance notice,
the MIT license with 2026 Tyeme Clifford copyright, and normalized package
version `0.0.1.1a0`. The desktop voice-isolation settings were rendered offscreen
for layout inspection. Diagnostics reported the real `rnnoise` backend.

Physical microphone quality, acoustic echo, end-to-end device latency, actual
network-service handshakes and GPU speech inference were not tested. The live
pipeline does not insert file-analysis passes or dynamic loudness normalization.

## Algorithm references

- [FFmpeg RNNoise filter](https://ffmpeg.org/ffmpeg-filters.html#arnndn)
- [FFmpeg FFT noise reduction](https://ffmpeg.org/ffmpeg-filters.html#afftdn)
- [FFmpeg loudness normalization](https://ffmpeg.org/ffmpeg-filters.html#loudnorm)
- [Xiph RNNoise](https://github.com/xiph/rnnoise)
- [Bundled model provenance](../ubuncast/assets/models/NOTICE.md)
