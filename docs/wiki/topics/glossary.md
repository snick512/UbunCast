# Technical glossary in plain English

Terms are linked to the tutorials that explain how to use them. You do not have to memorize this vocabulary.

| Term | What it means |
| --- | --- |
| [Source](studio.md) | Something you add to a scene, such as a microphone, picture or sound. |
| [Scene](studio.md) | A saved arrangement of sources for a particular part of your show. |
| [Fader](mixing.md) | A slider that changes a sound's volume in the mix. |
| [Main / Program](mixing.md) | The main finished audio mix used by RTMP, recording track 1 and the audio cable. |
| [Radio / Monitor](mixing.md) | Separate Icecast and headphone routing; they can differ from Main. |
| [dBFS / peak / RMS](mixing.md) | Digital sound level; peak is the strongest signal and RMS indicates average strength. |
| [Clipping](voice.md) | Distortion when the recording signal exceeds its allowed maximum. |
| [RNNoise / voice isolation](voice.md) | Local noise reduction designed to help speech stand out. |
| [DSP / EQ](voice.md) | Digital signal processing and shaping the frequency balance of sound. |
| [Presence / Body](voice.md) | Tone adjustments affecting perceived speech clarity and warmth. |
| [Compression / limiting](voice.md) | Reduce uneven volume and control peaks; neither repairs an already clipped input. |
| [Threshold / ratio / knee](voice.md#why-use-two-compressors) | The level where compression acts, how strongly levels above that threshold are controlled, and how gradually compression starts. |
| [Attack / release / makeup gain](voice.md#compressor-1-the-primary-speech-leveler) | How quickly the compressor responds, how quickly it recovers, and level compensation after compression. |
| [High-pass / low-pass](voice.md#factory-starting-settings-input-and-filters) | Reduce low or high frequencies to remove unwanted rumble or hiss. |
| [CRF / encoder preset](quality-settings.md#desktop-output-encoding) | Recording/replay video quality target and the encoder's CPU versus compression-efficiency setting. |
| [720p / 1080p / FPS](quality-settings.md#video-canvas-and-source-capture) | Picture height and how many frames per second form the video. |
| [Pad / Loop](pads.md) | A cue button for sound or video; loop repeats it. |
| [Real Shuffle](playlists.md) | Plays available tracks through a full cycle before repeating, with saved history. |
| [Rotation break](playlists.md) | Switches briefly to a secondary playlist for announcements or other tracks. |
| [Metadata / now playing](visuals.md) | Artist/title details or automatically displayed music information. |
| [Whisper](captions.md) | Speech recognition used to generate text from audio. |
| [SRT / WebVTT](captions.md) | Text subtitle formats that include timing. |
| [Burned-in captions](captions.md) | Captions permanently drawn into the video picture. |
| [Audio cable / virtual microphone](audio-cable.md) | A software input device carrying the processed Main mix. |
| [RTMP](destinations.md) | A protocol often used to send a live program to a streaming server. |
| [Icecast](destinations.md) | An independent audio streaming server for radio audiences. |
| [Relay](relay.md) | A server that receives a live feed and converts it for browser playback. |
| [HLS](relay.md) | Web playback using media segments and a live playlist. |
| [LAN / VPN](own-website.md) | A local area network, or an authorized private network link between devices. A viewer and media server must be reachable by their intended audience. |
| [VPS / dedicated server](own-website.md) | A rented virtual machine or an entire physical server at a remote location. |
| [Origin](own-website.md) | The combination of protocol, hostname and port from which a browser loads a resource. |
| [HTTPS / TLS](tls-certificates.md) | Encrypted web communication using trusted certificates to verify server identity. |
| [ACME / Let's Encrypt / Certbot](tls-certificates.md) | A certificate automation protocol, a public certificate authority, and one client for obtaining and renewing certificates. |
| [S3 / CDN / CORS](own-website.md) | Compatible object storage, content delivery network, and browser permissions for reading across origins. |
| [Reverse proxy / WebSocket](reverse-proxy.md) | A server forwarding web traffic, and a persistent connection used by the mobile broadcaster. |
| [Multitrack / replay](recording.md) | Preserve independently mixed audio streams; save recent completed media from a rolling cache. |
| [LUFS / true peak](recording.md) | Loudness and maximum predicted signal peak measurements for a finished copy. |
| [Keyframe](relay-recording.md) | A complete video frame where recording/splitting can safely begin. |
| [Bitrate / FPS / latency](performance.md) | Data sent per second, video frames per second, and the delay before playback. |
| [SQLite / JSON](ownership.md) | The default local searchable database and structured settings file. |
