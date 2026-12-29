# Make an archive on the Relay server

Relay can independently record the incoming broadcast into a private MP4 archive. It copies the incoming H.264/AAC packets without another encode, and can continue serving live HLS while recording. It is separate from both the Studio local recording and Desktop mobile recording.

## Start an archive

In the Relay dashboard open **Recordings**. Choose **Automatically on every stream** or **Manual controls** and save between broadcasts. In manual mode, select **Start recording** while connected. Start takes effect at a usable keyframe/audio packet. Choose audio with video or audio-only independently of HLS delivery.

Parts are split at keyframes, with a default 15-minute interval that you can configure. Select **Stop and combine**, or let the publisher disconnect. The completed parts are combined into an MP4 in the background. When the archive is Ready in **Saved broadcasts**, use **Download MP4**.

Recording is private, whether Relay runs on your local network, VPN or a remote server. Do not expose the private recordings directory through your web server or proxy. It is not uploaded by the live S3 delivery feature, included in the public viewer ZIP, or automatically retained by the HLS cache.

## Manage disk space safely

- Set a recording storage limit and required free-space reserve. Defaults are 10,240 MB and 256 MB respectively.
- Combining needs additional free space roughly equal to the archive size, plus the reserve. Plan for the parts and complete file.
- If a recording or combine fails, raw readable parts are preserved for recovery. Check the error, free disk space and use **Combine again**.
- Retention options may delete completed archives if you enable them. Leave automatic removal disabled unless you understand the consequences and have backed up the content.

A power loss can leave the last unflushed part incomplete. Recovery may be partial. Allow normal finalization time before shutting down. Reconnecting starts a separate archive.

**Tip:** Download and verify completed MP4s while you still have storage space. Keep an independent backup; a rolling live window is not an archive.

[Relay MP4 recording and recovery reference](https://github.com/snick512/UbunCast/blob/main/ubuncast-relay/README.md#record-incoming-streams-as-mp4)
