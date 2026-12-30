# Broadcast to RTMP and Icecast

A destination is a service that receives your show. You can broadcast to YouTube, Twitch, another compatible RTMP service, your own server, or a combination of these. UbunCast does not create accounts or automatically configure external services.

## Which destination should I choose?

| Want to deliver… | Use… |
| --- | --- |
| Live video and audio on YouTube, Twitch or another compatible video platform | RTMP (Main / Program mix) |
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
3. Give the profile a recognizable name and test its intended settings. Use **Send audio only** for an audio-only RTMP profile. For RTMP, use the provider's `rtmps://` server URL when supported. For Icecast, enable **Use TLS** if the server supports it.
4. Select the server to include it in group Start, or use that server's own **Start** button.
5. Wait for actual output progress, then check the receiving player from a different device. Stop the destination after your test.

RTMP uses Main; Icecast uses Radio. Ensure your intended sources are routed there. Changing a selected checkbox does not start or stop an already-running connection. The group Stop stops all connections of that type.

## Connect to YouTube, Twitch or another RTMP service

RTMP is a way to send your live picture and sound to a streaming server. The **server URL** tells UbunCast where to send the show; the **stream key** authorizes it to publish to your destination. These are separate fields. You do not need to install another encoder or connect your platform account inside UbunCast.

### 1. Get your server URL and key

- **YouTube:** Sign in to [YouTube Studio](https://studio.youtube.com/). Choose Create → Go live, then Stream in the Live Control Room. Enable live streaming first if requested; account eligibility and activation requirements apply. Set a title and choose private or unlisted for a rehearsal. Copy the stream URL (prefer RTMPS if offered) and the stream key. See [YouTube's encoder guide](https://support.google.com/youtube/answer/2907883).
- **Twitch:** Open the [Creator Dashboard](https://dashboard.twitch.tv/), then Settings → Stream and copy your Primary Stream Key. Use a recommended [Twitch ingest endpoint](https://help.twitch.tv/s/twitch-ingest-recommendation), for example `rtmp://live.twitch.tv/app` if appropriate. Do not include the key in the URL. See [Twitch's stream key guide](https://help.twitch.tv/s/article/twitch-stream-key-faq) and [broadcast URL reference](https://dev.twitch.tv/docs/video-broadcast).
- **Other RTMP services or your own Relay:** Look for live streaming, external encoder, custom RTMP or streaming setup in the service's dashboard. Copy its provided ingest/server URL and private key. Confirm that the service accepts H.264 video and AAC audio at the resolution, frame rate and bitrate you choose. A web player URL is not an ingest URL.

**Tip:** A stream key is like a password. Never share it, paste it into a public URL, or show it in a screenshot, video or support message. Reset it in the provider dashboard if exposed.

### 2. Enter them in UbunCast

![Actual Studio settings RTMP Server 1 tab with Destination name, Server URL, masked Stream key, Send audio only unchecked, Connection timeout, Stream buffer and Apply. The values are fictitious.](../screenshots/rtmp-settings.png)

1. From Studio, open **Broadcast destinations → RTMP servers → Configure…** on the server you want to use. Or open **Studio settings → RTMP → Server 1** (or Server 2).
2. Enter a friendly **Destination name**, such as YouTube or Twitch.
3. Paste the service's server address into **Server URL**, including the full `rtmp://` or `rtmps://` prefix and application path. Paste only the private key in **Stream key**. Do not append the key, credentials or query parameters to the server URL.
4. Leave **Send audio only** unchecked for ordinary YouTube and Twitch video streams. Add a camera, screen capture or artwork and check the program preview. Use **Mixing… → Main** to select the audio the audience should hear.
5. In **Studio settings → Video & audio**, choose settings within the destination's published limits. A modest 720p/30 fps video setup can be a sensible starting point; use the service's current bitrate, codec and keyframe guidance. Apply your changes, then close settings.

The screenshots use real UbunCast controls with nonfunctional example values and a masked dummy key. Replace them with your own values; no account or live destination was connected for these captures.

### 3. Start, check and stop your broadcast

![Actual RTMP servers page showing separate YouTube and Twitch example profiles, Use checkboxes, Start and Configure controls.](../screenshots/rtmp-servers.png)

1. Return to **Broadcast destinations → RTMP servers**. Click the profile's own **Start**, or select its **Use** checkbox and start the selected RTMP destinations from Studio.
2. Check the platform's preview or status. In YouTube's Live Control Room, finish **Go live** when required; auto-start may publish immediately. Twitch may become public as soon as it receives your stream, so only Start when ready. Check the actual picture and audio from a different device using headphones.
3. To finish, stop the appropriate destination in UbunCast and end the broadcast on the platform if required. Confirm that it is no longer live. A separate local recording can continue if you choose.

You can configure YouTube in Server 1 and Twitch, your own Relay, or another compatible RTMP service in Server 2. Start one or both as your computer, upload bandwidth, and the platforms' current rules permit. Each encoder adds load. Icecast remains separate; see [quality settings](quality-settings.md#desktop-output-encoding).

## Bring your broadcast-ready sound into other applications

You can keep your UbunCast sound even when you are not on air. Enable **Studio settings → Audio cable → Enable UbunCast microphone**, Apply, and choose **UbunCast** as the microphone in any application that supports it. This carries the processed Main mix, not a platform stream; if your Icecast Radio mix is different, route the desired sources to Main too. Keep Studio open and avoid feeding call playback back into Main. See [Use UbunCast as a microphone](audio-cable.md).

## What if a connection fails?

Check the error under the affected destination. Confirm the server address, credentials, network, receiver listening port, and firewall. Do not share your stream key in a screenshot or support message.

The per-profile connection timeout defaults to 15 seconds. The stream buffer defaults to 3 seconds and can help with brief stalls; repeated buffering is a sign to reduce bitrate, resolution, frame rate, or output count. Persistent overload stops the affected destination instead of accumulating an unlimited queue. Other healthy outputs and recordings remain independent. Classic RTMP ingest into Relay is unencrypted; use a private/VPN path or appropriately configured TLS TCP proxy when crossing untrusted networks.

**Tip:** Always make a short local recording too, if you want a copy you control. A live service outage need not cost you your show.

[Multiple destinations reference](https://github.com/snick512/UbunCast/blob/main/docs/desktop-guide.md#multiple-broadcast-destinations) · [Install and connect Relay](relay.md)
