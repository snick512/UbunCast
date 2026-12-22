# Security development tools

These checks are development and release tools. The application and its normal
installer do not install or import the scanners. Existing policy and regression
checks remain in [`../tools/security_audit.py`](../tools/security_audit.py).

## Setup

Use Python 3.11+ and the usual FFmpeg / Qt prerequisites. GitHub uses Python 3.12
on disposable Ubuntu 24.04 runners. To audit the complete dependency trees, install
both projects with **captions and MySQL** enabled:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[mysql,captions]' -e './ubuncast-relay[mysql,captions]'
make security-install
```

`security-install` adds Bandit, pip-audit and Hypothesis to the development
environment, creates a separate `.venv-semgrep`, and installs Gitleaks, ShellCheck
and Trivy under `.security-tools`. The reviewed binary downloads support Linux
x86_64 and are checked against the SHA-256 pins in
[`toolchain.json`](toolchain.json) **before** extraction or execution. Python
tool versions are pinned in the two root `requirements-*.txt` files.

For passive web checks, install Java (Ubuntu: `sudo apt-get install default-jre-headless`)
and the reviewed ZAP distribution:

```bash
make security-install-web
make security-web
```

Other platforms can install native Gitleaks, ShellCheck, Trivy and Semgrep builds
and override `GITLEAKS`, `SHELLCHECK`, `TRIVY` and `SEMGREP` when invoking Make.
The ZAP installer and process cleanup currently target Linux x86_64.

## Checks

| Command | Coverage / failure policy |
| --- | --- |
| `make security` | Existing offline repository policy and both application regression suites. |
| `make security-full` | Existing policy, both regression suites, Bandit, installed Python advisories and native runtime prerequisites. Writes `.security-reports/audit.json`. |
| `make security-secrets` | Gitleaks defaults plus publishing / recording capability rules. Scans all locally available Git refs and full history, with secret output redacted. Any finding or scanner error fails. |
| `make security-sast-tests security-sast` | Validate local Semgrep rules and positive / negative fixtures, then analyze application Python, browser JavaScript and tooling. Findings and scanner errors fail. |
| `make security-shell` | ShellCheck warnings and errors in both installers, both launchers and `prod.sh` fail. |
| `make security-properties` | Hypothesis-generated JSON, AMF and WebSocket cases; stateful session login / logout / expiry; installer integrity and web-fixture tests. Missing Hypothesis fails. No listener or model download is needed. |
| `make security-trivy` | Freeze exact installed dependencies, including optional extras, then scan that inventory with Trivy. High / critical advisories and scanner / database errors fail. No unfixed-vulnerability ignore is enabled. |
| `make security-extended` | All the preceding release, source, generated-test and dependency checks. Requires all development tools. |
| `make security-web` | ZAP passive scan of disposable loopback relay-admin, mobile and desktop-console HTTP surfaces, including authenticated reads and role-isolation checks. Medium / high alerts and unavailable scanning fail. |
| `make security-host` | Trivy OS-package scan of the machine on which it is run. Run this on the actual relay / desktop host to assess packaged FFmpeg and other OS dependencies. High / critical advisories fail. |

The Trivy CI job scans the resolved Python inventory. It does **not** certify the
production server's native libraries: run `make security-host` there. Package
metadata cannot account for every manually compiled or bundled codec. Maintain
those components separately. Missing tools, inaccessible advisory databases and
unavailable local listeners must remain failures rather than clean scans.

## GitHub workflows

- [`Security`](../.github/workflows/security.yml) has separate jobs for Gitleaks,
  Semgrep, ShellCheck, generated tests, existing regressions / Bandit / pip-audit,
  and Trivy. Both dependency jobs install the desktop and relay with `mysql,captions`.
- [`Web security`](../.github/workflows/security-web.yml) downloads the pinned ZAP
  archive and scans local fixtures with fresh temporary passwords.
- Both run on pushes, pull requests, manual dispatch and weekly schedules.
  Scheduled runs use GitHub's default branch. Commit / push these files to the
  repository and enable Actions for them to run. Configure branch protection to
  require the desired jobs after reviewing the first run.
- Jobs use hosted runners, read-only repository permissions and SHA-pinned
  actions. Checkout credentials are not retained. No production secret, target
  hostname, deployment credential or pull-request-target trigger is needed.
- Gitleaks checks out full history. Local shallow clones must fetch the history
  and refs to be checked; the scanner cannot inspect commits absent from a clone.
- Available JSON reports are retained as Actions artifacts for seven days, even
  after a failing check. Scanner / install failure may prevent a report from
  being created; that job still fails.

The existing Gitea workflow also installs captions and MySQL and runs the
generated checks alongside its original release gate.

## Scope and triage

The Semgrep configuration is a reviewed, local rule set with Python process /
dynamic-code checks, SQL taint from selected request/input sources, JavaScript
dynamic-code / document-write checks and URL-to-HTML taint. It uses CE's local
analysis; it is not a complete cross-file authorization or data-flow proof.
The paired `rules.py` / `rules.js` files are deliberately unsafe **test fixtures**
and are excluded from application scanning and packaging by the explicit source
targets. Extend these fixtures whenever changing a rule.

ZAP observes an explicit set of real HTTP handler routes, not a full browser
crawl. The fixture starts no RTMP receiver, desktop capture, inference, encoder
or cloud delivery. Its desktop controller permits status reads only. It verifies
anonymous denial, actual login, authenticated reads and admin/mobile role
separation before accepting coverage. Missing passive rules or absent proxied
HTTP traffic also fail. Reports omit cookies, credentials, request/response
bodies, query values and evidence. Temporary profiles, ZAP sessions and raw logs
are removed after the run; fixture HTTP is local and has no TLS termination.

This scan does not exercise camera permissions, public proxy/TLS behavior,
live media, WebSocket streaming or every administrator mutation. Existing
regression tests and deployment checks remain necessary. To diagnose only the
fixture startup / login path, run:

```bash
.venv/bin/python tools/security_web_scan.py --fixture-smoke
```

That command writes `web-fixture.json` and explicitly reports that the scanner
was not run. It is not a substitute for a ZAP pass. A failed ZAP artifact's
`stage` identifies fixture startup, scanner startup, authenticated requests,
passive scanning or findings as the failure point.

Review findings individually. Fix leaked secrets by revoking / rotating them;
removing a line does not revoke a credential. Keep exceptions narrow and
documented, and preserve negative test fixtures. There is no generated baseline
or blanket ignore list suppressing pre-existing findings.

## Maintenance and release provenance

Review the requirements pins, action SHAs, binary versions / hashes and local
rules regularly. Obtain new archive digests from each official GitHub release's
assets metadata, then review and update `toolchain.json` together. Do not replace
hash validation with a mutable `latest` download or disable a failing scanner.
Tool pins were checked against these primary sources on December 22, 2026:

- [Gitleaks v8.30.1](https://github.com/gitleaks/gitleaks/releases/tag/v8.30.1)
- [ShellCheck v0.12.0](https://github.com/koalaman/shellcheck/releases/tag/v0.12.0)
- [Trivy v0.77.0](https://github.com/aquasecurity/trivy/releases/tag/v0.77.0)
- [ZAP v2.17.1](https://github.com/zaproxy/zaproxy/releases/tag/v2.17.1)
- [Semgrep v1.190.0](https://github.com/semgrep/semgrep/releases/tag/v1.190.0)
- [Hypothesis documentation](https://hypothesis.readthedocs.io/en/latest/)

An archive digest establishes correspondence with the reviewed download, not
that a tool or its dependencies are free of vulnerabilities.
