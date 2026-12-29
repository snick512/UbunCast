# Mix sound for different audiences

A mix is simply the sound you combine from your sources. Routing lets you decide which listeners hear which sounds. It is normal to start with one microphone and add complexity later.

## Understand the routes

| Route | Who hears it? |
| --- | --- |
| Main / Program | RTMP viewers, Main recording track, replay and the UbunCast virtual microphone. |
| Radio | Icecast listeners, independently of Main. |
| Monitor | Your local headphones or system output when monitoring is enabled. |
| Tracks 2–6 | Extra stereo mixes you may preserve in a six-track local recording. |

For example, send voice to Main and Radio; put a video clip's soundtrack in Main, but not Radio if it would confuse radio listeners. Choose Monitor for what you need to hear in headphones. A source sent only to Radio will not appear in the virtual microphone.

## Assign separate recording tracks

![Mixing selections showing six stereo track meters and source assignments.](../screenshots/mixing.png)

1. Select **Mixing…** beneath the program meters, or **Mixing** on a source.
2. Keep Main selected for sources that belong in the overall show.
3. Optionally assign voice to Track 2, music to Track 3, sound pads to Track 4 and guest sources to Track 5. Tracks are mixes, so several sources can share a track, and a source can go to multiple tracks.
4. Check the independent Radio and Monitor controls. Listen to each intended output.
5. Enable **Record six stereo tracks** in recording settings. Otherwise only Main is saved.

Six-track audio-only files use MKA with lossless FLAC streams; video recordings use MKV or MP4 with six AAC streams. Your editing software must support importing those audio streams. Main is the default playing track.

## Understand the meters

A meter shows how strong a signal is. Peak shows maximum instantaneous level; RMS indicates its average strength. dBFS is digital level relative to the maximum; 0 dBFS is the top. Leave room for unexpected peaks. The master starts at 0 dB with a −1 dBFS sample-peak safety ceiling. Aim for a balanced, unclipped mix rather than constantly hitting that ceiling. The [audio and video settings guide](quality-settings.md#audio-quality-and-overall-mixer-settings) explains why the defaults start here. Meter text is available even if you cannot see the bars.

**Tip:** Monitoring is independent of routing. Hearing a source in your headphones does not prove it reaches the broadcast. Make a test recording and listen to the actual stream. Software headphone monitoring can have latency; a hardware interface's direct monitoring may be more comfortable.

[Independent audio routes](https://github.com/snick512/UbunCast/blob/main/docs/desktop-guide.md#independent-audio-routes) · [Recording options](recording.md)
