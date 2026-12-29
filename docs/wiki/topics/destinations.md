# Broadcast to RTMP and Icecast

A destination is a service that receives your show. You can use your own server, a compatible public platform, or both. UbunCast does not create accounts or automatically configure external services.

## Which destination should I choose?

| Want to deliver… | Use… |
| --- | --- |
| Live audio with a picture on a compatible video platform | RTMP (Main / Program mix) |
| Audio-only live program on an RTMP-compatible service | RTMP with Send audio only enabled |
| Independent internet radio | Icecast (Radio mix) |
| Live video or audio on your own LAN, VPN or public website | RTMP into UbunCast Relay, then an HLS viewer |

UbunCast supports two individually configurable RTMP and two Icecast destinations. Configure only the ones you need. Each starts and stops independently, and each has an encoder, so adding destinations increases CPU and upload bandwidth.

If you choose Relay, it can be hosted locally or remotely; the exported viewer and delivery origin do not have to share the same machine. See [host your own live player](own-website.md).

For the reasoning behind the starting bitrate, codec, keyframe and stream buffer values, see [output quality settings](quality-settings.md#desktop-output-encoding).

## Configure your first destination

![Broadcast destinations settings with two independent Icecast servers and start/configure controls.](../screenshots/destinations.png)

1. Open **Broadcast destinations → Configure…**, or the corresponding Studio settings page.
2. For RTMP, enter the service's server URL and separate private stream key. For Icecast, enter server host, port, mount, source credentials, codec and bitrate from your server administrator.
3. Give the profile a recognizable name and test its intended settings. Use **Send audio only** for an audio-only RTMP profile. Enable TLS where the receiving service supports secure transport.
4. Select the server to include it in group Start, or use that server's own **Start** button.
5. Wait for actual output progress, then check the receiving player from a different device. Stop the destination after your test.

RTMP uses Main; Icecast uses Radio. Ensure your intended sources are routed there. Changing a selected checkbox does not start or stop an already-running connection. The group Stop stops all connections of that type.

## What if a connection fails?

Check the error under the affected destination. Confirm the server address, credentials, network, receiver listening port, and firewall. Do not share your stream key in a screenshot or support message.

The per-profile connection timeout defaults to 15 seconds. The stream buffer defaults to 3 seconds and can help with brief stalls; repeated buffering is a sign to reduce bitrate, resolution, frame rate, or output count. Persistent overload stops the affected destination instead of accumulating an unlimited queue. Other healthy outputs and recordings remain independent. Classic RTMP ingest into Relay is unencrypted; use a private/VPN path or appropriately configured TLS TCP proxy when crossing untrusted networks.

**Tip:** Always make a short local recording too, if you want a copy you control. A live service outage need not cost you your show.

[Multiple destinations reference](https://github.com/snick512/UbunCast/blob/main/docs/desktop-guide.md#multiple-broadcast-destinations) · [Install and connect Relay](relay.md)
