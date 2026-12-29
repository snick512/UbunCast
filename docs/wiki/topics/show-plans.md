# Choose a workflow for your kind of show

There is no one way to be a broadcaster. These are example workflows, not requirements. Begin with the features you actually need and build from there.

## A community radio show

Set up a microphone, introduce your show, add your station IDs to an Audio Pad and build a primary music playlist with a secondary announcement rotation. Route voice and music to Radio and use Icecast metadata. Keep a local audio recording to archive your show. Music permissions and broadcasting arrangements remain your responsibility.

- [Voice production](voice.md)
- [Pads and cues](pads.md)
- [Music and rotation](playlists.md)
- [Broadcast destinations](destinations.md)

## A podcast, interview or educational show

Create a private audio recording first. Use Main for the combined result and optional separate tracks for independently captured guests, voice, music and cues. Edit after recording. Add accurate transcript or caption text as needed and make a separate publishing copy. No stream is required.

- [Routing and six tracks](mixing.md)
- [Record and prepare an archive](recording.md)
- [Captions](captions.md)

## A community meeting or an independent live event

Use a microphone and simple visuals, captions and local recording. Connect RTMP to Relay and export a viewer to a local network, a private VPN or a public website on a VPS/dedicated server. A private group does not need a public hosting platform. Let radio listeners tune into the separately mixed Icecast stream if appropriate. Test accessibility, guest consent, audio and bandwidth first.

- [Create a picture](visuals.md)
- [Relay](relay.md)
- [Host your own player and media](own-website.md)
- [Accessibility](accessibility.md)

## A field report, music performance or mobile conversation

Prepare your Relay HTTPS mobile publishing, test phone quality and orientation, and use mobile priority to hand over from Studio. Pair Desktop mobile recording if you want separate copies. Keep a local plan for interruptions; a live feed cannot recover missed network media.

- [Mobile broadcasting](mobile.md)
- [Mobile recording](mobile-recording.md)
- [Relay archives](relay-recording.md)

## A conversation without broadcasting

Use the Studio audio cable as a virtual microphone wherever supported. Route your voice and any media you want your peers to hear to Main, keep the receiving application's playback out of Main and leave broadcasts stopped. This is useful for calling friends, family, recording practice, or a creative group session.

[Virtual microphone guide](audio-cable.md)

## Before you go live

[Understand the audio and video starting defaults](quality-settings.md) and adapt them to your chosen workflow before you start a test.

- Microphone and speakers/headphones are correct. All source levels and desired routes are checked.
- Music, videos, recordings and guests can be used as planned.
- Recording folder, archive plan and disk space are checked.
- Correct destinations and test playback verified; credentials stay private.
- Captions or alternative information checked when needed.
- A fallback plan exists for network/technical problems.

**Tip:** A simple show that people can hear and understand is more important than a complicated setup.
