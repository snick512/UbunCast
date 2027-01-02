# Security policy and audit

## January 2, 2027 — ducking branch and repository follow-up

Reviewed `feature/ducking` at base `5a9e77e541342b2efc0e3c3517aa762b348ca920`,
including the working-tree changes documented in [AUDIT.md](AUDIT.md).
Current results and source fingerprints are in
[the dated evidence](docs/security-audit-2027-01-02.json); older dated reviews
below retain their original scope and results.

- Permanently retire console session stores before closing/reconfiguring their
  listeners. Reject old tokens and logins against retired stores. Recheck queued
  HTTP control authorization on the GUI thread immediately before execution;
  logout, expiry and listener retirement block pending actions.
- Parse Icecast and S3 XML through DTD-rejecting, bounded builders in both
  packages, including UTF-16 input. Keep finite response limits and reject
  oversized/truncated S3 responses rather than accepting partial data.
- Bound native probe stdout/stderr before retaining it, preserve deadlines and
  cleanup, and omit oversized desktop diagnostic lines before redaction. The byte/I/O limits do not
  replace OS resource limits or patching native codecs.
- Make the external audit fail closed on scanner errors, missing coverage,
  malformed JSON, unknown editable dependencies or incomplete advisories. Use
  Bandit 1.9.4 and a dedicated JSON report; audit all installed third-party
  distributions with fresh strict lookup. First-party application source is
  reviewed separately rather than looked up on PyPI.
- Bootstrap hash-pinned pip 26.3.1 before installing other packages in both
  installers and the existing Gitea gate. Upgrade existing profiles with the
  bootstrap command below; source synchronization alone does not update their
  Python tooling. `.aws` and `.ssh` state are excluded from repository content.
- Limit wheel discovery to each exact application package and its regular
  subpackages; include only declared assets. Verify distributions exclude
  sibling projects, tests, namespace children and stale build sources.

Verification: the combined gate passed, and runtime supplements plus final
focused rechecks bring current distinct coverage to **476 passing tests**
(315 desktop, 161 Relay). Bandit covered **93/93** expected Python source files
without errors or selected medium-or-higher/high-confidence findings; fresh
advisories covered **56/56** installed third-party distributions with no findings.
Both wheels passed package-scope/source-byte checks; syntax, policy and bundled
asset-integrity checks passed. See [AUDIT.md](AUDIT.md#verification) for the
primary-run skips, supplemental recovery, repeated checks and exact limits.

The XML guards have two local `B314` annotations at their mirrored constructors,
with explicit DTD, encoding, byte, depth and element-count checks and regression
coverage. These do not disable a global rule. No vulnerability ID or functional
check is suppressed. No new GitHub security workflows were restored.

The desktop console is a privileged local/LAN control surface. Use it only on a
trusted network or behind a correctly configured authenticated HTTPS boundary.
Loopback binding does not isolate other local users; configure a password on
shared hosts and protect the desktop account and its profile.
Revocation blocks future/pending commands, not operations already executing.
Ducking is off by default and adds no public endpoint or extra input device.

A successful code/policy/test/advisory gate is not production deployment
approval. Keep the earlier trust boundaries: protect profiles and recording
roots, use verified TLS and explicit trusted proxies, keep native dependencies
patched, and verify physical devices, real browser/phone permissions, models
and optional MySQL on the target system. The installed-inventory audit does not
certify every native/JavaScript dependency or historical Git object.


## December 27, 2026 — audio cable branch security audit (unreleased)

Reviewed `feature/audio-cable` at base commit
`9279a4b0da3b2c2db82be03af244394886c7fee0`, with the working-tree fixes
documented in [AUDIT.md](AUDIT.md). Scope: virtual-device ownership and cleanup,
native control processes, Main routing, settings persistence, authenticated
console commands, repository policy / bundled assets, and the inherited
desktop and Relay regressions. No production endpoint, saved user profile,
microphone, publishing credential or bucket configuration was used.

| Assessment | Finding and remediation |
| --- | --- |
| Low — fixed | **Ambiguous ownership matching:** cleanup accepted an ownership-tag substring anywhere in module arguments. Controlled replies containing a different owner with the same prefix, or the tag inside another property, incorrectly authorized cleanup. Parse the quoted arguments and properties; require one exact device name and one exact ownership property. Refuse duplicate / malformed identities and non-ASCII module IDs. This is local resource-ownership hardening, not a demonstrated remote privilege escalation. |
| Low — fixed | **Unbounded control-output capture:** the three-second `pactl` timeout did not bound captured stdout / stderr. Replace whole-response capture with a combined 1 MiB budget, bounded reads, explicit UTF-8 replacement, closed stdin, a child-I/O deadline and child cleanup on timeout / overflow. This bounds retained response data, not the audio server's or child process's total memory. |

Validation: **34 audio cable / security tests passed**, including 16 new
adversarial checks. Complete discovery covered **258 desktop and 157 Relay
tests**. Supplementary runs with the installed system JavaScriptCore and bundled
Node runtimes recovered every optional JavaScript skip: **412 of 415 distinct
tests passed**, two Relay TCP integration tests remain skipped, and one desktop
mobile-recording test is blocked by the socket sandbox. That same desktop
`PermissionError` was reproduced on an unchanged snapshot of the reviewed base.
Repository policy / bundled asset integrity, Python compilation, shell syntax
and CLI checks passed. Full counts and test IDs are in
[docs/security-audit.json](docs/security-audit.json).

**The full release gate has not passed.** Bandit and pip-audit are unavailable;
isolated installation attempts could not resolve their pinned versions from the
available package index. No fresh dependency-advisory, native CVE, live TLS,
physical-device or Discord registration clearance is claimed. Run
`make security-full` on a host with the required tools and socket / audio-server
access. The ownership marker is resource attribution within a trusted audio
session, not authentication against another process sharing that account or a
malicious audio server. The historical reviews below retain their original scope.

## December 22, 2026 — follow-up live publishing and captions audit (unreleased)

Reviewed the feature branch at `38eb679b751d18430e29a7f679eef36b0b923ecf`
after the audience-caption recognition and landscape changes. Scope: repository
policy and bundled asset integrity, administrator and mobile authentication,
proxy origins, WebSocket framing, encoder/recognizer publication, local and
bucket media delivery, and desktop-recording authorization regression checks.
No live production endpoint was probed or modified. The earlier reviews remain
historical evidence, not certification of this revision.

| Assessment | Finding and remediation |
| --- | --- |
| Medium | **Credential revocation race:** a queued administrator or mobile login could retain a password hash read before a rotation and recreate a session after revocation. Read the current hash under the session lock; mobile login also rechecks its IP/publishing policy there. Regression tests simulate rotation immediately before login acquires that lock. |
| Medium | **Ambiguous mobile controls and allocation:** WebSocket control messages previously accepted duplicate JSON keys, non-finite numbers and excessive nesting. Reuse the strict HTTP object decoder and reject oversized text/continuation frames before reading their masks or bodies. Binary media remains limited to 2 MiB. |
| Medium | **Media filesystem boundary:** cloud publication and caption recognition/diagnostics previously followed symlinks and read files without an enforced read bound (or used a size check followed by a separate open). Open the session directory and regular files without following symlinks, refuse FIFOs and traversal, and verify size on the opened descriptor. Bound each media object and each recognition batch to 64 MiB, playlists to 128 KiB, VTT drafts/objects to 256 KiB; reject invalid, repeated or excessive HLS references. This is defense in depth if the private media directory can be damaged or modified; no remote file-write or disclosure was demonstrated. |
| Medium | **Excessive public cache lifetime:** media and VTT objects previously advertised one-year immutable reuse even when retention was measured in seconds. New local responses and S3 uploads advertise a freshness lifetime of the lesser of 60 seconds or configured retention, with mandatory revalidation; manifests/status remain no-store. Public CORS responses always vary by Origin, including requests without an Origin. |
| Medium | **Decoder work and diagnostics:** limit individual FFmpeg allocations (64 MiB) for browser ingest and caption decoding/probing, use one caption decoder thread, discard unbounded decoder stderr, retain the caption input and decoded-audio limits, and allowlist numeric/STT-stage/error-class diagnostics. Unknown strings, transcript fields and non-finite values are not presented in the dashboard. |
| Low | **Origin scheme ambiguity:** a configured HTTPS public host implicitly admitted its HTTP origin. Require the configured public origin and retain direct loopback HTTP and explicitly configured HTTP origins for local development. |

### Validation

- Ten new regression tests passed, including simulated queued credential
  rotations, oversized control header/fragment rejection without reading the
  body, malformed JSON, symlink/FIFO/oversize rejection, S3 publication order
  and cache policy, and caption diagnostic filtering.
- Targeted existing relay suite: 64 passed, including real FFmpeg mobile
  ingest, caption timing, browser WebSocket and storage delivery cases.
- Complete relay suite: 149 discovered; 127 passed, 21 optional skips,
  one known pre-existing failure. The unchanged baseline also fails
  `test_mobile_preempts_only_when_ready_and_desktop_resumes_at_current_time`
  because FFprobe reports a resumed start time of 2.021029 s (asserted <2 s).
  No unrelated timestamp behavior or test threshold was changed.
- Final caption/storage/security recheck after refining descriptor reads: 26 passed.
- Desktop mobile-recording security subset: 6 passed.
- Offline repository policy scan: passed once the five omitted binary assets
  were restored from the exact upstream revision, Git-blob hashes matched, and
  reviewed SHA-256 manifest verification succeeded. These are not changed
  assets. The initial checkout-only scan failed on their absence.
- Full release gate: **not passed**. Desktop regressions are not certified
  (PySide6 is absent), the relay timing test above remains failing, Bandit and
  pip-audit are unavailable, and no fresh dependency advisory assessment was
  completed. No native/JavaScript CVE, fuzzing, production proxy, or physical
  device assurance is claimed.

### Operational limits

Public HLS and captions are intentionally public when enabled. Short cache
freshness is not deletion or access control: old cached/bucket objects keep
their prior metadata, and viewers can retain copies. Purge old CDN objects if
necessary and respect origin Cache-Control; CDN overrides may defeat it.
The decoder allocation cap is per allocation, not an OS process-memory limit;
keep FFmpeg and native libraries patched and run the relay without root.
The private relay root and its trusted ancestors must remain operator-owned.
The documented upstream Video.js integrity/SRI and release dependency-lock
work below is still open; authoritative upstream artifact hashes were not
available for verification here. Run the full release gate on a properly
provisioned Ubuntu host before declaring release readiness.

## December 22, 2026 — mobile recording security review (unreleased)

Reviewed the desktop / Relay mobile-recording feature at
`97cdb9830d818cc356d910d92995c7a14f47c8f7`, including the separate mobile
publisher password, session/CSRF boundary, scoped bearer key, source tap,
desktop supervisor, FFmpeg, caption exports and recording files. This addendum
describes the fixes on the mobile-recording development branch; it does not
assert that they are deployed. The December 16 policy review and later
historical addenda below remain applicable to their respective revisions.

| Finding (assessment) | Fix |
| --- | --- |
| High — one authenticated mobile session could log out and disconnect another browser or native RTMP publisher | Bind browser input to its owning session; logout revokes and disconnects only that session. Admin disconnect remains a separate privileged action. Verify the publishing session again after WebSocket setup and before media/control. |
| Medium — recording credential revocation and stale phone requests | Rotate/disable through the dedicated administrator action; reject replacement keys in generic settings. Clear the active source's request and discard queued taps. Recheck bearer authorization after each blocking tap read, before writing media. Previously transmitted or in-flight network bytes cannot be recalled. |
| Medium — recording continued after failed state authentication or unavailable mobile source | Fail closed on state errors or loss of readiness, stop the attempt and reconnect only after a valid ready state. Validate origin, endpoint, bearer syntax, response content type, state length (8 KiB) and duplicate/inconsistent JSON at the desktop request boundary. Direct HTTPS only remotely; no redirect or environment proxy. |
| Medium — disk and caption export exhaustion / subtitle injection | Cap stored cues (20,000, 512 characters each; warn on overflow), normalize text, isolate FFmpeg pipe inputs and local caption demuxers, bound decoder allocations/threads, and monitor free space during remux/burn. Use private unique temporary outputs, reject symbolic-link export targets, preserve raw files on failure, and index raw steps even if caption finalization fails. |
| Medium — subscriber count and slow/failed sockets affected routing | Check the exact 4,096-packet / 8-MiB per-tap limit before enqueueing, avoid socket replies under the publisher route lock, and recheck credentials before attaching. Limit remains two subscribers per mobile source. |
| Low — malformed settings / invalid recording directory and shutdown handling | Validate settings object types; failed directory setup marks the capture complete with a sanitized error; cap wait time at close and cancel pending caption exports rather than blocking shutdown indefinitely. |

The recording key is a live mobile-feed read capability, not a publisher,
administrator or local-desktop recording credential. Phone recording controls
are available only to the authenticated publisher's active WebSocket and only
affect the desktop if that desktop opts in. Relay's own recording lifecycle and
the studio six-track output remain independent. No historical recordings are
accessible through the feed API. The recording key is still stored in private
configuration files; anyone with access to those files or the local application
account is within the trust boundary.

### Validation and residual release checks

- Targeted regression tests cover unauthorized/rotated keys, duplicate/oversized
  state, logout isolation, revocation during WebSocket startup, bounded taps,
  request reset, fail-closed capture, directory failure, subtitle injection,
  disk reserve and symlink targets. The integration also captures a distinct
  mobile test tone over real local RTMP/HTTP/FFmpeg, without recording the
  desktop test tone, and verifies phone stop and restart. MKV and MP4 subtitle
  mux and MP4 burn-in are exercised with synthetic media.
- Run `python -m unittest tests.test_remote_recording tests.test_remote_recording_security -v`
  and, in `ubuncast-relay`, `python -m unittest tests.test_mobile_browser_ingest -v`.
  All 10 focused desktop tests and 17 focused Relay tests passed (the final
  WebSocket revocation regression was executed separately).
- Full desktop discovery: 201 tests (68 skipped, 3 failures and
  9 errors). Missing starter audio/model assets and Qt explain the asset,
  metadata, pad, playlist and related voice-isolation errors; the
  voice-isolation noise-reduction threshold also failed. Full Relay discovery:
  115 tests (93 passed, 21 skipped, one failure in the already-reproduced
  desktop resume timestamp threshold: 2.021 seconds vs less than 2 seconds).
  These broader failures are not cleared by the targeted security tests.
- Re-run the full release gate on a complete checkout using
  `python tools/security_audit.py --tests --external`. In this environment the
  available-text policy scan found no source-policy violations, but the five
  binary asset checks failed because those assets were absent in the connector
  checkout. Runtime release prerequisites, Bandit and pip-audit were also
  unavailable. No dependency-advisory, packaged asset, native codec CVE or
  Git-history secret clearance is claimed.
- Keep HTTPS certificate verification, explicit trusted proxy IPs, separate
  passwords, short edge request/header timeouts and protected profile/recording
  folders. Do not log the Authorization header. RTMP itself is not encrypted;
  use a private network/VPN or a secure ingest proxy when publishing remotely.
- Disk monitoring is a best-effort reserve, not a hard quota; another process or
  a filesystem error can still exhaust space. Local media decoders and model
  weights remain privileged native dependencies; keep them patched and use
  only trusted models. A hostile or stalled upstream may delay response-header
  parsing; the desktop caps shutdown waiting rather than guaranteeing that a
  blocked daemon has already finalized its last step.
- Verify a physical phone, Whisper inference/model download, GPU, Qt desktop,
  production TLS/proxy buffering and actual deployment configuration on the
  target machines before release. No production endpoint or user credentials
  were used for this review. This is a scoped implementation audit, not a
  penetration test, compliance certification, or production deployment approval.

---


Review date: **December 16, 2026 (America/New_York)**. Scope: desktop
**0.0.1.9-alpha**, relay **0.3.0**, and the security changes in this checkout,
based on revision `7066a0f`. Fixes below are **unreleased working-tree changes**;
the version strings alone do not establish that an installation contains them.

## Conclusion

The review reproduced and fixed HTTP validation, public-file serving,
diagnostic-redaction, and private-file permission gaps. Repeatable repository
checks and adversarial regression tests now cover these boundaries. The
desktop remains a trusted local application; the relay administrator remains
a privileged single-user service.

**This is a scoped code audit, not a compliance certification or a blanket
approval for public deployment.** Fresh dependency advisories and independent
Bandit analysis could not be run here: the tools were absent and the attempted
installation failed because package-index DNS/network access was unavailable.
The full security gate treats unavailable tools or advisory services as a
failure. Resolve the open release checks below before signing off a deployment.

## What was reviewed

- Desktop console HTTP parsing, login throttling, sessions, CSRF, Host/Origin
  checks, command dispatch, and output-state privacy.
- Relay dashboard, public viewer and HLS routes, byte ranges, settings,
  password changes, public exports, RTMP authentication and parser bounds.
- Process invocation, SQL parameter binding, S3 request signing and redirect
  policy, credential redaction, storage permissions, asset provenance, and
  existing service-hardening examples.

Tests use temporary profiles, synthetic media, in-memory HTTP/socket fixtures,
and local FFmpeg encoders. This audit did not use the owner's saved credentials,
start a production stream, change bucket permissions, or scan a public server.

Trust boundaries matter: an authenticated studio operator can start recording
and broadcast configured inputs. A relay administrator can change destinations,
reveal or rotate the publishing key, and configure storage. Local media and
native decoders execute with the application account's privileges. Public HLS
delivery is intentionally readable without administrator authentication.

## December 19 addendum: relay 0.5.1 proxy compatibility

WebSocket upgrades now accept one explicit `Content-Length: 0`; nonzero,
duplicate or invalid lengths and any transfer encoding remain rejected.
Origin, mobile sessions, setup CSRF and source-IP / trusted-proxy checks still
apply. Authenticated handshake validation failures enter the bounded SQLite
Activity log without copying request headers or authentication values. The
phone checks its authenticated HTTPS state after a connection failure to show
current publishing-policy errors or guidance for the WebSocket proxy route.

Local validation ran **110 relay tests: 108 passed, two actual TCP listener
checks skipped**. This includes rejection / cleanup behavior in the shipped
JavaScript, ambiguous upgrade framing, missing proxy upgrade headers and actual
media conversion with an explicit zero request length. Repository policy,
shell syntax and native 0.5.1 diagnostics passed. Physical iPhone and production
Apache routing verification remain deployment checks.

## December 19 addendum: relay 0.5.0 mobile publishing

The independent `/broadcast/` page publishes media with separate mobile
credentials; it does not expose desktop-console or relay-administration
capabilities. Mobile cookies, login throttling and CSRF tokens are isolated from
administrator sessions. Browser media uses a same-origin WebSocket with a
checked Origin and setup token; credentials never appear in URL parameters.
Camera / microphone permission is enabled only for the broadcaster document.

Mobile input defaults to disabled and, when enabled, private LAN / VPN source
ranges. Explicit IP / CIDR restrictions also apply to native mobile RTMP.
Forwarded client addresses are accepted only from configured proxy peers, with
right-to-left trust-chain evaluation; missing, duplicate, malformed and
untrusted forwarding data is refused. Native RTMP checks policy again at publish
time. Operators using a raw TCP / TLS proxy must enforce original-client IP
restrictions at that boundary because PROXY protocol is not implemented.

Only one desktop and one mobile publisher can occupy input slots. Mobile takes
priority at usable media, and standby desktop data is consumed without another
encoder. Handover uses fresh HLS / recording sessions and resets timestamps.
Media-idle / duration limits return to the desktop. Live mobile-policy saves
revoke sessions and disconnect mobile without closing the desktop RTMP socket;
the priority lock is enforced again at media selection to prevent an earlier
pending mobile connection from bypassing it.

The browser media bridge bounds message / queue sizes, upload rate, codec
headers, decoder pixels / threads and input protocols. WebSocket handling checks
masking, fragmentation, lengths, text and control frames without accepting
compression extensions. Browser camera switches preserve mute, Stop releases
capture, and a delayed permission result cannot start a cancelled broadcast.
Tests exercise MP4 / WebM conversion, HLS and MP4 decoding, takeover / fallback,
live revocation, network / proxy boundaries and the shipped phone JavaScript.
Physical iPhone / Android camera permissions, TLS proxy behavior, background
suspension and actual mobile networks remain deployment checks.

Local validation discovered **104 relay tests: 102 passed, two actual TCP
listener tests skipped**. The offline repository policy, shell syntax, native
diagnostics and relay 0.5.0 wheel / bundled broadcaster asset verification also
passed. No independent external vulnerability scan or physical-device claim is
made by these checks.

## December 19 addendum: relay 0.4.0 recording

MP4 recording adds administrator-only list, download, start, stop, retry and
delete routes. Download authentication is checked before opening media; Range
and HEAD use the existing bounded file server with symlink refusal. Mutations
reuse session, origin and CSRF validation. Recordings remain outside public HLS
and viewer / S3 exports, with private directories and MP4 files. The recording
catalog joins the existing optional database migration.

Recording feeds a separate source-copy FFmpeg worker through a bounded queue.
Storage / encoder failures stop the recording independently of live HLS.
Combining uses generated local filenames, a safe concat manifest, bounded error
capture and a temporary output published before source parts are removed.
Explicit age / capacity policies delete only completed catalog entries;
interrupted recordings retain parts for recovery. Recovery warns when media may
be incomplete. Combining needs temporary free space approximately equal to the
archive's size, and a forced shutdown can lose the final unflushed fragment.

Validation: the complete relay suite discovered 69 tests: **67 passed and 2
socket-dependent tests skipped**. The final suite includes a 125-second capture
split into three parts with reordered video, exact packet-count and join-timing
checks, full decoding, manual keyframe starts, audio-only capture, reconnects,
quota / retention behavior, private ranged downloads, CSRF, path traversal and
symlink checks. The relay 0.4.0 wheel and native prerequisites were verified.
The full desktop suite also passed (175 tests, one optional runtime check
skipped), and the offline repository policy passed. The dated audit and open
deployment checks below still apply; this addendum
does not replace external dependency or host-level verification.

## Findings and fixes

Ratings are review estimates, not CVSS scores. No authentication bypass or
remote code execution is claimed by the following reproduction tests.

| ID | Severity | Finding | Resolution in this checkout |
| --- | --- | --- | --- |
| UC-01 | Medium | Both HTTP interfaces accepted ambiguous framing such as duplicate Content-Length or Transfer-Encoding alongside a length; duplicate Host headers were not rejected. Different parsers/proxies could interpret these requests differently. | Reject duplicate Host, duplicate Origin, duplicate framing/type headers, all Transfer-Encoding, and non-decimal lengths. Existing body limits remain 8 KiB for the console and 64 KiB for the relay. |
| UC-02 | Medium | JSON endpoints accepted truncated bodies, duplicate members, non-finite numbers, and excessive nesting rather than enforcing a single strict request shape. | Require complete UTF-8 JSON objects, reject duplicate members and non-finite numbers, cap nesting at 32 container levels, and return controlled errors for invalid input. |
| UC-03 | Low | A non-ASCII CSRF header raised an exception in the desktop handler and produced an inconsistent error in the relay. | Validate ASCII and a single token header before constant-time comparison. Invalid tokens return 403 without executing an action. |
| UC-04 | Medium, conditional | Relay public-file checks rejected a symlinked leaf but followed a symlinked session directory. A local writer or mistaken filesystem setup could expose an unintended file through an allowed media name. | Open below explicit public roots using directory descriptors and O_NOFOLLOW for every component; require a regular file. This is covered by an external-directory symlink fixture. |
| UC-05 | Medium | Relay GET, Range, and HEAD loaded the entire public file into memory. Concurrent requests multiplied memory use, even when no body was needed. | Stream GET/Range in chunks of at most 64 KiB; use file metadata for HEAD. Reject malformed, duplicate, oversized, and zero-length suffix ranges with 416. |
| UC-06 | Low | Existing permissive desktop profile directories/settings files were not repaired at startup; existing relay settings-file permissions were also retained. | Reapply 0700 to the dedicated profile directory and 0600 to settings files before reading them. Existing atomic saves and private SQLite files remain in place. |
| UC-07 | Low | Relay diagnostics removed raw secrets but could retain URL-encoded variants, with replacement order dependent on set iteration. | Redact raw, percent-encoded, and form-encoded values, longest first. This is bounded diagnostic filtering, not a general data-loss-prevention system. |
| UC-08 | Defense in depth | The administrator HTML inherited the public player's broader network/CDN CSP. | Give administrator HTML a same-origin script/connect policy and deny framing; retain the separate playback policy for the public viewer. Add browser Permissions-Policy headers and omit Python's version banner. |
| UC-09 | High, affected builds | TLS-enabled encoder outputs relied on FFmpeg's defaults. The inspected FFmpeg 8.0.1 reports `tls_verify` defaulting to 0, permitting an encrypted connection without peer verification on that build. | Pass `-tls_verify 1` and the destination `-verifyhost` explicitly for RTMPS and TLS-enabled Icecast. Incompatible builds fail rather than silently disabling verification. Actual certificate/hostname validation on the deployment backend remains a required integration check. |

Reproductions and assertions are in
[`tests/test_security_checkpoints.py`](tests/test_security_checkpoints.py) and
[`ubuncast-relay/tests/test_security_checkpoints.py`](ubuncast-relay/tests/test_security_checkpoints.py).
Encoder TLS assertions are in
[`tests/test_security_transport.py`](tests/test_security_transport.py).

## Repeatable checkpoints

### During development

From the repository root, using the normal desktop environment:

```bash
.venv/bin/python tools/security_audit.py
make security
```

The first command is an offline policy check. `make security` also runs both
complete regression suites with Qt offscreen. Override the interpreter with
`make security PYTHON=/path/to/python` when necessary.

The policy check inspects tracked and nonignored new source files. It rejects
committed private state/key patterns, selected unsafe Python calls, shell-enabled
subprocesses, explicit TLS verification disabling, and unpinned external CI
actions. It checks required notices and SHA-256 baselines for the six bundled
model/audio/catalog assets, and rejects literal native TLS verification disabling.
Findings print locations and rule descriptions,
not matching credential values. Negative fixtures verify that the gate fails
on deliberately unsafe code and private filenames.

This small checker is **not a complete secret scanner or SAST engine**. It does
not inspect Git history, ignored runtime state, or arbitrary data flows, and it
does not establish that all secrets are absent. Asset digests detect changes
against the reviewed baseline; a digest is not proof that a dependency is safe.
Update [`security/bundled-assets.json`](security/bundled-assets.json) only after
reviewing changed assets, upstream provenance, and license notices.

### Before a release

Install the development tools on a machine with package-index/advisory access:

```bash
.venv/bin/python -m pip install --upgrade --no-deps --only-binary=:all: --require-hashes -r requirements-bootstrap.txt
.venv/bin/python -m pip install -r requirements-security.txt
make security-full
```

`security-full` runs the offline gate, both test suites, Bandit at medium-or-higher
severity/high confidence, and a fresh strict `pip-audit` lookup against a pinned
inventory of every installed third-party distribution. Only the first-party
UbunCast and Relay distributions are excluded from PyPI lookup; their source is
audited in the checkout. Unknown editable dependencies, missing advisory results,
Bandit parser/plugin errors and incomplete file coverage fail the gate. Bandit
evidence comes from its JSON report rather than its exit status or progress text.
Install optional MySQL dependencies before this check when shipping that option.
Neither tool is a runtime dependency. Network failure, missing tools, test failure,
or reported findings produce a nonzero exit; there are no blanket ignore lists or
automatic vulnerability fixes.
The full gate also requires the desktop runtime, FFmpeg/ffprobe, and the native
TLS verification/hostname options; it does not turn missing media prerequisites
into a clean result merely because media tests were skipped.

For machine-readable evidence:

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python tools/security_audit.py \
  --tests --external --json --output /tmp/ubuncast-security.json
```

Read `external_scans`, each check's status, and the limits field alongside
`selected_checks_passed`. A successful offline-only command does not imply that
external checks ran. Keep dated evidence with the exact release revision and
resolved dependency versions; rerun after relevant changes.

### Continuous integration

[`.gitea/workflows/security.yml`](.gitea/workflows/security.yml) provides push,
pull-request, manual, and weekly gates for a Gitea/Forgejo Actions runner. It
uses a commit-pinned checkout action, retains no checkout credentials, grants
read-only repository permissions where the forge enforces that declaration,
installs both projects including the optional
MySQL driver, and runs `make security-full`.

This workflow has **not been enabled or executed on the forge during this
review**. The owner must enable Actions, supply an isolated disposable Linux
runner labelled `ubuntu-latest` with Python/venv and package-install privileges,
and configure branch protection to require the security job. Do not run
untrusted pull-request jobs on the production broadcast host or a runner holding
production credentials. Tool versions and action pins require maintenance.
Verify effective job-token permissions on the installed forge version using its
[token-permission documentation](https://docs.gitea.com/usage/actions/token-permissions/);
the workflow declaration alone is not proof of enforcement.

## Evidence and limits

The dated local result is in
[`docs/security-audit.json`](docs/security-audit.json). The deliberately
fail-closed external-tool attempt is in
[`docs/security-external-audit.json`](docs/security-external-audit.json).
The final offline scan after policy/documentation edits is in
[`docs/security-policy-audit.json`](docs/security-policy-audit.json).
Evidence timestamps use UTC, which may be the following calendar day in Eastern
time. These snapshots are not automatically updated by future code changes.

| Local checkpoint | Recorded result |
| --- | --- |
| Complete desktop suite | 162 discovered: 161 passed, 1 skipped |
| Complete relay suite | 53 discovered: 45 passed, 8 skipped |
| Total | **206 passed, 9 skipped** |
| Offline repository policy | Passed; no findings from the implemented rules |
| Bandit / dependency advisories | Blocked, not a clean scan; required tools unavailable after package-index DNS failure |
| Native TLS option availability | Passed; this does not replace a real certificate/hostname handshake test |

The full suites exercise actual media encoders and include existing tests for
password salts/throttling, session expiry/revocation, unauthorized actions,
CSRF/origin checks, private public-config/viewer exports, parameterized storage,
RTMP wrong-key and oversized-message rejection, signed S3 requests, and scoped
upload deletion. A skipped live-socket/device check is not evidence of a live
production handshake. Review the counts and skip totals in the JSON evidence.

The systemd service example already supplies a separate account, UMask=0077,
NoNewPrivileges, PrivateTmp, and restricted writable paths. An attempted local
`systemd-analyze verify` could not complete under the execution sandbox's socket
restrictions, so host service verification remains pending.

## Open release and deployment checks

| Check | Status and required action |
| --- | --- |
| Python advisories and independent static analysis | **Pending.** Run `make security-full` with network access and resolve findings before release. The installed package inventory is recorded; no zero-CVE claim is made. |
| Native and JavaScript components | **Pending.** Review OS advisories for Python, FFmpeg, Qt and their native libraries, plus the pinned Video.js 8.24.2 bundle. `pip-audit` does not audit all native code or JavaScript embedded in a distribution. |
| Player supply chain and reproducible installs | **Open.** Video.js downloads/CDN fallback are version-pinned and use HTTPS but lack a verified upstream checksum/SRI lock. Runtime Python dependency ranges are not a complete hash-locked release environment. Verify upstream artifacts, retain their licenses, and review a resolved release lock/SBOM before redistribution. |
| Transport and public exposure | **Operator verification required.** The desktop console uses HTTP on a trusted local interface. Relay ingest is unencrypted RTMP; use a private network/VPN or TLS TCP proxy for an untrusted path. Keep relay administration on loopback behind an HTTPS proxy with request/time/rate limits. Test actual certificates, cookies, firewall rules, CORS, and proxy behavior. |
| Availability and untrusted media | **Residual risk.** Bounded request threads and buffers are not comprehensive DoS protection. FFmpeg/Qt decode native media without an application sandbox; use patched binaries and a dedicated unprivileged account. Do not treat arbitrary media as safe because its extension is allowed. |
| Credentials and authentication | **Operator verification required.** Service credentials remain plaintext in owner-private settings and can appear in encoder process arguments. Protect the account, host, backups and process visibility. Authentication is single-account without MFA; the existing scrypt work factor/password policy has not been certified against an assurance profile. Put internet-facing administration behind stronger access controls. |
| Database and storage | **Operator verification required.** The optional remote MySQL connection has no configurable TLS policy in this code. Use local/private transport or an authenticated encrypted tunnel. Exercise real database migration, backup/restore and retention on the intended host. |
| History and incident review | **Not covered.** Run a dedicated Git-history secret scan for a release; if exposure is confirmed, revoke/rotate affected credentials and review logs and artifacts. Never rely on deleting a working-tree file to revoke a key. |

## Compliance and license conclusions

The controls above provide partial evidence relevant to
[OWASP ASVS](https://asvs.owasp.org/) topics such as authentication, sessions,
validation, file handling, data protection, and configuration. No ASVS level
or requirement-by-requirement conformance is asserted. Passing these tests is
not proof of regulatory compliance for a deployment.

| Area | Evidence and remaining responsibility |
| --- | --- |
| Privacy and retention | Relay viewer analytics are opt-in aggregate counts. IP addresses are held temporarily for request throttling; recordings, source paths, settings and activity still require an operator's retention, access and backup policy. Recording consent and the right to broadcast supplied media require deployment-specific review. |
| Application source | The source MIT notices for 2026 Tyeme Clifford are retained. This does not relicense dependencies or user-supplied music/video. |
| Qt bindings | [Qt for Python](https://doc.qt.io/qtforpython-6/) has its own LGPL/GPL/commercial terms. The optional PyQt6 fallback has different terms. Review the actual redistributed binding and libraries. |
| FFmpeg | [FFmpeg licensing](https://ffmpeg.org/legal.html) depends on build options. The inspected system binary reports `--enable-gpl`; do not label all bundled/native components MIT. Packaging binaries needs a review of the actual build and corresponding obligations. |
| Model and sounds | The model notice records its upstream revision, declared status and SHA-256. Original starter sounds have their own provenance/MIT notice. The offline gate checks notice presence and asset digests; it is not an independent legal review of upstream claims. |
| Public player | Keep the upstream Apache-2.0 Video.js license with installed/exported player assets and inspect any other bundled dependency notices before distribution. |

Python's own documentation warns that
[`http.server`](https://docs.python.org/3/library/http.server.html) supplies only
basic security checks. These custom handlers and fixes do not replace a hardened
public edge or host-level assessment. FFmpeg's
[TLS protocol documentation](https://ffmpeg.org/ffmpeg-protocols.html#tls)
also describes backend-dependent certificate and hostname behavior; inspect the
installed build instead of assuming its defaults match another version.
The external tools' scopes are described
by [Bandit](https://bandit.readthedocs.io/en/latest/start.html) and
[pip-audit](https://github.com/pypa/pip-audit).

## Reporting and support

Report a suspected vulnerability privately to the repository owner using the
forge's private reporting facility if available. Otherwise request a private
contact channel before sending credentials, recordings, or exploit details.
This audit does not establish a new reporting inbox, response-time promise,
bug bounty, or support commitment for historical releases.

Include the affected revision, reproduction using synthetic data, expected and
observed behavior, and deployment context. Redact passwords, publishing keys,
session cookies, CSRF tokens and private source paths. Current development fixes
should be tested against both applications before a security release.


## Optional local caption sources — 2026-12-20

Live captions use the optional `faster-whisper` dependency in a separate spawned
process. No transcription HTTP API is used. Showing a source may fetch model
weights when downloads are enabled; the offline setting supplies
`local_files_only=True` and sets Hugging Face offline mode in that process. A
custom converted model directory must include its tokenizer as well as model
weights and configuration. CUDA dependencies and downloaded model provenance
remain the operator's responsibility. No Whisper model is bundled in the wheel.

PCM input, inference jobs, returned words, recent cues and presentation queues
are bounded. Full queues skip caption audio without blocking program mixing.
Hiding a source removes its picture immediately and requests final-phrase
completion; shutdown has a deadline and terminates / reaps its model process.
Recognition failures are confined to that source. Transcript history is private
SQL state in `captions.sqlite3` and participates in optional database migration.
It persists without automatic retention deletion. Caption text is visible to
authenticated desktop-console users through the existing status API.

The renderer uses plain text; the mobile console uses `textContent`; SRT / VTT
exports escape markup and stream SQL pages through a private temporary file
before atomic replacement of the user-selected destination. Export is a desktop
file-picker action, not an arbitrary remote path operation. Caption source
visibility uses the existing authenticated / CSRF-protected source command.

Caption regressions cover process failure / cancellation, bounded overload,
source visibility, capture-time timestamps, exported markup / offset handling,
SQLite persistence and MySQL-adapter round trips. The real Qt / FFmpeg path is
checked with known-text inference fixtures. Package-network access was
unavailable, so real Whisper accuracy, model loading, downloaded dependency
advisories, CUDA and physical-microphone performance remain unverified.


### Audience caption publication (branch implementation)

Off by default; only administrator settings enable audience speech publication.
The relay passes only validated caption options and its own completed fMP4
fragments to a separate recognizer process, with capped input size and bounded
decode/probe time. The recognizer permits model downloads only when enabled;
audio is decoded locally and never submitted to an external recognition API.
Model/decode failure does not block media publication. Caption cues are bounded,
escaped as WebVTT text, and committed once before exposure; late results are
discarded. The HTTP and S3 allowlists expose only session-specific published
subtitle playlists and generated VTT filenames, not encoder playlists,
recognizer drafts/status, or model files. Public subtitles have the same
visibility and retention as public media. Automatic transcription is not a
complete accessibility or accuracy guarantee. Verify model provenance and
hardware/runtime behavior before enabling in production.
