# UbunCast Mobile

A separate phone broadcaster at **`https://YOUR-RELAY/broadcast/`**. Its HTML, CSS
and JavaScript live in this directory, apart from the relay dashboard, public
viewer and desktop mobile console. It publishes camera / microphone media; it
does not provide remote control of the desktop application.

## Set up

1. Update / install UbunCast Relay **0.5.0** and restart it. The normal Python /
   FFmpeg installation is sufficient; no extra Python or JavaScript dependency
   is required.
2. Set the relay's **Public relay URL** to its HTTPS origin and put an HTTPS
   reverse proxy in front of the loopback HTTP server. The supplied Caddy example
   forwards WebSocket upgrades automatically. A remote phone needs HTTPS for
   camera access; an ordinary HTTP LAN address is insufficient. Localhost is
   permitted for development.
3. In **Mobile input**, enter a separate publishing password of at least 12
   characters and enable mobile publishing. Configure source networks below.
   For a local Caddy proxy, set **Trusted reverse proxy IPs** to the loopback
   address it actually uses, usually `127.0.0.1/32`.
4. Select **Save mobile settings**. This action applies only to mobile access,
   even during a desktop broadcast. It revokes mobile logins and disconnects an
   active mobile publisher; the desktop RTMP connection stays open.
5. Open `/broadcast/` on the phone, sign in, choose camera / microphone or audio
   only, preview, and select **Go live**. Grant camera / microphone permission.
   MP4 capture is preferred when supported; WebM is selected automatically when
   needed. No stream key is sent to the phone or stored in browser storage.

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
