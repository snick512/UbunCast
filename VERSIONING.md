# UbunCast versioning

The current desktop release is **0.0.2-alpha**, packaged as **0.0.2a0**.
This milestone adds the **UbunCast** virtual microphone carrying the finished
Main mix into compatible voice, video and recording applications, and completes the mobile
recording workflow with independent desktop / phone capture, phone recording
requests and optional live captions. It also includes shared local / server
Whisper settings, model selection and audio-cable security hardening.
See the [README](README.md) for setup and the [changelog](CHANGELOG.md) for
the release details and validation results.

| Release | Meaning |
| --- | --- |
| `0.0.1-alpha` | Initial studio baseline |
| `0.0.1.1-alpha` | Radio Ready Production / voice isolation update |
| `0.0.1.2-alpha` | Ten-slot sample pad source and dedicated pad shortcuts |
| `0.0.1.3-alpha` | Audio Pad / Video Pad, play-pause-resume and individual stops |
| `0.0.1.4-alpha` | Six stereo recording mixes and Mixing selections |
| `0.0.1.5-alpha` | Original starter jingles and independent pad system playback |
| `0.0.1.6-alpha` | Pad seek bar, preview playback controls and clip timing |
| `0.0.1.7-alpha` | Icecast Metadata tab and looping Audio / Video Pad slots |
| `0.0.1.8-alpha` | Playlist workspace, Real Shuffle and secondary rotation breaks |
| `0.0.1.9-alpha` | Playlist import workflow, progress / errors and refresh recovery |
| `0.0.1.10-alpha` | Local Whisper caption sources, placement / styling and subtitle export |
| `0.0.1.11-alpha` | Automatic Playlist now-playing source and one-click placement |
| `0.0.2-alpha` | Audio cable / UbunCast microphone, completed mobile recording and shared Whisper setup |

`ubuncast/__init__.py` contains the single application version. The desktop
title, Qt application metadata, `./run.sh --version`, `--diagnose` and
setuptools all use it. `config.json`'s integer `version` is the configuration
schema version and is independent of the release number.

Python packaging normalizes `0.0.2-alpha` to `0.0.2a0` (PEP 440).
The interface and changelog retain the display spelling. This project uses
alpha milestones with optional fourth-component updates, not strict SemVer.
`0.0.2-alpha` is the next feature milestone after the `0.0.1.x-alpha` series;
it is a substantial feature release while the application remains alpha.
Small follow-up releases can use `0.0.2.1-alpha`, `0.0.2.2-alpha`, and so on;
the next feature milestone would be `0.0.3-alpha`.

UbunCast Relay has its own version, currently **0.5.1**, in
`ubuncast-relay/pyproject.toml` and `ubuncast-relay/relay/__init__.py`.
The desktop milestone does not change that independent version. For mobile
recording and Whisper server support, update Desktop and Relay from the same
repository revision; the older Relay 0.5.1 release predates these additions.
Historical benchmark and audit versions describe the revisions actually
tested and must not be relabelled as new release evidence.

For a release, change `__version__`, add the corresponding dated changelog
entry, update this release table and the README release line / setup notes,
the desktop guide and the GitHub Pages project / homepage feature summaries,
and run the automated suite plus
`--version`, `--diagnose` and `--benchmark-audio`. Build a wheel and verify
that its normalized version matches the application version and that it
includes the voice model, its notice, the starter audio / catalog / notice,
and the MIT license. Record the completed checks with the release notes.
Release tags should use the display version prefixed with `v`, on the
reviewed release commit.
