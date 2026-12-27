# Security audit — feature/audio-cable

Review date: **December 27, 2026 (America/New_York)**.
Reviewed base: [`9279a4b0da3b2c2db82be03af244394886c7fee0`](https://github.com/snick512/UbunCast/commit/9279a4b0da3b2c2db82be03af244394886c7fee0).
The fixes and reports are local working-tree changes on `feature/audio-cable`;
the reviewed commit alone does not contain them. Source fingerprints are recorded
in [the machine-readable evidence](docs/security-audit.json).

## Result

Two low-severity local control / resource-ownership findings were reproduced or
confirmed by code review and fixed. The scoped review did not demonstrate a new
remote authentication bypass, shell injection or privilege escalation. This is
not a complete dependency or native-code clearance: **the full release gate is
not passed** because external scanners and real socket integration checks could
not be completed in this environment.

## Scope and method

- Review the audio cable's Main-mix handoff, device creation, process I/O,
  cancellation, ownership checks, cleanup and dashboard status.
- Exercise the actual console handler with authenticated, unauthenticated,
  forged-CSRF, cross-origin and revoked-session audio-cable commands.
- Run the repository's existing policy / credential-pattern / asset-integrity
  check and all desktop and Relay test modules in isolated unittest processes.
- Rerun skipped JavaScript assertions with the installed system JavaScriptCore
  and bundled Node runtimes, without changing the application's dependencies.
- Use temporary profiles, fixture HTTP / audio servers and native child pipes.
  Do not probe production, read saved credentials, open a physical microphone,
  publish a stream or change any deployment / bucket settings.

## Findings and fixes

| ID | Severity | Finding | Resolution |
| --- | --- | --- | --- |
| AC-2026-01 | Low | Cleanup searched for an owner substring in raw module arguments. A foreign owner with a matching prefix, or owner text embedded in another property, could pass that check when an otherwise matching module ID / name was reported. | Fixed: parse quoted arguments and their property group; require exactly one matching device-name argument and one exact ownership property. Reject duplicate / malformed names or owners, the wrong property kind and non-ASCII load identifiers. |
| AC-2026-02 | Low | `subprocess.run(capture_output=True)` collected the entire control reply before checking it. A timeout alone did not bound response memory. | Fixed: retain at most 1 MiB of combined stdout / stderr, enforce a three-second child-I/O budget, close stdin, replace malformed UTF-8, and kill / reap the child and close its pipes on overflow or timeout. |

AC-2026-01 was reproduced before the fix with controlled module-list replies;
no real foreign audio device was unloaded. Its impact is incorrect cleanup in a
trusted audio session, not a cross-user or remote authorization exploit.
AC-2026-02 is defensive hardening against a noisy / malformed native control
response. The command executable and configured audio server remain trusted;
the byte budget is not an OS limit on the child or server's total memory.
Process creation is outside the child-I/O deadline.

Changes are in [audio_cable.py](ubuncast/media/audio_cable.py), with dedicated
[security regressions](tests/test_audio_cable_security.py) and the existing
[functional regressions](tests/test_audio_cable.py). There are no new runtime
dependencies, public routes or listening services.

## Verification

| Check | Observed result |
| --- | --- |
| Focused audio cable / security coverage | 34 passed: the original 18 cases plus 16 new adversarial cases. |
| Desktop primary run | 258 discovered: 256 passed, one JavaScriptCore skip and one socket-permission error. |
| Relay primary run | 157 discovered: 125 passed and 32 optional-runtime / socket skips. |
| Supplemental desktop JavaScript | Both console checks passed with system Python / JavaScriptCore; this recovers the desktop runtime skip. |
| Supplemental Relay JavaScriptCore | All 22 previously skipped JavaScriptCore cases passed. |
| Supplemental Relay Node | All eight previously skipped Node cases passed with bundled Node v24.22.3. |
| Distinct coverage after supplements | 412 passed out of 415: desktop 257 / 258, Relay 155 / 157. One desktop check remains blocked and two Relay checks remain skipped. |
| Repository policy / asset integrity | Passed; see [policy evidence](docs/security-policy-audit.json). |
| Python compilation, shell syntax and CLI | Passed. FFmpeg TLS-option availability passed; no live certificate handshake was tested. |
| Bandit / fresh dependency advisories | Not run: the required tools are absent and independent pinned-tool installation attempts failed. See [external-gate evidence](docs/security-external-audit.json). |

Supplemental checks recover the same test IDs skipped in primary runs; their
counts are not added twice. Raw primary results and recovered IDs remain in
the JSON evidence. JavaScript execution uses shipped code with fixture DOMs /
media APIs; it is not a physical browser / phone test.

The blocked desktop case is
`tests.test_remote_recording.RelayIntegrationTests.test_mobile_only_capture_and_phone_stop`.
It fails while creating a local socket with `PermissionError: [Errno 1] Operation
not permitted`; an unchanged `9279a4b` snapshot reproduces the same error.
The remaining Relay skips are the real FFmpeg RTMP publisher / wrong-key test
and the real HTTP listener / login test. No assertions were weakened, thresholds
changed or tests disabled to obtain these results.

## Trust boundaries and remaining checks

The cable is off by default. When enabled, it publishes the post-fader,
post-mute, post-master / safety-ceiling **Main** mix to the selected audio session
as **UbunCast**. Record-only tracks and the separate Radio / monitor mixes do
not enter it unless their sources also belong to Main. Other applications in
that audio session can capture the published mix by selecting the device.
The console action retains the existing session, Host / Origin and CSRF guards.

The UUID property identifies resources for cleanup; it is not a secret or an
authentication mechanism. Another process with access to the same audio server
can inspect or change devices. Ownership checks use a server snapshot and do
not provide an atomic guarantee against a hostile or restarting server.
Normal shutdown / disable cleanup and errors are tested with controlled replies;
actual PipeWire / PulseAudio registration and Discord input selection still
require a local desktop session.

Dependency advisories, native FFmpeg / Qt / audio-library CVEs, model weights,
real TLS / reverse proxies, MySQL, physical microphones, GPU / speech accuracy,
real browser permissions and deployment configuration are not certified here.
The security review did not install or restore the previously rejected GitHub
security workflows. Earlier dated audits in [SECURITY.md](SECURITY.md) are
historical evidence rather than results for this revision.

## Reproduce and finish the release gate

From the repository root with the normal project environment:

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests.test_audio_cable tests.test_audio_cable_security -v
make security
.venv/bin/python -m pip install -r requirements-security.txt
make security-full
```

Run the complete gate on a host that permits the local TCP fixtures and has the
optional JavaScript runtimes. Verify the virtual microphone in a trusted desktop
audio session. Preserve the reported distinction between a passing policy /
functional check and an unavailable vulnerability / deployment check.

Implementation references: Python's [subprocess pipe buffering and timeouts](https://docs.python.org/3/library/subprocess.html),
[quoted-string parsing](https://docs.python.org/3/library/shlex.html), and
PipeWire's [remapped-source properties](https://docs.pipewire.org/page_pulse_module_remap_source.html).
