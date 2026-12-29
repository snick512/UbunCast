# Broadcast from an iPhone or Android

Your phone can become a camera and microphone for your own Relay. Take your show to an event, a field interview, or a conversation outdoors. This feature is different from the Desktop's remote-control console.

## Enable mobile publishing

1. Install or update Relay 0.5.1 from the same repository revision as Desktop. Configure a valid HTTPS origin and reverse proxy for the Relay web interface, whether it is hosted at home, through a VPN, or on a remote server. The phone must trust the certificate.
2. In Relay **Mobile input**, enable publishing and create a separate publishing password of at least 12 characters. Do not use your administrator password, RTMP key or desktop recording key.
3. Choose permitted networks (LAN/VPN is the default when enabled) and trusted proxy addresses to match the actual deployment. Broaden access only deliberately.
4. Save, then open `https://YOUR-RELAY/broadcast/` on the phone. Sign in, permit camera/microphone access, choose audio-only or video, and preview.
5. Choose quality and orientation, then select **Go live**. Check that Relay says the mobile input is on air, and verify the actual viewer.

The secure browser connection uses WebSocket upgrades at /api/mobile/socket. A dashboard that loads normally does not prove the media connection works. See [complete Nginx, Apache and Caddy proxy examples and lighttpd alternatives](reverse-proxy.md), and [certificate/renewal setup](tls-certificates.md). If Go live reports a secure media connection failure, check reverse proxy WebSocket forwarding and Activity rather than just changing quality.

## Walkthrough 1: Prepare your phone

![Actual mobile broadcaster in portrait preview with a simulated studio camera feed, the Expand viewfinder button, Preview only status and Go live button.](../screenshots/mobile-broadcaster.png)

This is the real mobile browser interface, captured with a simulated camera and silent test audio. No camera or microphone belonging to a person was used, and no public stream was started.

<video class="wiki-demo-video" controls playsinline preload="none" poster="https://ubuncast.org/media/mobile-preview.jpg" width="1280" height="720" aria-label="Prepare your phone — UbunCast Mobile demo"><source src="https://ubuncast.org/media/mobile-preview.mp4" type="video/mp4"><track kind="captions" src="https://ubuncast.org/media/mobile-preview.vtt" srclang="en" label="English"><a href="https://ubuncast.org/media/mobile-preview.mp4">Play or download the phone preparation demo</a></video>

[Watch or download the phone preparation demo](https://ubuncast.org/media/mobile-preview.mp4) (35 seconds, silent with on-screen instructions and English captions).

1. Open your own Relay at `https://YOUR-RELAY/broadcast/` in Safari or Chrome. Use the separate mobile publishing password, not the dashboard login. The RTMP receiver needs to be running to broadcast.
2. Select **Camera & microphone** or **Microphone only** in **Broadcast**.
3. Pick your **Video orientation** (Auto, Landscape or Portrait) and **Mobile data / quality** preset. The Relay administrator sets the maximum quality; Data saver is useful on a weaker connection.
4. Tap **Preview camera** (or **Preview microphone** in audio-only mode) and grant the browser permission. Check your framing. Tap **Expand viewfinder** or **Fullscreen viewfinder** if available; exit to return to all controls.
5. Use the front/rear camera button, check the microphone meter and use **Mute microphone** or **Unmute microphone** as needed. Preview is private to your phone; when it says **Preview only**, it is not broadcasting.

![Actual settings showing Camera and microphone, Landscape, Data saver, Close preview, Use front camera, Mute microphone, microphone meter and Go live.](../screenshots/mobile-controls.png)

## Walkthrough 2: Go live and return to Studio

<video class="wiki-demo-video" controls playsinline preload="none" poster="https://ubuncast.org/media/mobile-go-live.jpg" width="1280" height="720" aria-label="Go live and return to Studio — UbunCast Mobile demo"><source src="https://ubuncast.org/media/mobile-go-live.mp4" type="video/mp4"><track kind="captions" src="https://ubuncast.org/media/mobile-go-live.vtt" srclang="en" label="English"><a href="https://ubuncast.org/media/mobile-go-live.mp4">Play or download the mobile broadcast demo</a></video>

[Watch or download the mobile broadcast demo](https://ubuncast.org/media/mobile-go-live.mp4) (35 seconds, silent with on-screen instructions and English captions). The demo uses local simulated Relay responses to demonstrate these UI states, not an end-to-end public stream.

1. Tap **Go live**. Wait for the status to change from preparing to **On air · mobile priority**. With mobile priority enabled, a connected desktop is in standby.
2. Check the actual viewer on another device, including picture, sound and any separately configured audience captions. Keep the phone browser visible and unlocked.
3. If Relay and Desktop are paired and requests are authorized, tap **Request desktop recording**. Verify recording progress in the Desktop Mobile recording card; the request message alone does not confirm that a file is being saved. Relay recording is independent.
4. To request the end of the paired desktop recording, tap **Stop desktop recording**. This does not stop the phone stream.
5. Tap **Stop broadcast** to go off air. With mobile priority enabled, a still-connected desktop resumes after the Relay switches back; allow for player delay. Verify the public viewer and open any completed recordings.

**Tip:** If the camera is unavailable, check the browser's site permissions and that the Relay has a trusted HTTPS certificate. A secure media connection failure is often a proxy, receiver, or network issue; see the [reverse proxy guide](reverse-proxy.md) and Relay Activity. Never enter a publishing password on the marketing website or a demo page.

## Landscape or portrait?

Select Auto (camera), Landscape (16:9) or Portrait (9:16) before broadcasting. A fixed selection requests matching camera dimensions and fits the entire image without cropping or stretching; black bars may appear when the camera aspect differs. Hold the phone appropriately. Stop/start to change format. Use the enlarged or fullscreen viewfinder if your browser supports it.

## Hand over to the phone

With mobile priority enabled, Relay can keep a connected Desktop in standby while a ready phone input becomes the live feed. Stop the phone input and the Desktop automatically resumes at its current live position. Allow for HLS preparation and playback delay; switches create separate sessions. Desktop's direct Icecast stream continues independently.

Keep the browser visible and phone unlocked. Check battery, upload connection, audio, framing and permissions before leaving for an event. Front/rear camera switching briefly reconnects. Phone requests to record on Desktop require separate pairing and permission.

**Tip:** Begin with a lower quality preset on uncertain mobile connections. [Compare the quality selections and default caps](quality-settings.md#phone-broadcaster-quality). Test both picture and audio from another device before depending on the feed.

[Mobile broadcaster setup and HTTPS troubleshooting](https://github.com/snick512/UbunCast/blob/main/ubuncast-relay/relay/broadcaster/README.md) · [Desktop mobile recording](mobile-recording.md)
