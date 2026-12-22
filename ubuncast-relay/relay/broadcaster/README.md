# UbunCast Mobile

A separate phone broadcaster at **`https://YOUR-RELAY/broadcast/`**. Its HTML, CSS
and JavaScript live in this directory, apart from the relay dashboard, public
viewer and desktop mobile console. It publishes camera / microphone media; it
does not provide remote control of the desktop application.

## Set up

1. Update / install UbunCast Relay **0.5.1** and restart it. The normal Python /
   FFmpeg installation is sufficient; no extra Python or JavaScript dependency
   is required.
2. Set the relay's **Public relay URL** to its HTTPS origin and put an HTTPS
   reverse proxy in front of the loopback HTTP server. The supplied Caddy example
   forwards WebSocket upgrades automatically. A remote phone needs HTTPS for
   camera access; an ordinary HTTP LAN address is insufficient. Localhost is
   permitted for development.
3. In **Mobile input**, enter a separate publishing password of at least 12
   characters and enable mobile publishing. Use a unique password, separate
   from the administrator password, desktop recording key or RTMP keys.
   Configure source networks below.
   For a local Caddy proxy, set **Trusted reverse proxy IPs** to the loopback
   address it actually uses, usually `127.0.0.1/32`.
4. Select **Save mobile settings**. This action applies only to mobile access,
   even during a desktop broadcast. It revokes mobile logins and disconnects an
   active mobile publisher; the desktop RTMP connection stays open.
5. Open `/broadcast/` on the phone, sign in, choose camera / microphone or audio
   only, choose **Video orientation**, preview, and select **Go live**. Grant camera / microphone permission.
   MP4 capture is preferred when supported; WebM is selected automatically when
   needed. No stream key is sent to the phone or stored in browser storage.

## Camera framing and viewfinder

- **Auto (camera)** keeps the original camera-driven framing. **Landscape
  (16:9)** or **Portrait (9:16)** requests the corresponding camera dimensions
  and produces that fixed display aspect in the relay, including recordings
  and the public feed. Choose before going live; the choice is remembered on
  the device. The relay's configured maximum video height still applies.
- Hold your phone in the selected orientation for the best result. If a
  browser cannot provide the requested camera aspect, the relay fits the
  entire picture inside the selected frame with black bars rather than
  cropping or stretching it. The selection does not force a physical screen
  rotation or rotate the camera image. Stop and start again to change format.
- The larger viewfinder shows the whole camera image. Once camera preview is
  open, **Fullscreen viewfinder** uses the browser's element fullscreen when
  available; **Expand viewfinder** fills the web page on other browsers.
  Entering or leaving the viewfinder does not reconnect or restart capture.
  The expanded view includes Go live / Stop broadcast and an exit button.
  Audio-only mode does not need a video viewfinder. Some mobile browsers keep
  their address bar visible even when the page is expanded.

## Desktop recording request

On the mobile-recording development branch, a signed-in active browser can
request or stop desktop recording only when the Relay administrator has enabled
the dedicated recording capability and the paired desktop opts in. The request
does not control Relay's own recorder. Signing out stops only the publisher
owned by that browser session; it does not disconnect a different browser or a
native RTMP publisher. See the [mobile recording guide](../../../docs/mobile-recording.md)
and [security audit](../../../SECURITY.md).

## If the secure media connection fails

The page and sign-in use ordinary HTTPS. **Go live** also opens a secure
WebSocket at `/api/mobile/socket`; a proxy can serve the dashboard successfully
while rejecting this upgrade. An error at this step happens before camera
media reaches the encoder. Lowering the video quality will not repair a
rejected handshake.

Relay 0.5.1 accepts a single explicit `Content-Length: 0` on an otherwise valid
upgrade request, including when an HTTP proxy adds it. Requests containing a
body, transfer encoding or ambiguous lengths remain refused. Update the source
and restart the existing relay process with its existing data directory.

When the broadcaster can still authenticate over HTTPS, its connection error
now identifies the failed WebSocket and points to **Activity & account** in the
administrator dashboard. An authenticated upgrade rejected by the relay is
logged there without request headers, cookies or setup tokens. If no upgrade
rejection reaches Activity, inspect the HTTPS proxy's error log too.

- **Caddy:** the supplied [Caddyfile example](../../deploy/Caddyfile.example)
  forwards upgrades automatically.
- **Nginx:** merge the [mobile location](../../deploy/nginx-mobile.conf.example)
  into the existing HTTPS server block. It explicitly forwards HTTP/1.1,
  `Upgrade` and `Connection`; a normal HTTP-only proxy configuration is
  insufficient. Validate with `sudo nginx -t`, then reload Nginx.
- **Apache 2.4.47+:** merge the [mobile route](../../deploy/apache-mobile.conf.example)
  before the catch-all `ProxyPass` in the existing HTTPS virtual host. Enable
  `mod_proxy` / `mod_proxy_http`, validate with `sudo apachectl configtest`,
  then reload Apache.

Use the relay's actual HTTP port if it differs from `8788`. Preserve the
existing TLS and source-IP policy. When there is another proxy / CDN in front,
configure the verified client-address chain consistently for ordinary HTTP
and WebSocket requests. Trust only the actual proxy hops.

Proxy references: [Nginx WebSocket proxying](https://nginx.org/en/docs/http/websocket.html)
and [Apache protocol upgrades](https://httpd.apache.org/docs/2.4/mod/mod_proxy.html#proxypass).

## Desktop + mobile stacking

The desktop uses its ordinary RTMP application / stream key. Mobile has a
separate input slot shared by the browser broadcaster and native mobile RTMP
apps. At most one desktop and one mobile publisher may be connected. A second
publisher in the same slot is rejected.

With mobile priority enabled, a phone without usable media leaves the desktop
selected. Once mobile video reaches a keyframe (or audio-only capture supplies
audio), mobile is selected. The desktop remains connected and its incoming
packets are consumed without running a standby encoder. Stopping mobile,
disconnecting, reaching the duration limit or exceeding the media-idle timeout
returns to the desktop at its current live position and next keyframe. The
defaults are a **15-second** media timeout and **120-minute** mobile connection
limit. Both are configurable.

Handovers create new HLS sessions so incompatible codecs / timestamps are never
mixed. The existing viewer follows session changes, but handovers still have
ordinary HLS preparation / viewing delay. This is not a zero-delay video switch.
MP4 recording follows the selected input: each handover ends its current archive
and starts a separate one when automatic recording is enabled. Standby desktop
media is not recorded by the relay.

## Source network controls

| Mode | Behavior |
| --- | --- |
| LAN / VPN only, default | RFC1918, loopback, link-local, IPv6 local ranges and `100.64.0.0/10` |
| Only listed IPs / networks | Accept only the configured IPv4 / IPv6 addresses or CIDRs |
| Public IPs only | Reject local / VPN ranges and non-global source addresses |
| Any IP | Permit either class, with publishing authentication still required |

The allowed-address field further restricts any mode when populated. For a
WireGuard network, for example, use **Only listed** with `10.66.0.0/24`. A VPN
whose exit uses a public source address is not recognized as private: explicitly
allow that address / network. Network classification is based on the address
seen by the relay, not proof that a connection is using a VPN.

HTTP forwarding headers are refused unless the direct TCP peer is explicitly
trusted. Trusted proxies must provide one `X-Forwarded-For` header. The relay
also requires explicit proxy trust for a non-local HTTPS public origin, so a
proxy missing forwarding headers cannot silently appear to be a LAN client. It
walks the chain from the proxy toward the client, discarding only trusted hops;
spoofed left-hand addresses cannot claim LAN access. Missing / malformed real
client addresses, duplicate headers and `Forwarded` ambiguity are refused. Do
not trust an entire public network or a user-controlled proxy. Direct native
RTMP uses its actual TCP peer address and has no PROXY-protocol support: if a
TCP / TLS proxy is used there, enforce client IP restrictions at that proxy /
firewall too.

Mobile browser sessions use their own HttpOnly, SameSite cookie and CSRF token.
They cannot access administrator APIs. Login attempts are throttled, WebSocket
origins are checked, and setup requires the session token inside a bounded first
message. Media credentials are never placed in URLs. Changing mobile settings
revokes existing sessions. Keep administration behind HTTPS as described in the
main relay guide.

## Phone operation and resources

- Front / rear camera switching briefly reconnects the broadcaster and preserves
  microphone mute. The desktop can appear during that transition.
- Mute sends silence while leaving mobile selected. **Stop broadcast** ends
  capture, releases the camera / microphone and restores the desktop.
- Keep the page visible and the phone unlocked. The page requests a screen wake
  lock where supported, but mobile operating systems may still suspend capture
  on locking, app switching or interruption. A stalled feed times out rather than
  holding priority indefinitely.
- Data saver lowers capture quality. The dashboard sets the maximum height, FPS,
  video / audio bitrate, incoming browser upload rate and connection duration.
- Browser media crosses a same-origin secure WebSocket, then FFmpeg converts it
  to H.264 / AAC FLV for the relay's RTMP media pipeline. Browsers do not open a
  native RTMP socket. Only HTTPS is needed for the browser's network transport.
  A separate mobile RTMP application / key is available for native camera apps.
- Browser chunks are limited to 2 MiB. Client pending upload is limited to 4 MiB;
  the server input queue is limited to 8 MiB / 128 chunks. Decoder dimensions /
  threads and input protocols are bounded. Upload rate enforcement applies to
  browser media; native RTMP bandwidth shaping belongs in the firewall.
- Browser normalization adds an encoder before HLS, so small servers should use
  lower phone height / FPS / bitrate. No GPU or external transcoding service is
  required.

The test suite exercises the actual MP4 / WebM bridge, HLS decoding, MP4 archives,
RTMP priority / fallback, network policies, WebSocket boundaries and the shipped
JavaScript with simulated phone APIs. Real iPhone / Android camera, permission,
rotation, battery, interruption and mobile-network checks remain deployment
tests; browser API mocks do not establish physical-device compatibility.

References: [WebKit MediaRecorder](https://webkit.org/blog/11353/mediarecorder-api/),
[MediaStream Recording](https://www.w3.org/TR/mediastream-recording/), and
[RFC 6455](https://datatracker.ietf.org/doc/html/rfc6455).
