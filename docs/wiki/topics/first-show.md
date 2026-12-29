# Make your first show

You can make a short recording with just a Linux computer and microphone. There is no need to be on air yet. Practice privately, listen back, and go live when you feel ready.

## Install UbunCast

Desktop runs on Linux with Python 3.11 or newer, FFmpeg / ffprobe, and Qt 6. The installer sets up the Python environment. From a terminal on Ubuntu or Debian:

~~~bash
sudo apt install git python3 python3-venv ffmpeg libegl1 libopengl0 libxcb-cursor0 libxkbcommon-x11-0
git clone https://github.com/snick512/UbunCast.git
cd UbunCast
./install.sh --desktop
./run.sh
~~~

The desktop option adds a launcher to your current user's application menu. SQLite is included by default. You do not need a separate database server, paid account, or Relay to record locally. If you also want [local live captions](captions.md), run the installer with the additional --captions option.

## Try an isolated demo

~~~bash
./run.sh --data-dir /tmp/ubuncast-demo --demo
~~~

This opens a separate profile and adds simple synthetic test sources to an empty scene. Streams, recordings, replay and headphone playback start stopped. Your regular profile is not used.

## Record a one-minute introduction

1. Open Studio. Select **Add source → USB / system microphone** and choose the microphone you intend to use.
2. Speak normally. Look at the meter or read its numeric level. If it reaches the top or sounds distorted, lower the physical input gain first.
3. Open the source settings and try the default **Radio Ready Production** preset. [Learn why the voice preset starts this way](voice.md) and [how to choose audio/video quality](quality-settings.md).
4. Ensure the source is assigned to Main and not muted. Select the recording folder in **Studio settings → Recording & replay**. For speech only, enable audio-only recording.
5. Select **Start recording** on the Local recording card. Introduce yourself, pause briefly, and speak as you would on your show.
6. Stop recording, wait for the file to finish, then open it from **Recordings**. Listen for intelligibility, room noise, volume, and any unwanted sound.

**Tip:** Keep the original. If you like the take, create a separate publishing copy rather than altering the file. A quiet room and sensible microphone position usually help more than extreme processing.

## Ready to share?

See [Your studio at a glance](studio.md), [plan different types of shows](show-plans.md), and [broadcast destinations](destinations.md). You can always keep recording without broadcasting.

[Full installation and launch reference](https://github.com/snick512/UbunCast/blob/main/docs/desktop-guide.md#install-and-launch)
