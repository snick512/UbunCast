# Add radio ducking and harden console/media security

Add configurable radio ducking so a microphone or selected channel can lower
pads, playlists or another input across all routes or one output/recording
channel. Include dB reduction, threshold, stereo-linked attack/hold/recovery,
saved rules and live controls beside the meters and in Studio settings.

The security follow-up closes retired-console and queued-command revocation
gaps, rejects encoded XML DTDs and excessive responses, bounds native probe and
diagnostic capture, and makes audit failures visible. Both installers now
bootstrap a verified, hash-pinned pip before installing other packages. The
GitHub sync helper preserves branch tips and local edits in named backups.
Wheel discovery now excludes sibling projects, tests and stale build files
while retaining explicitly declared runtime assets.

Validation: **476 distinct tests passed** (315 desktop, 161 Relay) across the
combined gate, 31 recovered JavaScript-runtime skips and final focused rechecks.
Bandit 1.9.4 covered all **93** expected Python source files with no scan errors
or selected medium-or-higher/high-confidence findings. Fresh advisories covered
all **56** installed third-party distributions with no findings after the pip
upgrade. Both wheel builds passed adversarial package-scope and source-byte
checks; syntax, repository policy and bundled-asset checks passed. The audit
records the primary-run skips, one later diagnostic test, repeated checks and
the unchanged assertion/deadline in the playlist GUI synchronization fix.

Review [AUDIT.md](https://github.com/snick512/UbunCast/blob/feature/ducking/AUDIT.md),
[SECURITY.md](https://github.com/snick512/UbunCast/blob/feature/ducking/SECURITY.md)
and [dated evidence](https://github.com/snick512/UbunCast/blob/feature/ducking/docs/security-audit-2027-01-02.json).

Ducking stays disabled in existing profiles until enabled. There are no new
application runtime dependencies, public endpoints or package version changes.
Physical audio/phone, production TLS/proxy, model/GPU and real optional MySQL
checks remain deployment tasks. Python advisories do not certify native or
bundled JavaScript dependencies. Two XML-constructor Bandit annotations are
locally justified and regression-tested; no global rule or advisory ID is
ignored. No production settings or services were changed.

This PR is for review and is not merged automatically.
