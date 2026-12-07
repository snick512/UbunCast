# UbunCast Starter Sounds

Copyright (c) 2026 Tyeme Clifford. Distributed under the project's MIT license
(included in `LICENSE.txt` and the package license metadata). You may use,
edit and redistribute these cues, including in commercial broadcasts, under
that license.

| File | Original composition | Duration |
| --- | --- | --- |
| `neon-boot.flac` | Neon Boot — intro | 60 seconds |
| `packet-shift.flac` | Packet Shift — segue | 8 seconds |
| `orbit-offline.flac` | Orbit Offline — outro | 16 seconds |
| `quantum-quiz.flac` | Quantum Quiz — thinking / quiz | 30 seconds |

These are original synthesized compositions. They contain no downloaded
recordings or third-party samples. Quantum Quiz is an original game-show
thinking cue with its own melody.

The files are stereo 48 kHz, 16-bit lossless FLAC. The offline renderer uses
two-pass loudness matching at −18 LUFS with a −3 dBTP ceiling and fades at
the edges. Streaming / local playback still uses the bank's ordinary gain,
mute and routing controls. Playback is one-shot; nothing starts on assignment.

To reproduce them, run `python3 tools/generate_starter_sounds.py` from a
repository checkout with NumPy and FFmpeg installed. The generator includes
the note sequences, synth voices, percussion, arrangement and seeded noise.
No generation or download occurs when UbunCast runs.
