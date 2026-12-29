# Host your own live player and media

You do not need a public website, a cloud subscription, or a third-party streaming platform to share your show. Host your own player and media on a computer at home, across a local area network (LAN), through a private virtual network (VPN), or at a remote location such as a VPS or dedicated server. You decide who can reach the broadcast and where it is delivered.

UbunCast Relay exports a separate static viewer. The viewer page, the Relay that receives your live feed, and the media storage can all live on the same machine or on different machines you control. An audience does not need to sign in to the administrator dashboard.

## Choose where to host

| Where | What it means in practice |
| --- | --- |
| On your computer | Studio, Relay and a player can share one sufficiently capable Linux computer. Good for rehearsal or a personal test using localhost. |
| Local network (LAN) | Run Relay and the viewer on a home server, spare PC or another reachable machine. People on the same trusted network watch using its local address. No public domain or public internet audience is required. |
| Private VPN | Connect authorized remote viewers or publishers to your network using a VPN, such as WireGuard. Host at home or on a remote server; people need a route to the viewer and its media address. |
| VPS | A rented virtual Linux server can receive your broadcast from home and serve a reachable player. Your home computer typically initiates the outbound stream, so you need not expose your home network just to publish there. |
| Dedicated server | A whole remote physical machine gives you greater control of sustained resources. Useful when encoding, recording, viewers and captions require more capacity. |
| Separate website and storage | Keep the viewer on a static site, Relay on your own server and HLS on an optional object storage/CDN. These choices are independent. |

A LAN or VPN is not a content-management service. You still need appropriate network routes, firewall permissions and enough compute, disk and network capacity. The exported **Public viewer** has that name in the dashboard even when you intend it only for a private audience.

## Choose where your live media is delivered

- **Local delivery:** Here "local" means the Relay's own media origin, not necessarily your living room. The viewer reads HLS from Relay's `/media/` endpoint. This works whether Relay is on your LAN, a VPN, a VPS or a dedicated server. The network at the Relay location carries the audience's playback traffic.
- **S3-compatible storage:** Relay uploads completed HLS fragments, playlists and status to a compatible bucket. Viewers fetch directly from its configured bucket/CDN URL. You provision access, storage and billing yourself. This is optional; no cloud bucket or CDN is required for direct delivery.

Live fragments form a rolling playback cache, not a complete downloadable archive. Use [local recording](recording.md) or [Relay recording](relay-recording.md) for permanent copies.

## Try a LAN broadcast

1. [Install and start Relay](relay.md) on a suitable Linux machine. For a first same-machine test, use its loopback dashboard.
2. Give Relay a stable address on your trusted network (for example, `192.168.1.25`). Configure the Relay web listener/URL for that network; restrict access to the intended LAN using your firewall. See the [LAN deployment example](relay.md#host-on-a-lan-or-vpn).
3. Set Studio's RTMP destination using Relay's revealed connection details. Start a test stream and verify its status.
4. On Relay, open **Public viewer**. For local delivery set a reachable Public relay URL such as `http://192.168.1.25:8788`. Set the viewer origin to the exact scheme, address and port serving the exported viewer, for example `http://192.168.1.25:8080` on a separate static web server. Replace these example addresses with yours.
5. Export and host the viewer as described below. Test from another trusted computer, phone or tablet on the same LAN.

Use plain HTTP only for a trusted-network playback test; the traffic is unencrypted. For credentials or phone camera publishing, use [trusted HTTPS](tls-certificates.md), including on a LAN. With the bundled player assets present, this local delivery can work without using the internet for playback. Installation and optional model downloads may still require internet access. If the export refers to the external player CDN, vendor the player using `./run.sh vendor-player` and export again.

## Extend your broadcast over a VPN

Connect the Studio, Relay or viewers to the authorized VPN as required. For example, Relay might be reachable on `10.66.0.1`, while the static viewer is hosted on another VPN-connected device. Configure the actual reachable VPN URL and viewer origin, not the localhost address of the production computer.

Verify that each invited viewer can reach **both** the page and the media endpoint through the VPN. A static page may load while the HLS media is unreachable. Do not open the dashboard or stream ports to the entire internet just to let an invited audience watch. VPN access and firewall rules can restrict this audience; simply not sharing a URL is not authentication. A viewer with public bucket delivery is still publicly accessible if the bucket permits public reads.

## Host at a remote location

A remote Linux VPS or dedicated server can run Relay, serve the exported player and deliver HLS directly. Studio sends the stream over its home internet connection; a remote server can serve the audience without consuming home upload for every viewer. A public domain is optional for private VPN access, but for a public broadcast use a hostname and properly configured HTTPS.

1. Choose a server based on sustained CPU, RAM, disk and network transfer; see [capacity planning](performance.md). Start with one stream and realistic quality.
2. Install Relay, keep administration on loopback behind a [reverse proxy](reverse-proxy.md), and restrict publisher and administrator access. Set its external URL to the actual HTTPS origin or reachable trusted network URL.
3. Configure Desktop's destination using the receiver address and private key. Native RTMP and browser-based mobile publishing use different transport paths; an HTTPS reverse proxy alone is not an RTMP listener.
4. Export the viewer to that server or to a separate web host. Decide whether the player and media are private or available to the wider public. If public, expose only intended live media and keep private administration and archives restricted.
5. Rehearse from a real audience network. Check captions, buffering, mobile handover, and sustained upload/transfer.

If hosting publicly from home instead, your router, ISP, carrier-grade NAT, firewall and household upload capacity may limit reachability. A remote server or authorized VPN can avoid requiring unsolicited connections to your home computer. A VPS is not required for LAN or VPN use.

## Export a viewer

1. In **Public viewer** on Relay, set the title, welcome message, theme, accent, Public relay URL (or the configured public bucket URL), and actual viewer origin (for example `https://watch.example.com`).
2. Save and select **Download viewer ZIP**.
3. Extract the entire ZIP to the static hosting directory on your chosen machine. Keep `viewer-config.json`, scripts, styles and bundled player files together. A regular static web server is enough; it does not need PHP, a database or another Relay installation.
4. Open the player from an intended audience device. Test actual playback and CC, rather than assuming a loaded page means media is flowing.

Examples of origins for a single deployment:

| Setting | Example (replace with your actual address) |
| --- | --- |
| Relay on a trusted LAN | `http://192.168.1.25:8788` |
| Static viewer on that LAN | `http://192.168.1.25:8080` |
| Relay over trusted HTTPS | `https://relay.example.com` |
| Separate static HTTPS viewer | `https://watch.example.com` |

If the player is on a different origin from the media (a different scheme, hostname or port), set the viewer origin in Relay and configure the relevant cross-origin read permissions (CORS). An HTTPS player needs HTTPS media. Localhost, or an address on your private LAN, is not publicly reachable just because a website links to it. For private setups, keep the viewer and media reachable only by the intended network and use trusted certificates where appropriate.

Do not put administrative passwords, stream keys or recording keys into static viewer files. Optional viewer visit/play totals are disabled by default. They count requests, not concurrent viewers or data transfer; if anonymous public playback is separate from private administration, leave them disabled unless you deliberately configure a reachable statistics route.

## Set up your own storage delivery

In **S3 delivery**, select S3-compatible storage and enter:

| Field | What it means |
| --- | --- |
| API endpoint | Your storage provider's specific HTTPS upload endpoint. |
| Signing region | The provider's matching signing region. |
| Bucket and prefix | The existing bucket and dedicated folder for this Relay. |
| Access / secret key | Limited credentials to manage that prefix; keep private. |
| Addressing style | Select what the provider requires. |
| Public bucket URL | HTTPS public bucket or CDN root, not the private API URL or a dashboard URL. |

Use **Test saved S3 connection**. A successful test confirms an upload/delete, not public playback. Allow public reads only for the intended broadcast objects; configure CORS GET/HEAD for your viewer's actual origin. Bypass stale caching of live playlists and live.json. Use separate prefixes for each Relay. The replace CORS action replaces all rules: merge manually for shared buckets.

If playback fails, distinguish upload access from public read access, CORS, HTTPS and stale cache. Keep archives separate and allow retention windows long enough for viewers. Local/remote cleanup targets this Relay's media within its configured limits; it is not an archive workflow.

**Tip:** Start with your own LAN player. You can move the viewer or media delivery later while keeping your original content and production workflow under your control. Before opening to a larger audience, estimate bandwidth and storage charges with the [capacity planner](performance.md).

[Web server and reverse proxy examples](reverse-proxy.md) · [HTTPS and certificate renewals](tls-certificates.md) · [Public viewer instructions](https://github.com/snick512/UbunCast/blob/main/ubuncast-relay/README.md#separate-public-viewer) · [S3 delivery documentation](https://github.com/snick512/UbunCast/blob/main/ubuncast-relay/README.md#set-up-s3-compatible-delivery)
