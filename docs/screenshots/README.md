# UbunCast demo screenshots

[Back to the README](../../README.md) · [Complete desktop guide](../desktop-guide.md)

These are PNG captures of the actual Qt application running with original
synthetic media and the bundled starter sounds. Playback, meters, six-track
recording, and replay use the real media engine and FFmpeg. The microphone
settings show an unsaved setup form; no microphone is opened. RTMP and Icecast
destinations are not connected, and the metadata page reports that state.

## Gallery

| View | Screenshot |
| --- | --- |
| Studio: looping pad, meters, recording, replay | [studio.png](studio.png) |
| Playlists: music, Real Shuffle, rotation | [playlists.png](playlists.png) |
| Video Pad: active picture and soundtrack | [video-pad.png](video-pad.png) |
| Six-track assignments and meters | [mixing.png](mixing.png) |
| Microphone voice isolation | [voice-isolation.png](voice-isolation.png) |
| Microphone production tone and inline help | [production-tone.png](production-tone.png) |
| Recording and replay settings | [recording-settings.png](recording-settings.png) |
| Finished-file production copy settings | [production-copy.png](production-copy.png) |
| Automatic Icecast title selection | [metadata.png](metadata.png) |
| Independent broadcast destinations | [destinations.png](destinations.png) |
| Appearance settings | [appearance.png](appearance.png) |
| Studio in light mode | [studio-light.png](studio-light.png) |

## Regenerate

Install the desktop dependencies first, then run from the repository root:

```bash
.venv/bin/python tools/capture_readme.py
```

The capture script uses Qt's offscreen platform by default, so it also works
without an interactive desktop. It creates a temporary profile, imports real
tagged demo FLAC files, runs playback and local outputs, and captures the
application's own widgets. Dialog images show the menu itself; workspace images
show the entire application. It uses the project's existing dependencies.

Only the screenshots and [capture manifest](manifest.json) are retained. The
temporary media, recordings, replay cache, databases, and settings are removed
at exit. The user's studio profile is not changed, and system audio playback
and network outputs remain off. Choose another destination with
`--output /path/to/screenshots`.

The artwork and synthetic media are original demo material, and the starter
sounds are covered by the [bundled-sound notice](../../ubuncast/assets/audio/NOTICE.md).
The screenshots are provided under the project's [MIT license](../../LICENSE.txt).
