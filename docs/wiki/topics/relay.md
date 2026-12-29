# Put UbunCast Relay between your studio and your audience

Relay is an optional independent server. Studio sends a live feed; Relay turns that feed into HLS, a browser-friendly collection of small media segments and playlists. You can serve those segments directly from a computer on your LAN, through a VPN, from a remote VPS/dedicated server, or from optional compatible object storage/CDN. The viewer can be on the same host or another static website. You do not need a public domain for private network viewing.

**Studio → RTMP → Relay → HLS media → public viewer**

Icecast is a separate direct route from Studio to its radio server. Relay does not forward Icecast or create cloud accounts.

## First local test

On a Linux machine with Python 3.11+ and FFmpeg/ffprobe including H.264 (libx264) and AAC support, enter the Relay folder from the project:

~~~bash
cd ubuncast-relay
sudo apt install python3 python3-venv ffmpeg
./install.sh
./run.sh serve
~~~

Choose a private administrator password. On the Relay machine, open `http://127.0.0.1:8788/` (default dashboard). The receiver listens on port 1935 by default; the dashboard binds to loopback by default. Use a dedicated unprivileged account and private writable data directory for deployment.

1. In **RTMP input**, set the reachable host/port and application name.
2. Save, then use **Reveal connection details**. Copy the URL and separate key into an RTMP destination in Desktop.
3. Start the destination. Relay initially reports Preparing broadcast, then Live when HLS media exists.
4. Use **Overview → Open viewer** to check the test. A phone or external viewer cannot use 127.0.0.1 unless Relay runs there.

## Host on a LAN or VPN

A second device needs an address it can reach, not Relay's loopback address. On a trusted LAN, the repository documents choosing a web listener and public URL at launch. Prefer binding only the actual private interface when possible, and allow only intended clients through your firewall. For example, if the server is actually assigned 192.168.1.25:

~~~bash
./run.sh serve --host 192.168.1.25 --public-url http://192.168.1.25:8788
~~~

Replace the address with the actual server interface or use your trusted VPN address. The example is for controlled HTTP local playback testing. Use a [trusted HTTPS reverse proxy](reverse-proxy.md) instead for protected administration and mobile camera publishing. Restrict RTMP separately to trusted broadcasters; the default RTMP receiver listens on all interfaces. A remote audience member needs authorized network connectivity to the static player **and** its media address.

## Plan a real deployment

Keep the dashboard private behind a properly configured HTTPS reverse proxy and access controls. On a remote Linux VPS/dedicated host, the Studio can initiate its outbound connection to the server. You can keep the player available over VPN only, or publish it with HTTPS for a wider audience. See [full Nginx, Apache and Caddy examples, plus lighttpd and other options](reverse-proxy.md), and [Let’s Encrypt and renewal setup](tls-certificates.md). Use a reachable ingest address, firewall rules suitable for your intended publishers, and a private or encrypted network path for classic RTMP where needed. If you are behind carrier-grade NAT, consider a reachable hosted machine or suitable authorized private networking. Follow the project's deployment examples rather than copying credentials or opening every port.

Configure HLS resolution, frame rate, quality, bitrate, live window and storage. Defaults cap video at 720p 30 frames/s, with 2,500 kbps video plus 128 kbps audio. Choose audio-only HLS if video does not matter. See [why Relay begins with these quality settings](quality-settings.md#ubuncast-relay-the-audiences-delivered-settings), including segment length, window, bitrate and cache limits. One quality rendition is produced; there is ordinary HLS delay, not adaptive or sub-second HLS.

**Tip:** Test a local stream first, then HTTPS playback from a second device, before trying S3 or putting a mobile broadcaster on the open internet. More layers mean more possible configuration errors.

[Relay install and start](https://github.com/snick512/UbunCast/blob/main/ubuncast-relay/README.md#install-and-start) · [Host the relay](https://github.com/snick512/UbunCast/blob/main/ubuncast-relay/README.md#host-the-relay) · [Build your own viewer](own-website.md)
