# Mobile broadcast recording on UbunCast Desktop

Included in **UbunCast Desktop 0.0.2-alpha**. Update Desktop and Relay from the
same repository revision; their package version numbers are independent.

The desktop recording session manager uses independent input adapters: the
existing studio compositor and six-track mixer, or the original mobile feed.
Start both output cards for dual recording; their files are separate.

## Pairing and controls

1. Upgrade both Relay and Desktop from the same revision. In the Relay
   administrator dashboard open **Mobile input → Desktop mobile recordings**.
2. Generate a dedicated recording key and copy it immediately. Generating
   another revokes the old key, closes existing taps and clears the pending
   phone request. This is separate from the mobile publishing password,
   administrator password and RTMP stream keys. Enter the phone password in
   Relay **Mobile input → Separate mobile publishing password** and save the mobile settings;
   do not reuse the administrator password.
3. In Desktop, open **Settings → Mobile recording**. Enter the Relay HTTPS
   origin and recording key, choose the destination, and enable mobile recording.
   HTTP is allowed only on loopback for testing. The recorder connects directly,
   verifies HTTPS certificates, and does not follow redirects or environment
   proxy settings. The Recording module must be on.
4. Enable **Automatically record mobile broadcasts** to arm the desktop. Only
   a ready mobile input triggers capture. Use the Mobile recording card to
   start or stop manually, separately from Local recording.
5. Optionally enable **Allow phone to start / stop desktop capture**. In the
   signed-in browser broadcaster at /broadcast/, start broadcasting and then use
   **Request desktop recording** or **Stop desktop recording**. Requests apply
   only to that mobile session, override auto-start if allowed, and do not change
   Relay's MP4 recorder. The phone displays requested state, not confirmation of
   recording. An offline desktop cannot capture live media.

The desktop remote console includes the Mobile recording card when enabled.
A manual desktop stop suppresses auto-start for that session. A new mobile
session can auto-start again. Phone control is off by default; when enabled,
a new phone command can supersede the manual choice. Disable desktop recording
access on Relay to revoke the key.

## Files and recovery

The recorder pulls source-specific FLV via authenticated HTTPS and remuxes
H.264/AAC into MKV (recommended) or MP4. Capture begins at the next usable
keyframe/audio packet, not before connection. Each attempt gets a unique
Mobile-* directory; FFmpeg writes numbered keyframe-aligned steps and a CSV
timing index. Actual step lengths depend on keyframes. If the connection
breaks, or state polling fails authentication / validation, the recorder stops
that attempt and retries only once a valid ready mobile state returns. Each new attempt
has a separate directory rather than mixing in desktop footage. Network
media lost while disconnected cannot be recovered by this live-only endpoint.

Completed steps enter the existing searchable recording history when the attempt
finishes. Unfinished files remain on disk; after a power loss the last part may
be incomplete. MKV is preferable for recovery. Automatic merge and deletion
are not implemented. The configurable minimum-free-space reserve stops capture;
caption exports require additional available space above the reserve, use private
temporary files and stop if the reserve is reached. This is not a hard quota.
Stop automatic
capture before changing recording or database settings.

## Live captions

Choose local Whisper or an existing API server in **Settings → Whisper**.
Local recognition needs the optional dependency installed with `./install.sh --captions`;
server recognition needs its URL, optional API key and installed model ID instead.
Choose Off, Selectable track, Burn into video, or SRT file. A separate bounded
decoder receives the same mobile bytes and supplies 48 kHz PCM to the existing
live caption recognizer, not the local microphone. Select language and caption output
here. For local recognition, choose the model in Whisper settings or keep the
Mobile recording model; CPU/CUDA and download permission apply only to local
recognition. Cached models are required when downloads are disabled. Server
recognition sends mobile speech windows to the selected API endpoint.

Recognition runs during capture; cues use the media timeline and are clipped
to each step. Subtitle tracks or burn-in are finalized when the attempt ends.
SRT stays available if embedding fails. Burn-in needs FFmpeg's libass subtitles
filter and re-encodes video; selectable tracks copy the original compressed
video. Audio-only recordings use a subtitle track rather than burn-in.
Model loading, overload, device errors, or network loss can omit captions;
raw media recording continues independently. Cues are limited to 20,000 per
attempt and 512 characters per cue; invalid timing and embedded subtitle markup
are rejected or normalized. Failed/cancelled exports preserve original media
and any successfully written SRT. On application shutdown, remaining caption
exports may be cancelled to protect raw recordings and bound shutdown waiting.

## Deployment

Forward /api/desktop-recording/state and /api/desktop-recording/stream/{session}
through the existing HTTPS proxy preserving Authorization and disabling response
buffering. Nginx and Apache examples are in ubuncast-relay/deploy. Never expose
unencrypted HTTP remotely or put the bearer key in URLs. A slow desktop cannot
backpressure the publisher; subscribers are capped at 8 MiB and 4096 packets,
with at most two subscriptions per mobile source. Key rotation or disable
discards queued media and rechecks access during transfer (already delivered or
in-flight bytes cannot be recalled). A phone sign-out only stops its own browser
publisher, not a different browser session or native RTMP. Keep the recording
key private; do not log Authorization. See [security review](../SECURITY.md).

Relay's existing recording settings, files and lifecycle remain independent.

## Validation

Run `python -m unittest tests.test_remote_recording tests.test_remote_recording_security -v` from the Desktop root and
`python -m unittest tests.test_mobile_browser_ingest -v` from ubuncast-relay.
The integration uses real local RTMP, HTTP and FFmpeg. Speech recognition
accuracy, physical devices, target GPU, production proxy and desktop GUI
require target-machine verification.


## Optional live audience captions

The relay's separate **Audience captions** dashboard module can recognize
mobile audio locally and publish selectable live WebVTT to its HLS viewer,
independently of desktop recording captions. Configure the speech context and
extra audience synchronization delay between broadcasts. See the
[relay audience captions instructions](../ubuncast-relay/README.md#live-audience-captions-optional).
