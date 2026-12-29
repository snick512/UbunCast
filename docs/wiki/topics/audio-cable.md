# Use UbunCast as an input in other applications

You may want the same sound for a live radio show, a recording, a meeting or a conversation with friends and family. The optional **UbunCast microphone** makes the finished Main mix available as a virtual microphone to compatible applications.

You do not need to be live, and you do not need to record. Keep UbunCast open while using it.

## Set up the Linux audio cable

1. Check that PipeWire with PulseAudio service, or PulseAudio itself, is running. Install the utilities if needed:
   
   ~~~bash
   sudo apt install pulseaudio-utils
   ~~~
2. Open **Studio settings → Audio cable** and enable **UbunCast microphone**, then Apply. A switch and status also appear beside the program meters.
3. Wait for **UbunCast · Main mix**. Open the other application's microphone/input settings and choose **UbunCast** rather than your physical microphone. Reopen the app's device list if needed.
4. Route your microphone and any wanted sounds to Main. Set levels and mutes normally. Try the receiving application's microphone test.

## What sound is included?

The virtual microphone carries the processed Main mix after routing, faders, mute and master gain. Sources sent only to Radio or extra recording tracks are excluded unless also assigned to Main. Your headphones and local pad playback do not control what goes to the cable.

The receiving application might use noise suppression, automatic gain, echo cancellation, stereo downmixing or compression that changes your sound. Compare with a test and adjust those settings only where appropriate. This is not a virtual camera or a Windows/macOS audio driver.

## Avoid audio feedback

Keep the other application's speaker output out of your Main mix, otherwise callers could hear themselves repeated. Do not add UbunCast's own microphone or monitor back to its Main mix. Headphones can help keep sound out of your physical microphone.

If the cable is not detected, confirm its status, the Linux audio service and client utilities. If it reports **Needs attention**, follow the error, select **Reconnect audio cable**, or disable/enable it from Settings. Closing UbunCast normally removes its virtual devices.

**Tip:** Check the Main meter first if people cannot hear you; then check Main routing, the other application's selected input and its mute level. Keep a direct physical microphone available as a fallback.

[Audio cable setup and troubleshooting](https://github.com/snick512/UbunCast/blob/main/docs/audio-cable.md)

See [Radio Ready Production](voice.md) for the reasoning behind the default processing and how to adjust your voice for conversations as well as broadcasts.
