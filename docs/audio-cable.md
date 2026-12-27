# Use UbunCast as a microphone

Available in **UbunCast Desktop 0.0.2-alpha**. See the [release notes](../CHANGELOG.md#desktop-002-alpha--2026-12-27).

The optional **Audio cable** publishes the studio's **Main** audio mix as an input device named **UbunCast**. Bring the same voice processing and balanced sound you prepare for broadcasts into everyday conversations with peers, friends and family. Use UbunCast as an input in other applications where possible — voice and video calls, meetings, browser calls, recorders, and other applications that accept a system microphone.

## Enable and connect

1. On Linux, make sure PipeWire with its PulseAudio service, or PulseAudio itself, is running. Install the client utilities if needed:

   ```bash
   sudo apt install pulseaudio-utils
   ```

2. Open **Studio settings → Audio cable**, enable **UbunCast microphone**, and Apply. You can also use **UbunCast microphone** beside the program meters.
3. Wait for **UbunCast · Main mix**. In the receiving application, select **UbunCast** as the microphone / input device. Use the receiving application's own audio, voice or microphone settings to locate its input selector. Reopen that selector or the application if it has cached the device list.
4. Add a real microphone, Playlist player, Audio Pad or another audio source to UbunCast. Use **Mixing… → Main** to select the inputs sent to the cable. Adjust their faders and mute buttons normally.

For music, the receiving application's noise suppression, automatic gain and echo processing can change the mix. Adjust those controls there as needed. The other application may also downmix the stereo input or compress it for a voice call.

## What it carries

The cable receives the same **48 kHz stereo float PCM Main mix** used by program outputs and recording track 1, after source processing, Main routing, source gain / mute, master gain and the safety ceiling. Playlist playback and pad soundtracks join it when routed to Main. If you use a separate Icecast Radio mix, route the desired sources to Main as well. A source assigned only to Radio or recording tracks 2–6 is excluded.

Headphone monitoring and **Play on system output** control what you hear locally; they do not enable the cable or determine its contents. The cable works with streams, recording and replay stopped. It adds no encoder, opens no physical capture device and uses a bounded queue on its own worker so a slow or disconnected audio server cannot block the Main mixer.

The enable preference is saved in the existing private JSON settings and restored at the next launch. Disabling the cable or closing the studio stops its playback process and removes the two virtual devices created by that instance. The cable does not issue commands to change system defaults, move existing application streams or edit audio service configuration files. Cleanup checks the saved module ID, module type, exact device name and exact ownership property before unloading. The studio must remain open while other applications use the cable.

Audio-server control replies have a combined 1 MiB stdout / stderr budget and a three-second child-I/O deadline. A noisy or stalled command fails the cable without blocking Main. These limits do not sandbox the audio server or bound all of its memory. The ownership tag is resource attribution within a trusted audio session, not authentication against another process sharing that session. See the [security audit](../AUDIT.md) for scope and remaining checks.

## Status and troubleshooting

- **Preparing:** the worker is creating the virtual output and microphone.
- **UbunCast · Main mix:** select **UbunCast** in the receiving application's input list.
- **Needs attention:** check the displayed error. Install missing utilities or restore the audio service, then choose **Reconnect audio cable**, or Apply the enabled preference again. Recording and streaming can continue during cable reconnection.
- **Delayed audio blocks dropped:** the cable's short queue filled. It discards the oldest queued sound rather than building up delay. Check audio server load; other outputs remain independent.
- **Device already exists:** another UbunCast instance may own the cable. Disable that instance first. If a previous process crashed and left devices behind, inspect `pactl list short modules`; unload only its `module-remap-source source_name=ubuncast` module and then its `module-null-sink sink_name=ubuncast_main` module using their numeric IDs and `pactl unload-module ID`. A normal disable or exit performs this cleanup automatically. Do not unload unrelated audio modules.
- **No sound:** confirm the studio Main meters are moving, the source is unmuted and assigned to Main, and the receiving application selected UbunCast rather than a physical microphone. Receiver-side input volume and mute still apply.

Keep the call application's playback out of the Main mix to avoid sending callers their own audio back. If you capture desktop sound, select a separate playback device for the call or exclude that capture from Main. Do not add **UbunCast** or its monitor as an input source to its own Main mix.

This first implementation supports Linux with PipeWire / PulseAudio. It does not install Windows or macOS virtual audio drivers and does not publish a virtual camera.

The implementation uses the documented [PipeWire null sink](https://docs.pipewire.org/page_pulse_module_null_sink.html) and [remapped source](https://docs.pipewire.org/page_pulse_module_remap_source.html), also provided by [PulseAudio](https://www.freedesktop.org/wiki/Software/PulseAudio/Documentation/User/Modules/).
