PYTHON ?= .venv/bin/python

.PHONY: security security-full

# Offline policy plus both regression suites. No live user profile is used.
security:
	QT_QPA_PLATFORM=offscreen $(PYTHON) tools/security_audit.py --tests

# Release gate: missing audit tools, unavailable advisories, and findings fail.
security-full:
	QT_QPA_PLATFORM=offscreen $(PYTHON) tools/security_audit.py --tests --external
