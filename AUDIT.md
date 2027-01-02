# Security audit — feature/ducking

Review date: **January 2, 2027 (America/New_York)**. Reviewed base:
[`5a9e77e541342b2efc0e3c3517aa762b348ca920`](https://github.com/snick512/UbunCast/commit/5a9e77e541342b2efc0e3c3517aa762b348ca920).
This review covers that revision plus the fixes described here. The base commit
alone does not contain the fixes. See the dated
[machine-readable evidence](docs/security-audit-2027-01-02.json) for final source
fingerprints, check results and coverage limits.

## Result and scope

The review reproduced and fixed console retirement and queued-command
revocation gaps, an incomplete-scan false pass in the audit gate, an XML
encoding bypass, and unbounded native probe/diagnostic capture. A fresh advisory
lookup also identified outdated pip tooling; installation now bootstraps a
hash-pinned replacement before installing application packages. Wheel inspection
also found overly broad package discovery; both distributions now use explicit
package and asset boundaries.

Scope includes desktop source validation, ducking/routing and persistence,
console authentication/CSRF and command dispatch, source/playlist/pad decoding,
recording/export and native process I/O; Relay HTTP, RTMP, mobile WebSockets,
proxy policy, desktop-recording authorization, media publication/serving, S3
responses and database queries; browser controls, installers, synchronization,
and the existing repository/security gate. Automated checks inspect the current
checkout, not the entire Git history or every native dependency.

Testing used temporary profiles, synthetic inputs, fixture HTTP/audio services
and disposable Git repositories. No production endpoint, saved credential,
physical microphone, bucket or publishing destination was used. Changes are
prepared on `feature/ducking` for review; this audit does not merge or deploy it.

## Findings and fixes

| ID | Assessment | Confirmed behavior and remediation |
| --- | --- | --- |
| DK-2027-01 | Medium — fixed | **Retired console sessions:** stopping/reconfiguring the listener closed its socket without invalidating the session store retained by in-flight handlers. Controlled tests retained an old token and issued another login after stop. Permanently close the old store under its lock before shutting down the listener; reject existing tokens and queued/new logins against it. |
| DK-2027-02 | Medium — fixed | **Queued authorization:** HTTP handlers authenticated before enqueueing, but the GUI executed pending commands without rechecking logout, expiry or listener retirement. Carry a live authorization callback to the command boundary and reject revoked commands before any control action; preserve valid following commands. Commands already executing cannot be recalled. |
| DK-2027-03 | Medium — fixed | **Incomplete SAST reported as success:** Bandit 1.8.6 returned exit 0 under Python 3.14 with errors for every application source file. Pin 1.9.4; require valid JSON, complete file coverage, no parser/plugin errors and no selected findings. Read a dedicated report rather than progress-contaminated stdout. Audit installed third-party requirements with strict, fresh advisory lookup; only the two first-party applications are excluded, and unknown editable packages or missing results fail closed. |
| DK-2027-04 | Low — fixed | **Encoded XML DTDs:** Icecast's raw-byte DTD check missed UTF-16 declarations; S3 error XML also used the unrestricted parser entry point. A small fixture demonstrated entity acceptance, not remote code execution. Both packages now use identical parser guards that reject every DTD callback, cap bytes/depth/elements and normalize unsupported encodings. Oversized S3 replies are rejected instead of silently truncated. |
| DK-2027-05 | Low — fixed | **Native response allocation:** FFprobe metadata and some desktop diagnostic lines were captured without a byte bound. Share the existing audio-control I/O protections with media probes in both packages: cap combined stdout/stderr at 1 MiB, close stdin, retain time limits, kill/reap on timeout/overflow and limit retained diagnostic lines to 4 KiB. Omit oversized lines entirely before redaction so a split credential cannot leak through a truncated fragment. These limits do not cap a decoder's own memory or process-creation time. |
| DK-2027-06 | Medium — fixed for installation/tooling | **Old pip bootstrap:** fresh advisory results contained records for pip 25.1.1. Desktop/Relay installation and the existing Gitea gate now bootstrap pip 26.3.1 using its PyPI-published wheel SHA-256 before other packages. The development requirements pin it too. The reviewed environment was upgraded with hash verification and re-audited. This concerns package installation, not a demonstrated live-stream exploit. |
| DK-2027-07 | Low — fixed | **Wheel scope:** the desktop's `ubuncast*` namespace discovery included the sibling Relay tree, tests and stale ignored Relay build sources. Restrict discovery to the exact application packages and their regular subpackages, and use explicitly declared package data in both distributions. Build disposable fixtures containing prefix siblings, namespace children and a sibling build tree; verify these are absent and every packaged runtime file matches current source. Each package's own build directory starts clean. No credential disclosure was demonstrated. |

Additional hardening keeps credentials out of implicit redirect/proxy paths for
the fixed HTTPS player-download URLs, restricts documentation probes to direct
loopback HTTP, and excludes `.aws`/`.ssh` state from repository scans/commits.
The WebSocket accept digest is unchanged; `usedforsecurity=False` explicitly
identifies its RFC-defined, non-authentication purpose.

Two narrowly scoped `B314` annotations remain at the mirrored XML parser
constructors. They are reviewed false positives for the custom DTD-rejecting
parser, with UTF-8/UTF-16, external-DTD and structural-budget regressions. No
Bandit rule is globally disabled, no advisory ID is ignored, and no functional
assertion or timeout was relaxed. One playlist test now waits for its actual GUI
row after worker completion, preserving its original assertion and deadline.

The synchronization helper is included with an isolated Git integration fixture
covering diverged tips, staged/unstaged/untracked backups, exact restoration,
ignored data, repeated runs, another worktree, a missing remote branch and an
ignored-file collision, including the first publication of the previously
untracked helper itself. It fetches, backs up and updates local branches only;
it does not push, erase backups, remove Git locks or change permissions.

## Verification

| Check | Observed result |
| --- | --- |
| Combined code/test/advisory gate | Passed. Desktop: 314 discovered, 313 passed and one optional JavaScriptCore skip. Relay: 161 discovered, 131 passed and 30 optional JavaScriptCore/Node skips. Actual local socket and FFmpeg integration checks passed in this environment. |
| JavaScript runtime supplements | All 31 skipped IDs passed with system Python / JavaScriptCore and Node v20.16.0. These are the same test IDs, counted once, using shipped scripts and fixture DOM/media APIs. |
| Final focused checks | 35 security, XML, installer, audit-tool and Git-sync tests passed after the last diagnostic/helper edits. A separate 60-test native/audio/network recheck passed, including real FFmpeg integration. Repeated tests are not added to distinct totals. |
| Current distinct regression coverage | **476 passed: 315 desktop and 161 Relay.** One additional diagnostic credential-fragment test was added after the combined run and passed in the focused rechecks. |
| Supported SAST | Bandit 1.9.4 analyzed all **93 expected application/tool Python files**, with no scan errors and no medium-or-higher, high-confidence findings. Two documented local XML annotations remain. This is the configured selection, not a claim of zero lower-severity/lower-confidence observations. |
| Fresh Python dependency advisories | **56 of 56 installed third-party distributions audited; no findings.** Only the installed first-party application is excluded from PyPI lookup. The audit environment includes the optional captions runtime; the real MySQL backend is not installed/tested. |
| Installers and Git sync | Both installer bootstrap/order/failure tests passed. The sync integration fixture passed with real disposable repositories, including its own first publication and recoverable staged/unstaged/untracked edits. |
| Distribution, syntax and policy | Both wheels rebuilt with adversarial package-discovery fixtures; required runtime modules/assets retained and packaged runtime bytes matched source. Python parsing, Bash syntax, CLI versions, whitespace, repository policy and bundled-asset integrity passed; exact counts and wheel hashes are in the dated evidence. |

The first broad run exposed a GUI retry-test timing race: the worker completed
before its queued row refresh. The test now waits for the original row assertion
under its existing deadline; ten focused repetitions and the final combined run
passed. Non-fatal resource warnings from HTTP/SQLite test-fixture cleanup were
observed; they are not hidden or treated as a production leak demonstration.

## Boundaries and remaining deployment checks

Ducking is opt-in local mixing, with at most 32 validated rules. Reduction,
threshold and timing values must be finite and within bounds. It creates no
listener, additional capture device or independent authorization surface.
Microphone sidechains use processed, unmuted input independently of channel
routing; targets retain their faders, routing and recording assignments.
Existing routing/recording tests and adversarial setting checks remain enabled.

The desktop account and its private configuration remain trusted. Native
executables, codecs and model weights run with that account's permissions.
Python advisory coverage concerns the installed inventory at the recorded time;
it is not a complete FFmpeg/Qt/Video.js/native-library CVE assessment, dependency
lock, software supply-chain attestation, Git-history secret clearance, fuzzing
campaign or compliance certification. The pinned Video.js version's independent
upstream artifact-integrity work noted in earlier reviews remains open.
Build release artifacts from a clean checkout/build directory: the packaging
backend can reuse its own previous `build/lib` contents. The package-discovery
fix prevents sibling trees from being discovered; it does not sanitize an
arbitrarily modified build backend or its existing staging directory.

Live TLS/proxy configuration, physical audio/phone permissions, actual speech
recognition/GPU behavior and a real optional MySQL server still need target-host
checks. No settings, password rotation, production media or storage policy was
changed by this audit. Review the PR and deployment configuration independently
before merging or deploying.

## Reproduce

```bash
.venv/bin/python -m pip install --upgrade --no-deps --only-binary=:all: --require-hashes -r requirements-bootstrap.txt
.venv/bin/python -m pip install -r requirements-security.txt
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests.test_console_revocation tests.test_native_output_limits tests.test_xml_security tests.test_security_audit_tool tests.test_install_bootstrap tests.test_github_sync -v
make security-full
```

Supplemental JavaScript checks use the system Python/JavaScriptCore and the
available Node runtime against the shipped scripts and fixture DOM/media APIs.
They exercise the same skipped test IDs; they are not added twice to totals or
presented as a physical-browser test.

References: [OWASP session invalidation](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html),
[Bandit Python 3.14 support](https://github.com/PyCQA/bandit/releases),
[pip 26.3.1 wheel/provenance](https://pypi.org/project/pip/26.3.1/#files),
and [pip-audit](https://github.com/pypa/pip-audit).

---

## Historical review — feature/audio-cable

Review date: **December 27, 2026 (America/New_York)**.
Reviewed base: [`9279a4b0da3b2c2db82be03af244394886c7fee0`](https://github.com/snick512/UbunCast/commit/9279a4b0da3b2c2db82be03af244394886c7fee0).
The fixes and reports are local working-tree changes on `feature/audio-cable`;
the reviewed commit alone does not contain them. Source fingerprints are recorded
in [the machine-readable evidence](docs/security-audit.json).

### Result

Two low-severity local control / resource-ownership findings were reproduced or
confirmed by code review and fixed. The scoped review did not demonstrate a new
remote authentication bypass, shell injection or privilege escalation. This is
not a complete dependency or native-code clearance: **the full release gate is
not passed** because external scanners and real socket integration checks could
not be completed in this environment.

### Scope and method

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

### Findings and fixes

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

### Verification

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

### Trust boundaries and remaining checks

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

### Reproduce and finish the release gate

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
