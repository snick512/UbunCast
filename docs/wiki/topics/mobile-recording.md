# Keep the original mobile feed on your desktop

You may want the footage from your phone and the complete studio show as two separate recordings, so you can edit them independently. Desktop 0.0.2-alpha has a dedicated mobile recording card, separate from Local recording.

## Pair Desktop and Relay

1. Update both components from the same repository revision.
2. In the Relay dashboard open **Mobile input → Desktop mobile recordings** and generate a dedicated recording key. Copy it immediately. Generating another revokes the old one.
3. In Desktop **Settings → Mobile recording**, enter the Relay's HTTPS origin and this key. Choose a private destination folder and enable the feature. The Recording module must be visible.
4. Enable **Automatically record mobile broadcasts** if you want capture armed whenever ready mobile media appears. Otherwise use the Mobile recording card manually.
5. To capture the studio at the same time, also start **Local recording**. The two cards have separate files, status and start/stop actions.

Optional: allow a signed-in phone broadcaster to request start/stop for its own session. The phone shows a **requested** state, not confirmation that a file exists. Verify Desktop's actual recording progress. Desktop must remain running and connected. The Relay's independent MP4 recorder is unaffected.

## Request recording from your phone

See the [mobile broadcasting walkthrough](mobile.md#walkthrough-2-go-live-and-return-to-studio). Once you are on air and Relay and Desktop are paired, scroll to **Desktop recording** and tap **Request desktop recording** (if permitted). Confirm progress on the Desktop Mobile recording card. To request a stop, tap **Stop desktop recording**; this does not stop your mobile broadcast. **Stop broadcast** ends the mobile session. The phone controls are requests only, not proof of a saved file.

## Choose your files and captions

Mobile files are source-specific H.264/AAC remuxed into numbered MKV (recommended) or MP4 parts, starting at a usable keyframe/audio packet. Completed parts appear in Recordings after the attempt ends. Reconnects create separate attempts; missed data is not recoverable from this live feed. Parts are not automatically merged.

Choose captions Off, Selectable track, Burn into video, or SRT file. Speech recognition listens to phone audio, not the local microphone, using your Desktop Whisper backend. Captions are finalized against each part when the attempt ends; caption failure preserves raw media. Burn-in needs FFmpeg's subtitles support and additional encoding/time/disk space. Allow a free-space reserve and check the folder regularly.

**Tip:** Run a short two-recording rehearsal, stop both, and open both files. You can also record at Relay as a separate safety copy. Do not post recording keys in logs or public pages; keep HTTPS proxy authorization/stream handling configured according to the deployment guide.

[Mobile desktop pairing and recovery](https://github.com/snick512/UbunCast/blob/main/docs/mobile-recording.md) · [Live captions](captions.md) · [Relay recording](relay-recording.md)

