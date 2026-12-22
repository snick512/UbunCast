# UbunCast versioning

The current desktop release is **0.0.1.11-alpha**, packaged as **0.0.1.11a0**.
It adds an automatically updating Playlist now-playing source with one-click
screen placement, font / background controls and a live layout preview.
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

`ubuncast/__init__.py` contains the single application version. The desktop
title, Qt application metadata, `./run.sh --version`, `--diagnose` and
setuptools all use it. `config.json`'s integer `version` is the configuration
schema version and is independent of the release number.

Python packaging normalizes `0.0.1.11-alpha` to `0.0.1.11a0` (PEP 440).
The interface and changelog retain the requested display spelling. This
project uses a four-component alpha release sequence, not strict SemVer.
The next update in this sequence would be `0.0.1.12-alpha`.

For a release, change `__version__`, add the corresponding dated changelog
entry, update this release table and the README release line / setup notes,
and run the automated suite plus
`--version`, `--diagnose` and `--benchmark-audio`. Build a wheel and verify
that its normalized version matches the application version and that it
includes the voice model, its notice, the starter audio / catalog / notice,
and the MIT license. Record the completed checks with the release notes.
Release tags should use the display version prefixed with `v`, on the
reviewed release commit.
