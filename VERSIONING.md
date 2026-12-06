# UbunCast versioning

| Release | Meaning |
| --- | --- |
| `0.0.1-alpha` | Initial studio baseline |
| `0.0.1.1-alpha` | Radio Ready Production / voice isolation update |
| `0.0.1.2-alpha` | Ten-slot sample pad source and dedicated pad shortcuts |
| `0.0.1.3-alpha` | Audio Pad / Video Pad, play-pause-resume and individual stops |
| `0.0.1.4-alpha` | Six stereo recording mixes and Mixing selections |

`ubuncast/__init__.py` contains the single application version. The desktop
title, Qt application metadata, `./run.sh --version`, `--diagnose` and
setuptools all use it. `config.json`'s integer `version` is the configuration
schema version and is independent of the release number.

Python packaging normalizes `0.0.1.4-alpha` to `0.0.1.4a0` (PEP 440).
The interface and changelog retain the requested display spelling. This
project uses a four-component alpha release sequence, not strict SemVer.
The next update in this sequence would be `0.0.1.5-alpha`.

For a release, change `__version__`, add the corresponding dated changelog
entry, update the README release line, and run the automated suite plus
`--version`, `--diagnose` and `--benchmark-audio`. Build a wheel and verify
that the voice model, its notice, and the MIT license are included. Release
tags should use the display version prefixed with `v`, on the reviewed
release commit.
