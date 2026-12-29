# Give your audio a picture and song titles

UbunCast is designed around audio. Basic video can make a show easier to follow: cover art, a microphone camera, screen sharing, an on-screen title, a now-playing label or captions. It is not intended to replace a full video-effects editor.

## Build a simple visual presentation

In Studio, use **Add source** for an image, text, camera or screen capture, then arrange the sources in your scene. Keep the important words and subjects away from the edges. On Wayland, screen-capture availability depends on the system's capture support; consult the desktop guide if the screen is not available. Keep video resolution and frame rate within what your computer can sustain. Studio starts at 1280 × 720 and 30 FPS for a practical balance of readability and processing cost; adjust it when your content or hardware calls for another approach. See [canvas and encoder settings](quality-settings.md#video-canvas-and-source-capture).

For a purely audio broadcast, omit visuals and choose audio-only RTMP, Icecast, or audio-only recording as appropriate.

## Show the current artist and song

1. Add **Now playing (Playlist)** as a visual source.
2. Use its nine-position placement grid to choose top, center or bottom, aligned left, center or right.
3. Customize font, size, text and background color, transparency, and margins. Preview before saving.
4. Decide whether to include artist information, paused titles, rotation tracks or an idle message.

The overlay follows the actual Playlist player, including Real Shuffle, Next/Previous and secondary breaks. Normally it clears when playback stops. It needs no optional speech-recognition dependency. Visual overlays appear in RTMP video, program preview, local video recording and replay, not in audio-only streams.

## Publish the song title to your Icecast listeners

![Icecast Metadata tab automatically following playlist and pad titles with separate server status.](../screenshots/metadata.png)

Open **Metadata** beside Audio mixer and Recordings. Enter a manual title and publish it, or choose automatic tracking of Playlist player, Audio Pad, Video Pad, or a combination. Choose one or both Icecast servers, save and check each server's status. Automatic mode uses eligible sources routed to Radio and reads tags or fallback names.

This is text sent to the radio server, not text painted over a video. Live mount-title updates support MP3 or AAC; Ogg/Opus needs in-stream metadata.

**Tip:** Use readable, high-contrast text that stays visible over the background; confirm on a phone. Metadata and visual titles are separate, so test both when simulcasting.

[Now-playing reference](https://github.com/snick512/UbunCast/blob/main/docs/now-playing.md) · [Icecast metadata](https://github.com/snick512/UbunCast/blob/main/docs/desktop-guide.md#icecast-current-song-metadata)
