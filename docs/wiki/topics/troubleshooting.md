# Troubleshooting: start with the simplest check

When something fails, take a breath. You are not expected to know every setting. Make one change at a time, record what changed, and test before the next change.

## No sound, weak sound, echo or distortion

- Check the actual input device, mute, physical gain, and mixer meter. If the input itself is clipped, lower physical gain before adjusting effects.
- Check the route: Main for RTMP/virtual mic and Radio for Icecast. Check Main master gain and the intended output.
- If you hear an echo, check for a speaker feeding the microphone, duplicate capture, receiving-app playback routed to Main or a feedback loop. Use headphones and isolate guest/call playback.
- If voice isolation cuts quiet words, lower suppression or adjust the gate and compare a recording with processing bypassed. If speech sounds squeezed or pumps, consider less compression or makeup gain. See [Voice production](voice.md#why-use-two-compressors) and [audio/video quality defaults](quality-settings.md).

## Stream is connecting, buffering, or fails

Confirm the destination's server URL, private key/password, listening port and network. Look at Broadcast destinations and Activity for the affected error; do not publish credentials or raw private logs. Try one destination at a realistic bitrate. If overloaded, reduce resolution/FPS/bitrate or add fewer outputs. Short stalls may benefit from a modest buffer; persistent errors need resource or network investigation.

See [Broadcast destinations](destinations.md) and [Relay setup](relay.md).

## Audience viewer stays offline or does not play

Check if Relay receives the input and actually produces HLS, not just if Desktop reports connected. Open the Relay viewer first; if local works but external does not, inspect public HTTPS URL, public reads, viewer origin / CORS and playlist cache. If using S3, the successful upload test alone does not prove the browser can fetch media. Confirm you're testing the intended domain or private LAN/VPN address, not localhost. From the audience device, verify both the viewer and media origin are reachable and use compatible schemes. Publicly hosted static HTML cannot make a private address reachable. See [host your own live player](own-website.md).

## Mobile browser cannot go live

If Preview or camera permission fails, check camera/microphone permissions and HTTPS. If secure media fails after sign-in, check the WebSocket /api/mobile/socket reverse proxy route and Activity. Compare the relevant [Nginx, Apache, Caddy or lighttpd guidance](reverse-proxy.md) and verify [certificate trust and renewal](tls-certificates.md). A loaded page or successful login is not an upgraded socket. Lower quality only when the media connection itself works. Keep phone screen awake and foregrounded. See [Mobile broadcasting](mobile.md).

## Captions remain empty or delayed

Check recognizer status, installed local model or configured server, selected speech input and mute/routing. Speak several complete sentences at a normal level. If you use Relay captions, check scope and output cues as well as viewer CC and configured delay. After correcting Desktop setup, hide/show the caption source to retry. Accuracy and timing depend on the model and audio; check [caption documentation](captions.md).

## Recording does not appear

Check whether Local, Mobile, or Relay recording was actually started. Confirm the path, free space, permissions and completion/finalization state. Replays need completed segments; mobile Desktop needs a ready input and connected paired Desktop. Relay's Combine again can recover readable parts if combining failed; it may not recover missing media. Keep original files.

## Collect a useful report

1. Capture Desktop / Relay version and OS.
2. Describe what you expected, what happened, and which route/device/output you used.
3. Reproduce with a brief synthetic or authorized test where possible. Include exact error wording with private keys, passwords, session IDs, addresses and personal information removed.
4. Explain what you already tried. Report in the [GitHub Issues area](https://github.com/snick512/UbunCast/issues); privately report security concerns using the [security policy](https://github.com/snick512/UbunCast/blob/main/SECURITY.md).

**Tip:** Verify the simplest local workflow before adding another service or advanced setting. Save the last known-working configuration.
