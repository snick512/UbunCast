# Playlist now-playing source

Add **Now playing (Playlist)** from **Studio → Add source** to put the current artist and song title on your picture. It follows the existing Playlist player automatically, across song endings, shuffle, Next / Previous, direct track selection, scene changes and optional secondary rotation breaks. No extra package, audio capture or manual title update is needed.

1. Add music to a playlist and choose it as Primary in the **Playlists** workspace.
2. In Studio, select **Add source → Now playing (Playlist)** and save it.
3. Double-click the source and open **Position**. Click one of the nine placement buttons: **Top left**, **Top center**, **Top right**, **Center left**, **Center**, **Center right**, **Bottom left**, **Bottom center**, or **Bottom right**. Vertical / horizontal selectors provide the same choices for keyboard use. The source starts at **Top left**.
4. Open **Font & background** to choose the font family, size, bold / italic, text and background colors, background transparency, source opacity and line limits. The preview updates with your changes and the current song. When playback is stopped and no idle message is set, the editor uses an example song so you can still place it.
5. Start playlist playback. The actual overlay follows the track currently playing; it never shows the prepared next track early. Move this source above your background / camera in Sources to keep it in front. New overlays are added at the front automatically.

The text, layout and visibility controls are independent of the studio's dark / light theme. Font size is pixels at 720p and scales with canvas height; 32 pixels at 720p becomes 48 pixels at 1080p. Safe margin is a percentage of the shorter canvas dimension. These anchored positions replace free dragging for this source. Long text wraps to the selected line / character limits and is shortened with an ellipsis when necessary.

| Source setting | Behavior |
| --- | --- |
| Label before the song | Defaults to `Now playing:`; blank shows just the track information |
| Include artist | Defaults on; uses `Artist — Title`, or just Title if the artist is missing |
| Keep title while paused | Defaults on; off shows the idle message or clears the picture while paused |
| Include rotation tracks | Defaults on; follows station IDs / commercials, then returns to the music title; off shows the idle message during those tracks |
| When nothing is playing | Optional idle message; blank clears text on Stop, end of playlist, loading, failure or unavailable player |

The Playlist library supplies stored artist / title tags and its existing filename-title fallback when tags are absent. Paths and lookahead metadata are not displayed. The overlay follows playback state independently of faders and audio routing; muting the player does not change the selected track.

The compositor reads one small in-memory player snapshot for each picture containing a visible now-playing source. It does no file probing, network access or database queries on the render path. The same composed picture reaches preview, video recordings, RTMP and replay, including a downstream Relay viewer. This also works headless and continues when you switch between Studio and Playlists. Audio-only outputs have no overlay picture.

Appearance / behavior settings are JSON within the source's existing studio SQL record, so they persist with scenes and participate in SQLite ↔ optional MySQL / MariaDB migration. Hiding a source through the desktop or authenticated mobile source controls removes only that overlay and leaves playlist playback running.

Validation uses actual Playlist PCM playback, automatic track transitions, Qt rendering and a real FFmpeg video recording without GUI ticks. Other checks cover nine one-click positions, fonts / opacity, live appearance edits, pause / stop / rotation policy, metadata fallback, accessibility and SQL migration. Run `QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests.test_now_playing tests.test_captions tests.test_migration -v` for focused coverage.

Release validation: 203 desktop tests completed (202 passed, one optional JavaScriptCore check skipped in the virtual environment); both console JavaScript checks passed separately on the system runtime. CLI diagnostics, the existing audio CPU benchmark, offline repository policy and versioned wheel source / asset verification passed.
