# Broadcast from an iPhone or Android

Your phone can become a camera and microphone for your own Relay. Take your show to an event, a field interview, or a conversation outdoors. This feature is different from the Desktop's remote-control console.

## Enable mobile publishing

1. Install or update Relay 0.5.1 from the same repository revision as Desktop. Configure a valid HTTPS origin and reverse proxy for the Relay web interface, whether it is hosted at home, through a VPN, or on a remote server. The phone must trust the certificate.
2. In Relay **Mobile input**, enable publishing and create a separate publishing password of at least 12 characters. Do not use your administrator password, RTMP key or desktop recording key.
3. Choose permitted networks (LAN/VPN is the default when enabled) and trusted proxy addresses to match the actual deployment. Broaden access only deliberately.
4. Save, then open `https://YOUR-RELAY/broadcast/` on the phone. Sign in, permit camera/microphone access, choose audio-only or video, and preview.
5. Choose quality and orientation, then select **Go live**. Check that Relay says the mobile input is on air, and verify the actual viewer.

The secure browser connection uses WebSocket upgrades at /api/mobile/socket. A dashboard that loads normally does not prove the media connection works. See [complete Nginx, Apache and Caddy proxy examples and lighttpd alternatives](reverse-proxy.md), and [certificate/renewal setup](tls-certificates.md). If Go live reports a secure media connection failure, check reverse proxy WebSocket forwarding and Activity rather than just changing quality.

## Landscape or portrait?

Select Auto (camera), Landscape (16:9) or Portrait (9:16) before broadcasting. A fixed selection requests matching camera dimensions and fits the entire image without cropping or stretching; black bars may appear when the camera aspect differs. Hold the phone appropriately. Stop/start to change format. Use the enlarged or fullscreen viewfinder if your browser supports it.

## Hand over to the phone

With mobile priority enabled, Relay can keep a connected Desktop in standby while a ready phone input becomes the live feed. Stop the phone input and the Desktop automatically resumes at its current live position. Allow for HLS preparation and playback delay; switches create separate sessions. Desktop's direct Icecast stream continues independently.

Keep the browser visible and phone unlocked. Check battery, upload connection, audio, framing and permissions before leaving for an event. Front/rear camera switching briefly reconnects. Phone requests to record on Desktop require separate pairing and permission.

**Tip:** Begin with a lower quality preset on uncertain mobile connections. [Compare the quality selections and default caps](quality-settings.md#phone-broadcaster-quality). Test both picture and audio from another device before depending on the feed.

[Mobile broadcaster setup and HTTPS troubleshooting](https://github.com/snick512/UbunCast/blob/main/ubuncast-relay/relay/broadcaster/README.md) · [Desktop mobile recording](mobile-recording.md)
