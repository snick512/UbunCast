# Sound clear with Radio Ready Production

Radio Ready Production is a practical **starting approach to your sound**, not a rule for how your voice should sound. New microphone sources begin with a speech-oriented preset based on the project's supplied production script. It aims to make speech easier to understand, reduce distractions, even out differences in speaking level, and leave a margin against digital overload. Adjust every processor for your microphone, room, voice, speaking style and audience. You can choose another starting preset or disable individual effects.

A quiet room and a well-positioned microphone matter more than any number of processors. The explanations below describe the engineering rationale for the factory choices in Desktop 0.0.2-alpha; they are not a claim that those values are optimal for every person or that they have been measured as ideal for your hardware.

![Voice isolation settings showing the Balanced noise processing mode, suppression strength and inline help.](../screenshots/voice-isolation.png)

## Start with a healthy microphone signal

Speak at a comfortable distance and use headphones if playing music or guests. Reduce noise and reflections where possible. A pop filter or slightly off-axis microphone can reduce bursts of air without software. Adjust the microphone or interface's physical gain so loud speech does not distort before reaching UbunCast. An initial raw peak reading around −12 to −6 dBFS is a useful example for a test take, not a required target. This leaves headroom for laughter and unexpectedly loud words. The source meters can reflect processing, so compare with radio processing bypassed while checking the device's own input level.

Overloading the microphone, interface or digital input causes clipping. Lowering a software fader afterward cannot reliably repair clipped sound. Record a short sample of normal, soft and loud speech before making changes.

Open the microphone's source editor. **Audio processing** contains the preset, input, filters, gate and first compressor; **Voice isolation** contains suppression controls; **Production tone** contains EQ, the second compressor and the source limiter. Each group has independent switches and inline help.

## Why the processors are in this order

The processing chain follows this sequence:

1. Convert to the shared audio format and use mono voice if selected.
2. Set source input gain, then remove low rumble and high-frequency material.
3. Reduce background noise and quiet residual sound.
4. Shape the voice using presence and body EQ.
5. Manage speaking dynamics with two compressors.
6. Apply a source peak limiter.
7. Send the processed source into the shared mixer, where its fader and mute affect the assigned routes and the independent final mix ceiling protects the sum.

Removing unwanted sound first helps later processors respond more to the intended voice. EQ is before compression, so a frequency boost can also change the signal that triggers compression. Compression can raise the prominence of remaining noise, which is why isolation and gentle gating happen earlier. The limiter comes last to catch remaining peaks. This is a logical speech-production order, not the only possible audio engineering approach.

## Factory starting settings: input and filters

| Setting and default | Why start here; how to adapt |
| --- | --- |
| Enable radio processing: On | Start with the complete speech chain for a new microphone. Turn it off to hear the untreated source; music and desktop media use Clean by default. |
| Mono voice: On | A centered spoken voice does not need two different channels. Processing one channel reduces work and feeds both stereo output channels. Turn off for a genuinely stereo source. |
| Input gain: 0 dB | Adds no digital gain before the chain. Avoid automatically boosting an unknown mic. Increase only if the input is healthy but low; reduce if the processors are being driven too hard. |
| High-pass: On, 80 Hz | Reduces very low rumble, handling vibration and bass from air movement. This is a compromise between cleanup and preserving most speech fundamentals. Lower it if a low voice loses too much weight; raise gently if the room or microphone produces persistent low rumble. |
| Low-pass: On, 14 kHz | Reduces the highest frequency content, including some hiss, while preserving most of the speech band. Raise or disable if the microphone sounds too dull; lower cautiously if high-end noise is a problem. |

The filters roll off frequencies gradually rather than removing everything at a perfectly sharp boundary. They are not a de-esser or a cure for room echo.

## Voice isolation and the gentle gate

Voice isolation reduces some unwanted background sound. It cannot guarantee that only your voice remains, and cannot reliably separate overlapping speakers.

| Mode | In plain English |
| --- | --- |
| Economy | FFT noise reduction, suited to steady fans or hiss; lower processing cost. |
| Balanced (default) | Uses the bundled RNNoise voice model through FFmpeg on the CPU, with no GPU or cloud service required. A useful general starting point for speech. |
| Increased | RNNoise followed by a mild residual FFT pass. More cleanup can also soften quiet syllables and consume more CPU. |

The default neural suppression strength is **1.0** (fully processed rather than blending the original back). Balanced does not use the FFT controls. If words feel metallic, breaths sound strange or the opening of a word disappears, lower the neural strength to blend some original sound back, or bypass and compare. A steady fan is usually easier to reduce than multiple people talking. A blank model path uses the bundled model; custom models must be compatible FFmpeg .rnnn files. The Activity log and source status disclose a fallback to Economy if RNNoise is unavailable.

For Economy, the inherited starting values are **18 dB reduction**, **−40 dBFS initial noise floor**, **tracking off**, and **smoothing 6**; Increased caps the residual FFT reduction at 9 dB. These give a starting cleanup level and avoid continuously chasing a changing noise floor by default. The actual floor depends on your room and microphone. Use tracking if it helps variable steady noise, and change reduction/smoothing slowly to avoid artifacts. Disabled controls do not affect the selected mode.

The gate follows suppression. It is a downward expander, reducing quiet material rather than making all sound below the threshold instantly silent.

| Gate setting | Radio Ready default and purpose |
| --- | --- |
| Threshold | −48 dBFS: a relatively low starting boundary for reducing remaining quiet noise between phrases. Raise only if residual noise is too noticeable and quiet speech remains intact. Lower if words disappear. |
| Ratio | 2:1: gentle expansion below the boundary rather than an abrupt hard gate. Increase cautiously for stronger attenuation; reduce toward 1:1 for more natural transitions. |
| Attack | 10 ms: a short transition as the gate opens. A faster opening may help lost consonants; an excessively abrupt change can sound unnatural. |
| Release | 180 ms: returns to attenuation gradually between words to avoid rapid chopping. Increase if the sound falls away too quickly; shorten if noise lingers unnecessarily. |
| Minimum gain / range | −20 dB: caps the gate's attenuation. This leaves a reduced room tone rather than enforcing complete silence. Set closer to 0 dB for less suppression. |

If your environment is already quiet, less gating and isolation may sound better. Disable a processor if it makes the recording worse.

## Production tone

![Production tone controls for EQ, Body, Presence, compressor and inline explanations.](../screenshots/production-tone.png)

Equalization (EQ) adjusts selected frequencies. Speech does not need to be artificially made deeper or brighter: aim for intelligibility and a comfortable sound at normal listening volume.

| EQ setting | Radio Ready default and purpose |
| --- | --- |
| Presence | +3 dB at 3,000 Hz: a modest boost in a region important for many consonants and speech detail. Helps make speech stand out without simply turning the entire source up. Reduce if sibilance or harshness is already prominent. |
| Body | −2 dB at 150 Hz: trims a little low-mid energy that can contribute to boominess or a close-mic effect. Reduce the cut or use a slight boost if a voice lacks warmth. |
| EQ width (Q) | 1.0: moderately broad shaping rather than a surgical notch. Lower Q affects a wider region; higher Q isolates a narrower range. Shift each center frequency to suit the actual voice and mic. |

Enable or bypass the voice EQ and listen. Frequency centers are examples, not a definition of how every high or low voice ought to sound. A narrow harsh resonance may need different treatment; do not assume a presence boost is always helpful.

## Why use two compressors?

A compressor reduces louder portions relative to quieter portions. The aim is to reduce excessive differences in speaking level, not to eliminate expressive dynamics. For example, someone speaking gently and then laughing should remain easy to listen to without making every syllable equally loud. Compression is not noise removal and is not the same as the source fader.

Both UbunCast compressors use RMS-based level detection. The first catches and shapes speech dynamics at a lower threshold with a relatively quick response. The second works on the result with a higher threshold, gentler ratio and slower timing. Taking two controlled passes can sound less aggressive than asking one stage to do all the work, but both stages together can still over-compress a voice.

### Compressor 1: the primary speech leveler

| Control | Starting setting and rationale |
| --- | --- |
| Threshold | −18 dBFS: begins controlling louder speech in a typical well-gained signal. Lower (more negative) means more of the signal is compressed; raise for less intervention. A quiet input may not engage it at all. |
| Ratio | 3:1: moderate control of increases above the threshold. Use a lower ratio for natural dynamics; increase only if there is a clear need. |
| Attack | 5 ms: responds quickly to sharp increases while allowing some speech articulation. Too fast can dull consonants; too slow can let peaks through. |
| Release | 60 ms: recovers fairly quickly between syllables. Too short may create obvious pumping or roughness; too long can hold speech down after a louder word. |
| Knee | 3: smooths the transition around the threshold; this is the FFmpeg knee parameter, not 3 dB. Values closer to 1 make the boundary harder, larger values make it softer. |
| Makeup gain | 1.5×, approximately +3.5 dB: restores some level lost in compression. It also boosts any remaining noise and can drive the second stage harder. Reduce it if the output is already loud. |

### Compressor 2: a gentler second pass

| Control | Starting setting and rationale |
| --- | --- |
| Threshold | −12 dBFS: set higher than the first stage, to manage louder portions of its processed and makeup-boosted output. It is not an independent reading of the raw microphone. |
| Ratio | 2:1: gentler control of remaining variation. |
| Attack | 15 ms: slower response than stage one to preserve some onset detail. |
| Release | 120 ms: more gradual recovery for the final leveling pass. |
| Knee | 2: a softened transition around the second threshold. |
| Makeup gain | 1.2×, approximately +1.6 dB: adds a smaller level compensation. Consider reducing it, or disabling this stage, when the first compressor is sufficient. |

### What does a 3:1 ratio actually do?

Here is a simplified steady-state example for compressor 1, before makeup gain. With a threshold of −18 dBFS, an input of −6 dBFS is 12 dB above the threshold. At 3:1, that 12 dB becomes 4 dB, giving an output around −14 dBFS: about 8 dB of gain reduction.

| Input (illustrative) | Output before makeup (simplified) |
| --- | --- |
| −24 dBFS | −24 dBFS (below threshold, outside the knee) |
| −12 dBFS | −16 dBFS |
| −6 dBFS | −14 dBFS |

The real FFmpeg compressor uses a soft knee, timed attack/release and RMS level detection; makeup gain, the next compressor and limiter also change the result. This table teaches the ratio relationship, not a measured meter trace or guaranteed result in UbunCast.

Listen for recognizable symptoms: a voice that sounds lifeless or squeezed, breaths and noise rising audibly between words, or a rhythm of unwanted volume swells (pumping). Try higher thresholds, lower ratios, less makeup gain, or a single compressor. Do not turn up input gain just to make the compressor work harder.

## Why limit the peaks?

The factory source limiter is enabled at **−1.5 dBFS**, with **5 ms look-ahead**, **50 ms release**, and **4× oversampling**. It catches remaining large peaks after EQ, compression and makeup gain and leaves a margin below digital full scale. Look-ahead gives the limiter a small amount of time to react; the release lets it recover after a peak. Upsampling to 192 kHz before limiting and then returning to 48 kHz aims to reduce inter-sample overshoot. It costs additional CPU and is not a guarantee of exact true-peak compliance after resampling or lossy encoding. Automatic level boosting within the limiter is disabled.

Treat the limiter as an occasional safety net, not a primary loudness control. If it is constantly working, reduce upstream input gain, EQ boosts or compressor makeup gain. A source fader is after the source limiter, so use that fader instead to control the level sent to the shared mix. Turn off oversampling if necessary to keep a low-powered machine stable and test the result. A source limiter is different from the mixer's independent −1 dBFS **sample-peak safety ceiling**. The mixer combines sources; a sum can still overload even if no individual source clips. Do not rely on that ceiling to fix an overloaded mix.

## Choosing another starting preset

| Preset | Best reason to try it |
| --- | --- |
| Radio Ready Production | The default for new microphones: centered mono speech, Balanced isolation, EQ, two compressors and oversampled limiter. |
| Radio voice | Simpler chain with first compression, filters, gentle gate and limiter; isolation, EQ and second compression are off. It defaults to +3 dB input gain and a 120 ms first release; check your microphone's gain. |
| Gentle voice | Based on Radio voice, with +1 dB input gain, −14 dBFS first threshold, 2:1 ratio and +2 dB makeup; useful when you want lighter level control. |
| Clean | Disables radio processing. A natural choice for music, desktop sound, already-processed inputs or a comparison recording. Normal mixer routing, faders and final mix safety ceiling remain. |

A preset is a starting configuration. Choose an individual control or another preset when your conditions change. Already saved sources may have different values; do not assume every existing profile uses factory defaults.

## A simple tuning routine

1. Check physical gain and record a short untreated sample. Speak normally, softly and loudly, with realistic pauses.
2. Apply the preset and reduce isolation or gating if quiet syllables disappear. Compare with bypass at a similar listening level; louder is not automatically better.
3. Adjust Body and Presence in small steps, only if the voice needs it.
4. Start with the first compressor. If the voice needs more consistency, enable the second; if it is overprocessed, reduce or disable it. Watch the combination of makeup gain and levels.
5. Confirm the source and master meters have headroom, and listen to the actual Main/Radio mix with other sources present. Keep the monitoring volume comfortable.
6. Save your settings, record again and listen on headphones and ordinary speakers. Repeat after changing microphone, room or voice needs. Source processing/capture edits restart that source, so tune between takes or broadcasts rather than interrupting a live show.

**Tip:** You can use the same processed voice for RTMP, Icecast, recording and, where supported, as an input in another application. Source processing is shared, not duplicated for each destination. The [audio and video settings guide](quality-settings.md) explains how to choose the rest of your studio settings.

All isolation modes and source effects use local CPU processing. To measure audio-processing cost on your hardware, run `./run.sh --benchmark-audio` from the Desktop repository; it compares processing modes on synthetic audio, not complete simultaneous broadcasting capacity. See [performance](performance.md). If a recording already uses the live voice chain, do not apply it twice. Make [a separate publishing copy](recording.md#finish-a-publishing-copy) for file loudness normalization.

[Factory preset source](https://github.com/snick512/UbunCast/blob/main/ubuncast/config.py) · [Processing order and implementation](https://github.com/snick512/UbunCast/blob/main/ubuncast/media/dsp.py) · [Full Radio Ready Production guide](https://github.com/snick512/UbunCast/blob/main/docs/desktop-guide.md#radio-ready-production) · [FFmpeg compressor and audio filter reference](https://ffmpeg.org/ffmpeg-filters.html#acompressor)
