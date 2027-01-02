#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
task_mysql=false
task_captions=false
task_vendor=true
task_stdin=false
task_data="$PWD/data"
while (($#)); do
    case "$1" in
        --mysql) task_mysql=true; shift ;;
        --captions) task_captions=true; shift ;;
        --no-vendor) task_vendor=false; shift ;;
        --password-stdin) task_stdin=true; shift ;;
        --data-dir) task_data="${2:?Provide a data directory}"; shift 2 ;;
        *) printf '%s\n' 'Usage: ./install.sh [--mysql] [--captions] [--no-vendor] [--password-stdin] [--data-dir PATH]' >&2; exit 2 ;;
    esac
done
if ! command -v python3 >/dev/null || ! command -v ffmpeg >/dev/null || ! command -v ffprobe >/dev/null; then
    printf '%s\n' 'Install Python 3.11+, python3-venv and FFmpeg first.' 'Ubuntu / Debian: sudo apt install python3 python3-venv ffmpeg' >&2
    exit 1
fi
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,11) else "Python 3.11 or newer is required.")'
if [[ ! -x .venv/bin/python ]]; then python3 -m venv .venv; fi
.venv/bin/python -m pip install --upgrade --no-deps --only-binary=:all: --require-hashes -r requirements-bootstrap.txt </dev/null
task_package='.'
if "$task_mysql" && "$task_captions"; then task_package='.[mysql,captions]'
elif "$task_mysql"; then task_package='.[mysql]'
elif "$task_captions"; then task_package='.[captions]'; fi
.venv/bin/python -m pip install -e "$task_package" </dev/null
.venv/bin/python -m relay diagnose
if "$task_vendor"; then
    if ! .venv/bin/python -m relay vendor-player; then
        printf '%s\n' 'Installation continues with the pinned Video.js CDN fallback. Re-run ./run.sh vendor-player when online.' >&2
    fi
fi
if [[ ! -f "$task_data/settings.json" ]]; then
    task_init_args=(init --data-dir "$task_data")
    if "$task_stdin"; then task_init_args+=(--password-stdin); fi
    .venv/bin/python -m relay "${task_init_args[@]}"
fi
printf 'UbunCast Relay is installed.\nStart: ./run.sh serve --data-dir %q\nDashboard: http://127.0.0.1:8788/\n' "$task_data"
