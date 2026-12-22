PYTHON ?= .venv/bin/python
GITLEAKS ?= .security-tools/bin/gitleaks
SHELLCHECK ?= .security-tools/bin/shellcheck
TRIVY ?= .security-tools/bin/trivy
SEMGREP ?= .venv-semgrep/bin/semgrep

.PHONY: security security-full security-install security-install-web security-extended \
	security-secrets security-sast security-sast-tests security-shell security-properties \
	security-trivy security-host security-web

# Offline policy plus both regression suites. No live user profile is used.
security:
	QT_QPA_PLATFORM=offscreen $(PYTHON) tools/security_audit.py --tests

# Release gate: missing audit tools, unavailable advisories, and findings fail.
security-full:
	mkdir -p .security-reports
	QT_QPA_PLATFORM=offscreen $(PYTHON) tools/security_audit.py --tests --external --output .security-reports/audit.json

# Development tools only. The normal application installer does not call this.
security-install:
	$(PYTHON) -m pip install -r requirements-security.txt
	python3 -m venv .venv-semgrep
	.venv-semgrep/bin/python -m pip install -r requirements-semgrep.txt
	$(PYTHON) tools/install_security_tools.py gitleaks shellcheck trivy

# ZAP additionally requires Java 17+ (Ubuntu: default-jre-headless).
security-install-web:
	$(PYTHON) tools/install_security_tools.py zap

security-extended: security-full security-secrets security-sast-tests security-sast security-shell security-properties security-trivy

security-secrets:
	mkdir -p .security-reports
	$(GITLEAKS) git --config security/gitleaks.toml --redact=100 --log-opts="--all --full-history" --report-format json --report-path .security-reports/gitleaks.json .

security-sast-tests:
	$(SEMGREP) scan --metrics=off --disable-version-check --validate --config security/semgrep/rules.yml
	$(SEMGREP) scan --metrics=off --disable-version-check --test security/semgrep

security-sast:
	mkdir -p .security-reports
	$(SEMGREP) scan --metrics=off --disable-version-check --error --strict --config security/semgrep/rules.yml --json --output .security-reports/semgrep.json ubuncast ubuncast-relay/relay tools

security-shell:
	$(SHELLCHECK) --severity=warning install.sh run.sh prod.sh ubuncast-relay/install.sh ubuncast-relay/run.sh

security-properties:
	PYTHONPATH=ubuncast-relay $(PYTHON) -m unittest discover -s security/tests -v

# Scan exact installed versions, including optional extras, rather than ranges.
security-trivy:
	mkdir -p .security-reports/dependencies
	$(PYTHON) -m pip freeze --exclude-editable > .security-reports/dependencies/requirements.txt
	$(TRIVY) fs --scanners vuln --severity HIGH,CRITICAL --exit-code 1 --format json --output .security-reports/trivy.json .security-reports/dependencies

# Run on the actual deployment host. A GitHub runner is not the relay server.
security-host:
	$(TRIVY) rootfs --pkg-types os --scanners vuln --severity HIGH,CRITICAL --exit-code 1 /

security-web:
	$(PYTHON) tools/security_web_scan.py
