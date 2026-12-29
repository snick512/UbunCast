# Record, save replays and finish a publishing copy

A live broadcast is temporary. Keeping a recording lets you edit, archive, create highlights, or share later on your own terms. A local recording can run even when you are not streaming.

![Recording and replay settings with audio-only controls, six recording tracks, and time and disk limits.](../screenshots/recording-settings.png)

## Choose a recording format

| Need | Options |
| --- | --- |
| Single audio mix | FLAC (lossless), 24-bit WAV, MP3 |
| Six separate audio mixes | MKA containing six lossless FLAC streams |
| Video with one or six stereo mixes | MKV or MP4 with H.264 video and AAC audio |

Set recording folder, audio-only option and six-track mode in **Studio settings → Recording & replay**. MKV is the default video format and is generally a useful starting point for recordings. MP4 particularly benefits from a clean finish. Make sure your editing software can open the chosen file and separate streams.

1. Start **Local recording**.
2. Confirm recording progress, speak or play your show, and watch free disk space.
3. Stop and allow finalization.
4. Open **Recordings** and check the saved file. Incomplete files are marked rather than reported as a successful archive.

## Save moments from the replay buffer

Enable Replay before the interesting moment happens. It continuously keeps short, encoded segments in a rolling disk cache; set a time limit, size limit, or both. Press **Save replay** or F9 to export the recent completed segments into your recordings folder. The active, unfinished segment is not included, so the clip may end a short time before the current moment.

The buffer clears when stopped, but exported clips remain. Video replay uses MKV; audio-only replay uses MKA/AAC. Enable it only when you actually want the temporary cache and allow disk space for export.

## Finish a publishing copy

![Radio Ready Production copy dialog with loudness and true-peak normalization targets.](../screenshots/production-copy.png)

In **Recordings**, select a finished file and open **Radio Ready Production**. Choose loudness and true-peak targets. The defaults are −16 LUFS integrated, −1.5 dBTP and an 11 LU loudness-range target; the [mastering defaults](quality-settings.md#finished-recordings-why-the-mastering-defaults-differ) explain why these are starting targets rather than fixed requirements. The first pass measures the file, and the second makes a new copy at the requested targets. The original stays untouched. When the file already contains the live voice effects, leave **Apply voice processing** off to avoid doing them twice. The normalization applies to Main/first audio stream; additional streams are preserved in compatible multitrack containers. Do this after live outputs have stopped to avoid competing for CPU.

**Tip:** Record a private rehearsal and listen through the entire signal path. Keep verified backups of originals. Relay recordings and mobile recordings are separate workflows, described next.

[Recording and replay reference](https://github.com/snick512/UbunCast/blob/main/docs/desktop-guide.md#recording-and-replay) · [Mobile recording](mobile-recording.md) · [Relay archiving](relay-recording.md)
